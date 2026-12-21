"""v3e akışını temizleyip v4 kaynaklarını (F, G, H, I) birleştirir.

    python training/v4_birlestir.py [--seed 4400] [--kuru]

- İlk çalıştırmada mevcut `data/train.jsonl` ve `data/validation.jsonl` dosyaları
  `data/train-v3e.jsonl` / `data/validation-v3e.jsonl` olarak yedeklenir; sonraki
  çalıştırmalar hep bu yedeklerden okur.
- Eski v3e akışından bozuk morfoloji (`saatta`, `saatlık`, `ocaka`, `aralıkı`),
  binlik noktasız 4 haneli aralıklar (`1000-1500`) ve `data/v4/haric-md5.txt`
  ile eşleşen satırlar çıkarılır.
- Yeni v4 kaynaklarının (`f`, `g`, `h`, `i`) raporlarındaki bütün eşiklerin geçmiş
  olması zorunludur (`hepsi_gecti == True`).
- Öncelik: donmuş testler (`test`, `test-v1`, `test-v2`, `test-v3`) ve `test-v4` >
  `validation` > `train`. Test/validation sızıntısı sıfırlanır.
- Çıktı: `data/train.jsonl`, `data/validation.jsonl`, `data/test-v4.jsonl`,
  `data/metadata-v4.json`. Eski test dosyalarına dokunulmaz.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
if str(KOK / "src") not in sys.path:
    sys.path.insert(0, str(KOK / "src"))
if str(KOK / "training") not in sys.path:
    sys.path.insert(0, str(KOK / "training"))

from megazeka_sayi.cikarim import koru  # noqa: E402
from v4_ortak import (  # noqa: E402
    BAYT_SINIRI,
    HARIC_4GRAM_YOLU,
    HARIC_MD5_YOLU,
    haric_4gram_yukle,
    haric_md5_yukle,
    morfoloji_hatasi_var_mi,
    ngram_hashleri,
    oku_jsonl,
    ozet,
    yaz_jsonl,
)

VERI = KOK / "data"
KAYNAKLAR = ("f", "g", "h", "i")
DONMUS_TESTLER = ("test.jsonl", "test-v1.jsonl", "test-v2.jsonl", "test-v3.jsonl")


def sha256_dosya(yol: Path) -> str:
    h = hashlib.sha256()
    with open(yol, "rb") as f:
        for parca in iter(lambda: f.read(1 << 20), b""):
            h.update(parca)
    return h.hexdigest()


def birlestir(
    eski: dict[str, list[dict]],
    yeni_kaynaklar: dict[str, dict[str, list[dict]]],
    donmus_test_girdileri: set[str],
    haric_md5: set[str],
    haric_4gram: set[str],
    seed: int = 4400,
) -> tuple[dict[str, list[dict]], dict]:
    """Saf birleştirme fonksiyonu (test edilebilir, yan etkisiz)."""
    sayim = {b: Counter() for b in ("train", "validation", "test-v4")}

    # 1. Yeni v4 kaynaklarını topla ve kendi aralarındaki çelişkileri tara
    yeni_adaylar: list[tuple[str, str, dict]] = []
    yeni_hedefler: dict[str, set[str]] = defaultdict(set)
    for k in KAYNAKLAR:
        for b, hedef_b in (("train", "train"), ("validation", "validation"), ("test", "test-v4")):
            for r in yeni_kaynaklar[k][b]:
                sat = {
                    "girdi": r["girdi"],
                    "hedef": r["hedef"],
                    "kategori": r["kategori"],
                    "sablon": r["sablon"],
                    "kaynak": k,
                }
                yeni_adaylar.append((hedef_b, k, sat))
                yeni_hedefler[sat["girdi"]].add(sat["hedef"])

    yeni_celiskili = {g for g, hs in yeni_hedefler.items() if len(hs) > 1}
    yeni_tek_hedef = {g: next(iter(hs)) for g, hs in yeni_hedefler.items() if len(hs) == 1}

    # 2. Yeni satırları filtrele (md5, 4gram, morfo, bayt, koru, çelişki)
    gecen_yeni: list[tuple[str, dict]] = []
    for b, k, r in yeni_adaylar:
        g, h = r["girdi"], r["hedef"]
        if g in yeni_celiskili:
            sayim[b]["yeni_celiskili"] += 1
            continue
        if max(len(g.encode("utf-8")), len(h.encode("utf-8"))) > BAYT_SINIRI:
            sayim[b]["yeni_bayt_asimi"] += 1
            continue
        if morfoloji_hatasi_var_mi(g, h):
            sayim[b]["yeni_morfoloji"] += 1
            continue
        if ozet(g) in haric_md5 or ozet(h) in haric_md5:
            sayim[b]["yeni_haric_md5"] += 1
            continue
        if (ngram_hashleri(g, 4) & haric_4gram) or (ngram_hashleri(h, 4) & haric_4gram):
            sayim[b]["yeni_haric_4gram"] += 1
            continue
        c, u = koru(g, h)
        if c != h or u:
            sayim[b]["yeni_koru_uyumsuz"] += 1
            continue
        if b != "test-v4" and g in donmus_test_girdileri:
            sayim[b]["yeni_donmus_test_cakismasi"] += 1
            continue
        gecen_yeni.append((b, r))

    # 3. Eski v3e satırlarını temizle
    gecen_eski: list[tuple[str, dict]] = []
    for b in ("train", "validation"):
        for r in eski[b]:
            g, h = r["girdi"], r["hedef"]
            if ozet(g) in haric_md5 or ozet(h) in haric_md5:
                sayim[b]["eski_haric_md5"] += 1
                continue
            if morfoloji_hatasi_var_mi(g, h):
                sayim[b]["eski_morfoloji"] += 1
                continue
            if max(len(g.encode("utf-8")), len(h.encode("utf-8"))) > BAYT_SINIRI:
                sayim[b]["eski_bayt_asimi"] += 1
                continue
            if g in yeni_celiskili:
                sayim[b]["eski_yeni_celiskili"] += 1
                continue
            if g in yeni_tek_hedef:
                if yeni_tek_hedef[g] != h:
                    sayim[b]["eski_v4_ile_celisen"] += 1
                else:
                    sayim[b]["eski_v4_ile_ayni"] += 1
                continue
            sat = {k2: v2 for k2, v2 in r.items() if k2 != "olgu"}
            if "kaynak" not in sat:
                sat["kaynak"] = "v3e"
            gecen_eski.append((b, sat))

    # 4. Bölüm önceliği: test-v4 > validation > train (girdi ve pozitif hedef izolasyonu)
    sahip_g: dict[str, str] = {}
    sahip_h: dict[str, str] = {}
    tum_adaylar = gecen_yeni + gecen_eski
    for oncelik in ("test-v4", "validation", "train"):
        for b, r in tum_adaylar:
            if b == oncelik:
                sahip_g.setdefault(r["girdi"], b)
                if r["girdi"] != r["hedef"]:
                    sahip_h.setdefault(r["hedef"], b)

    temiz: dict[str, list[dict]] = {"train": [], "validation": [], "test-v4": []}
    gorulen: dict[str, set[tuple[str, str]]] = {b: set() for b in temiz}
    # Eski E1 satırlarının kasıtlı 2x ağırlığını koru, diğer her şeyi tekilleştir.
    e1_sayac: Counter[tuple[str, str]] = Counter()

    for b, r in tum_adaylar:
        g, h = r["girdi"], r["hedef"]
        if sahip_g.get(g) != b:
            sayim[b]["bolum_girdi_cakismasi"] += 1
            continue
        if g != h and sahip_h.get(h) != b:
            sayim[b]["bolum_hedef_cakismasi"] += 1
            continue
        anahtar = (g, h)
        is_e1 = b == "train" and r.get("kaynak") == "e" and str(r.get("sablon", "")).startswith("v3e-e1-")
        if is_e1:
            e1_sayac[anahtar] += 1
            if e1_sayac[anahtar] > 2:
                sayim[b]["yinelenen"] += 1
                continue
            temiz[b].append(r)
        else:
            if anahtar in gorulen[b]:
                sayim[b]["yinelenen"] += 1
                continue
            gorulen[b].add(anahtar)
            temiz[b].append(r)

    rapor = {
        "versiyon": "v4",
        "seed": seed,
        "yeni_kaynaklar_arasi_celiski": len(yeni_celiskili),
        "bolumler": {},
    }
    for b, satirlar in temiz.items():
        random.Random(f"{seed}-{b}").shuffle(satirlar)
        rapor["bolumler"][b] = {
            "satir": len(satirlar),
            "kaynak": dict(sorted(Counter(r.get("kaynak", "?") for r in satirlar).items())),
            "kategori": dict(sorted(Counter(r["kategori"] for r in satirlar).items())),
            "negatif_payi": round(sum(r["girdi"] == r["hedef"] for r in satirlar) / max(1, len(satirlar)), 4),
            "max_bayt": max((max(len(r["girdi"].encode()), len(r["hedef"].encode())) for r in satirlar), default=0),
            "elemeler": dict(sorted(sayim[b].items())),
            "cikarilan_toplam": sum(sayim[b].values()),
        }
    return temiz, rapor


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--seed", type=int, default=4400)
    ap.add_argument("--kuru", action="store_true", help="dosya yazmadan kontrol et")
    ap.add_argument("--data", type=Path, default=VERI)
    ap.add_argument("--haric-md5", type=Path, default=HARIC_MD5_YOLU)
    ap.add_argument("--haric-4gram", type=Path, default=HARIC_4GRAM_YOLU)
    a = ap.parse_args(argv)

    v4_dir = a.data / "v4"
    # Tüm kaynak raporları geçmiş olmalı
    for k in KAYNAKLAR:
        rp = v4_dir / f"{k}-rapor.json"
        if not rp.exists():
            raise FileNotFoundError(f"Eksik kaynak raporu: {rp}")
        r = json.loads(rp.read_text(encoding="utf-8"))
        if not r.get("hepsi_gecti"):
            kalan = [ek for ek, ev in r.get("esikler", {}).items() if not ev.get("gecti")]
            raise ValueError(f"Kaynak {k} eşikleri geçmedi: {kalan}")

    yeni_kaynaklar = {
        k: {b: oku_jsonl(v4_dir / f"{k}-{b}.jsonl") for b in ("train", "validation", "test")}
        for k in KAYNAKLAR
    }

    eski = {}
    for b in ("train", "validation"):
        yedek = a.data / f"{b}-v3e.jsonl"
        eski[b] = oku_jsonl(yedek if yedek.exists() else a.data / f"{b}.jsonl")

    donmus_test_girdileri: set[str] = set()
    for tf in DONMUS_TESTLER:
        p = a.data / tf
        if p.exists():
            donmus_test_girdileri |= {r["girdi"] for r in oku_jsonl(p)}

    haric_md5 = haric_md5_yukle(a.haric_md5)
    haric_4gram = haric_4gram_yukle(a.haric_4gram)

    temiz, rapor = birlestir(eski, yeni_kaynaklar, donmus_test_girdileri, haric_md5, haric_4gram, a.seed)

    if not a.kuru:
        for b in ("train", "validation"):
            yedek = a.data / f"{b}-v3e.jsonl"
            if not yedek.exists():
                shutil.copyfile(a.data / f"{b}.jsonl", yedek)
        yaz_jsonl(a.data / "train.jsonl", temiz["train"])
        yaz_jsonl(a.data / "validation.jsonl", temiz["validation"])
        yaz_jsonl(a.data / "test-v4.jsonl", temiz["test-v4"])
        rapor["sha256"] = {
            "train.jsonl": sha256_dosya(a.data / "train.jsonl"),
            "validation.jsonl": sha256_dosya(a.data / "validation.jsonl"),
            "test-v4.jsonl": sha256_dosya(a.data / "test-v4.jsonl"),
        }
        (a.data / "metadata-v4.json").write_text(json.dumps(rapor, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps(rapor, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
