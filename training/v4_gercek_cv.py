"""Megazeka-Sayı v4 · Kaynak I: Kullanılmamış Common Voice TR CC0 + Doğru Morfolojili Uzun Karma Sentetik.

Kullanım:
    python training/v4_gercek_cv.py --seed 4404 --out data/v4 --train 18000 --validation 800 --test 800

Alt olgular:
  * I1a (`v4i-cvk-<md5[:8]>`): Daha önce kullanılmamış, `v3_gercek.d1_grubu` onaylı güvenli sayı-köklü
    Common Voice TR CC0 cümleleri (girdi = hedef; özgün ve `cv_duz` biçimleri aynı bölümde).
  * I1b (`v4i-cvd-<md5[:8]>`): Daha önce kullanılmamış, rakamsız/sembolsüz, ≥4 sözcüklü, sayı-köksüz
    doğal Türkçe Common Voice TR CC0 cümleleri (girdi = hedef; özgün ve `cv_duz` biçimleri aynı bölümde).
  * I2 (`v4i-karma-<no>`): 192 ayrı şablonla doğru morfolojili uzun, karma çok-varlıklı & ekli
    yüksek zorluklu sentetik cümleler (~%85 pozitif + %15 idempotent yazılı negatif):
      - İnce çekimli `saat` (`saatte`, `saatten`, `saate`, `saatlik`, `saati`, `saatin`, `saatle`)
      - Doğru ay ekli tarihler (`14 Ocak'ta`, `25 Aralık'tan`, `8 Kasım 2026'da`, `29 Ekim 1923'te`)
      - Büyük iç sıfırlı sayılar (ekli/eksiz: `1.005.002`, `20.004.050`, `3.010.000 TL`, `7.002'den`)
      - Ekli ondalıklar, yüzdeler ve birimler (`3,14'ten`, `0,05'lik`, `%42,5'ten`, `48 kHz'de`, `300 kWh'lik`)
      - 3 farklı varlıklı uzun pasajlar (≤180 bayt; belirsiz telefon elenir; bulaşma dirençli)
      - Soru ekli ve idempotent (zaten doğru yazılı) uzun cümleler

Körlük kuralı: `evaluation/` klasörü asla okunmaz veya listelenmez; dışlama yalnız `v4_ortak` üzerinden
hashlenmiş `data/v4/haric-md5.txt` ve `data/v4/haric-4gram.txt` dosyalarıyla yapılır.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
if str(KOK / "src") not in sys.path:
    sys.path.insert(0, str(KOK / "src"))
if str(KOK / "training") not in sys.path:
    sys.path.insert(0, str(KOK / "training"))

from megazeka_sayi import sayilar as S  # noqa: E402
from megazeka_sayi import varliklar as V  # noqa: E402
from megazeka_sayi.turkce import (  # noqa: E402
    iiuu,
    inflect,
    lower_tr,
    son_unlu,
    written_suffix,
)
from megazeka_sayi.varliklar import AYLAR, Varlik  # noqa: E402
from uret import SAYI_KOKLERI, cv_duz  # noqa: E402
import v2_sayisal as V2  # noqa: E402
import v3_birlestir as V3B  # noqa: E402
import v3_gercek as V3  # noqa: E402
import v4_ortak as O  # noqa: E402

BOLUMLER = ("train", "validation", "test")
_TURKCE_IZINLI_KARAKTER = re.compile(r"[^a-zA-ZçğıöşüÇĞİÖŞÜâîûÂÎÛ\s.,!?;:'\"’‘“”„«»\-–—()…]")
_SAYI_SEMBOL = re.compile(r"\d|[%&@#/+=*<>°²³]")
_SERT_AYLAR_YUMUSAR = frozenset({"Ocak", "Aralık"})

# ======================================================================================================
# 1. I1: KULLANILMAMIŞ COMMON VOICE TR CC0 HAVUZU
# ======================================================================================================


def referans_veri_dosyalari(data_dir: Path = KOK / "data") -> list[Path]:
    """Determinizm için train-v3e/validation-v3e varsa onları, yoksa mevcut train/validation ve test-*.jsonl'yi döner.
    ASLA `evaluation/` dizinine bakmaz."""
    dosyalar: list[Path] = []
    for ad, yedek in (("train.jsonl", "train-v3e.jsonl"), ("validation.jsonl", "validation-v3e.jsonl")):
        p = data_dir / yedek if (data_dir / yedek).exists() else data_dir / ad
        if p.exists():
            dosyalar.append(p)
    for ad in ("test.jsonl", "test-v1.jsonl", "test-v2.jsonl", "test-v3.jsonl"):
        p = data_dir / ad
        if p.exists():
            dosyalar.append(p)
    return dosyalar


def kullanilan_cv_duz_yukle(data_dir: Path = KOK / "data") -> set[str]:
    """Mevcut v1–v3 veri dosyalarında geçmiş tüm `cv_duz` cümlelerini toplar."""
    kullanilan: set[str] = set()
    for p in referans_veri_dosyalari(data_dir):
        with open(p, "r", encoding="utf-8") as f:
            for satir in f:
                if not satir.strip():
                    continue
                r = json.loads(satir)
                kullanilan.add(cv_duz(r["girdi"]))
                kullanilan.add(cv_duz(r["hedef"]))
    return kullanilan


def cv_bolum_kovasi(oz: str) -> str:
    """`oz[:8]` (şablon kimliği öneki) üzerinden deterministik bölüm ataması.
    Aynı cümlenin özgün ve düz biçimi (ve olası 8-hex çakışması) kesinlikle aynı bölüme düşer."""
    kova = int(oz[:8], 16) % 100
    if kova < 6:
        return "test"
    if kova < 12:
        return "validation"
    return "train"


def i1b_uygun_mu(metin: str) -> bool:
    """Sayı-köksüz, rakam/sembol içermeyen, ≥4 sözcüklü doğal Türkçe cümle mi?"""
    if not metin or len(metin.encode("utf-8")) > O.BAYT_SINIRI:
        return False
    if _SAYI_SEMBOL.search(metin):
        return False
    if _TURKCE_IZINLI_KARAKTER.search(metin):
        return False
    if re.search(r"[qwxQWX]", metin):
        return False
    tk = V3.sozcukler(metin)
    if len(tk) < 4:
        return False
    if any(w.startswith(SAYI_KOKLERI) for w in tk):
        return False
    return True


def i1_havuz_yukle(
    cv_yolu: Path,
    kullanilan: set[str],
    haric_md5: set[str],
    haric_4gram: set[str],
    seed: int = 4404,
) -> tuple[dict[str, dict[str, list[tuple[str, str, str]]]], dict[str, int]]:
    """Common Voice TR dosyasından kullanılmamış I1a ve I1b havuzlarını yükler.

    Dönen yapı:
        havuz[bolum]["i1a" | "i1b"] = [(oz, ozgun, duz), ...]
    """
    if not cv_yolu.exists():
        raise FileNotFoundError(f"Common Voice dosyası bulunamadı: {cv_yolu}")

    havuz: dict[str, dict[str, list[tuple[str, str, str]]]] = {
        b: {"i1a": [], "i1b": []} for b in BOLUMLER
    }
    i1a_grup_havuz: dict[str, dict[str, list[tuple[str, str, str]]]] = {
        b: {"zamir": [], "diger": [], "bir_cesitli": [], "bir_diger": []} for b in BOLUMLER
    }
    gorulen_duz: set[str] = set()
    sayim: Counter[str] = Counter()

    for ham in cv_yolu.read_text(encoding="utf-8-sig").splitlines():
        t = ham.strip()
        if not t:
            continue
        sayim["toplam_cv"] += 1
        d = cv_duz(t)
        if not d:
            sayim["bos_duz"] += 1
            continue
        if d in kullanilan:
            sayim["daha_once_kullanilmis"] += 1
            continue
        if d in gorulen_duz:
            sayim["cv_yinelenen"] += 1
            continue
        gorulen_duz.add(d)

        if len(t.encode("utf-8")) > O.BAYT_SINIRI:
            sayim["bayt_asimi"] += 1
            continue
        if O.morfoloji_hatasi_var_mi(t, t) or O.morfoloji_hatasi_var_mi(d, d):
            sayim["morfoloji"] += 1
            continue
        if O.dislanmali_mi(t, t, haric_md5, haric_4gram) or O.dislanmali_mi(d, d, haric_md5, haric_4gram):
            sayim["haric_dislandi"] += 1
            continue

        oz = O.ozet(t)
        bolum = cv_bolum_kovasi(oz)

        grup = V3.d1_grubu(t)
        if grup is not None and V3.d1_grubu(d) is not None:
            ok_t, _ = O.satir_gecerli_mi(t, t, haric_md5, haric_4gram, koru_zorunlu=True)
            ok_d, _ = O.satir_gecerli_mi(d, d, haric_md5, haric_4gram, koru_zorunlu=True)
            if not (ok_t and ok_d):
                sayim["koru_elendi"] += 1
                continue
            if grup in ("zamir", "diger"):
                i1a_grup_havuz[bolum][grup].append((oz, t, d))
            else:
                tk = V3.sozcukler(t)
                cesitli = any(w.startswith(SAYI_KOKLERI) and w != "bir" for w in tk)
                alt = "bir_cesitli" if cesitli else "bir_diger"
                i1a_grup_havuz[bolum][alt].append((oz, t, d))
            sayim["i1a_aday"] += 1
        elif i1b_uygun_mu(t) and i1b_uygun_mu(d):
            ok_t, _ = O.satir_gecerli_mi(t, t, haric_md5, haric_4gram, koru_zorunlu=True)
            ok_d, _ = O.satir_gecerli_mi(d, d, haric_md5, haric_4gram, koru_zorunlu=True)
            if not (ok_t and ok_d):
                sayim["koru_elendi"] += 1
                continue
            havuz[bolum]["i1b"].append((oz, t, d))
            sayim["i1b_aday"] += 1
        else:
            sayim["i1_uygunsuz"] += 1

    for b in BOLUMLER:
        sirali_i1a: list[tuple[str, str, str]] = []
        for g_ad in ("zamir", "diger", "bir_cesitli", "bir_diger"):
            liste = i1a_grup_havuz[b][g_ad]
            random.Random(f"{seed}-i1a-{b}-{g_ad}").shuffle(liste)
            sirali_i1a.extend(liste)
        havuz[b]["i1a"] = sirali_i1a
        random.Random(f"{seed}-i1b-{b}").shuffle(havuz[b]["i1b"])

    return havuz, dict(sayim)


def i1_bolum_uret(
    adaylar: list[tuple[str, str, str]],
    kota: int,
    sablon_onek: str,
    rng: random.Random,
    gorulen_girdi: set[str],
    gorulen_hedef: set[str],
    max_ilk_sozcuk: int | None = None,
    ilk_sayac: Counter[str] | None = None,
) -> list[dict]:
    """Önce tüm benzersiz cümlelerden bir biçim (~%55 düz, ~%45 özgün), kalan kota için ikinci biçimi ekler.
    Aynı cümlenin iki biçimi aynı `sablon` kimliğiyle aynı bölümde kalır."""
    satirlar: list[dict] = []
    ikinci_tur: list[tuple[str, str]] = []
    if ilk_sayac is None:
        ilk_sayac = Counter()

    def ilk_uygun(metin: str) -> bool:
        if max_ilk_sozcuk is None:
            return True
        parcalar = metin.split()
        if not parcalar:
            return False
        return ilk_sayac[lower_tr(parcalar[0])] < max_ilk_sozcuk

    def ekle(metin: str, oz: str) -> bool:
        if metin in gorulen_girdi or metin in gorulen_hedef:
            return False
        if not ilk_uygun(metin):
            return False
        gorulen_girdi.add(metin)
        gorulen_hedef.add(metin)
        parcalar = metin.split()
        if parcalar:
            ilk_sayac[lower_tr(parcalar[0])] += 1
        satirlar.append({
            "girdi": metin,
            "hedef": metin,
            "kategori": "negatif_dogal",
            "sablon": f"{sablon_onek}-{oz[:8]}",
        })
        return True

    for oz, ozgun, duz in adaylar:
        if len(satirlar) >= kota:
            break
        duz_once = rng.random() < 0.55
        ilk_b, son_b = (duz, ozgun) if duz_once else (ozgun, duz)
        if ekle(ilk_b, oz):
            if son_b != ilk_b:
                ikinci_tur.append((oz, son_b))

    if len(satirlar) < kota:
        rng.shuffle(ikinci_tur)
        for oz, metin in ikinci_tur:
            if len(satirlar) >= kota:
                break
            ekle(metin, oz)

    return satirlar


# ======================================================================================================
# 2. I2: DOĞRU MORFOLOJİLİ VARLIK KURUCULARI
# ======================================================================================================

BIRIMLER_I2 = {
    **V2.BIRIM2,
    "khz": ("kHz", "kilohertz", [["kilohertz"]], "apostrof"),
}

KISALTMALI_BIRIMLER = (
    "kg", "g", "mg", "km", "m", "cm", "mm", "L", "mL",
    "m2", "m3", "km2", "GB", "MB", "TB", "kW", "W", "V",
    "kwh", "hz", "khz", "mhz", "C",
)

DURUM_EKLERI = ("bulunma", "ayrilma", "yonelme", "belirtme", "ilgi", "vasita", "lik")


def _ince_saat_kok(kok: str) -> str:
    k = lower_tr(kok)
    return k[:-4] + "saet" if k.endswith("saat") else kok


def _ek_sozlu_yazili(
    sozcukler: list[str],
    yazili: str,
    kanonik_son: str,
    ek: str | None,
    kip: str = "apostrof",
) -> tuple[str, str]:
    """`saat` / `kilovatsaat` ince çekim kuralıyla sözlü ve yazılı ek üretir."""
    if not ek:
        return " ".join(sozcukler), yazili
    son_soz = sozcukler[-1]
    if lower_tr(son_soz) == "saat":
        cekili, _ = O.cek_tr(son_soz, ek)
    elif lower_tr(son_soz).endswith("saat"):
        cekili, _ = V2.inflect2(son_soz, ek)
    else:
        cekili, _ = inflect(son_soz, ek)
    sozlu = " ".join(sozcukler[:-1] + [cekili])
    if kip == "apostrof":
        yaz_ek = written_suffix(_ince_saat_kok(kanonik_son), ek)
        return sozlu, f"{yazili}'{yaz_ek}"
    assert yazili.endswith(son_soz), (yazili, sozcukler)
    return sozlu, yazili[: -len(son_soz)] + cekili


def soru_eki_sec(sozlu: str) -> str:
    """Sözlü ifadenin son sözcüğüne göre ayrı soru eki (`mı/mi/mu/mü`) seçer."""
    tk = re.findall(r"[^\W\d_]+", lower_tr(sozlu))
    kok = tk[-1] if tk else "bir"
    if kok.endswith("saat"):
        return "mi"
    return "m" + iiuu(son_unlu(kok))


def kur_ince_saat_suresi(
    tam: int,
    kesir: str = "",
    ek: str = "lik",
    bucuk: bool = False,
) -> Varlik:
    """`3 saatlik`, `2 saatte`, `12 saatten`, `1,5 saatlik`, `10 saate` (kesinlikle `saatta`/`saatlık` YOK)."""
    soz_num = V._num_kelimeleri(tam, kesir, bucuk=bucuk)
    yaz_num = V._num(tam, kesir)
    saat_ekli, _ = O.cek_tr("saat", ek)
    sozlu = " ".join(soz_num + [saat_ekli])
    yazili = f"{yaz_num} {saat_ekli}"
    return Varlik(yazili, sozlu, "olcu")


def kur_ay_ekli_tarih(
    gun: int,
    ay_idx: int,
    yil: int | None = None,
    ek: str | None = "bulunma",
) -> Varlik:
    """TDK + koruma uyumlu ekli tarih: `14 Ocak'ta`, `25 Aralık'tan`, `14 Ocak'taki`, `8 Kasım 2026'da`.
    `Ocak`/`Aralık` yumuşama gerektiren ek almaz (kesinlikle `ocaka`/`aralıkı`/`ocağın` yok!)."""
    ay = AYLAR[ay_idx % 12]
    ay_kucuk = lower_tr(ay)
    gun_k = S.sayi_kelimeleri(gun)
    if yil is not None:
        yil_k = S.sayi_kelimeleri(yil)
        if not ek:
            return Varlik(f"{gun} {ay} {yil}", " ".join(gun_k + [ay_kucuk] + yil_k), "tarih")
        son_yil = yil_k[-1]
        if ek == "lik" and son_yil == "bir":
            ek = "bulunma"
        soz_son, _ = inflect(son_yil, ek)
        yaz_ek = written_suffix(son_yil, ek)
        sozlu = " ".join(gun_k + [ay_kucuk] + yil_k[:-1] + [soz_son])
        yazili = f"{gun} {ay} {yil}'{yaz_ek}"
        return Varlik(yazili, sozlu, "tarih")

    if not ek:
        return Varlik(f"{gun} {ay}", " ".join(gun_k + [ay_kucuk]), "tarih")
    izinli_ek = ek
    if ay in _SERT_AYLAR_YUMUSAR and izinli_ek not in ("bulunma", "ayrilma", "bulunma_ki"):
        izinli_ek = "bulunma"
    if izinli_ek not in ("bulunma", "ayrilma", "bulunma_ki", "yonelme"):
        izinli_ek = "bulunma"
    ay_ekli_soz, _ = inflect(ay_kucuk, izinli_ek)
    yaz_ek = written_suffix(ay_kucuk, izinli_ek)
    if lower_tr(ay + yaz_ek) != ay_ekli_soz:
        ay_ekli_soz, _ = inflect(ay_kucuk, "bulunma")
        yaz_ek = written_suffix(ay_kucuk, "bulunma")
    return Varlik(f"{gun} {ay}'{yaz_ek}", " ".join(gun_k + [ay_ekli_soz]), "tarih")


def sifirli_sayi_sec(rng: random.Random, uc_grup_p: float = 0.45, yil_haric: bool = True) -> int:
    """En az bir iç grubu `000`, `00x`, `0x0`, `0xx` olan 4–8 haneli iç sıfırlı sayı."""
    for _ in range(30):
        uc = rng.random() < uc_grup_p
        if uc:
            ust = rng.choice([1, 2, 3, 4, 5, 7, 8, 9, 10, 12, 15, 20, 25, 30, 40, 50, 75, 80])
            kalip = rng.choice(["00x_00y", "000_00x", "0x0_000", "00x_0y0", "000_0xy", "0xy_00x"])
            if kalip == "00x_00y":
                g1, g2 = rng.randint(1, 9), rng.randint(1, 9)
            elif kalip == "000_00x":
                g1, g2 = 0, rng.randint(1, 9)
            elif kalip == "0x0_000":
                g1, g2 = rng.choice([10, 20, 30, 40, 50, 60, 70, 80, 90]), 0
            elif kalip == "00x_0y0":
                g1, g2 = rng.randint(1, 9), rng.choice([10, 20, 30, 40, 50, 60, 70, 80, 90])
            elif kalip == "000_0xy":
                g1, g2 = 0, rng.randint(11, 99)
            else:
                g1, g2 = rng.randint(11, 99), rng.randint(1, 9)
            n = ust * 1_000_000 + g1 * 1_000 + g2
        else:
            ust = rng.choice([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 20, 30, 40, 50, 80, 100, 105, 205, 300, 405, 500, 805])
            kalip = rng.choice(["00x", "0x0", "0xy"])
            if kalip == "00x":
                g1 = rng.randint(1, 9)
            elif kalip == "0x0":
                g1 = rng.choice([10, 20, 30, 40, 50, 60, 70, 80, 90])
            else:
                g1 = rng.randint(11, 99)
            n = ust * 1_000 + g1
        if yil_haric and 1000 <= n <= 2100:
            continue
        return n
    return 1_005_002


def kur_sifirli_sayi(rng: random.Random, ek: str | None = None, uc_grup_p: float = 0.45) -> Varlik:
    """İç sıfırlı büyük sayı (ekli/eksiz). `birlik` engellenir."""
    for _ in range(25):
        n = sifirli_sayi_sec(rng, uc_grup_p=uc_grup_p, yil_haric=True)
        soz = S.sayi_oku(n)
        son = soz.split()[-1]
        if ek == "lik" and son == "bir":
            continue
        yaz, soz_ekli = O.sayi_ekli(n, ek)
        return Varlik(yaz, soz_ekli, "buyuk" if n >= 1_000_000 else "kardinal")
    yaz, soz_ekli = O.sayi_ekli(7_002, ek)
    return Varlik(yaz, soz_ekli, "kardinal")


def kur_sifirli_para(rng: random.Random, ek: str | None = None) -> Varlik:
    """İç sıfırlı büyük TL tutarı (ekli veya kuruşlu)."""
    n = sifirli_sayi_sec(rng, uc_grup_p=0.40, yil_haric=False)
    kurus = rng.choice([25, 50, 75, 90]) if (ek is None and rng.random() < 0.25) else None
    turk_lirasi = ek is None and kurus is None and rng.random() < 0.15
    yaz, soz = O.para_tl(n, kurus=kurus, ek=ek, turk_lirasi=turk_lirasi)
    return Varlik(yaz, soz, "para")


def kur_sifirli_birim(
    rng: random.Random,
    birimler: tuple[str, ...] | None = None,
    ek: str | None = None,
) -> Varlik:
    """İç sıfırlı büyük sayı + anlam uyumlu birim."""
    b = rng.choice(birimler or ("km", "m", "kg", "L", "m2", "m3", "kW", "kwh"))
    n = sifirli_sayi_sec(rng, uc_grup_p=0.20, yil_haric=False)
    return kur_birim_i2(n, "", b, rng.randrange(2), False, ek)


def kur_birim_i2(
    tam: int,
    kesir: str = "",
    birim: str = "kg",
    soz_idx: int = 0,
    bucuk: bool = False,
    ek: str | None = None,
) -> Varlik:
    """`_BIRIMLER` (kHz, kWh, m², m³, km², °C dahil) için doğru morfolojili birim kurucusu."""
    yaz_b, kan, secenekler, kip = BIRIMLER_I2[birim]
    sayi_k = V._num_kelimeleri(tam, kesir, bucuk=bucuk)
    sayi_yaz = V._num(tam, kesir)
    sozcukler = list(sayi_k) + secenekler[soz_idx % len(secenekler)]
    yazili = f"{sayi_yaz} {yaz_b}"
    s, y = _ek_sozlu_yazili(sozcukler, yazili, kan, ek, kip)
    return Varlik(y, s, "olcu")


def kur_ekli_ondalik(rng: random.Random, ek: str | None = None) -> Varlik:
    """Ekli ondalık (`3,14'ten`, `0,05'lik`, `12,5'e`). `birlik` ve bağlamsız `on-` engellenir."""
    ek = ek or rng.choice(DURUM_EKLERI)
    for _ in range(30):
        r = rng.random()
        if r < 0.28:
            tam = rng.randint(0, 25)
            kesir = "5"
            bucuk = tam > 0 and rng.random() < 0.50
        elif r < 0.55:
            tam = 0
            kesir = rng.choice(["05", "02", "04", "08", "15", "25", "75", "5", "4", "8"])
            bucuk = False
        else:
            tam = rng.randint(1, 95)
            kesir = rng.choice(["14", "25", "75", "5", "2", "3", "4", "6", "7", "8", "9", "05", "35", "45"])
            bucuk = False
        soz_k = V._num_kelimeleri(tam, kesir, bucuk=bucuk)
        kan_son = V._kanonik_son(tam, kesir)
        if ek == "lik" and (soz_k[-1] == "bir" or kan_son == "bir"):
            continue
        if soz_k[-1] == "on" and ek in ("yonelme", "belirtme", "ilgi", "bulunma", "ayrilma"):
            continue
        yaz = V._num(tam, kesir)
        s, y = _ek_sozlu_yazili(soz_k, yaz, kan_son, ek, "apostrof")
        return Varlik(y, s, "ondalik")
    s, y = _ek_sozlu_yazili(["üç", "virgül", "on", "dört"], "3,14", "dört", "ayrilma", "apostrof")
    return Varlik(y, s, "ondalik")


def kur_ekli_yuzde(rng: random.Random, ek: str | None = None, ondalik_p: float = 0.65) -> Varlik:
    """Ekli yüzde (`%42,5'ten`, `%12,5'lik`, `%35'e`). `birlik` kesinlikle engellenir."""
    ek = ek or rng.choice(DURUM_EKLERI)
    for _ in range(30):
        if rng.random() < ondalik_p:
            tam = rng.randint(0, 85)
            kesir = rng.choice(["5", "25", "75", "2", "4", "8", "05", "15", "35"])
            bucuk = kesir == "5" and tam > 0 and rng.random() < 0.45
        else:
            tam = rng.choice([2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 15, 18, 20, 25, 30, 35, 40, 45, 50, 60, 65, 70, 75, 80, 90])
            kesir, bucuk = "", False
        soz_k = ["yüzde"] + V._num_kelimeleri(tam, kesir, bucuk=bucuk)
        kan_son = V._kanonik_son(tam, kesir)
        if ek == "lik" and (soz_k[-1] == "bir" or kan_son == "bir"):
            continue
        yaz = "%" + V._num(tam, kesir)
        s, y = _ek_sozlu_yazili(soz_k, yaz, kan_son, ek, "apostrof")
        return Varlik(y, s, "yuzde")
    return V.kur_yuzde(42, "5", ek="ayrilma")


def ornekle_birim_ekli_i2(
    rng: random.Random,
    birim: str | None = None,
    ek: str | None = None,
    havuz: tuple[str, ...] | None = None,
) -> Varlik:
    """Tüm `_BIRIMLER` kısaltmalarında (kHz, kWh, m², m³, km², °C, 1 kg/L/m dahil) ekli/eksiz ölçü."""
    b = birim or rng.choice(havuz or KISALTMALI_BIRIMLER)
    ek_sec = ek if ek is not None else rng.choice(DURUM_EKLERI)
    if b == "kg":
        tam, kesir = rng.choice([(1, ""), (1, "5"), (2, "5"), (3, "5"), (5, ""), (12, "5"), (25, ""), (40, "")])
    elif b == "g":
        tam, kesir = rng.choice([50, 125, 250, 500, 750, 850]), ""
    elif b == "mg":
        tam, kesir = rng.choice([25, 50, 100, 150, 250, 500]), ""
    elif b == "km":
        tam, kesir = rng.choice([(1, "5"), (2, "5"), (5, ""), (12, "5"), (45, ""), (120, ""), (350, "")])
    elif b == "m":
        tam, kesir = rng.choice([(1, ""), (1, "5"), (2, "5"), (10, ""), (25, ""), (150, ""), (400, "")])
    elif b == "cm":
        tam, kesir = rng.choice([15, 25, 40, 75, 120, 180]), ""
    elif b == "mm":
        tam, kesir = rng.choice([(2, "5"), (5, ""), (8, ""), (12, ""), (20, ""), (35, "")])
    elif b == "L":
        tam, kesir = rng.choice([(1, ""), (1, "5"), (2, "5"), (5, ""), (10, ""), (20, ""), (45, "")])
    elif b == "mL":
        tam, kesir = rng.choice([50, 100, 150, 200, 250, 330, 500, 750]), ""
    elif b == "m2":
        tam, kesir = rng.choice([45, 75, 90, 120, 150, 240, 350]), ""
    elif b == "m3":
        tam, kesir = rng.choice([(1, "5"), (12, ""), (25, ""), (45, ""), (120, ""), (250, "")])
    elif b == "km2":
        tam, kesir = rng.choice([(2, "5"), (8, ""), (12, ""), (35, ""), (140, ""), (500, "")])
    elif b == "GB":
        tam, kesir = rng.choice([4, 8, 16, 32, 64, 128, 256, 512]), ""
    elif b == "MB":
        tam, kesir = rng.choice([12, 64, 128, 256, 512, 800]), ""
    elif b == "TB":
        tam, kesir = rng.choice([(1, ""), (2, ""), (4, ""), (8, ""), (1, "5")])
    elif b == "kW":
        tam, kesir = rng.choice([(2, "5"), (4, "5"), (11, ""), (22, ""), (50, ""), (120, "")])
    elif b == "W":
        tam, kesir = rng.choice([15, 45, 65, 100, 250, 600, 1200]), ""
    elif b == "V":
        tam, kesir = rng.choice([5, 12, 24, 48, 110, 220, 380]), ""
    elif b == "kwh":
        tam, kesir = rng.choice([15, 45, 120, 250, 300, 450, 800, 1500]), ""
    elif b == "hz":
        tam, kesir = rng.choice([50, 60, 120, 144, 240]), ""
    elif b == "khz":
        tam, kesir = rng.choice([(8, ""), (16, ""), (22, "05"), (44, "1"), (48, ""), (96, ""), (192, "")])
    elif b == "mhz":
        tam, kesir = rng.choice([(2, "4"), (5, ""), (100, ""), (433, ""), (800, ""), (2400, "")])
    elif b == "C":
        tam, kesir = rng.choice([(4, ""), (18, "5"), (22, ""), (35, ""), (37, "5"), (42, "")])
    else:
        tam, kesir = 10, ""
    bucuk = kesir == "5" and tam > 0 and rng.random() < 0.55
    return kur_birim_i2(tam, kesir, b, rng.randrange(2), bucuk, ek_sec or None)


def ornekle_bilesik_sure(rng: random.Random, ek: str | None = None) -> Varlik:
    """`2 saat 15 dakika`, `1 saat 45 dakikada`, `3 saat 20 dakikalık`."""
    h = rng.randint(1, 6)
    m = rng.choice([10, 15, 20, 25, 30, 35, 40, 45, 50])
    return V2.kur_bilesik([(h, "saat"), (m, "dakika")], ek=ek)


def ornekle_bilesik_agirlik(rng: random.Random, ek: str | None = None) -> Varlik:
    """`1 kg 250 g`, `3 kg 500 g`."""
    return V2.kur_bilesik([(rng.randint(1, 5), "kg"), (rng.choice([150, 200, 250, 350, 500, 750]), "g")], ek=ek)


def ornekle_bilesik_karisim(rng: random.Random, ek: str | None = None) -> Varlik:
    """`1 kg 250 g` veya `1 L 500 mL`."""
    if rng.random() < 0.5:
        return ornekle_bilesik_agirlik(rng, ek=ek)
    return V2.kur_bilesik([(rng.randint(1, 3), "L"), (rng.choice([200, 250, 300, 500, 750]), "mL")], ek=ek)


def ornekle_saat_i2(rng: random.Random, ek: str | None = "bulunma") -> Varlik:
    """`saat 14.30'da`, `saat 9.15'te`, `saat 1'de`, `saat 18.00'den`."""
    if rng.random() < 0.25:
        h = rng.choice([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 14, 15, 16, 17, 18, 20])
        v = V.kur_saat(h, 0, False, "tam", ek)
    else:
        h = rng.choice([7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21])
        m = rng.choice([5, 10, 15, 20, 30, 40, 45, 50])
        bucuk = m == 30 and rng.random() < 0.55
        v = V.kur_saat(h, m, bucuk, "dk", ek)
    return Varlik(f"saat {v.yazili}", f"saat {v.sozlu}", "saat")


def ornekle_kucuk_yazi(rng: random.Random) -> Varlik:
    """Bağlamsız 2–9 sayı (küçük sayı politikası gereği yazıyla kalır: bulaşma direnci)."""
    n = rng.randint(2, 9)
    soz = S.sayi_oku(n)
    return Varlik(soz, soz, "kardinal", kalir=True)


def ornekle_buyuk_kardinal(rng: random.Random, ek: str | None = None) -> Varlik:
    """12–450 arası kardinal (rakam olur)."""
    for _ in range(20):
        n = rng.choice([12, 14, 15, 18, 24, 28, 32, 36, 42, 48, 54, 65, 72, 85, 96, 120, 145, 180, 240, 320, 450])
        son = S.sayi_oku(n).split()[-1]
        if ek == "lik" and son == "bir":
            continue
        yaz, soz = O.sayi_ekli(n, ek)
        return Varlik(yaz, soz, "kardinal")
    yaz, soz = O.sayi_ekli(42, ek)
    return Varlik(yaz, soz, "kardinal")


def kur_sira_sabit(rng: random.Random, ad: str) -> Varlik:
    """Anlam uyumlu sabit adla yalın sıra sayısı: `1. kat`, `2. madde`, `3. bölüm`."""
    n = rng.choice([1, 2, 3, 4, 5, 6, 7, 8, 10, 12])
    v = V.kur_sira(n)
    return Varlik(f"{v.yazili} {ad}", f"{v.sozlu} {ad}", "sira")


def ornekle_ondalik_zaman(rng: random.Random, ek: str | None = None) -> Varlik:
    """`1,5 ay`, `2,5 yıl`, `1,5 ayda`, `3,5 yılda` (bağlam ondalık -> `1` dahil rakam; `buçuk` sözlüleştirmesi)."""
    birim = rng.choice(["ay", "yil", "hafta"])
    tam = rng.choice([1, 2, 3, 4, 6])
    return kur_birim_i2(tam, "5", birim, 0, True, ek)


def ornekle_baglamli_bir(rng: random.Random, ek: str | None = None, sadece_urun: bool = False) -> Varlik:
    """SPEC §1.1: `1 kg`, `1 L`, `1 m`, `1 TL`, `1,5 ay`, `1 kg'dan`, `1 TL'ye`."""
    secenek = ("kg", "L", "m") if sadece_urun else ("kg", "L", "m", "TL")
    tip = rng.choice(secenek)
    if tip == "TL":
        yaz, soz = O.para_tl(1, ek=ek)
        return Varlik(yaz, soz, "para")
    return kur_birim_i2(1, "", tip, rng.randrange(2), False, ek)


def ornekle_para_orta(rng: random.Random, ek: str | None = None) -> Varlik:
    """Orta/büyük gerçekçi TL tutarı."""
    lira = rng.choice([45, 85, 120, 250, 450, 750, 1250, 2400, 3500, 4850, 12500, 28400, 65000])
    kurus = rng.choice([50, 75, 25, 90]) if (ek is None and rng.random() < 0.35) else None
    yaz, soz = O.para_tl(lira, kurus=kurus, ek=ek)
    return Varlik(yaz, soz, "para")


def ornekle_tel_guvenli(rng: random.Random, ek: str | None = None) -> Varlik:
    """`v2_sayisal.ornekle_tel` ile kesinlikle tek ayrışımlı telefon."""
    return V2.ornekle_tel(rng, ek=ek)


# ======================================================================================================
# 3. I2 ŞABLON KATALOĞU (192 AYRI, DOĞAL TÜRKÇE ŞABLON)
# ======================================================================================================


@dataclass(frozen=True)
class SablonI2:
    id: str
    grup: str
    kategori: str
    kalip: str
    slotlar: tuple[tuple[str, str], ...]
    soru: bool = False


def _slot_uret(spec: str, rng: random.Random) -> Varlik:
    """Slot belirtimine göre deterministik (yazılı, sözlü) varlık üretir."""
    if spec in ("saat_lik", "saat_te", "saat_ten", "saat_e", "saat_i", "saat_in", "saat_le"):
        ek_harita = {
            "saat_lik": "lik",
            "saat_te": "bulunma",
            "saat_ten": "ayrilma",
            "saat_e": "yonelme",
            "saat_i": "belirtme",
            "saat_in": "ilgi",
            "saat_le": "vasita",
        }
        ek_ad = ek_harita[spec]
        # SPEC-v3-kararlar Karar 1: tek sözcüklük 0-9 tam sayı + saat* rakam olmaz;
        # yalnız >=10 tam sayılar (10..72) veya ondalıklı süreler (1,5/2,5/3,5/4,5/6,5 buçuk ya da ,25/,75) rakam olur.
        if ek_ad in ("lik", "bulunma", "ayrilma", "yonelme") and rng.random() < 0.35:
            if rng.random() < 0.75:
                return kur_ince_saat_suresi(rng.choice([1, 2, 3, 4, 6, 7, 12]), "5", ek_ad, True)
            return kur_ince_saat_suresi(rng.choice([1, 2, 3, 4]), rng.choice(["25", "75"]), ek_ad, False)
        return kur_ince_saat_suresi(rng.choice([10, 11, 12, 14, 15, 16, 18, 20, 24, 30, 36, 48, 72]), "", ek_ad)
    if spec == "hiz_km":
        return kur_birim_i2(rng.choice([40, 50, 60, 75, 80, 90, 100, 110, 120, 130, 140, 160, 220]), "", "km")
    if spec == "mesafe_km":
        return kur_birim_i2(rng.choice([45, 60, 85, 120, 150, 180, 220, 240, 320, 450, 600]), "", "km")
    if spec == "hacim_m3":
        return kur_birim_i2(rng.choice([15, 25, 40, 60, 120, 250, 400]), "", "m3")
    if spec == "guc_kwh":
        return kur_birim_i2(rng.choice([12, 25, 45, 80, 150, 300, 450, 750]), "", "kwh")

    if spec == "tarih_ay_da":
        ay = rng.choice([0, 11, 0, 11, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
        return kur_ay_ekli_tarih(rng.randint(1, 28), ay, None, "bulunma")
    if spec == "tarih_ay_dan":
        ay = rng.choice([0, 11, 0, 11, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
        return kur_ay_ekli_tarih(rng.randint(1, 28), ay, None, "ayrilma")
    if spec == "tarih_ay_daki":
        ay = rng.choice([0, 11, 0, 11, 2, 3, 4, 5, 8, 9, 10])
        return kur_ay_ekli_tarih(rng.randint(1, 28), ay, None, "bulunma_ki")
    if spec == "tarih_ay_a":
        ay = rng.choice([1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
        return kur_ay_ekli_tarih(rng.randint(1, 28), ay, None, "yonelme")
    if spec == "tarih_yil_da":
        ay = rng.randint(0, 11)
        yil = rng.choice([1923, 1984, 1998, 2005, 2016, 2021, 2023, 2024, 2025, 2026])
        return kur_ay_ekli_tarih(rng.randint(1, 28), ay, yil, "bulunma")
    if spec == "tarih_yil_guncel_da":
        ay = rng.randint(0, 11)
        yil = rng.choice([2025, 2026, 2027, 2028])
        return kur_ay_ekli_tarih(rng.randint(1, 28), ay, yil, "bulunma")
    if spec == "tarih_yil_dan":
        ay = rng.randint(0, 11)
        yil = rng.choice([1995, 2008, 2014, 2018, 2022, 2024, 2025, 2026])
        return kur_ay_ekli_tarih(rng.randint(1, 28), ay, yil, "ayrilma")
    if spec == "tarih_yil_a":
        ay = rng.randint(0, 11)
        yil = rng.choice([2025, 2026, 2027, 2028, 2030])
        return kur_ay_ekli_tarih(rng.randint(1, 28), ay, yil, "yonelme")
    if spec == "tarih_yil_daki":
        ay = rng.randint(0, 11)
        yil = rng.choice([2019, 2021, 2023, 2024, 2025, 2026])
        return kur_ay_ekli_tarih(rng.randint(1, 28), ay, yil, "bulunma_ki")

    if spec == "sifirli_yalin":
        return kur_sifirli_sayi(rng, ek=None, uc_grup_p=0.55)
    if spec == "sifirli_den":
        return kur_sifirli_sayi(rng, ek="ayrilma", uc_grup_p=0.45)
    if spec == "sifirli_e":
        return kur_sifirli_sayi(rng, ek="yonelme", uc_grup_p=0.45)
    if spec == "sifirli_i":
        return kur_sifirli_sayi(rng, ek="belirtme", uc_grup_p=0.45)
    if spec == "sifirli_de":
        return kur_sifirli_sayi(rng, ek="bulunma", uc_grup_p=0.45)
    if spec == "sifirli_in":
        return kur_sifirli_sayi(rng, ek="ilgi", uc_grup_p=0.45)
    if spec == "sifirli_tl":
        return kur_sifirli_para(rng, ek=None)
    if spec == "sifirli_tl_ye":
        return kur_sifirli_para(rng, ek="yonelme")
    if spec == "sifirli_tl_den":
        return kur_sifirli_para(rng, ek="ayrilma")
    if spec == "sifirli_tl_lik":
        return kur_sifirli_para(rng, ek="lik")
    if spec == "sifirli_birim_km":
        return kur_sifirli_birim(rng, birimler=("km",), ek=None)
    if spec == "sifirli_birim_uzunluk":
        return kur_sifirli_birim(rng, birimler=("km", "m"), ek=None)
    if spec == "sifirli_birim_enerji":
        return kur_sifirli_birim(rng, birimler=("kwh", "kW"), ek=None)
    if spec == "sifirli_birim_depo_den":
        return kur_sifirli_birim(rng, birimler=("kg", "L", "m3"), ek="ayrilma")

    if spec == "ond_den":
        return kur_ekli_ondalik(rng, "ayrilma")
    if spec == "ond_e":
        return kur_ekli_ondalik(rng, "yonelme")
    if spec == "ond_i":
        return kur_ekli_ondalik(rng, "belirtme")
    if spec == "ond_de":
        return kur_ekli_ondalik(rng, "bulunma")
    if spec == "ond_lik":
        return kur_ekli_ondalik(rng, "lik")
    if spec == "ond_le":
        return kur_ekli_ondalik(rng, "vasita")
    if spec == "ond_in":
        return kur_ekli_ondalik(rng, "ilgi")

    if spec == "yuzde_yalin":
        return V.ornekle_yuzde(rng)
    if spec == "yuzde_den":
        return kur_ekli_yuzde(rng, "ayrilma")
    if spec == "yuzde_e":
        return kur_ekli_yuzde(rng, "yonelme")
    if spec == "yuzde_i":
        return kur_ekli_yuzde(rng, "belirtme")
    if spec == "yuzde_si":
        return kur_ekli_yuzde(rng, "iyelik3")
    if spec == "yuzde_lik":
        return kur_ekli_yuzde(rng, "lik")
    if spec == "yuzde_de":
        return kur_ekli_yuzde(rng, "bulunma")
    if spec == "yuzde_le":
        return kur_ekli_yuzde(rng, "vasita")

    if spec == "birim_den":
        return ornekle_birim_ekli_i2(rng, ek="ayrilma", havuz=("W", "kW", "kwh", "V"))
    if spec == "birim_veri_e":
        return ornekle_birim_ekli_i2(rng, ek="yonelme", havuz=("GB", "MB", "TB"))
    if spec == "birim_veri_yalin":
        return ornekle_birim_ekli_i2(rng, ek="", havuz=("GB", "MB"))
    if spec == "birim_lik":
        return ornekle_birim_ekli_i2(rng, ek="lik", havuz=("kg", "g", "mg", "L", "mL", "cm", "mm"))
    if spec == "birim_de":
        return ornekle_birim_ekli_i2(rng, ek="bulunma", havuz=("V", "W", "kW", "hz", "khz", "mhz", "C"))
    if spec == "birim_agirlik_i":
        return ornekle_birim_ekli_i2(rng, ek="belirtme", havuz=("kg", "g"))
    if spec == "birim_agirlik_yalin":
        return ornekle_birim_ekli_i2(rng, ek="", havuz=("kg", "g"))
    if spec == "birim_agirlik_lik":
        return ornekle_birim_ekli_i2(rng, ek="lik", havuz=("kg", "g"))
    if spec == "birim_su_yalin":
        return ornekle_birim_ekli_i2(rng, ek="", havuz=("L", "m3"))
    if spec == "birim_alan_yalin":
        return ornekle_birim_ekli_i2(rng, ek="", havuz=("m2", "km2"))
    if spec == "birim_khz_de":
        return ornekle_birim_ekli_i2(rng, birim="khz", ek="bulunma")
    if spec == "birim_kwh_lik":
        return ornekle_birim_ekli_i2(rng, birim="kwh", ek="lik")
    if spec == "birim_c_de":
        return ornekle_birim_ekli_i2(rng, birim="C", ek="bulunma")
    if spec == "birim_m2_lik":
        return ornekle_birim_ekli_i2(rng, birim="m2", ek="lik")
    if spec == "birim_m2_yalin":
        return ornekle_birim_ekli_i2(rng, birim="m2", ek="")
    if spec == "birim_ml_ye":
        return ornekle_birim_ekli_i2(rng, birim="mL", ek="yonelme")
    if spec == "birim_ml_lik":
        return ornekle_birim_ekli_i2(rng, birim="mL", ek="lik")
    if spec == "birim_l_lik":
        return ornekle_birim_ekli_i2(rng, birim="L", ek="lik")
    if spec == "birim_kg_dan":
        return ornekle_birim_ekli_i2(rng, birim="kg", ek="ayrilma")

    if spec == "saat_v_da":
        return ornekle_saat_i2(rng, "bulunma")
    if spec == "saat_v_dan":
        return ornekle_saat_i2(rng, "ayrilma")
    if spec == "saat_v_a":
        return ornekle_saat_i2(rng, "yonelme")
    if spec == "bilesik_sure":
        return ornekle_bilesik_sure(rng, None)
    if spec == "bilesik_sure_da":
        return ornekle_bilesik_sure(rng, "bulunma")
    if spec == "bilesik_sure_lik":
        return ornekle_bilesik_sure(rng, "lik")
    if spec == "bilesik_agirlik":
        return ornekle_bilesik_agirlik(rng, None)
    if spec == "bilesik_karisim":
        return ornekle_bilesik_karisim(rng, None)
    if spec == "para_yalin":
        return ornekle_para_orta(rng, None)
    if spec == "para_ye":
        return ornekle_para_orta(rng, "yonelme")
    if spec == "para_dan":
        return ornekle_para_orta(rng, "ayrilma")
    if spec == "para_lik":
        return ornekle_para_orta(rng, "lik")
    if spec == "tel":
        return ornekle_tel_guvenli(rng, None)
    if spec == "tel_den":
        return ornekle_tel_guvenli(rng, "ayrilma")
    if spec == "tel_i":
        return ornekle_tel_guvenli(rng, "belirtme")
    if spec == "kucuk_yazi":
        return ornekle_kucuk_yazi(rng)
    if spec == "kardinal":
        return ornekle_buyuk_kardinal(rng, None)
    if spec == "kardinal_den":
        return ornekle_buyuk_kardinal(rng, "ayrilma")
    if spec == "sira_kat":
        return kur_sira_sabit(rng, "kat")
    if spec == "sira_madde":
        return kur_sira_sabit(rng, "madde")
    if spec == "sira_bolum":
        return kur_sira_sabit(rng, "bölüm")
    if spec == "sira_oturum":
        return kur_sira_sabit(rng, "oturum")
    if spec == "sira_durak":
        return kur_sira_sabit(rng, "durak")
    if spec == "ond_zaman":
        return ornekle_ondalik_zaman(rng, None)
    if spec == "ond_zaman_da":
        return ornekle_ondalik_zaman(rng, "bulunma")
    if spec == "bir_baglam":
        return ornekle_baglamli_bir(rng, None, sadece_urun=True)
    if spec == "bir_baglam_dan":
        return ornekle_baglamli_bir(rng, "ayrilma", sadece_urun=True)
    if spec == "bir_baglam_lik":
        return ornekle_baglamli_bir(rng, "lik", sadece_urun=False)
    if spec == "sicaklik_yalin":
        return ornekle_birim_ekli_i2(rng, birim="C", ek="")

    raise KeyError(f"Bilinmeyen slot türü: {spec}")


def _sablonlari_kur() -> list[SablonI2]:
    """192 ayrı, doğal Türkçe, yüksek zorluklu I2 şablonunu kurar."""
    ham: list[tuple[str, str, str, tuple[tuple[str, str], ...], bool]] = [
        # ---------------- I2A: İnce çekimli `saat` + sayı (30 şablon) ----------------
        ("saat", "olcu", "otoyolda saatte {a} hızla ilerleyen araç {b} yolculuk sonunda mola verdi", (("a", "hiz_km"), ("b", "saat_lik")), False),
        ("saat", "olcu", "yeni pompa saatte {a} su basıyor ve {b} depoyu tamamen dolduruyor", (("a", "hacim_m3"), ("b", "saat_te")), False),
        ("saat", "olcu", "kurye {a} tam {b} mesafe katettiğini ve yakıtının azaldığını bildirdi", (("a", "saat_te"), ("b", "mesafe_km")), False),
        ("saat", "olcu", "gece vardiyasında çalışan ekip {a} eğitimden sonra sınavı tamamladı", (("a", "saat_lik"),), False),
        ("saat", "olcu", "şiddetli rüzgâr yüzünden feribot seferi {a} fazla gecikti", (("a", "saat_ten"),), False),
        ("saat", "olcu", "teknisyenler arızayı giderince bekleme süresi {a} kadar düştü", (("a", "saat_e"),), False),
        ("saat", "olcu", "güneş santrali saatte {a} enerji üretiyor ve günlük hedefi aşıyor", (("a", "guc_kwh"),), False),
        ("saat", "olcu", "yoğun kar yağışı nedeniyle dağ yolundaki çalışma {a} aştı", (("a", "saat_i"),), False),
        ("saat", "olcu", "uzun {a} uçuşun ardından yolcular bavullarını beklemeye başladı", (("a", "saat_lik"),), False),
        ("saat", "olcu", "tren saatte {a} ortalama hızla gidince {b} tüm güzergâhı bitirdi", (("a", "hiz_km"), ("b", "saat_te")), False),
        ("saat", "olcu", "doktorlar ameliyatın {a} yakın sürebileceğini aileye önceden anlattı", (("a", "saat_e"),), False),
        ("saat", "olcu", "fabrika hattı {a} beri tam kapasiteyle çalışıyor ve verim arttı", (("a", "saat_ten"),), False),
        ("saat", "olcu", "yürüyüş grubu {a} yürüyüşle {b} tırmanarak yaylaya ulaştı", (("a", "saat_lik"), ("b", "mesafe_km")), False),
        ("saat", "olcu", "pil testi sırasında cihaz {a} kesintisiz oynatma süresine ulaştı", (("a", "saat_lik"),), False),
        ("saat", "olcu", "bakım ekibi {a} trafoyu yenileyip mahalleye elektrik verdi", (("a", "saat_te"),), False),
        ("saat", "olcu", "fırtına sırasında rüzgârın hızı saatte {a} üzerine çıktı", (("a", "hiz_km"),), False),
        ("saat", "olcu", "pilotlar {a} simülatör eğitimiyle yeni prosedürleri pekiştirdi", (("a", "saat_lik"),), False),
        ("saat", "olcu", "öğrenciler {a} uzun süren laboratuvar deneyinin raporunu yazdı", (("a", "saat_ten"),), False),
        ("saat", "olcu", "servis aracı {a} yoğun trafikte ancak {b} yol gidebildi", (("a", "saat_te"), ("b", "mesafe_km")), False),
        ("saat", "olcu", "belediye su kesintisinin {a} sona ereceğini duyurdu", (("a", "saat_te"),), False),
        ("saat", "olcu", "sunucu yedeklemesi eskiden uzun sürüyordu, şimdi {a} indi", (("a", "saat_e"),), False),
        ("saat", "olcu", "sporcu {a} yarışı bitirip en iyi derecesini geliştirdi", (("a", "saat_le"),), False),
        ("saat", "olcu", "sürücüler {a} sonunda zorunlu dinlenme molası vermek zorunda", (("a", "saat_in"),), False),
        ("saat", "olcu", "elektrikli otobüs {a} şarjla şehir içinde {b} yol yapıyor", (("a", "saat_lik"), ("b", "mesafe_km")), False),
        ("saat", "olcu", "kargo uçağı saatte {a} hızla uçarak {b} kenti geçti", (("a", "hiz_km"), ("b", "saat_te")), False),
        ("saat", "olcu", "dağcılar {a} tırmanışın ardından kamp alanına güvenle indi", (("a", "saat_lik"),), False),
        ("saat", "olcu", "atölyedeki fırın {a} fazla yüksek sıcaklıkta bırakılmamalı", (("a", "saat_ten"),), False),
        ("saat", "olcu", "mühendisler {a} testin ardından motorun verimini {b} yükseltti", (("a", "saat_lik"), ("b", "yuzde_e")), False),
        ("saat", "olcu", "kamyon {a} toplam {b} yol gidip {c} yakıt masrafı çıkardı", (("a", "saat_te"), ("b", "mesafe_km"), ("c", "para_yalin")), False),
        ("saat", "olcu", "soğutma kulesi saatte {a} devirdaim yaparak sıcaklığı dengeliyor", (("a", "hacim_m3"),), False),

        # ---------------- I2B: Doğru ay ekli tarihler (30 şablon) ----------------
        ("tarih", "tarih", "belediye meclisi {a} yapılan oturumda yeni bütçeyi kabul etti", (("a", "tarih_ay_da"),), False),
        ("tarih", "tarih", "meteoroloji kayıtlarına göre {a} beri bölgede yağış görülmedi", (("a", "tarih_ay_dan"),), False),
        ("tarih", "tarih", "kurul {a} toplantıda bütün teklifleri tek tek değerlendirecek", (("a", "tarih_ay_daki"),), False),
        ("tarih", "tarih", "başvuru süresi yoğun talep üzerine {a} kadar uzatıldı", (("a", "tarih_ay_a"),), False),
        ("tarih", "tarih", "tarihî köprü {a} düzenlenen törenle yeniden trafiğe açıldı", (("a", "tarih_yil_da"),), False),
        ("tarih", "tarih", "müze {a} itibaren pazartesi günleri dışında her gün açık", (("a", "tarih_yil_dan"),), False),
        ("tarih", "tarih", "inşaat firması teslim tarihini {a} ertelediğini resmen bildirdi", (("a", "tarih_yil_a"),), False),
        ("tarih", "tarih", "arşivde {a} gazeteler dijital ortama aktarılarak korundu", (("a", "tarih_yil_daki"),), False),
        ("tarih", "tarih", "yeni yönetmelik {a} yürürlüğe girecek ve tüm şubelerde uygulanacak", (("a", "tarih_ay_da"),), False),
        ("tarih", "tarih", "sergi {a} başlayıp ay sonuna kadar ziyaretçilere açık kalacak", (("a", "tarih_ay_da"),), False),
        ("tarih", "tarih", "fatura itirazları {a} önce müşteri hizmetlerine iletilmelidir", (("a", "tarih_ay_dan"),), False),
        ("tarih", "tarih", "konser biletleri {a} satışa çıkınca kısa sürede tükendi", (("a", "tarih_yil_da"),), False),
        ("tarih", "tarih", "okul yönetimi {a} sınavın takvimini panoya astı", (("a", "tarih_ay_daki"),), False),
        ("tarih", "tarih", "limandaki bakım çalışması {a} kadar kesintisiz devam edecek", (("a", "tarih_ay_a"),), False),
        ("tarih", "tarih", "dernek {a} kuruldu ve o günden beri yüzlerce öğrenciye burs verdi", (("a", "tarih_yil_da"),), False),
        ("tarih", "tarih", "bölgedeki kazı çalışmaları {a} bu yana aralıksız sürdürülüyor", (("a", "tarih_yil_dan"),), False),
        ("tarih", "tarih", "kültür merkezi {a} festival için hazırlıklarını tamamladı", (("a", "tarih_ay_daki"),), False),
        ("tarih", "tarih", "enerji tarifesi {a} geçerli olmak üzere yeniden düzenlendi", (("a", "tarih_ay_da"),), False),
        ("tarih", "tarih", "kütüphane {a} sonra hafta sonları da hizmet vermeye başlayacak", (("a", "tarih_ay_dan"),), False),
        ("tarih", "tarih", "proje raporu {a} kadar bakanlığa teslim edilmek zorunda", (("a", "tarih_yil_a"),), False),
        ("tarih", "tarih", "hastane ek binası {a} hizmete girince randevu süresi kısaldı", (("a", "tarih_yil_da"),), False),
        ("tarih", "tarih", "komisyon {a} oturumda {b} tutarındaki ödeneği onayladı", (("a", "tarih_ay_daki"), ("b", "para_yalin")), False),
        ("tarih", "tarih", "şirket {a} açıkladığı bilançoda {b} büyüme kaydettiğini duyurdu", (("a", "tarih_ay_da"), ("b", "yuzde_yalin")), False),
        ("tarih", "tarih", "sözleşme {a} başlayacak ve aylık kira {b} olacak", (("a", "tarih_yil_guncel_da"), ("b", "para_yalin")), False),
        ("tarih", "tarih", "seferler {a} itibaren {b} hareket edecek şekilde güncellendi", (("a", "tarih_ay_dan"), ("b", "saat_v_da")), False),
        ("tarih", "tarih", "yarışma {a} yapılacak ve {b} fazla sporcu katılacak", (("a", "tarih_ay_da"), ("b", "kardinal_den")), False),
        ("tarih", "tarih", "kayıt yenileme dönemi {a} sona erecek, ücret ise {b}", (("a", "tarih_yil_guncel_da"), ("b", "para_yalin")), False),
        ("tarih", "tarih", "seminer {a} ertelendi ama içerik ve konuşmacılar değişmedi", (("a", "tarih_ay_a"),), False),
        ("tarih", "tarih", "araştırmacılar {a} ölçümlerde sıcaklık ortalamasının arttığını saptadı", (("a", "tarih_yil_daki"),), False),
        ("tarih", "tarih", "kış indirimi {a} başlayıp {b} oranında fırsat sunacak", (("a", "tarih_ay_da"), ("b", "yuzde_yalin")), False),

        # ---------------- I2C: Büyük iç sıfırlı sayılar ekli/eksiz (32 şablon) ----------------
        ("sifirli", "buyuk", "nüfus verilerine göre şehrin toplam nüfusu {a} olarak açıklandı", (("a", "sifirli_yalin"),), False),
        ("sifirli", "para", "belediye altyapı ihalesi için {a} tutarında kaynak ayırdı", (("a", "sifirli_tl"),), False),
        ("sifirli", "para", "yenileme maliyetinin {a} çıkması üzerine proje yeniden gözden geçirildi", (("a", "sifirli_tl_ye"),), False),
        ("sifirli", "para", "şirket yıl sonu borcunu {a} daha aşağı çekmeyi başardı", (("a", "sifirli_tl_den"),), False),
        ("sifirli", "para", "bakanlık kırsal kalkınma için {a} destek paketi hazırladı", (("a", "sifirli_tl_lik"),), False),
        ("sifirli", "kardinal", "kayıtlı seçmen sayısı geçen döneme göre {a} fazla görünüyor", (("a", "sifirli_den"),), False),
        ("sifirli", "kardinal", "dijital arşivdeki belge adedi bu yıl {a} ulaştı", (("a", "sifirli_e"),), False),
        ("sifirli", "kardinal", "müzenin yıllık ziyaretçi sayısı geçen hafta {a} geçti", (("a", "sifirli_i"),), False),
        ("sifirli", "kardinal", "sistemde aktif abone sayısı {a} sabitlenmiş durumda", (("a", "sifirli_de"),), False),
        ("sifirli", "kardinal", "raporda {a} üzerinde kayıt tek tek doğrulandı", (("a", "sifirli_in"),), False),
        ("sifirli", "olcu", "filodaki araçlar bir yılda toplam {a} yol yaparak rekor kırdı", (("a", "sifirli_birim_km"),), False),
        ("sifirli", "olcu", "depo kapasitesi {a} fazla malzeme alabilecek biçimde büyütüldü", (("a", "sifirli_birim_depo_den"),), False),
        ("sifirli", "buyuk", "sayım sonucunda bölgede tam {a} ağaç bulunduğu tespit edildi", (("a", "sifirli_yalin"),), False),
        ("sifirli", "para", "fabrikanın aylık elektrik faturası {a} tutarında kesildi", (("a", "sifirli_tl"),), False),
        ("sifirli", "kardinal", "platformun indirme sayısı kısa sürede {a} aşarak zirveye çıktı", (("a", "sifirli_i"),), False),
        ("sifirli", "kardinal", "ankete katılan kullanıcı sayısı {a} yaklaştı", (("a", "sifirli_e"),), False),
        ("sifirli", "para", "ihale taban bedeli {a} başlatıldı ve üç firma teklif verdi", (("a", "sifirli_tl_den"),), False),
        ("sifirli", "para", "yatırımcılar yeni tesis için {a} ek bütçe onayladı", (("a", "sifirli_tl_lik"),), False),
        ("sifirli", "olcu", "hattın toplam uzunluğu ölçüm sonunda {a} olarak kaydedildi", (("a", "sifirli_birim_uzunluk"),), False),
        ("sifirli", "kardinal", "bilet satışları ilk gün {a} fazla talep gördü", (("a", "sifirli_den"),), False),
        ("sifirli", "kardinal", "kütüphanenin kataloğunda bugün itibarıyla {a} kitap yer alıyor", (("a", "sifirli_yalin"),), False),
        ("sifirli", "para", "onarım gideri beklenenden yüksek çıkıp {a} yükseldi", (("a", "sifirli_tl_ye"),), False),
        ("sifirli", "kardinal", "stadyumun yıllık toplam seyirci sayısı {a} kaldı", (("a", "sifirli_de"),), False),
        ("sifirli", "kardinal", "kurum {a} yakın başvuruyu iki hafta içinde sonuçlandırdı", (("a", "sifirli_e"),), False),
        ("sifirli", "para", "bağış kampanyasında toplanan miktar {a} buldu", (("a", "sifirli_tl"),), False),
        ("sifirli", "kardinal", "veri tabanındaki {a} kaydın tamamı gece yedeklendi", (("a", "sifirli_yalin"),), False),
        ("sifirli", "kardinal", "üretim adedi geçen ay {a} geçerek planın üstüne çıktı", (("a", "sifirli_i"),), False),
        ("sifirli", "olcu", "santralin yıllık enerji üretimi {a} seviyesine ulaştı", (("a", "sifirli_birim_enerji"),), False),
        ("sifirli", "para", "sigorta poliçesi {a} teminat kapsamıyla yenilendi", (("a", "sifirli_tl_lik"),), False),
        ("sifirli", "kardinal", "sistemin günlük işlem hacmi {a} biraz üstünde seyrediyor", (("a", "sifirli_in"),), False),
        ("sifirli", "kardinal", "fuar boyunca {a} fazla misafir stantları gezdi", (("a", "sifirli_den"),), False),
        ("sifirli", "para", "toplam ciro geçen çeyrekte {a} seviyesinde gerçekleşti", (("a", "sifirli_tl"),), False),

        # ---------------- I2D: Ekli ondalıklar, yüzdeler ve birimler (36 şablon) ----------------
        ("ekli", "ondalik", "deneydeki sapma oranı {a} düşük çıktığı için ölçüm geçerli sayıldı", (("a", "ond_den"),), False),
        ("ekli", "ondalik", "katsayı son güncellemeden sonra {a} çıkarıldı", (("a", "ond_e"),), False),
        ("ekli", "ondalik", "hesaplama sonucunda elde edilen değer {a} biraz aştı", (("a", "ond_i"),), False),
        ("ekli", "ondalik", "sensörün okuduğu ortalama değer uzun süre {a} kaldı", (("a", "ond_de"),), False),
        ("ekli", "ondalik", "kalibrasyon için {a} hassasiyet payı yeterli görüldü", (("a", "ond_lik"),), False),
        ("ekli", "ondalik", "ekip {a} çarparak yeni katsayıyı tablo hâline getirdi", (("a", "ond_le"),), False),
        ("ekli", "ondalik", "ölçülen pH değeri {a} altında kalınca numune ayrıldı", (("a", "ond_in"),), False),
        ("ekli", "yuzde", "yıllık enflasyon beklentisi {a} aşağı yönlü revize edildi", (("a", "yuzde_den"),), False),
        ("ekli", "yuzde", "katılım oranı geçen seçime kıyasla {a} yükseldi", (("a", "yuzde_e"),), False),
        ("ekli", "yuzde", "toplam gelirin {a} araştırma projelerine ayrılıyor", (("a", "yuzde_si"),), False),
        ("ekli", "yuzde", "mağaza sezon sonunda {a} indirim kampanyası başlattı", (("a", "yuzde_lik"),), False),
        ("ekli", "yuzde", "doluluk oranı hafta boyunca {a} dengelendi", (("a", "yuzde_de"),), False),
        ("ekli", "yuzde", "bu sektör {a} ihracatta ilk sıraya yerleşti", (("a", "yuzde_le"),), False),
        ("ekli", "olcu", "kargo paketi {a} ağır olduğu için ek ücret uygulandı", (("a", "birim_kg_dan"),), False),
        ("ekli", "olcu", "markette {a} cam şişeler üst rafa dizilmişti", (("a", "birim_l_lik"),), False),
        ("ekli", "olcu", "hemşire çözeltiyi {a} tamamlayıp tüpü etiketledi", (("a", "birim_ml_ye"),), False),
        ("ekli", "olcu", "aile {a} bahçeli daireyi görmek için emlakçıyla buluştu", (("a", "birim_m2_lik"),), False),
        ("ekli", "olcu", "numuneler buzdolabında değil {a} sabit sıcaklıkta saklandı", (("a", "birim_c_de"),), False),
        ("ekli", "olcu", "stüdyoda bütün ses kayıtları {a} temiz biçimde alındı", (("a", "birim_khz_de"),), False),
        ("ekli", "olcu", "evdeki güneş paneli ayda {a} üretim kapasitesine sahip", (("a", "birim_kwh_lik"),), False),
        ("ekli", "olcu", "cihazın elektrik tüketimi {a} fazla olunca sigorta attı", (("a", "birim_den"),), False),
        ("ekli", "olcu", "yeni güncellemeyle bellek sınırı {a} yükseltildi", (("a", "birim_veri_e"),), False),
        ("ekli", "olcu", "laboratuvarda {a} küçük bir örnek alınarak test yapıldı", (("a", "birim_lik"),), False),
        ("ekli", "olcu", "sistem en yüksek verimi {a} çalışırken veriyor", (("a", "birim_de"),), False),
        ("ekli", "olcu", "taşıma bandı {a} aşan kolileri otomatik olarak ayırıyor", (("a", "birim_agirlik_i"),), False),
        ("ekli", "olcu", "manavdan alınan {a} poşet eve gelene kadar yırtıldı", (("a", "bir_baglam_lik"),), False),
        ("ekli", "olcu", "koli {a} hafif görünse de içi oldukça kırılgandı", (("a", "bir_baglam_dan"),), False),
        ("ekli", "olcu", "satıcı tek parça ürünü {a} olarak tartıp paketledi", (("a", "bir_baglam"),), False),
        ("ekli", "olcu", "tadilat çalışması planlandığı gibi {a} tamamlanıp teslim edildi", (("a", "ond_zaman_da"),), False),
        ("ekli", "olcu", "proje yaklaşık {a} sürecek ve iki aşamada bitecek", (("a", "ond_zaman"),), False),
        ("ekli", "yuzde", "komisyon oranı {a} düşürülünce esnaf rahat bir nefes aldı", (("a", "yuzde_e"),), False),
        ("ekli", "olcu", "kablo dayanıklılık testi {a} başarıyla geçildi", (("a", "birim_de"),), False),
        ("ekli", "ondalik", "faiz makası {a} daralınca piyasadaki oynaklık azaldı", (("a", "ond_den"),), False),
        ("ekli", "olcu", "ses mühendisi kaydı {a} işleyip {b} dosya olarak kaydetti", (("a", "birim_khz_de"), ("b", "birim_veri_yalin")), False),
        ("ekli", "yuzde", "bütçenin {a} eğitim için, kalanı ise {b} projeye ayrıldı", (("a", "yuzde_si"), ("b", "birim_kwh_lik")), False),
        ("ekli", "olcu", "kazan {a} çalışırken basınç sensörü {b} üzerinde uyarı verdi", (("a", "birim_c_de"), ("b", "ond_in")), False),

        # ---------------- I2E: 3 farklı varlıklı uzun pasajlar (44 şablon, ≤180 bayt) ----------------
        # Tarih + saat + para (8)
        ("cokvarlik", "karisik", "ihale {a} {b} başlayacak ve geçici teminat {c} olacak", (("a", "tarih_ay_da"), ("b", "saat_v_da"), ("c", "para_yalin")), False),
        ("cokvarlik", "karisik", "müzayede {a} {b} açıldı, ilk eser {c} satıldı", (("a", "tarih_yil_da"), ("b", "saat_v_da"), ("c", "para_ye")), False),
        ("cokvarlik", "karisik", "konferans {a} {b} kadar sürecek, kayıt bedeli {c}", (("a", "tarih_ay_da"), ("b", "saat_v_a"), ("c", "para_yalin")), False),
        ("cokvarlik", "karisik", "mağaza {a} {b} itibaren {c} alışverişe hediye veriyor", (("a", "tarih_ay_da"), ("b", "saat_v_dan"), ("c", "para_lik")), False),
        ("cokvarlik", "karisik", "sözleşme {a} {b} imzalandı, toplam tutar {c} çıktı", (("a", "tarih_yil_da"), ("b", "saat_v_da"), ("c", "para_ye")), False),
        ("cokvarlik", "karisik", "bilet gişesi {a} {b} açılıyor ve fiyatlar {c} başlıyor", (("a", "tarih_ay_da"), ("b", "saat_v_da"), ("c", "para_dan")), False),
        ("cokvarlik", "karisik", "kurs {a} {b} başlıyor, dönemlik katılım ücreti {c}", (("a", "tarih_yil_guncel_da"), ("b", "saat_v_da"), ("c", "para_yalin")), False),
        ("cokvarlik", "karisik", "yardım gecesi {a} {b} düzenlendi ve {c} bağış toplandı", (("a", "tarih_ay_da"), ("b", "saat_v_da"), ("c", "sifirli_tl")), False),

        # Ölçü + yüzde + kardinal (8)
        ("cokvarlik", "karisik", "depodaki {a} paketlerin {b} ayrıldı, geriye {c} koli kaldı", (("a", "birim_agirlik_lik"), ("b", "yuzde_si"), ("c", "kardinal")), False),
        ("cokvarlik", "karisik", "hasat edilen {a} ürünün {b} ihraç edildi, {c} kasa iç pazara gitti", (("a", "birim_agirlik_yalin"), ("b", "yuzde_si"), ("c", "kardinal")), False),
        ("cokvarlik", "karisik", "fabrikada {a} malzeme işlendi, fire oranı {b} düştü, {c} işçi çalıştı", (("a", "birim_agirlik_yalin"), ("b", "yuzde_e"), ("c", "kardinal")), False),
        ("cokvarlik", "karisik", "testte {a} numunenin {b} sağlam çıktı ve {c} rapor onaylandı", (("a", "birim_lik"), ("b", "yuzde_si"), ("c", "kardinal")), False),
        ("cokvarlik", "karisik", "yeni model {a} ağırlığında, verimlilik {b} arttı ve {c} adet üretildi", (("a", "birim_agirlik_yalin"), ("b", "yuzde_yalin"), ("c", "kardinal")), False),
        ("cokvarlik", "karisik", "sulamada {a} su kullanıldı, tasarruf {b} ulaştı, {c} tarla sulandı", (("a", "birim_su_yalin"), ("b", "yuzde_e"), ("c", "kardinal")), False),
        ("cokvarlik", "karisik", "kütüphanede {a} salonun {b} doldu, içeride {c} öğrenci çalışıyor", (("a", "birim_m2_lik"), ("b", "yuzde_si"), ("c", "kardinal")), False),
        ("cokvarlik", "karisik", "laboratuvar {a} şişelerden {b} indirimle {c} kutu sipariş etti", (("a", "birim_l_lik"), ("b", "yuzde_lik"), ("c", "kardinal")), False),

        # Bileşik süre + mesafe + sıcaklık (7)
        ("cokvarlik", "bilesik", "ekip {a} tam {b} yol gitti, dışarıda hava {c} kaldı", (("a", "bilesik_sure_da"), ("b", "mesafe_km"), ("c", "birim_c_de")), False),
        ("cokvarlik", "bilesik", "bisikletçiler {a} parkurda {b} pedal çevirdi, sıcaklık {c} ölçüldü", (("a", "bilesik_sure_lik"), ("b", "mesafe_km"), ("c", "sicaklik_yalin")), False),
        ("cokvarlik", "bilesik", "otobüs {a} {b} mesafeyi aldı, kabin sıcaklığı {c} tutuldu", (("a", "bilesik_sure_da"), ("b", "mesafe_km"), ("c", "birim_c_de")), False),
        ("cokvarlik", "bilesik", "deneme sürüşü {a} sürdü, araç {b} gitti ve motor {c} çalıştı", (("a", "bilesik_sure"), ("b", "mesafe_km"), ("c", "birim_c_de")), False),
        ("cokvarlik", "bilesik", "koşucular {a} içinde {b} parkuru tamamladı, termometre {c} gösterdi", (("a", "bilesik_sure"), ("b", "mesafe_km"), ("c", "sicaklik_yalin")), False),
        ("cokvarlik", "bilesik", "nakliye aracı {a} {b} yol yaptı, soğuk zincir {c} korundu", (("a", "bilesik_sure_da"), ("b", "mesafe_km"), ("c", "birim_c_de")), False),
        ("cokvarlik", "bilesik", "keşif turu {a} devam etti, toplam {b} yüründü, hava {c} idi", (("a", "bilesik_sure"), ("b", "mesafe_km"), ("c", "sicaklik_yalin")), False),

        # Telefon + saat + tarih/para (7) — belirsiz telefon elenir, bayt ≤180 korunur
        ("cokvarlik", "karisik", "danışma {a} {b} sonra {c} hattından açık", (("a", "tarih_ay_da"), ("b", "saat_v_dan"), ("c", "tel")), False),
        ("cokvarlik", "karisik", "randevu için {a} kadar {b} numarasını arayın, ücret {c}", (("a", "saat_v_a"), ("b", "tel"), ("c", "para_yalin")), False),
        ("cokvarlik", "karisik", "servis {a} {b} gelecek, gerekirse {c} arayın", (("a", "tarih_ay_da"), ("b", "saat_v_da"), ("c", "tel_i")), False),
        ("cokvarlik", "karisik", "teslimat {a} olacak, kurye {b} aradı, tutar {c}", (("a", "saat_v_da"), ("b", "tel_den"), ("c", "para_yalin")), False),
        ("cokvarlik", "karisik", "destek {a} {b} kadar açık, acil hat {c}", (("a", "tarih_ay_dan"), ("b", "saat_v_a"), ("c", "tel")), False),
        ("cokvarlik", "karisik", "kayıt {a} {b} onaylandı, mesaj {c} geldi", (("a", "tarih_ay_da"), ("b", "saat_v_da"), ("c", "tel_den")), False),
        ("cokvarlik", "karisik", "merkez {a} açılıyor, bilgi hattı {b}, ücret {c}", (("a", "saat_v_da"), ("b", "tel"), ("c", "para_yalin")), False),

        # İnce saat + iç sıfırlı + yüzde/ölçü (7)
        ("cokvarlik", "karisik", "tesis {a} vardiyada {b} parça üretti, hata oranı {c} indi", (("a", "saat_lik"), ("b", "sifirli_yalin"), ("c", "yuzde_e")), False),
        ("cokvarlik", "karisik", "sistem {a} {b} işlem gerçekleştirdi ve verimi {c} çıkardı", (("a", "saat_te"), ("b", "sifirli_yalin"), ("c", "yuzde_e")), False),
        ("cokvarlik", "karisik", "kompresör saatte {a} hava bastı, günlük maliyet {b} oldu, {c} tasarruf sağlandı", (("a", "hacim_m3"), ("b", "sifirli_tl"), ("c", "yuzde_yalin")), False),
        ("cokvarlik", "karisik", "santral {a} kesintisiz çalışıp {b} üretti, kâr marjı {c} buldu", (("a", "saat_te"), ("b", "sifirli_birim_enerji"), ("c", "yuzde_i")), False),
        ("cokvarlik", "karisik", "nakliye {a} fazla sürdü, bütçe {b} oldu ve yakıt gideri {c} düştü", (("a", "saat_ten"), ("b", "sifirli_tl"), ("c", "yuzde_den")), False),
        ("cokvarlik", "karisik", "araştırma ekibi {a} alınan kayıtta {b} satır veri taradı, doğruluk {c} kaldı", (("a", "birim_khz_de"), ("b", "sifirli_yalin"), ("c", "yuzde_de")), False),
        ("cokvarlik", "karisik", "kurum {a} proje için {b} bütçe ayırdı, {c} kısmı peşin ödendi", (("a", "birim_kwh_lik"), ("b", "sifirli_tl"), ("c", "yuzde_yalin")), False),

        # Bulaşma direnci: bağlamsız küçük sayı (yazıyla kalır) + 2–3 bağlamlı varlık (7)
        ("cokvarlik", "karisik", "toplantıda {a} mühendis {b} {c} raporu inceledi", (("a", "kucuk_yazi"), ("b", "tarih_ay_da"), ("c", "saat_v_da")), False),
        ("cokvarlik", "karisik", "bahçedeki {a} işçi {b} ağırlığındaki {c} koliyi kamyona yükledi", (("a", "kucuk_yazi"), ("b", "bilesik_agirlik"), ("c", "kardinal")), False),
        ("cokvarlik", "karisik", "salonda {a} öğrenci {b} alınan kaydı dinledi ve {c} not aldı", (("a", "kucuk_yazi"), ("b", "birim_khz_de"), ("c", "kardinal")), False),
        ("cokvarlik", "karisik", "komisyonda {a} üye {b} tutarındaki teklifi {c} oyla kabul etti", (("a", "kucuk_yazi"), ("b", "para_yalin"), ("c", "yuzde_yalin")), False),
        ("cokvarlik", "karisik", "laboratuvarda {a} uzman {b} numuneyi {c} bekletip ölçtü", (("a", "kucuk_yazi"), ("b", "birim_ml_lik"), ("c", "birim_c_de")), False),
        ("cokvarlik", "karisik", "ekipte {a} teknisyen {b} bakım yaptı ve tüketimi {c} indirdi", (("a", "kucuk_yazi"), ("b", "saat_lik"), ("c", "yuzde_e")), False),
        ("cokvarlik", "karisik", "ofiste {a} personel {b} {c} kadar telefonlara baktı", (("a", "kucuk_yazi"), ("b", "tarih_ay_da"), ("c", "saat_v_a")), False),

        # ---------------- I2F: Soru ekli, sıra+ad, ondalıklı süre, karma (20 şablon) ----------------
        ("soru", "para", "yeni tarifenin aylık ücreti gerçekten {a} ¶", (("a", "para_yalin"),), True),
        ("soru", "yuzde", "bu yılki büyüme oranı beklenen gibi {a} ¶", (("a", "yuzde_yalin"),), True),
        ("soru", "olcu", "paketin toplam ağırlığı tam olarak {a} ¶", (("a", "birim_agirlik_yalin"),), True),
        ("soru", "saat", "toplantı yarın {a} ¶", (("a", "saat_v_da"),), True),
        ("soru", "tarih", "açılış töreni {a} ¶", (("a", "tarih_ay_da"),), True),
        ("soru", "olcu", "yolculuk gerçekten {a} ¶", (("a", "saat_lik"),), True),
        ("soru", "ondalik", "ölçülen sapma değeri {a} ¶", (("a", "ond_den"),), True),
        ("soru", "buyuk", "toplam kayıt sayısı {a} ¶", (("a", "sifirli_yalin"),), True),
        ("soru", "para", "bütçe teklifi {a} ¶", (("a", "sifirli_tl"),), True),
        ("soru", "olcu", "stüdyodaki kayıt {a} ¶", (("a", "birim_khz_de"),), True),
        ("soru", "karisik", "yönetmelikteki {a} gereği {b} başlayan süreç {c} tamamlandı", (("a", "sira_madde"), ("b", "tarih_ay_da"), ("c", "ond_zaman_da")), False),
        ("soru", "karisik", "binadaki {a} ofisi {b} kiralandı, alanı ise {c}", (("a", "sira_kat"), ("b", "para_ye"), ("c", "birim_m2_yalin")), False),
        ("soru", "karisik", "rapordaki {a} özeti {b} artışı ve {c} bütçeyi açıklıyor", (("a", "sira_bolum"), ("b", "yuzde_yalin"), ("c", "sifirli_tl")), False),
        ("soru", "bilesik", "kursun {a} kaydı {b} yapılacak ve dersler {c} sürecek", (("a", "sira_oturum"), ("b", "tarih_ay_da"), ("c", "bilesik_sure")), False),
        ("soru", "karisik", "deneyde {a} karışım hazırlandı, {b} beklemenin ardından {c} ölçüm alındı", (("a", "bilesik_karisim"), ("b", "saat_lik"), ("c", "birim_c_de")), False),
        ("soru", "karisik", "hızlı tren {a} sonra saatte {b} hızla ilerleyerek {c} noktasına vardı", (("a", "saat_v_dan"), ("b", "hiz_km"), ("c", "sira_durak")), False),
        ("soru", "karisik", "tarım projesi {a} devam etti, {b} alanda {c} verim artışı görüldü", (("a", "ond_zaman"), ("b", "birim_alan_yalin"), ("c", "yuzde_yalin")), False),
        ("soru", "karisik", "müşteri {a} ürün aldı, kasada {b} ödedi ve {c} indirim kazandı", (("a", "bir_baglam"), ("b", "para_yalin"), ("c", "yuzde_yalin")), False),
        ("soru", "bilesik", "hastanedeki {a} polikliniği {b} açılıyor, muayene süresi {c}", (("a", "sira_kat"), ("b", "saat_v_da"), ("c", "bilesik_sure")), False),
        ("soru", "karisik", "elektrikli araç {a} tüketimle {b} yol gitti, batarya {c} doldu", (("a", "birim_kwh_lik"), ("b", "mesafe_km"), ("c", "saat_te")), False),
    ]
    return [
        SablonI2(
            id=f"v4i-karma-{i:03d}",
            grup=grup,
            kategori=kat,
            kalip=kalip,
            slotlar=slotlar,
            soru=soru,
        )
        for i, (grup, kat, kalip, slotlar, soru) in enumerate(ham, start=1)
    ]


SABLONLAR_I2: tuple[SablonI2, ...] = tuple(_sablonlari_kur())


def sablonlari_bol(seed: int = 4404) -> dict[str, list[SablonI2]]:
    """192 I2 şablonunu her alt gruptan orantılı olarak ayrık train/validation/test kümelerine böler.
    En az %16 test, en az %10 validation garanti edilir."""
    gruplar: dict[str, list[SablonI2]] = {}
    for s in SABLONLAR_I2:
        gruplar.setdefault(s.grup, []).append(s)

    bolumler: dict[str, list[SablonI2]] = {"train": [], "validation": [], "test": []}
    for g_ad in sorted(gruplar):
        liste = list(gruplar[g_ad])
        random.Random(f"{seed}-i2-bol-{g_ad}").shuffle(liste)
        n = len(liste)
        n_test = max(3, round(n * 0.17))
        n_val = max(2, round(n * 0.10))
        bolumler["test"].extend(liste[:n_test])
        bolumler["validation"].extend(liste[n_test : n_test + n_val])
        bolumler["train"].extend(liste[n_test + n_val :])
    return bolumler


def i2_satir_render(
    sb: SablonI2,
    rng: random.Random,
    buyuk_harf: bool,
    idempotent: bool = False,
) -> dict:
    """Tek bir I2 şablonundan (girdi, hedef, kategori, sablon) satırı üretir."""
    degerler: dict[str, Varlik] = {ad: _slot_uret(spec, rng) for ad, spec in sb.slotlar}
    govde = sb.kalip

    if not buyuk_harf:
        govde = govde.replace(",", "")
        son_isaret = ""
    else:
        son_isaret = "?" if sb.soru else "."

    parcalar_g = govde
    parcalar_h = govde
    for ad, v in degerler.items():
        parcalar_g = parcalar_g.replace("{" + ad + "}", v.sozlu)
        parcalar_h = parcalar_h.replace("{" + ad + "}", v.yazili)

    if sb.soru and "¶" in parcalar_g:
        son_varlik = degerler[sb.slotlar[-1][0]]
        se = soru_eki_sec(son_varlik.sozlu)
        parcalar_g = parcalar_g.replace("¶", se)
        parcalar_h = parcalar_h.replace("¶", se)

    if buyuk_harf:
        parcalar_g = O.bas_harf(parcalar_g) + son_isaret
        parcalar_h = O.bas_harf(parcalar_h) + son_isaret

    parcalar_g = re.sub(r"\s+", " ", parcalar_g).strip()
    parcalar_h = re.sub(r"\s+", " ", parcalar_h).strip()

    if idempotent:
        return {
            "girdi": parcalar_h,
            "hedef": parcalar_h,
            "kategori": "negatif_yazili",
            "sablon": sb.id,
        }
    return {
        "girdi": parcalar_g,
        "hedef": parcalar_h,
        "kategori": sb.kategori if parcalar_g != parcalar_h else "negatif_yazili",
        "sablon": sb.id,
    }


def i2_bolum_uret(
    sablonlar: list[SablonI2],
    kota: int,
    rng: random.Random,
    haric_md5: set[str],
    haric_4gram: set[str],
    gorulen_girdi: set[str],
    gorulen_hedef: set[str],
    atilan: Counter[str],
    idempotent_orani: float = 0.15,
) -> list[dict]:
    """I2 bölümünü şablonlar arasında dengeli biçimde doldurur."""
    satirlar: list[dict] = []
    if kota <= 0 or not sablonlar:
        return satirlar

    hedef_idem = round(kota * idempotent_orani)
    hedef_poz = kota - hedef_idem
    poz_say = 0
    idem_say = 0

    sablon_sayac: Counter[str] = Counter()
    ardisik_hata: Counter[str] = Counter()
    etkin: list[SablonI2] = list(sablonlar)
    max_deneme = max(kota * 25, 2500)

    for _ in range(max_deneme):
        if len(satirlar) >= kota or not etkin:
            break
        en_az = min(sablon_sayac[s.id] for s in etkin)
        aday_sablonlar = [s for s in etkin if sablon_sayac[s.id] == en_az]
        sb = rng.choice(aday_sablonlar)

        if poz_say >= hedef_poz:
            idem = True
        elif idem_say >= hedef_idem:
            idem = False
        else:
            idem = rng.random() < idempotent_orani

        buyuk = rng.random() < 0.45
        r = i2_satir_render(sb, rng, buyuk_harf=buyuk, idempotent=idem)
        g, h = r["girdi"], r["hedef"]

        hata = None
        if not idem and g == h:
            hata = "i2_esit_poz"
        elif V2.telefon_satiri_belirsiz(g, h):
            hata = "i2_belirsiz_tel"
        elif V3B.eski_karar_ihlali(r) is not None:
            hata = "i2_eski_karar"
        else:
            ok, neden = O.satir_gecerli_mi(g, h, haric_md5, haric_4gram, koru_zorunlu=True)
            if not ok:
                hata = f"i2_{neden}"
            elif g in gorulen_girdi or h in gorulen_hedef or (idem and g in gorulen_hedef):
                hata = "i2_yinelenen"

        if hata is not None:
            atilan[hata] += 1
            ardisik_hata[sb.id] += 1
            if ardisik_hata[sb.id] >= 30:
                etkin = [s for s in etkin if s.id != sb.id]
            continue

        ardisik_hata[sb.id] = 0
        gorulen_girdi.add(g)
        gorulen_hedef.add(h)
        sablon_sayac[sb.id] += 1
        satirlar.append(r)
        if idem:
            idem_say += 1
        else:
            poz_say += 1

    return satirlar


# ======================================================================================================
# 4. ANA ÜRETİM BORU HATTI VE CLI
# ======================================================================================================


def kotalari_hesapla(toplam: int) -> dict[str, int]:
    """Toplam bölüm kotasını I1a (%25), I1b (%41.67), I2 (%33.33) olarak böler (18.000 → 4.500 / 7.500 / 6.000)."""
    i1_toplam = round(toplam * (2 / 3))
    i2 = toplam - i1_toplam
    i1a = round(i1_toplam * 0.375)
    i1b = i1_toplam - i1a
    return {"i1a": i1a, "i1b": i1b, "i2": i2}


def uret_hepsi(
    seed: int = 4404,
    train_kota: int = 18000,
    val_kota: int = 800,
    test_kota: int = 800,
    cv_yolu: Path = O.CV_YOLU,
    data_dir: Path = KOK / "data",
) -> tuple[dict[str, list[dict]], dict]:
    """Kaynak I'nın tüm bölümlerini (train/validation/test) ve doğrulama raporunu üretir."""
    haric_md5 = O.haric_md5_yukle()
    haric_4gram = O.haric_4gram_yukle()
    kullanilan = kullanilan_cv_duz_yukle(data_dir)
    havuz, cv_sayim = i1_havuz_yukle(cv_yolu, kullanilan, haric_md5, haric_4gram, seed=seed)
    i2_sablonlar = sablonlari_bol(seed=seed)

    bolum_kotalari = {
        "train": kotalari_hesapla(train_kota),
        "validation": kotalari_hesapla(val_kota),
        "test": kotalari_hesapla(test_kota),
    }

    gorulen_girdi: set[str] = set()
    gorulen_hedef: set[str] = set()
    atilan: Counter[str] = Counter()
    bolumler: dict[str, list[dict]] = {}
    alt_olgu_sayim: dict[str, dict[str, int]] = {}

    for b in BOLUMLER:
        rng = random.Random(f"{seed}-kaynak-i-{b}")
        k = bolum_kotalari[b]
        hedef_toplam = k["i1a"] + k["i1b"] + k["i2"]
        ilk_tavan = max(25, int(hedef_toplam * 0.035)) if b == "train" else None
        ilk_sayac: Counter[str] = Counter()

        s_i1a = i1_bolum_uret(
            havuz[b]["i1a"], k["i1a"], "v4i-cvk", rng,
            gorulen_girdi, gorulen_hedef, max_ilk_sozcuk=ilk_tavan, ilk_sayac=ilk_sayac,
        )
        i1b_kota = k["i1b"] + max(0, k["i1a"] - len(s_i1a))
        s_i1b = i1_bolum_uret(
            havuz[b]["i1b"], i1b_kota, "v4i-cvd", rng,
            gorulen_girdi, gorulen_hedef, max_ilk_sozcuk=ilk_tavan, ilk_sayac=ilk_sayac,
        )
        s_i2 = i2_bolum_uret(
            i2_sablonlar[b], k["i2"], rng,
            haric_md5, haric_4gram, gorulen_girdi, gorulen_hedef, atilan,
        )

        hepsi_b = s_i1a + s_i1b + s_i2
        rng.shuffle(hepsi_b)
        bolumler[b] = hepsi_b
        alt_olgu_sayim[b] = {
            "I1a": len(s_i1a),
            "I1b": len(s_i1b),
            "I2_pozitif": sum(1 for r in s_i2 if r["girdi"] != r["hedef"]),
            "I2_idempotent": sum(1 for r in s_i2 if r["girdi"] == r["hedef"]),
            "I2_toplam": len(s_i2),
        }

    rapor = O.kaynak_raporu(
        "i", bolumler, haric_md5, haric_4gram, min_sablon=150
    )
    rapor["seed"] = seed
    rapor["alt_olgular"] = alt_olgu_sayim
    rapor["cv_havuz_sayim"] = cv_sayim
    rapor["i2_sablon_dagilimi"] = {b: len(i2_sablonlar[b]) for b in BOLUMLER}
    rapor["i2_toplam_sablon"] = len(SABLONLAR_I2)
    rapor["elenenler"] = dict(sorted(atilan.items()))
    return bolumler, rapor


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Megazeka-Sayı v4 Kaynak I üreteci")
    ap.add_argument("--seed", type=int, default=4404)
    ap.add_argument("--out", type=Path, default=KOK / "data" / "v4")
    ap.add_argument("--train", type=int, default=18000)
    ap.add_argument("--validation", type=int, default=800)
    ap.add_argument("--test", type=int, default=800)
    ap.add_argument("--cv", type=Path, default=O.CV_YOLU)
    args = ap.parse_args(argv)

    bolumler, rapor = uret_hepsi(
        seed=args.seed,
        train_kota=args.train,
        val_kota=args.validation,
        test_kota=args.test,
        cv_yolu=args.cv,
    )

    out_dir: Path = args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    for b in BOLUMLER:
        O.yaz_jsonl(out_dir / f"i-{b}.jsonl", bolumler[b])
    rapor_yolu = out_dir / "i-rapor.json"
    rapor_yolu.write_text(json.dumps(rapor, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(
        f"Kaynak I tamamlandı -> {out_dir} | "
        f"train={len(bolumler['train'])}, val={len(bolumler['validation'])}, test={len(bolumler['test'])} | "
        f"hepsi_gecti={rapor['hepsi_gecti']}"
    )
    if not rapor["hepsi_gecti"]:
        basarisiz = {k: v for k, v in rapor["esikler"].items() if not v["gecti"]}
        raise SystemExit(f"Kalite eşikleri geçilemedi: {basarisiz}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
