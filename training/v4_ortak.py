"""Megazeka-Sayı v4 veri kaynakları için ortak yardımcılar, dışlama ve kalite denetimi.

Tüm v4 üreteçleri (`v4_hatalar.py`, `v4_atasozu_deyim.py`, `v4_modern_asr.py`, `v4_gercek_cv.py`)
bu modülü kullanarak aynı morfoloji, koruma uyumu, kör dışlama ve çeşitlilik standartlarını garanti eder.
`evaluation/*.jsonl` dosyaları asla açılmaz; yalnız hashlenmiş `data/v4/haric-md5.txt` ve
`data/v4/haric-3gram.txt` dosyaları okunur.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
if str(KOK / "src") not in sys.path:
    sys.path.insert(0, str(KOK / "src"))
if str(KOK / "training") not in sys.path:
    sys.path.insert(0, str(KOK / "training"))

from megazeka_sayi import sayilar as S  # noqa: E402
from megazeka_sayi.cikarim import koru  # noqa: E402
from megazeka_sayi.turkce import (  # noqa: E402
    SERT_UNSUZ,
    UNLULER,
    ae,
    ek_uret,
    iiuu,
    ilk_harfi_buyut,
    inflect,
    lower_tr,
    son_unlu,
    written_suffix,
)
from uret import cv_duz  # noqa: E402

BAYT_SINIRI = 180
CV_YOLU = KOK.parent / "proje" / "megazeka" / "data" / "raw" / "common_voice_tr.txt"
HARIC_MD5_YOLU = KOK / "data" / "v4" / "haric-md5.txt"
HARIC_4GRAM_YOLU = KOK / "data" / "v4" / "haric-4gram.txt"
HARIC_ATASOZU_3GRAM_YOLU = KOK / "data" / "v4" / "haric-atasozu-3gram.txt"

_BOZUK_MORFO = re.compile(r"\b(?:saatta|saattan|saata|saatlık|ocaka|aralıkı)\b")
_NOKTASIZ_ARALIK = re.compile(r"\b\d{4}-\d{4}\b")
_NOKTALAMA = re.compile(r"[^\w\s]|_")

_SAAT_EKLERI = {
    "bulunma": "te",
    "ayrilma": "ten",
    "yonelme": "e",
    "belirtme": "i",
    "ilgi": "in",
    "iyelik3": "i",
    "vasita": "le",
    "lik": "lik",
    "cogul": "ler",
    "cogul_bulunma": "lerde",
    "bulunma_ki": "teki",
}


def ozet(metin: str) -> str:
    return hashlib.md5(cv_duz(metin).encode("utf-8")).hexdigest()


def haric_md5_yukle(yol: Path = HARIC_MD5_YOLU) -> set[str]:
    satirlar = yol.read_text(encoding="utf-8").splitlines()
    if any(not re.fullmatch("[0-9a-f]{32}", s.strip()) for s in satirlar if s.strip()):
        raise ValueError(f"Geçersiz md5: {yol}")
    return {s.strip() for s in satirlar if s.strip()}


def haric_4gram_yukle(yol: Path = HARIC_4GRAM_YOLU) -> set[str]:
    satirlar = yol.read_text(encoding="utf-8").splitlines()
    if any(not re.fullmatch("[0-9a-f]{32}", s.strip()) for s in satirlar if s.strip()):
        raise ValueError(f"Geçersiz 4-gram hash: {yol}")
    return {s.strip() for s in satirlar if s.strip()}


def haric_atasozu_3gram_yukle(yol: Path = HARIC_ATASOZU_3GRAM_YOLU) -> set[str]:
    satirlar = yol.read_text(encoding="utf-8").splitlines()
    if any(not re.fullmatch("[0-9a-f]{32}", s.strip()) for s in satirlar if s.strip()):
        raise ValueError(f"Geçersiz atasözü 3-gram hash: {yol}")
    return {s.strip() for s in satirlar if s.strip()}


def ngram_hashleri(metin: str, n: int) -> set[str]:
    w = re.findall(r"[^\W\d_]+", lower_tr(metin))
    return {
        hashlib.md5(" ".join(w[i : i + n]).encode("utf-8")).hexdigest()
        for i in range(len(w) - n + 1)
    }


def dislanmali_mi(
    girdi: str,
    hedef: str,
    haric_md5: set[str],
    haric_4gram: set[str] | None = None,
    haric_atasozu_3gram: set[str] | None = None,
) -> bool:
    if ozet(girdi) in haric_md5 or ozet(hedef) in haric_md5:
        return True
    if haric_4gram:
        if (ngram_hashleri(girdi, 4) & haric_4gram) or (ngram_hashleri(hedef, 4) & haric_4gram):
            return True
    if haric_atasozu_3gram:
        if (ngram_hashleri(girdi, 3) & haric_atasozu_3gram) or (ngram_hashleri(hedef, 3) & haric_atasozu_3gram):
            return True
    return False


def cek_tr(kelime: str, ek: str) -> tuple[str, str]:
    """`turkce.inflect` sarmalayıcısı: `saat` sözcüğünü ince çeker (saatte/saatten/saate/saatlik)."""
    onceki, bosluk, son = kelime.rpartition(" ")
    if lower_tr(son) == "saat":
        parca = _SAAT_EKLERI[ek]
        return onceki + bosluk + son + parca, parca
    return inflect(kelime, ek)


def ek_parcasi(kok: str, tur: str) -> str:
    """İyelik, ek-fiil ve standart durum ekleri."""
    u = son_unlu(kok)
    ince = iiuu(u)
    sesli = lower_tr(kok)[-1] in UNLULER
    d = "t" if lower_tr(kok)[-1] in SERT_UNSUZ else "d"
    if tur in {"m", "n", "miz", "niz"}:
        return ("" if sesli else ince) + {
            "m": "m",
            "n": "n",
            "miz": "m" + ince + "z",
            "niz": "n" + ince + "z",
        }[tur]
    if tur == "si":
        return ("s" if sesli else "") + ince
    if tur == "leri":
        return "l" + ae(u) + "r" + ("ı" if ae(u) == "a" else "i")
    if tur == "sini":
        return ek_parcasi(kok, "si") + "n" + ince
    if tur == "dir":
        return d + ince + "r"
    if tur == "di":
        return ("y" if sesli else "") + d + ince
    if tur == "mis":
        return ("y" if sesli else "") + "m" + ince + "ş"
    return cek_tr(kok, tur)[1]


def iyelik_hal(n: int, hal: str) -> tuple[str, str]:
    """3. tekil iyelik + hâl: kırkını → 40'ını, ellisinden → 50'sinden, otuzunda → 30'unda."""
    soz = S.sayi_oku(n)
    son = soz.split()[-1]
    p = ek_parcasi(son, "si")
    u = son_unlu(p)
    ek = p + {
        "": "",
        "ni": "n" + iiuu(u),
        "nde": "nd" + ae(u),
        "nden": "nd" + ae(u) + "n",
        "ne": "n" + ae(u),
    }[hal]
    return S.yaz_sayi(n) + "'" + ek, soz + ek


def sayi_ekli(n: int, ek: str | None = None) -> tuple[str, str]:
    """(yazılı, sözlü) tam sayı, isteğe bağlı ekli (4'e / dörde; 1.000'i / bini)."""
    yaz = S.yaz_sayi(n)
    soz = S.sayi_oku(n)
    if not ek:
        return yaz, soz
    son = soz.split()[-1]
    if ek in {"bulunma", "ayrilma", "yonelme", "belirtme", "ilgi", "iyelik3", "vasita", "lik", "cogul", "cogul_bulunma", "bulunma_ki"}:
        parca = written_suffix(son, ek)
        soz_ekli, _ = inflect(soz, ek)
        return f"{yaz}'{parca}", soz_ekli
    parca = ek_parcasi(son, ek)
    return f"{yaz}'{parca}", soz + parca


def para_tl(
    lira: int,
    kurus: int | None = None,
    ek: str | None = None,
    turk_lirasi: bool = False,
) -> tuple[str, str]:
    """(yazılı, sözlü) TL biçimi. Ek TL okunuşuna (`te le`) göre, sözlü `lira`ya göre."""
    if kurus is None:
        yaz = f"{S.yaz_sayi(lira)} TL"
        soz_temel = f"{S.sayi_oku(lira)} {'Türk lirası' if turk_lirasi else 'lira'}"
    else:
        yaz = f"{S.yaz_sayi(lira)},{kurus:02d} TL"
        if turk_lirasi:
            soz_temel = f"{S.sayi_oku(lira)} Türk lirası {S.sayi_oku(kurus)} kuruş"
        else:
            soz_temel = f"{S.sayi_oku(lira)} lira {S.sayi_oku(kurus)} kuruş"
    if not ek or turk_lirasi:
        return yaz, soz_temel
    yaz_ek = ek_parcasi("tele", ek)
    if kurus is None:
        soz_ek = ek_parcasi("lira", ek)
        return f"{yaz}'{yaz_ek}", soz_temel + soz_ek
    # Kuruşlu parada ek son sözcük olan kuruş'a gelir
    soz_ek = ek_parcasi("kuruş", ek)
    return f"{yaz}'{yaz_ek}", soz_temel + soz_ek


def duzlestir_bicim(metin: str) -> str:
    """Cümle noktalama ve büyük harfini ASR benzeri küçük harf noktalamasız biçime indirir.
    Sayı içi `.` `,` `%` `-` `'` `:` işaretlerini korur!"""
    s = lower_tr(metin)
    # Cümle kenar/ara noktalamasını kaldır ama rakam içi işaretlere dokunma
    s = re.sub(r'["""“”„«»!?();:…]+', " ", s)
    # Sözcük sonundaki nokta veya virgülü kaldır (rakam arası değilse)
    s = re.sub(r"(?<!\d)[.,](?!\d)", " ", s)
    s = re.sub(r"(?<=\d)[.,](?=\s|$)", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def bas_harf(metin: str) -> str:
    return ilk_harfi_buyut(metin) if metin and metin[0].isalpha() else metin


def morfoloji_hatasi_var_mi(girdi: str, hedef: str) -> bool:
    if _BOZUK_MORFO.search(lower_tr(girdi)) or _BOZUK_MORFO.search(lower_tr(hedef)):
        return True
    if _NOKTASIZ_ARALIK.search(hedef):
        # 1990-2000 gibi yıl aralığı hariç 4 haneli noktasız aralık yasak
        for m in _NOKTASIZ_ARALIK.finditer(hedef):
            a, b = (int(x) for x in m.group(0).split("-"))
            if not (1800 <= a <= 2100 and 1800 <= b <= 2100):
                return True
    return False


def satir_gecerli_mi(
    girdi: str,
    hedef: str,
    haric_md5: set[str],
    haric_4gram: set[str] | None = None,
    haric_atasozu_3gram: set[str] | None = None,
    koru_zorunlu: bool = True,
) -> tuple[bool, str]:
    """Tek satırı bayt sınırı, morfoloji, dışlama ve `koru()` uyumu açısından doğrular."""
    if not girdi or not hedef:
        return False, "bos"
    if max(len(girdi.encode("utf-8")), len(hedef.encode("utf-8"))) > BAYT_SINIRI:
        return False, "bayt_asimi"
    if morfoloji_hatasi_var_mi(girdi, hedef):
        return False, "morfoloji"
    if dislanmali_mi(girdi, hedef, haric_md5, haric_4gram, haric_atasozu_3gram):
        return False, "dislandi"
    if koru_zorunlu:
        c, u = koru(girdi, hedef)
        if c != hedef or u:
            return False, "koru_uyumsuz"
    return True, "ok"


def yaz_jsonl(yol: Path, satirlar: list[dict]) -> None:
    yol.parent.mkdir(parents=True, exist_ok=True)
    with open(yol, "w", encoding="utf-8", newline="\n") as f:
        for r in satirlar:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def oku_jsonl(yol: Path) -> list[dict]:
    return [json.loads(s) for s in yol.read_text(encoding="utf-8").splitlines() if s.strip()]


def kaynak_raporu(
    ad: str,
    bolumler: dict[str, list[dict]],
    haric_md5: set[str],
    haric_4gram: set[str] | None = None,
    haric_atasozu_3gram: set[str] | None = None,
    min_sablon: int = 150,
    max_sablon_payi: float = 0.015,
    max_ilk_sozcuk_payi: float = 0.06,
) -> dict:
    """Bir v4 kaynağının tüm kalite ve çeşitlilik eşiklerini hesaplar."""
    train = bolumler["train"]
    val = bolumler["validation"]
    test = bolumler["test"]

    # Bölüm izolasyonu
    tr_s = {r["sablon"] for r in train}
    va_s = {r["sablon"] for r in val}
    te_s = {r["sablon"] for r in test}
    tr_g = {r["girdi"] for r in train}
    va_g = {r["girdi"] for r in val}
    te_g = {r["girdi"] for r in test}

    # Çelişki taraması
    hedefler: dict[str, set[str]] = {}
    koru_hatasi = 0
    morfo_hatasi = 0
    bayt_hatasi = 0
    md5_cakisma = 0
    gram4_cakisma = 0
    ata3_cakisma = 0
    for rows in (train, val, test):
        for r in rows:
            g, h = r["girdi"], r["hedef"]
            hedefler.setdefault(g, set()).add(h)
            if max(len(g.encode("utf-8")), len(h.encode("utf-8"))) > BAYT_SINIRI:
                bayt_hatasi += 1
            if morfoloji_hatasi_var_mi(g, h):
                morfo_hatasi += 1
            if ozet(g) in haric_md5 or ozet(h) in haric_md5:
                md5_cakisma += 1
            if haric_4gram and ((ngram_hashleri(g, 4) & haric_4gram) or (ngram_hashleri(h, 4) & haric_4gram)):
                gram4_cakisma += 1
            if haric_atasozu_3gram and ((ngram_hashleri(g, 3) & haric_atasozu_3gram) or (ngram_hashleri(h, 3) & haric_atasozu_3gram)):
                ata3_cakisma += 1
            c, u = koru(g, h)
            if c != h or u:
                koru_hatasi += 1
    celiski = sum(1 for hs in hedefler.values() if len(hs) > 1)

    sablon_say = Counter(r["sablon"] for r in train)
    ilk_say = Counter(lower_tr(r["girdi"].split()[0]) for r in train if r["girdi"].split())
    en_sik_sablon_payi = (sablon_say.most_common(1)[0][1] / len(train)) if train else 0.0
    en_sik_ilk_payi = (ilk_say.most_common(1)[0][1] / len(train)) if train else 0.0
    neg_payi = sum(r["girdi"] == r["hedef"] for r in train) / max(1, len(train))

    esikler = {
        "koru_hatasi_sifir": {"deger": koru_hatasi, "gecti": koru_hatasi == 0},
        "morfo_hatasi_sifir": {"deger": morfo_hatasi, "gecti": morfo_hatasi == 0},
        "bayt_siniri": {"deger": bayt_hatasi, "gecti": bayt_hatasi == 0},
        "celiski_sifir": {"deger": celiski, "gecti": celiski == 0},
        "md5_cakisma_sifir": {"deger": md5_cakisma, "gecti": md5_cakisma == 0},
        "gram4_cakisma_sifir": {
            "deger": gram4_cakisma,
            "gecti": (gram4_cakisma == 0) if haric_4gram is not None else True,
        },
        "atasozu_gram3_cakisma_sifir": {
            "deger": ata3_cakisma,
            "gecti": (ata3_cakisma == 0) if haric_atasozu_3gram is not None else True,
        },
        "test_sablon_ayrik": {"deger": len(te_s & (tr_s | va_s)), "gecti": len(te_s & (tr_s | va_s)) == 0},
        "test_girdi_ayrik": {"deger": len(te_g & (tr_g | va_g)), "gecti": len(te_g & (tr_g | va_g)) == 0},
        "val_girdi_ayrik": {"deger": len(va_g & tr_g), "gecti": len(va_g & tr_g) == 0},
        "min_sablon": {"deger": len(tr_s | va_s | te_s), "esik": min_sablon, "gecti": len(tr_s | va_s | te_s) >= min_sablon},
        "max_sablon_payi": {
            "deger": round(en_sik_sablon_payi, 4),
            "esik": max_sablon_payi,
            "gecti": en_sik_sablon_payi <= max_sablon_payi,
        },
        "max_ilk_sozcuk_payi": {
            "deger": round(en_sik_ilk_payi, 4),
            "esik": max_ilk_sozcuk_payi,
            "gecti": en_sik_ilk_payi <= max_ilk_sozcuk_payi,
        },
    }
    return {
        "kaynak": ad,
        "bolumler": {
            b: {
                "satir": len(rows),
                "negatif_payi": round(sum(r["girdi"] == r["hedef"] for r in rows) / max(1, len(rows)), 4),
                "sablon": len({r["sablon"] for r in rows}),
                "kategori": dict(sorted(Counter(r["kategori"] for r in rows).items())),
            }
            for b, rows in bolumler.items()
        },
        "train_en_sik_sablon": sablon_say.most_common(5),
        "train_en_sik_ilk_sozcuk": ilk_say.most_common(5),
        "train_negatif_payi": round(neg_payi, 4),
        "esikler": esikler,
        "hepsi_gecti": all(e["gecti"] for e in esikler.values()),
    }
