"""Megazeka-Sayı ByT5 + LoRA kontrol noktasını birleştirip llama.cpp GGUF'a (F16 + kuantalama) aktarır.

ByT5 ham UTF-8 bayt token kimlikleri kullanır (0=<pad>, 1=</s>, 2=<unk>, 3..258=0x00..0xFF baytları).
Standart llama.cpp T5 UGM dönüştürücüsü SentencePiece dosyası bekler ve bayt geri dönüşü (byte fallback)
uygulamadığı için <unk> üretir. Bu betik 0x20 boşluğunu ID 35'te '▁' (U+2581), kalan 255 baytı <0xXX>
BYTE token'ı olarak gömerek llama-completion'da Hugging Face ByT5Tokenizer ile 1-1 bayt-birebir kimlik üretir.
"""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile
import torch
from peft import PeftModel
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

ROOT = Path(__file__).resolve().parents[1]


def merge_checkpoint(base_dir: Path, checkpoint_dir: Path, merged_dir: Path):
    merged_dir.mkdir(parents=True, exist_ok=True)
    local_only = base_dir.exists()
    base_ref = str(base_dir) if local_only else "google/byt5-base"
    tokenizer = AutoTokenizer.from_pretrained(base_ref, local_files_only=local_only)
    base = AutoModelForSeq2SeqLM.from_pretrained(base_ref, local_files_only=local_only, dtype=torch.float32)
    model = PeftModel.from_pretrained(base, checkpoint_dir, local_files_only=True)
    merged = model.merge_and_unload()
    merged.save_pretrained(merged_dir, safe_serialization=True)
    tokenizer.save_pretrained(merged_dir)


def export_f16(merged_dir: Path, out_f16: Path, llama_cpp_dir: Path, model_name: str):
    sys.path.insert(0, str(llama_cpp_dir / "gguf-py"))
    sys.path.insert(0, str(llama_cpp_dir))
    import gguf
    from conversion.base import SentencePieceTokenTypes
    from conversion.t5 import T5Model

    class ByT5Model(T5Model):
        model_arch = gguf.MODEL_ARCH.T5

        def set_vocab(self):
            vocab_size = self.hparams.get("vocab_size", 384)
            tokens: list[bytes] = [b"<pad>", b"</s>", b"<unk>"]
            scores: list[float] = [0.0, 0.0, 0.0]
            toktypes: list[int] = [
                SentencePieceTokenTypes.CONTROL,
                SentencePieceTokenTypes.CONTROL,
                SentencePieceTokenTypes.UNKNOWN,
            ]
            for b in range(256):
                if b == 0x20:
                    tokens.append("\u2581".encode("utf-8"))
                    scores.append(0.0)
                    toktypes.append(SentencePieceTokenTypes.NORMAL)
                else:
                    tokens.append(f"<0x{b:02X}>".encode("utf-8"))
                    scores.append(-10.0)
                    toktypes.append(SentencePieceTokenTypes.BYTE)
            for idx in range(100):
                tokens.append(f"<extra_id_{idx}>".encode("utf-8"))
                scores.append(-1000.0)
                toktypes.append(SentencePieceTokenTypes.UNUSED)
            while len(tokens) < vocab_size:
                tokens.append(f"[PAD{len(tokens)}]".encode("utf-8"))
                scores.append(-1000.0)
                toktypes.append(SentencePieceTokenTypes.UNUSED)

            self.gguf_writer.add_tokenizer_model("llama")
            self.gguf_writer.add_tokenizer_pre("default")
            self.gguf_writer.add_token_list(tokens)
            self.gguf_writer.add_token_scores(scores)
            self.gguf_writer.add_token_types(toktypes)
            self.gguf_writer.add_add_space_prefix(False)
            self.gguf_writer.add_remove_extra_whitespaces(False)
            self.gguf_writer.add_clean_spaces(False)
            self.gguf_writer.add_pad_token_id(0)
            self.gguf_writer.add_eos_token_id(1)
            self.gguf_writer.add_unk_token_id(2)
            self.gguf_writer.add_add_bos_token(False)
            self.gguf_writer.add_add_eos_token(True)

    out_f16.parent.mkdir(parents=True, exist_ok=True)
    conv = ByT5Model(
        dir_model=merged_dir,
        ftype=gguf.LlamaFileType.MOSTLY_F16,
        fname_out=out_f16,
        is_big_endian=False,
        use_temp_file=True,
        eager=False,
        metadata_override=None,
        model_name=model_name,
        split_max_tensors=0,
        split_max_size=0,
        dry_run=False,
        small_first_shard=False,
    )
    conv.write()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=ROOT.parent / "proje/megazeka/models/base-byt5-base")
    parser.add_argument("--checkpoint", type=Path, default=ROOT / "models/checkpoints/v4-best")
    parser.add_argument("--llama-cpp", type=Path, required=True, help="llama.cpp kaynak klasörü")
    parser.add_argument("--quantize-bin", type=Path, help="İsteğe bağlı llama-quantize çalıştırılabilir yolu")
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--prefix", default="megazeka-sayi-v4")
    parser.add_argument("--quants", nargs="*", default=["Q8_0", "Q4_K_M"])
    parser.add_argument("--model-name", default="Megazeka-Sayı v4.0 (ByT5-base Turkish ITN)")
    args = parser.parse_args()

    with tempfile.TemporaryDirectory(prefix="megazeka-sayi-merge-") as tmp:
        merged_dir = Path(tmp) / "merged"
        merge_checkpoint(args.base, args.checkpoint, merged_dir)
        out_f16 = args.out_dir / f"{args.prefix}-f16.gguf"
        export_f16(merged_dir, out_f16, args.llama_cpp, args.model_name)
        print("Wrote:", out_f16, f"({out_f16.stat().st_size / 1e6:.1f} MB)")
        if args.quantize_bin:
            for q in args.quants:
                dst = args.out_dir / f"{args.prefix}-{q.lower()}.gguf"
                subprocess.run([str(args.quantize_bin), str(out_f16), str(dst), q], check=True)
                print("Wrote:", dst, f"({dst.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
