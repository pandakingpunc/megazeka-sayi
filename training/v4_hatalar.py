"""Megazeka-Sayı v4 · Kaynak F: v3 hata onarımı (SPEC-v4 §1).

Odaklanan altı alt olgu:
  F1 · Aralık sınırları (tek/onluk/yüzlük/4+ haneli binlik noktalı, ekli, buçuklu) ve asla aralık
       olmayan negatif kalıplar.
  F2 · Bulaşma direnci: aynı cümlede karma pozitif + bağlamsız küçük sayı / eş-yazımlı fiil-ad-zamir /
       üleştirme.
  F3 · Kelime içi sayı alt-dizgisi tuzakları (kahvaltı, güç, uç, suç, dert, kabin, türbin, bina,
       balta, telefon, salon, karton, beton, limon, kamyon, pantolon, vagon, sezon, kupon, hediye,
       belediye, yüzük, yüzey, gündüz, üçgen, ikiz ...) hem pozitif karma hem tamamen negatif.
  F4 · Eksik kalan pozitifler (`bir` + birim/para + karşıt, `bir buçuk` + süre/ölçü/para, ekli yalın
       `bin` ve onluklar, cümle başı küçük ekli para tekrarlı, sıra+ad + karşıt, 3 haneli & berabere
       skorlar).
  F5 · Virgüllü sıralı sayılar (`80, 100.000 TL'si`, `7, 800 hanelik`), çoklu para tutarı ayrımı ve
       ondalık karşıtları.
  F6 · 3–7 ardışık yinelenen rakamlı uzun kodlar, telefon + posta kodu / çift uzun kod (≤ 180 bayt,
       belirsiz telefon elenir) ve 4–7 haneli ekli yarı-normalleşmiş binlik noktası + yıl karşıtı.

Kullanım:
    python training/v4_hatalar.py --seed 4401 --out data/v4 --train 28000 --validation 1000 --test 1000
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

KOK = Path(__file__).resolve().parent.parent
if str(KOK / "src") not in sys.path:
    sys.path.insert(0, str(KOK / "src"))
if str(KOK / "training") not in sys.path:
    sys.path.insert(0, str(KOK / "training"))

from megazeka_sayi import sayilar as S  # noqa: E402
from megazeka_sayi import varliklar as V  # noqa: E402
from megazeka_sayi.turkce import inflect, written_suffix  # noqa: E402

import v2_sayisal as V2  # noqa: E402
import v4_ortak as O  # noqa: E402


# ======================================================================================================
# 1. ORTAK SÖZLÜKLER VE YARDIMCILAR
# ======================================================================================================

OZNELER = [
    "ekibimiz", "müdürümüz", "komşumuz", "kardeşim", "arkadaşım", "öğretmen", "müşteri",
    "görevli", "usta", "yönetici", "satıcı", "sürücü", "doktor", "mühendis", "avukat",
    "danışman", "teknisyen", "muhasebeci", "kurye", "memur", "misafir", "uzman", "esnaf",
    "araştırmacı", "tasarımcı", "editör", "çiftçi", "mimar", "pilot", "hemşire",
    "antrenör", "koordinatör", "operatör", "denetçi", "rehber", "temsilci",
]

ZAMANLAR = [
    "bugün", "dün", "yarın", "sabah", "akşam", "öğlen", "az önce", "biraz önce",
    "geçen hafta", "dün akşam", "hafta sonu", "pazartesi", "salı günü", "çarşamba",
    "perşembe", "cuma günü", "geçen ay", "son dönemde", "toplantıdan sonra", "öğleden sonra",
    "mesai bitiminde", "hafta başında", "ay sonunda", "sabah erkenden", "akşamüstü",
    "ertesi gün", "kısa süre önce", "yakın zamanda",
]

YERLER = [
    "ofiste", "evde", "depoda", "mağazada", "pazarda", "okulda", "bahçede", "atölyede",
    "şubede", "salonda", "kütüphanede", "fabrikada", "sahada", "klinikte", "laboratuvarda",
    "markette", "fırında", "otoparkta", "istasyonda", "durakta", "kantinde", "mutfakta",
    "merkezde", "serviste", "balkonda", "terasta", "antrede", "koridorda",
]

GIRISLER = [
    "rapora göre", "kayda göre", "tahminlere göre", "listeye bakılırsa", "hesaba göre",
    "son verilere göre", "bildirime göre", "planlamaya göre", "açıklamaya göre",
    "ölçümlere göre", "sonuca göre", "incelemeye göre", "notlara göre", "duyuruya göre",
    "belgeye göre", "tutanaklara göre", "söylenenlere göre", "tabloya bakılırsa",
    "özete göre", "değerlendirmeye göre",
]

KUCUK_ADLAR = [
    "kişi", "çocuk", "öğrenci", "arkadaş", "kedi", "köpek", "kitap", "sandalye", "masa",
    "kapı", "oda", "soru", "tablo", "ağaç", "ev", "araç", "takım", "kutu", "dosya",
    "pencere", "koltuk", "fincan", "defter", "yolcu", "çalışan", "misafir", "kalem",
    "çanta", "bardak", "tabak", "mektup", "daire", "dolap", "bisiklet", "doktor", "yazar",
]

KUCUK_SAYILAR = [2, 3, 4, 5, 6, 7, 8, 9]


def soru_eki(kelime: str) -> str:
    """Son ünlüye göre TDK uyumlu ayrı soru eki (mı/mi/mu/mü)."""
    return "m" + O.iiuu(O.son_unlu(kelime))


def bicimle(
    rng: random.Random,
    g: str,
    h: str,
    soru: bool = False,
) -> tuple[str, str]:
    """~%55 küçük harf düz ASR, ~%45 büyük harf + noktalı biçim üretir."""
    g = " ".join(g.split())
    h = " ".join(h.split())
    if rng.random() < 0.45:
        son = "?" if soru else "."
        gb = O.bas_harf(g) + ("" if g.endswith((".", "?", "!")) else son)
        hb = O.bas_harf(h) + ("" if h.endswith((".", "?", "!")) else son)
        return gb, hb
    return g, h


def _aralik_yaz(a: int, b: int) -> tuple[str, str]:
    """(sozlu, yazili) yalın aralık (binlik noktalı)."""
    return f"{S.sayi_oku(a)} {S.sayi_oku(b)}", f"{S.yaz_sayi(a)}-{S.yaz_sayi(b)}"


def _aralik_birimli(
    rng: random.Random,
    a: int,
    b: int,
    birim: str | None = None,
    ek: str | None = None,
) -> tuple[str, str]:
    """(sozlu, yazili) aralık + isteğe bağlı birim ve ek."""
    if birim is None:
        if ek is None:
            return _aralik_yaz(a, b)
        b_yaz, b_soz = O.sayi_ekli(b, ek)
        return f"{S.sayi_oku(a)} {b_soz}", f"{S.yaz_sayi(a)}-{b_yaz}"
    if birim == "TL":
        if ek is None:
            return f"{S.sayi_oku(a)} {S.sayi_oku(b)} lira", f"{S.yaz_sayi(a)}-{S.yaz_sayi(b)} TL"
        yaz_ek = O.ek_parcasi("tele", ek)
        soz_ek = O.ek_parcasi("lira", ek)
        return f"{S.sayi_oku(a)} {S.sayi_oku(b)} lira{soz_ek}", f"{S.yaz_sayi(a)}-{S.yaz_sayi(b)} TL'{yaz_ek}"
    if birim in V2.BIRIM2:
        v = V2.kur_aralik2(a, b, birim=birim, soz_idx=rng.randrange(2), ek=ek)
        return v.sozlu, v.yazili
    if ek is None:
        return f"{S.sayi_oku(a)} {S.sayi_oku(b)} {birim}", f"{S.yaz_sayi(a)}-{S.yaz_sayi(b)} {birim}"
    ekli, _ = O.cek_tr(birim, ek)
    return f"{S.sayi_oku(a)} {S.sayi_oku(b)} {ekli}", f"{S.yaz_sayi(a)}-{S.yaz_sayi(b)} {ekli}"


def _bucuk_aralik(
    rng: random.Random,
    tam: int,
    birim: str,
    ek: str | None = None,
) -> tuple[str, str]:
    """`bir buçuk iki saat` → `1,5-2 saat`; `iki buçuk üç kiloluk` → `2,5-3 kg'lık`."""
    ust = tam + 1
    soz_num = f"{S.sayi_oku(tam)} buçuk {S.sayi_oku(ust)}"
    yaz_num = f"{tam},5-{ust}"
    if birim in V2.BIRIM2:
        yaz_b, kan, sec, kip = V2.BIRIM2[birim]
        soz_b = sec[rng.randrange(len(sec))]
        soz_k = soz_num.split() + soz_b
        yazili = f"{yaz_num} {yaz_b}"
        if not ek:
            return " ".join(soz_k), yazili
        s, y = V2._birlestir2(soz_k, yazili, kan, ek, kip)
        return s, y
    if not ek:
        return f"{soz_num} {birim}", f"{yaz_num} {birim}"
    ekli, _ = O.cek_tr(birim, ek)
    return f"{soz_num} {ekli}", f"{yaz_num} {ekli}"


def _saat_kur(rng: random.Random, ek: str | None = "bulunma") -> tuple[str, str]:
    """Doğal saat ifadesi (`saat 14.30'da`, `saat 8'de`, `saat 6.15'te`)."""
    r = rng.random()
    h = rng.randint(1, 23)
    if r < 0.45:
        v = V.kur_saat(h, 0, bicim="tam", ek=ek)
        return f"saat {v.sozlu}", f"saat {v.yazili}"
    if r < 0.72:
        v = V.kur_saat(h, 30, bucuk=(rng.random() < 0.5 and h <= 12), bicim="dk", ek=ek)
        return f"saat {v.sozlu}", f"saat {v.yazili}"
    m = rng.choice([5, 10, 15, 20, 25, 35, 40, 45, 50, 55])
    v = V.kur_saat(h, m, bicim="dk", ek=ek)
    return f"saat {v.sozlu}", f"saat {v.yazili}"


def _saat_deyisi_kur(rng: random.Random) -> tuple[str, str]:
    """`altıyı çeyrek geçe` → `6'yı çeyrek geçe`, `beşe on kala` → `5'e 10 kala`."""
    h = rng.randint(1, 12)
    h_soz = S.sayi_oku(h)
    kalip = rng.choice(["geçe", "geçiyor", "kala", "var"])
    ek_tur = "belirtme" if kalip in ("geçe", "geçiyor") else "yonelme"
    h_soz_ek, _ = inflect(h_soz, ek_tur)
    h_yaz_ek = f"{h}'{written_suffix(h_soz, ek_tur)}"
    if rng.random() < 0.45:
        return f"{h_soz_ek} çeyrek {kalip}", f"{h_yaz_ek} çeyrek {kalip}"
    dk = rng.choice([5, 10, 20, 25])
    return f"{h_soz_ek} {S.sayi_oku(dk)} {kalip}", f"{h_yaz_ek} {dk} {kalip}"


def _tutar_sec(rng: random.Random, aralik: str = "orta") -> int:
    if aralik == "kucuk":
        return rng.choice([12, 15, 18, 20, 24, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80, 85, 90, 95])
    if aralik == "yuzluk":
        return rng.choice([
            110, 120, 125, 140, 150, 160, 175, 180, 200, 220, 240, 250, 275, 300,
            320, 350, 380, 400, 425, 450, 480, 500, 550, 600, 650, 700, 750, 800, 850, 900, 950,
        ])
    if aralik == "binlik":
        return rng.choice([
            1100, 1200, 1250, 1400, 1500, 1650, 1750, 1800, 2000, 2250, 2400, 2500, 2750,
            3000, 3200, 3500, 3800, 4000, 4250, 4500, 5000, 5500, 6500, 7500, 8000, 9500,
            12000, 14500, 15000, 18500, 20000, 22500, 24500, 25000, 28500, 32000, 35000,
            42500, 45000, 55000, 60000, 75000, 85000, 95000, 100000,
        ])
    return rng.choice([
        45, 50, 75, 90, 120, 150, 180, 200, 250, 350, 450, 500, 650, 750, 900,
        1200, 1500, 2200, 2500, 3500, 4500, 5000, 7500, 8500, 12500, 18000, 25000,
    ])


def _poz_oge_kur(rng: random.Random) -> tuple[str, str, str]:
    """Bulaşma direnci (F2) için çeşitli tekil pozitif sayısal öğe (sozlu, yazili, tur)."""
    tur = rng.choices(["para", "olcu", "aralik", "yuzde", "kardinal", "saat"], [26, 24, 18, 12, 12, 8])[0]
    if tur == "para":
        n = _tutar_sec(rng)
        ek = rng.choice([None, None, "yonelme", "ayrilma", "belirtme", "lik"])
        y, s = O.para_tl(n, ek=ek)
        return s, y, "para"
    if tur == "olcu":
        b = rng.choice(["kg", "g", "km", "m", "cm", "L", "mL", "m2", "GB", "kW", "V"])
        lo, hi = {"kg": (2, 40), "g": (100, 900), "km": (5, 300), "m": (10, 400), "cm": (15, 180),
                  "L": (2, 30), "mL": (100, 750), "m2": (30, 250), "GB": (8, 512), "kW": (5, 150), "V": (12, 240)}[b]
        n = rng.randint(lo, hi)
        if b in ("g", "mL"):
            n = (n // 50) * 50
        v = V2.kur_olcu2(n, "", b, soz_idx=rng.randrange(2))
        return v.sozlu, v.yazili, "olcu"
    if tur == "aralik":
        a, b = rng.choice([(3, 4), (4, 5), (5, 6), (5, 10), (10, 15), (15, 20), (20, 30), (30, 40), (100, 150)])
        ad = rng.choice(["adım", "dakika", "sayfa", "metre", "kilo", "lira", "gün", "saat"])
        if ad == "metre":
            s, y = _aralik_birimli(rng, a, b, "m")
        elif ad == "kilo":
            s, y = _aralik_birimli(rng, a, b, "kg")
        elif ad == "lira":
            s, y = _aralik_birimli(rng, a, b, "TL")
        else:
            s, y = _aralik_birimli(rng, a, b, ad)
        return s, y, "aralik"
    if tur == "yuzde":
        p = rng.choice([5, 10, 12, 15, 18, 20, 25, 30, 35, 40, 50, 60, 75])
        v = V.kur_yuzde(p)
        return v.sozlu, v.yazili, "yuzde"
    if tur == "saat":
        s, y = _saat_kur(rng, ek="bulunma")
        return s, y, "saat"
    n = rng.choice([12, 14, 15, 18, 20, 24, 25, 30, 35, 40, 45, 50, 60, 75, 80, 90, 120, 150, 250])
    ad = rng.choice(["sayfa", "dakika", "soru", "paket", "kutu", "adet", "parça", "kişi", "gün"])
    return f"{S.sayi_oku(n)} {ad}", f"{S.yaz_sayi(n)} {ad}", "kardinal"


@dataclass(frozen=True)
class Sablon:
    kimlik: str
    havuz: str
    kategori: str
    uret: Callable[[random.Random], tuple[str, str]]


# ======================================================================================================
# 2. F1 · ARALIK SINIRLARI VE KARŞITLARI (~5.000 train)
# ======================================================================================================

_F1_KUCUK_CIFTLER = [(2, 3), (3, 4), (3, 5), (4, 5), (4, 6), (5, 6), (5, 7), (5, 8), (5, 10), (6, 7), (6, 8), (7, 8), (7, 9), (8, 10)]
_F1_ORTA_CIFTLER = [
    (10, 12), (10, 15), (12, 15), (15, 20), (18, 20), (20, 25), (20, 30), (25, 30),
    (30, 35), (30, 40), (40, 50), (50, 60), (60, 70), (60, 75), (70, 80), (80, 90),
    (100, 120), (100, 150), (120, 150), (150, 200), (200, 250), (250, 300), (300, 400),
    (400, 500), (500, 600), (600, 750), (700, 800), (800, 900),
]
_F1_BINLIK_CIFTLER = [
    (1000, 1200), (1000, 1500), (1200, 1500), (1500, 2000), (2000, 2500), (2000, 3000),
    (2500, 3000), (3000, 3500), (3000, 4000), (4000, 5000), (5000, 6000), (5000, 7000),
    (6000, 8000), (8000, 10000), (10000, 12000), (10000, 15000), (15000, 20000),
    (20000, 25000), (25000, 30000), (30000, 40000), (50000, 60000), (100000, 150000),
]
_F1_EKLI_CIFTLER = [
    (3, 4), (4, 5), (5, 10), (6, 8), (8, 10), (10, 12), (10, 15), (12, 15), (15, 20),
    (17, 18), (18, 20), (20, 25), (20, 30), (30, 40), (40, 50), (50, 60), (60, 70),
    (70, 80), (100, 150), (200, 250), (300, 400), (1000, 1500), (2000, 2500), (5000, 6000),
]


def _f1_sablonlari() -> list[Sablon]:
    out: list[Sablon] = []
    idx = 0

    def ekle(havuz: str, kat: str, yap: Callable[[random.Random], tuple[str, str, bool]]) -> None:
        nonlocal idx
        idx += 1
        def _fn(r: random.Random) -> tuple[str, str]:
            g, h, soru = yap(r)
            return bicimle(r, g, h, soru=soru)
        out.append(Sablon(f"v4f-f1-{idx:03d}", havuz, kat, _fn))

    def _kucuk_ar(rng, birim_list):
        a, b = rng.choice(_F1_KUCUK_CIFTLER)
        return _aralik_birimli(rng, a, b, rng.choice(birim_list))

    # --- F1a: Küçük aralıklar (8 şablon) ---
    def _f1k1(r):
        s, y = _kucuk_ar(r, ["adım", "dakika", "m", "km"])
        z = r.choice(ZAMANLAR)
        fiil = r.choice(["yürüdük", "ilerledik", "koştuk", "gittik", "devam ettik"])
        return f"{z} {s} {fiil}", f"{z} {y} {fiil}", False

    def _f1k2(r):
        s, y = _kucuk_ar(r, ["kişi", "kişilik", "gün", "saat", "hafta"])
        y2 = r.choice(YERLER)
        if s.endswith("kişilik"):
            ad = r.choice(["masa", "grup", "ekip", "oda"])
            return f"{y2} {s} {ad} ayırdık", f"{y2} {y} {ad} ayırdık", False
        son = r.choice(["bekledi", "kaldı", "çalıştı", "hazırlandı"]) if s.endswith("kişi") else r.choice(["sürdü", "bekledik", "kaldık", "çalıştık"])
        return f"{y2} {s} {son}", f"{y2} {y} {son}", False

    def _f1k3(r):
        bir = r.choice(["kg", "L", "m", "TL"])
        a, b = r.choice(_F1_KUCUK_CIFTLER)
        s, y = _aralik_birimli(r, a, b, bir)
        oz = r.choice(OZNELER)
        nes = {
            "kg": r.choice(["elma", "un", "patates", "domates", "peynir"]),
            "L": r.choice(["süt", "su", "zeytinyağı", "ayran"]),
            "m": r.choice(["kumaş", "kablo", "ip", "hortum"]),
            "TL": r.choice(["bahşiş", "fark", "ücret", "harçlık"]),
        }[bir]
        fiil = r.choice(["aldı", "istedi", "getirdi", "ayırdı"]) if bir != "TL" else r.choice(["verdi", "ödedi", "ayırdı", "bıraktı"])
        return f"{oz} {s} {nes} {fiil}", f"{oz} {y} {nes} {fiil}", False

    def _f1k4(r):
        s, y = _kucuk_ar(r, ["sayfa", "satır", "soru", "parça", "kutu", "paket"])
        gr = r.choice(GIRISLER)
        son = r.choice(["eksik kalmış", "hazırlandı", "eklenecek", "güncellendi", "incelendi"])
        return f"{gr} {s} {son}", f"{gr} {y} {son}", False

    def _f1k5(r):
        s, y = _kucuk_ar(r, ["dakika", "saat", "gün", "ay", "yıl"])
        bas = r.choice(["işlem", "yolculuk", "tamirat", "teslimat", "toplantı", "bekleyiş", "proje", "hazırlık", "kontrol"])
        son = r.choice(["kadar sürer", "içinde biter", "civarında tamamlanır", "kadar uzayabilir"])
        return f"{bas} {s} {son}", f"{bas} {y} {son}", False

    def _f1k6(r):
        s, y = _kucuk_ar(r, ["adım", "m", "cm", "km"])
        yer = r.choice(["kapıdan", "duraktan", "köşeden", "parktan", "binadan", "istasyondan", "girişten"])
        yon = r.choice(["ileride", "geride", "ötede", "uzakta", "aşağıda", "yukarıda"])
        fiil = r.choice(["bekliyoruz", "duruyor", "görünüyor", "kaldı"])
        return f"{yer} {s} {yon} {fiil}", f"{yer} {y} {yon} {fiil}", False

    def _f1k7(r):
        s, y = _kucuk_ar(r, ["kişi", "gün", "saat", "kg", "L"])
        bas = r.choice(["sizce", "sence", "acaba", "gerçekten"])
        sor = r.choice(["yeterli olur mu", "bize yeter mi", "uygun mudur", "fazla mı gelir"])
        return f"{bas} {s} {sor}", f"{bas} {y} {sor}", True

    def _f1k8(r):
        a, b = r.choice(_F1_KUCUK_CIFTLER)
        s, y = _aralik_yaz(a, b)
        bas = r.choice(["en fazla", "yaklaşık", "ortalama", "kabaca", "tahminen", "aşağı yukarı"])
        ad = r.choice(["tur", "defa", "kere", "parça", "kutu", "fincan", "bardak", "tabak"])
        son = r.choice(["yeter", "lazım", "çıkıyor", "oluyor", "gerekiyor"])
        return f"{bas} {s} {ad} {son}", f"{bas} {y} {ad} {son}", False

    for fn in (_f1k1, _f1k2, _f1k3, _f1k4, _f1k5, _f1k6, _f1k7, _f1k8):
        ekle("f1_kucuk", "aralik", fn)

    # --- F1b: Onluk ve yüzlük aralıklar (8 şablon) ---
    def _orta_ar(r, birs):
        a, b = r.choice(_F1_ORTA_CIFTLER)
        return _aralik_birimli(r, a, b, r.choice(birs))

    def _f1o1(r):
        s, y = _orta_ar(r, ["dakika", "gün", "saat", "sayfa", "kişi"])
        z = r.choice(ZAMANLAR)
        son = r.choice(["ayırmak gerekiyor", "beklemek zorunda kaldık", "planladık", "not aldık", "ayrıldı"])
        return f"{z} {s} {son}", f"{z} {y} {son}", False

    def _f1o2(r):
        s, y = _orta_ar(r, ["TL", "kg", "g", "m", "km", "m2", "L"])
        oz = r.choice(OZNELER)
        son = r.choice(["teklif etti", "hesapladı", "öngörüyor", "belirledi", "yazdı"])
        return f"{oz} {s} {son}", f"{oz} {y} {son}", False

    def _f1o3(r):
        s, y = _orta_ar(r, ["kişi", "paket", "kutu", "adet", "dosya", "soru"])
        yer = r.choice(YERLER)
        son = r.choice(["toplanmış", "hazırlanmış", "listelenmiş", "sıralanmış", "dağıtıldı"])
        return f"{yer} {s} {son}", f"{yer} {y} {son}", False

    def _f1o4(r):
        s, y = _orta_ar(r, ["TL", "km", "m", "cm", "g"])
        gr = r.choice(GIRISLER)
        son = r.choice(["civarında kalıyor", "arasında değişiyor", "düzeyinde seyrediyor", "bandında görünüyor"])
        return f"{gr} {s} {son}", f"{gr} {y} {son}", False

    def _f1o5(r):
        a, b = r.choice(_F1_ORTA_CIFTLER)
        s, y = _aralik_yaz(a, b)
        bas = r.choice(["her gün", "haftada", "ayda", "oturumda", "vardiyada", "seferde", "dönemde"])
        ad = r.choice(["sayfa", "satır", "örnek", "kayıt", "başvuru", "ürün", "parça"])
        fiil = r.choice(["kontrol ediliyor", "işleniyor", "tamamlanıyor", "gönderiliyor"])
        return f"{bas} {s} {ad} {fiil}", f"{bas} {y} {ad} {fiil}", False

    def _f1o6(r):
        s, y = _orta_ar(r, ["TL", "kg", "m2", "km"])
        oz = r.choice(["yeni seri", "seçilen paket", "mevcut alan", "eski cihaz", "standart model", "özel sürüm"])
        son = r.choice(["tutuyor", "geliyor", "buluyor", "ediyor"])
        return f"{oz} ortalama {s} {son}", f"{oz} ortalama {y} {son}", False

    def _f1o7(r):
        s, y = _orta_ar(r, ["dakika", "TL", "kişi", "km"])
        bas = r.choice(["toplamda", "kabaca", "yaklaşık", "aşağı yukarı", "tahminen"])
        sor = r.choice(["civarında mı olur", "kadar mı tutar", "civarında mı gelir", "kadar mı sürer"])
        return f"{bas} {s} {sor}", f"{bas} {y} {sor}", True

    def _f1o8(r):
        a, b = r.choice(_F1_ORTA_CIFTLER)
        s, y = _aralik_yaz(a, b)
        bas = r.choice(["sınavda", "ankette", "testte", "raporda", "tabloda", "listede", "ölçümde"])
        son = r.choice(["puan aralığı hedeflendi", "seviyesinde skor çıktı", "civarı sonuç geldi", "puan ortalaması oluştu"])
        return f"{bas} {s} {son}", f"{bas} {y} {son}", False

    for fn in (_f1o1, _f1o2, _f1o3, _f1o4, _f1o5, _f1o6, _f1o7, _f1o8):
        ekle("f1_orta", "aralik", fn)

    # --- F1c: 4–6 haneli binlik noktalı aralıklar (6 şablon) ---
    def _binlik_ar(r, birs):
        a, b = r.choice(_F1_BINLIK_CIFTLER)
        return _aralik_birimli(r, a, b, r.choice(birs))

    def _f1b1(r):
        s, y = _binlik_ar(r, ["TL"])
        oz = r.choice(["aylık kira", "tamir masrafı", "bilet ücreti", "servis bedeli", "paket fiyatı", "aidat tutarı", "günlük bütçe", "onarım maliyeti"])
        son = r.choice(["civarında", "arasında değişiyor", "tutuyor", "bandında"])
        return f"{oz} {s} {son}", f"{oz} {y} {son}", False

    def _f1b2(r):
        s, y = _binlik_ar(r, ["kişi", "adet", "kutu", "paket", "ürün"])
        yer = r.choice(["fuara", "konsere", "etkinliğe", "depoya", "stadyuma", "toplantıya", "sergiye"])
        fiil = r.choice(["katıldı", "geldi", "ulaştı", "teslim edildi", "giriş yaptı"])
        return f"{yer} {s} {fiil}", f"{yer} {y} {fiil}", False

    def _f1b3(r):
        s, y = _binlik_ar(r, ["TL", "m2", "kg", "km"])
        gr = r.choice(GIRISLER)
        son = r.choice(["gerekli görünüyor", "ayrılmış durumda", "planlandı", "hesaplandı"])
        return f"{gr} {s} {son}", f"{gr} {y} {son}", False

    def _f1b4(r):
        a, b = r.choice(_F1_BINLIK_CIFTLER)
        ek = r.choice(["yonelme", "ayrilma", "lik"])
        s, y = _aralik_birimli(r, a, b, "TL", ek=ek)
        oz = r.choice(OZNELER)
        if ek == "lik":
            ad = r.choice(["bütçe", "fatura", "harcama", "teklif", "ödeme", "sipariş"])
            return f"{oz} {s} {ad} hazırladı", f"{oz} {y} {ad} hazırladı", False
        if ek == "yonelme":
            return f"{oz} maliyeti {s} indirdi", f"{oz} maliyeti {y} indirdi", False
        return f"{oz} fiyatların {s} başladığını söyledi", f"{oz} fiyatların {y} başladığını söyledi", False

    def _f1b5(r):
        s, y = _binlik_ar(r, ["TL", "kişi", "m2"])
        z = r.choice(ZAMANLAR)
        son = r.choice(["hedefliyoruz", "bekliyoruz", "tahmin ediyoruz", "öngörüyoruz"])
        return f"{z} {s} {son}", f"{z} {y} {son}", False

    def _f1b6(r):
        a, b = r.choice(_F1_BINLIK_CIFTLER)
        bas = r.choice(["yeni dönemde", "ilk etapta", "ikinci aşamada", "yıllık planda", "projede", "son çeyrekte"])
        ad = r.choice(["metrekare", "kişi", "başvuru", "kayıt", "abone", "işlem"])
        if ad == "metrekare":
            s, y = _aralik_birimli(r, a, b, "m2")
            return f"{bas} {s} alan kullanılacak", f"{bas} {y} alan kullanılacak", False
        s, y = _aralik_yaz(a, b)
        return f"{bas} {s} {ad} öngörülüyor", f"{bas} {y} {ad} öngörülüyor", False

    for fn in (_f1b1, _f1b2, _f1b3, _f1b4, _f1b5, _f1b6):
        ekle("f1_binlik", "aralik", fn)

    # --- F1d: Ekli aralıklar (6 şablon) ---
    def _f1e1(r):
        a, b = r.choice(_F1_EKLI_CIFTLER)
        s, y = _aralik_birimli(r, a, b, None, ek="ayrilma")
        bas = r.choice(["sayı", "oran", "fiyat", "miktar", "toplam", "yaş", "puan", "kayıt"])
        son = r.choice(["başlıyor", "fazla çıktı", "az değil", "aşağı düşmedi", "yukarıda"])
        return f"{bas} {s} {son}", f"{bas} {y} {son}", False

    def _f1e2(r):
        a, b = r.choice(_F1_EKLI_CIFTLER)
        s, y = _aralik_birimli(r, a, b, None, ek="yonelme")
        z = r.choice(ZAMANLAR)
        son = r.choice(["kadar çıktı", "çıktı", "yükseldi", "düştü", "yaklaştı", "ulaştı"])
        return f"{z} değer {s} {son}", f"{z} değer {y} {son}", False

    def _f1e3(r):
        a, b = r.choice(_F1_EKLI_CIFTLER)
        s, y = _aralik_birimli(r, a, b, None, ek="belirtme")
        oz = r.choice(OZNELER)
        son = r.choice(["bulur dedi", "geçer diye uyardı", "aşmaz dedi", "gördü", "aştı dedi"])
        return f"{oz} toplamın {s} {son}", f"{oz} toplamın {y} {son}", False

    def _f1e4(r):
        a, b = r.choice(_F1_EKLI_CIFTLER)
        s, y = _aralik_birimli(r, a, b, None, ek="bulunma")
        gr = r.choice(GIRISLER)
        son = r.choice(["sabitlendi", "kaldı", "durdu", "dengelendi"])
        return f"{gr} gösterge {s} {son}", f"{gr} gösterge {y} {son}", False

    def _f1e5(r):
        a, b = r.choice(_F1_EKLI_CIFTLER)
        s, y = _aralik_birimli(r, a, b, None, ek="iyelik3")
        yer = r.choice(YERLER)
        son = r.choice(["hemen ayrıldı", "seçildi", "kabul edildi", "onaylandı"])
        return f"{yer} gelenlerin {s} {son}", f"{yer} gelenlerin {y} {son}", False

    def _f1e6(r):
        a, b = r.choice(_F1_EKLI_CIFTLER)
        s, y = _aralik_birimli(r, a, b, None, ek="ilgi")
        bas = r.choice(["sonuç", "talep", "kayıt", "katılım", "üretim", "başvuru"])
        son = r.choice(["üzerinde gerçekleşti", "altında kaldı", "etrafında toplandı"])
        return f"{bas} {s} {son}", f"{bas} {y} {son}", False

    for fn in (_f1e1, _f1e2, _f1e3, _f1e4, _f1e5, _f1e6):
        ekle("f1_ekli", "aralik", fn)

    # --- F1e: Buçuklu aralıklar (6 şablon) ---
    def _f1u1(r):
        tam = r.choice([1, 2, 3, 4, 5])
        bir = r.choice(["saat", "gün", "hafta", "ay", "yıl"])
        s, y = _bucuk_aralik(r, tam, bir)
        bas = r.choice(["yolculuk", "eğitim", "tedavi", "montaj", "bakım", "toplantı", "çalışma", "proje", "sınav"])
        son = r.choice(["sürdü", "sürecek", "devam etti", "kadar aldı"])
        return f"{bas} {s} {son}", f"{bas} {y} {son}", False

    def _f1u2(r):
        tam = r.choice([1, 2, 3, 4, 5])
        bir = r.choice(["kg", "L", "m", "km"])
        s, y = _bucuk_aralik(r, tam, bir)
        oz = r.choice(OZNELER)
        urun = {"kg": r.choice(["un", "elma", "domates", "peynir", "patates", "şeker"]),
                "L": r.choice(["süt", "su", "yağ", "meyve suyu"]),
                "m": r.choice(["kumaş", "kablo", "ip", "hortum"]),
                "km": r.choice(["yol", "parkur", "mesafe"])}[bir]
        fiil = r.choice(["aldı", "kullandı", "ölçtü", "getirdi", "hazırladı"])
        return f"{oz} {s} {urun} {fiil}", f"{oz} {y} {urun} {fiil}", False

    def _f1u3(r):
        tam = r.choice([1, 2, 3, 4])
        ek = r.choice(["bulunma", "ayrilma", "lik"])
        s, y = _bucuk_aralik(r, tam, "saat", ek=ek)
        z = r.choice(ZAMANLAR)
        if ek == "lik":
            ad = r.choice(["yol", "film", "ders", "sunum", "program", "mola"])
            return f"{z} {s} {ad} planladık", f"{z} {y} {ad} planladık", False
        if ek == "bulunma":
            return f"{z} iş {s} bitti", f"{z} iş {y} bitti", False
        return f"{z} toplantı {s} fazla sürdü", f"{z} toplantı {y} fazla sürdü", False

    def _f1u4(r):
        tam = r.choice([1, 2, 3, 4, 5])
        ek = r.choice(["lik", "ayrilma"])
        bir = r.choice(["kg", "L", "m"])
        s, y = _bucuk_aralik(r, tam, bir, ek=ek)
        yer = r.choice(YERLER)
        if ek == "lik":
            kap = {"kg": "paket", "L": "bidon", "m": "rulo"}[bir]
            return f"{yer} {s} {kap} bulduk", f"{yer} {y} {kap} bulduk", False
        return f"{yer} tüketim {s} az değil", f"{yer} tüketim {y} az değil", False

    def _f1u5(r):
        tam = r.choice([1, 2, 3, 4])
        bir = r.choice(["saat", "gün", "ay", "kg", "L"])
        s, y = _bucuk_aralik(r, tam, bir)
        bas = r.choice(["sizce", "projede", "hazırlıkta", "normalde", "sence"])
        sor = r.choice(["yeterli olur mu", "uzun mu sürer", "uygun mudur"]) if bir in ("saat", "gün", "ay") else r.choice(["yeterli olur mu", "fazla mı gelir", "uygun mudur"])
        return f"{bas} {s} {sor}", f"{bas} {y} {sor}", True

    def _f1u6(r):
        tam = r.choice([1, 2, 3, 4])
        bir = r.choice(["saat", "ay", "kg", "km", "L"])
        s, y = _bucuk_aralik(r, tam, bir)
        gr = r.choice(GIRISLER)
        son = r.choice(["gerektiği belirtildi", "süreceği bildirildi", "yeteceği yazıldı", "ayrıldı"])
        return f"{gr} {s} {son}", f"{gr} {y} {son}", False

    for fn in (_f1u1, _f1u2, _f1u3, _f1u4, _f1u5, _f1u6):
        ekle("f1_bucuk", "aralik", fn)

    # --- F1 negatif: Asla aralık olmayan kalıplar (20 şablon — yüksek kombinasyonlu!) ---
    def _neg(g: str, soru: bool = False) -> tuple[str, str, bool]:
        return g, g, soru

    def _f1n1(r):
        oz = r.choice(OZNELER)
        z = r.choice(ZAMANLAR)
        ad = r.choice(["bir iş", "bir sunum", "bir plan", "bir akşam", "bir yemek", "bir program", "bir organizasyon", "bir performans"])
        fiil = r.choice(["çıkardı", "hazırladı", "sergiledi", "yaptı", "planladı"])
        return _neg(f"{oz} {z} dört dörtlük {ad} {fiil}")

    def _f1n2(r):
        hal = r.choice(["dört bir yanında", "dört bir yandan", "dört bir yanını", "dört bir yana", "dört bir yanımız"])
        z = r.choice(ZAMANLAR)
        if hal == "dört bir yanında":
            yer = r.choice(["şehrin", "bahçenin", "meydanın", "köyün", "parkın", "evin", "okulun", "sahilin"])
            nes = r.choice(["çiçekler açmıştı", "fenerler yanıyordu", "ağaçlar sıralanmıştı", "kalabalık vardı", "şenlik sürüyordu"])
            return _neg(f"{z} {yer} dört bir yanında {nes}")
        if hal == "dört bir yandan":
            kim = r.choice(["misafirler", "ziyaretçiler", "komşular", "gönüllüler", "öğrenciler", "destekçiler"])
            return _neg(f"{z} dört bir yandan {kim} gelmeye başladı")
        if hal == "dört bir yanını":
            yer = r.choice(["bahçenin", "avlunun", "parkın", "odanın", "terasın"])
            etk = r.choice(["yapraklarla kapladı", "özenle temizledi", "ışıklarla süsledi", "tek tek kontrol etti"])
            return _neg(f"{r.choice(OZNELER)} {yer} dört bir yanını {etk}")
        if hal == "dört bir yana":
            oz = r.choice(["haber", "duyuru", "müjde", "davet", "koku", "müzik sesi"])
            return _neg(f"{oz} {z} dört bir yana hızla yayıldı")
        nes = r.choice(["kitaplarla", "dosyalarla", "kutularla", "çiçeklerle", "defterlerle"])
        return _neg(f"{r.choice(YERLER)} dört bir yanımız {nes} doluydu")

    def _f1n3(r):
        oz = r.choice(OZNELER)
        kal = r.choice(["beş para etmez", "beş para etmeyen", "beş parasız"])
        if kal == "beş para etmez":
            nes = r.choice(["eski cihaz", "kırık masa", "bozuk parça", "çürük tahta", "uydurma bahane", "yarım plan", "hatalı kablo"])
            return _neg(f"{oz} {r.choice(ZAMANLAR)} o {nes} beş para etmez dedi")
        if kal == "beş para etmeyen":
            nes = r.choice(["malzemelerle", "bahanelerle", "eşyalarla", "parçalarla", "sözlerle", "aletlerle"])
            return _neg(f"{r.choice(YERLER)} beş para etmeyen {nes} vakit kaybettik")
        oz2 = r.choice(["dedem", "amcam", "ustamız", "komşumuz", "esnaf", "yazar"])
        yer2 = r.choice(["kendi dükkanını", "atölyesini", "işletmesini", "hayatını"])
        return _neg(f"{oz2} gençliğinde beş parasız yola çıkıp {yer2} kurmuş")

    def _f1n4(r):
        oz = r.choice(OZNELER)
        kal = r.choice(["on para etmez", "on para kıymeti", "on paralık"])
        if kal == "on para etmez":
            nes = r.choice(["boş sözler", "o bahaneler", "tutulmayan vaatler", "kaba tavırlar", "eski parçalar"])
            return _neg(f"{oz} gözümde {nes} on para etmez dedi")
        if kal == "on para kıymeti":
            nes = r.choice(["boş vaatlerin", "asılsız iddiaların", "eski kağıtların", "kırık parçaların", "yalan sözlerin"])
            return _neg(f"{oz} için {nes} on para kıymeti kalmadı")
        z = r.choice(ZAMANLAR)
        ad = r.choice(["bir mesele", "bir tartışma", "bir bahane", "bir hata", "bir yanlış anlaşılma"])
        return _neg(f"{z} on paralık {ad} yüzünden herkes gerildi")

    def _f1n5(r):
        z = r.choice(ZAMANLAR)
        oz = r.choice(OZNELER)
        if r.random() < 0.7:
            ad = r.choice(["altın", "ekmek", "simit", "karpuz", "börek", "pasta"])
            fiil = r.choice(["aldı", "getirdi", "hazırladı", "ayırdı", "ikram etti"])
            return _neg(f"{z} {oz} iki çeyrek {ad} {fiil}")
        ad = r.choice(["saat", "dönem"])
        fiil = r.choice(["sürdü", "geçti", "kaldı", "bekledik"])
        return _neg(f"{z} {r.choice(YERLER)} iki çeyrek {ad} {fiil}")

    def _f1n6(r):
        z = r.choice(ZAMANLAR)
        yer = r.choice(YERLER)
        ad = r.choice(["gün", "kişi", "dakika", "saat", "hafta", "ay", "adım", "satır", "kelime", "parça"])
        if ad == "kişi":
            return _neg(f"{z} {yer} sadece bir iki kişi bekliyordu")
        if ad in ("satır", "kelime"):
            return _neg(f"{r.choice(OZNELER)} deftere bir iki {ad} not bıraktı")
        if ad == "parça":
            return _neg(f"{z} {yer} bir iki parça {r.choice(['börek', 'ekmek', 'peynir', 'kek'])} aldık")
        if ad == "adım":
            return _neg(f"{r.choice(OZNELER)} {yer} bir iki adım atıp durdu")
        return _neg(f"{z} {yer} bir iki {ad} dinlenip tekrar çalıştık")

    def _f1n7(r):
        oz = r.choice(OZNELER)
        ad = r.choice(["gün", "hafta", "dakika", "saat", "ay"])
        son = r.choice(["haber vereceğini söyledi", "döneceğini bildirdi", "beklememizi istedi", "biteceğini yazdı"])
        return _neg(f"{oz} bir iki {ad} içinde {son}")

    def _f1n8(r):
        z = r.choice(ZAMANLAR)
        oz = r.choice(OZNELER)
        nes = r.choice(["boş vaatler", "sahte belgeler", "eski sözler", "kırık aletler", "çürük tahtalar"])
        son = r.choice(["on para etmez", "on para kıymeti taşımaz", "beş para etmez"])
        return _neg(f"{z} {oz} bu {nes} {son} dedi")

    def _f1n9(r):
        oz = r.choice(OZNELER)
        z = r.choice(ZAMANLAR)
        fiil = r.choice([
            "kapıyı çalıp duruyor", "telefonu kontrol ediyor", "saatine bakıyor", "aynı soruyu soruyor",
            "dışarı çıkıp geri geliyor", "pencereden bakıyor", "fikrini değiştiriyor", "sözümü kesiyor",
        ])
        return _neg(f"{oz} {z} ikide bir {fiil}")

    def _f1n10(r):
        z = r.choice(ZAMANLAR)
        oz = r.choice(OZNELER)
        if r.random() < 0.5:
            nes = r.choice(["örnekler", "sonuçlar", "kayıtlar", "ölçümler", "belgeler", "yanıtlar"])
            fiil = r.choice(["aynı çıktı", "uyuştu", "karşılaştırıldı", "örtüştü", "tutarlı geldi"])
            return _neg(f"{z} hazırlanan {nes} bire bir {fiil}")
        kim = r.choice(["öğrenciyle", "katılımcıyla", "müşteriyle", "çalışanla", "üyeyle", "danışanla"])
        fiil = r.choice(["görüşme yaptı", "ilgilendi", "çalıştı", "konuştu", "destek verdi"])
        return _neg(f"{oz} {z} her {kim} birebir {fiil}")

    def _f1n11(r):
        z = r.choice(ZAMANLAR)
        kesir = r.choice(["beşte bir", "beşte biri", "beşte ikisi", "üçte bir", "üçte biri", "üçte ikisi",
                          "dörtte üç", "dörtte üçü", "dörtte biri", "onda bir", "onda biri", "onda dokuzu"])
        nes = r.choice(["pastanın", "gelirin", "ekibin", "sınıfın", "bahçenin", "bütçenin", "ürünün", "suyun", "toprağın"])
        if kesir.endswith(("i", "ü", "u", "ı")):
            son = r.choice(["ayrıldı", "tükendi", "hazırlandı", "kaldı", "dağıtıldı", "satıldı"])
            return _neg(f"{z} {nes} {kesir} {son}")
        son = r.choice(["oranında azaldı", "kadar eksildi", "pay ayrıldı", "ölçüsünde paylaştı"])
        return _neg(f"{r.choice(GIRISLER)} toplam miktar {kesir} {son}")

    def _f1n12(r):
        z = r.choice(ZAMANLAR)
        oz = r.choice(OZNELER)
        kesir = r.choice(["üçte birini", "dörtte üçünü", "beşte birini", "onda birini", "dörtte birini", "beşte ikisini"])
        nes = r.choice(["kitabın", "yolun", "işin", "borcun", "projenin", "ödevin", "raporun", "arazinin"])
        fiil = r.choice(["tamamladı", "bitirdi", "ödedi", "okudu", "harcadı", "ayırdı"])
        return _neg(f"{oz} {z} {nes} {kesir} {fiil}")

    def _f1n13(r):
        oz = r.choice(OZNELER)
        kal = r.choice(["bin bir güçlükle", "bin bir türlü", "bin bir emekle", "bin bir zahmetle", "bin bir çabayla"])
        if kal == "bin bir türlü":
            nes = r.choice(["bahane", "sorun", "engel", "hikaye", "zorluk", "teklif"])
            return _neg(f"{r.choice(YERLER)} {oz} bin bir türlü {nes} anlattı")
        nes = r.choice(["evi", "atölyeyi", "projeyi", "bahçeyi", "kitabı", "sergiyi"])
        fiil = r.choice(["kurdu", "hazırladı", "tamamladı", "bitirdi"])
        return _neg(f"{oz} o {nes} {kal} {fiil}")

    def _f1n14(r):
        z = r.choice(ZAMANLAR)
        yer = r.choice(YERLER)
        kel = r.choice(["birden", "birdenbire"])
        olay = r.choice([
            "yağmur bastırdı", "elektrikler kesildi", "hava soğudu", "rüzgar şiddetlendi",
            "kapı açıldı", "güneş bulutların arkasına girdi", "herkes ayağa kalktı", "sessizlik çöktü",
        ])
        return _neg(f"{z} {yer} {kel} {olay}")

    def _f1n15(r):
        z = r.choice(ZAMANLAR)
        hayvan = r.choice(["atlar", "kısraklar", "süvariler", "yılkı atları", "genç taylar", "atlılar"])
        yer = r.choice(["ovada", "çayırda", "bozkırda", "tarlada", "patikada", "sahilde", "vadide"])
        fiil = r.choice(["koşuyordu", "ilerledi", "uzaklaştı", "geçti", "koştu"])
        return _neg(f"{z} {hayvan} {yer} dört nala {fiil}")

    def _f1n16(r):
        oz = r.choice(OZNELER)
        z = r.choice(ZAMANLAR)
        fiil = r.choice(["anlattı", "saydı", "açıkladı", "sıraladı", "kontrol etti", "inceledi", "yazdı", "topladı"])
        nes = r.choice(["olayları", "detayları", "isimleri", "belgeleri", "sorunları", "hataları", "maddeleri", "sebepleri"])
        return _neg(f"{oz} {z} bütün {nes} bir bir {fiil}")

    def _f1n17(r):
        oz = r.choice(OZNELER)
        z = r.choice(ZAMANLAR)
        fiil = r.choice(["anlatıp", "sayıp", "açıklayıp", "sıralayıp", "yazıp", "inceleyip"])
        son = r.choice(["masadan kalktı", "toplantıdan ayrıldı", "defteri kapattı", "odadan çıktı"])
        return _neg(f"{oz} {z} yaşadıklarını bir bir {fiil} {son}")

    def _f1n18(r):
        oz = r.choice(OZNELER)
        kal = r.choice([
            "dört dörtlük bir sistem", "on paralık bir mesele", "bir iki günlük iş",
            "ikide bir araması", "beş para etmez bir teklif", "birebir aynı plan",
        ])
        sor = r.choice(["sence doğru mu", "gerçekten öyle mi", "doğru sayılır mı", "mantıklı mı"])
        return _neg(f"{oz} için {kal} {sor}", soru=True)

    def _f1n19(r):
        z = r.choice(ZAMANLAR)
        yer = r.choice(YERLER)
        kal = r.choice(["dört dörtlük", "bire bir", "birebir"])
        nes = r.choice(["hazırlık", "plan", "ölçüm", "düzen", "hesap"])
        return _neg(f"{z} {yer} yapılan {nes} {kal} oldu")

    def _f1n20(r):
        oz = r.choice(OZNELER)
        yer = r.choice(YERLER)
        kal = r.choice(["bir iki kişiyle", "bir iki günlüğüne", "bir iki dakikalığına", "bir iki saatliğine"])
        fiil = r.choice(["görüştü", "uğradı", "bekledi", "konuştu", "çalıştı"])
        return _neg(f"{oz} {yer} {kal} {fiil}")

    def _f1n21(r):
        z = r.choice(ZAMANLAR)
        yer = r.choice(YERLER)
        kal = r.choice(["on para etmez", "on para kıymeti yok", "on paralık değeri yok"])
        nes = r.choice(["o raporun", "eski planın", "boş sözlerin", "yarım işin", "sahte belgenin"])
        if kal == "on para etmez":
            nes2 = r.choice(["o rapor", "eski plan", "yarım iş", "bozuk alet", "uydurma bahane"])
            return _neg(f"{z} {yer} {nes2} on para etmez denildi")
        return _neg(f"{z} {yer} {nes} {kal} denildi")

    def _f1n22(r):
        z = r.choice(ZAMANLAR)
        yer = r.choice(YERLER)
        nes = r.choice(["o makine", "eski telefon", "kırık sandalye", "yırtık dosya", "bozuk saat"])
        return _neg(f"{z} {yer} bulunan {nes} beş para etmez")

    def _f1n23(r):
        z = r.choice(ZAMANLAR)
        yer = r.choice(YERLER)
        nes = r.choice(["altın", "ekmek", "simit", "börek", "pasta", "karpuz"])
        return _neg(f"{z} {yer} masada iki çeyrek {nes} kalmıştı")

    def _f1n24(r):
        z = r.choice(ZAMANLAR)
        yer = r.choice(["salonda", "meydanda", "bahçede", "parkta", "sahilde", "köyde"])
        nes = r.choice(["bayraklar asılmıştı", "lambalar yanıyordu", "insanlar toplanmıştı", "çiçekler dizilmişti"])
        return _neg(f"{z} {yer} dört bir yanında {nes}")

    def _f1n25(r):
        oz = r.choice(["süvari", "binici", "genç at", "yarış atı", "beyaz kısrak"])
        yer = r.choice(["vadide", "bozkırda", "kumsalda", "ovada", "patikada"])
        return _neg(f"{r.choice(ZAMANLAR)} {oz} {yer} dört nala uzaklaştı")

    def _f1n26(r):
        z = r.choice(ZAMANLAR)
        oz = r.choice(OZNELER)
        kal = r.choice(["bin bir emekle", "bin bir zahmetle", "bin bir güçlükle", "bin bir çabayla"])
        nes = r.choice(["arşivi düzenledi", "raporu bitirdi", "sergiyi açtı", "atölyeyi kurdu"])
        return _neg(f"{z} {oz} {kal} {nes}")

    def _f1n27(r):
        z = r.choice(ZAMANLAR)
        oz = r.choice(OZNELER)
        kel = r.choice(["birden", "birdenbire"])
        fiil = r.choice(["durup geri döndü", "konuşmayı kesti", "gülümsemeye başladı", "ayağa kalktı", "kapıyı kapattı"])
        return _neg(f"{z} {oz} {kel} {fiil}")

    def _f1n28(r):
        z = r.choice(ZAMANLAR)
        oz = r.choice(OZNELER)
        if r.random() < 0.5:
            return _neg(f"{z} {oz} ikide bir {r.choice(['telefona bakıyor', 'saati soruyor', 'odadan çıkıyor', 'masayı düzeltiyor'])}")
        nes = r.choice(["gelirin", "bütçenin", "ekibin", "ürünün", "alanın"])
        kesir = r.choice(["altıda biri", "sekizde biri", "beşte ikisi", "dörtte üçü"])
        return _neg(f"{z} {oz} {nes} {kesir} ayrıldı dedi")

    for fn in (_f1n1, _f1n2, _f1n3, _f1n4, _f1n5, _f1n6, _f1n7, _f1n8, _f1n9, _f1n10,
               _f1n11, _f1n12, _f1n13, _f1n14, _f1n15, _f1n16, _f1n17, _f1n18, _f1n19, _f1n20,
               _f1n21, _f1n22, _f1n23, _f1n24, _f1n25, _f1n26, _f1n27, _f1n28):
        ekle("f1_neg", "negatif_kalip", fn)

    return out


# ======================================================================================================
# 3. F2 · BULAŞMA DİRENCİ — KARMA POZİTİF + NEGATİF / KÜÇÜK SAYI (~5.500 train)
# ======================================================================================================

def _f2_sablonlari() -> list[Sablon]:
    out: list[Sablon] = []
    idx = 0

    def ekle(havuz: str, kat: str, yap: Callable[[random.Random], tuple[str, str, bool]]) -> None:
        nonlocal idx
        idx += 1
        def _fn(r: random.Random) -> tuple[str, str]:
            g, h, soru = yap(r)
            return bicimle(r, g, h, soru=soru)
        out.append(Sablon(f"v4f-f2-{idx:03d}", havuz, kat, _fn))

    def _kucuk(r: random.Random) -> tuple[str, str]:
        return S.sayi_oku(r.choice(KUCUK_SAYILAR)), r.choice(KUCUK_ADLAR)

    # --- F2a: Bağlamsız 0–9 küçük sayı + büyük sayı/aralık/para/ölçü/yüzde/saat (22 şablon) ---
    def _f2a1(r):
        k_soz = S.sayi_oku(r.choice(KUCUK_SAYILAR))
        ad = r.choice(["çocuk", "kişi", "öğrenci", "arkadaş", "yolcu", "misafir"])
        a, b = r.choice([(3, 4), (4, 5), (5, 10), (10, 15), (15, 20), (20, 30)])
        asoz, ayaz = _aralik_birimli(r, a, b, r.choice(["adım", "m", "dakika"]))
        yer = r.choice(["ileride", "ötede", "geride", "kapıda", "köşede"])
        fiil = r.choice(["bekliyor", "duruyor", "yürüyor", "oturuyor"])
        return f"{k_soz} {ad} {asoz} {yer} {fiil}", f"{k_soz} {ad} {ayaz} {yer} {fiil}", False

    def _f2a2(r):
        k_soz = S.sayi_oku(r.choice(KUCUK_SAYILAR))
        ad = r.choice(["kişi", "arkadaş", "misafir", "çalışan", "öğrenci", "komşu"])
        n = _tutar_sec(r, "binlik")
        py, ps = O.para_tl(n)
        fiil = r.choice(["ödedi", "topladı", "harcadı", "verdi", "yatırdı"])
        return f"{k_soz} {ad} toplam {ps} {fiil}", f"{k_soz} {ad} toplam {py} {fiil}", False

    def _f2a3(r):
        z = r.choice(ZAMANLAR)
        k_soz = S.sayi_oku(r.choice(KUCUK_SAYILAR))
        ad = r.choice(["öğrenci", "çocuk", "katılımcı", "yazar", "araştırmacı"])
        n = r.choice([15, 20, 25, 30, 35, 40, 45, 50, 60, 75, 80, 120, 150])
        nes = r.choice(["sayfa", "soru", "problem", "kelime", "satır"])
        fiil = r.choice(["okudu", "çözdü", "yazdı", "tamamladı", "inceledi"])
        return f"{z} {k_soz} {ad} {S.sayi_oku(n)} {nes} {fiil}", f"{z} {k_soz} {ad} {n} {nes} {fiil}", False

    def _f2a4(r):
        k_soz = S.sayi_oku(r.choice(KUCUK_SAYILAR))
        ad = r.choice(["kedi", "köpek", "tavşan", "kuş"])
        b = r.choice(["kg", "g"])
        n = r.randint(2, 12) if b == "kg" else r.choice([200, 250, 300, 400, 500, 750, 800])
        v = V2.kur_olcu2(n, "", b, soz_idx=r.randrange(2))
        yer = r.choice(["bahçedeki", "sokaktaki", "avludaki", "kapıdaki"])
        fiil = r.choice(["bitirdi", "tüketti", "paylaştı"])
        return f"{yer} {k_soz} {ad} {v.sozlu} mamayı {fiil}", f"{yer} {k_soz} {ad} {v.yazili} mamayı {fiil}", False

    def _f2a5(r):
        k_soz = S.sayi_oku(r.choice(KUCUK_SAYILAR))
        ad = r.choice(["sandalye", "masa", "koltuk", "dolap", "tablo", "kapı", "pencere"])
        n = _tutar_sec(r, "yuzluk")
        py, ps = O.para_tl(n, ek="yonelme")
        yer = r.choice(YERLER)
        return f"{yer} {k_soz} {ad} için {ps} anlaştık", f"{yer} {k_soz} {ad} için {py} anlaştık", False

    def _f2a6(r):
        k_soz = S.sayi_oku(r.choice(KUCUK_SAYILAR))
        ad = r.choice(["oda", "daire", "ev", "bahçe"])
        m2 = r.choice([45, 55, 65, 75, 85, 90, 110, 120, 140, 160, 180])
        v = V2.kur_olcu2(m2, "", "m2")
        kira = _tutar_sec(r, "binlik")
        py, ps = O.para_tl(kira)
        return f"{k_soz} {ad} {v.sozlu} büyüklüğünde ve {ps} değerinde", f"{k_soz} {ad} {v.yazili} büyüklüğünde ve {py} değerinde", False

    def _f2a7(r):
        ps, py, _ = _poz_oge_kur(r)
        k_soz, ad = _kucuk(r)
        bas = r.choice(["raporda", "listede", "kayıtlarda", "tabloda", "belgede"])
        return f"{bas} {ps} yanında {k_soz} {ad} daha kayıtlı", f"{bas} {py} yanında {k_soz} {ad} daha kayıtlı", False

    def _f2a8(r):
        p = r.choice([10, 15, 20, 25, 30, 40, 50])
        v = V.kur_yuzde(p)
        k_soz = S.sayi_oku(r.choice(KUCUK_SAYILAR))
        ad = r.choice(["kitap", "defter", "çanta", "kalem", "tabak", "fincan", "kutu"])
        oz = r.choice(OZNELER)
        return f"{oz} {v.sozlu} indirimle {k_soz} {ad} aldı", f"{oz} {v.yazili} indirimle {k_soz} {ad} aldı", False

    def _f2a9(r):
        ss, sy = _saat_kur(r, ek="bulunma")
        k_soz = S.sayi_oku(r.choice(KUCUK_SAYILAR))
        ad = r.choice(["kişi", "arkadaş", "öğrenci", "doktor", "mühendis", "misafir"])
        yer = r.choice(YERLER)
        fiil = r.choice(["geldi", "toplanıyor", "hazır bulundu", "katıldı", "ayrıldı"])
        return f"{yer} {ss} {k_soz} {ad} {fiil}", f"{yer} {sy} {k_soz} {ad} {fiil}", False

    def _f2a10(r):
        k_soz = S.sayi_oku(r.choice(KUCUK_SAYILAR))
        ad = r.choice(["araç", "kamyon", "bisiklet", "otobüs"])
        km = r.choice([15, 25, 40, 60, 80, 120, 180, 250, 320])
        v = V2.kur_olcu2(km, "", "km")
        z = r.choice(ZAMANLAR)
        return f"{z} {k_soz} {ad} {v.sozlu} yol gidip merkeze ulaştı", f"{z} {k_soz} {ad} {v.yazili} yol gidip merkeze ulaştı", False

    def _f2a11(r):
        n = r.choice([12, 18, 24, 30, 36, 48, 60, 80, 100, 120])
        k_soz = S.sayi_oku(r.choice(KUCUK_SAYILAR))
        ad = r.choice(["kutu", "dosya", "kitap", "sandalye", "masa", "tablo"])
        yer = r.choice(["depodaki", "raftaki", "salondaki", "şubedeki"])
        return f"{yer} {S.sayi_oku(n)} üründen sadece {k_soz} {ad} sağlam kaldı", f"{yer} {n} üründen sadece {k_soz} {ad} sağlam kaldı", False

    def _f2a12(r):
        k_soz = S.sayi_oku(r.choice(KUCUK_SAYILAR))
        ad = r.choice(["ağaç", "fidan", "saksı", "direk"])
        m = r.choice([5, 8, 10, 12, 15, 20, 25, 30])
        v = V2.kur_olcu2(m, "", "m")
        yer = r.choice(["yol kenarında", "bahçe duvarında", "park girişinde", "sokağın başında"])
        return f"{yer} {k_soz} {ad} ve {v.sozlu} çit var", f"{yer} {k_soz} {ad} ve {v.yazili} çit var", False

    def _f2a13(r):
        k_soz = S.sayi_oku(r.choice(KUCUK_SAYILAR))
        ad = r.choice(["takım", "ekip", "grup"])
        p = r.choice([12, 16, 18, 20, 24, 32, 40, 48])
        yer = r.choice(["turnuvada", "ligde", "etkinlikte", "yarışmada"])
        return f"{yer} {k_soz} {ad} toplam {S.sayi_oku(p)} maç oynadı", f"{yer} {k_soz} {ad} toplam {p} maç oynadı", False

    def _f2a14(r):
        k_soz = S.sayi_oku(r.choice(KUCUK_SAYILAR))
        ad = r.choice(["soru", "madde", "konu", "örnek"])
        dk = r.choice([15, 20, 25, 30, 40, 45, 50, 60])
        etk = r.choice(["sınavda", "testte", "denemede", "derste"])
        return f"{etk} {k_soz} {ad} için {S.sayi_oku(dk)} dakika süre verildi", f"{etk} {k_soz} {ad} için {dk} dakika süre verildi", False

    def _f2a15(r):
        n = _tutar_sec(r, "orta")
        py, ps = O.para_tl(n, ek="lik")
        k_soz = S.sayi_oku(r.choice(KUCUK_SAYILAR))
        ad = r.choice(["tabak", "bardak", "fincan", "kitap", "defter", "çanta"])
        bas = r.choice(["listede", "faturada", "siparişte", "pakette"])
        return f"{bas} {ps} ürünün yanında {k_soz} {ad} görünüyor", f"{bas} {py} ürünün yanında {k_soz} {ad} görünüyor", False

    def _f2a16(r):
        k_soz = S.sayi_oku(r.choice(KUCUK_SAYILAR))
        ad = r.choice(["dosya", "klasör", "belge", "mektup"])
        gb = r.choice([4, 8, 16, 32, 64, 128, 256])
        v = V2.kur_olcu2(gb, "", "GB")
        yer = r.choice(["masada", "çekmecede", "çantada", "dolapta"])
        return f"{yer} {k_soz} {ad} ve {v.sozlu} bellek duruyor", f"{yer} {k_soz} {ad} ve {v.yazili} bellek duruyor", False

    def _f2a17(r):
        a, b = r.choice([(10, 15), (15, 20), (20, 25), (30, 40), (50, 60)])
        asoz, ayaz = _aralik_birimli(r, a, b, "TL")
        k_soz = S.sayi_oku(r.choice(KUCUK_SAYILAR))
        ad = r.choice(["kişi", "çocuk", "öğrenci", "misafir"])
        return f"kişi başı {asoz} ödeyerek {k_soz} {ad} içeri girdi", f"kişi başı {ayaz} ödeyerek {k_soz} {ad} içeri girdi", False

    def _f2a18(r):
        k_soz = S.sayi_oku(r.choice(KUCUK_SAYILAR))
        ad = r.choice(["pencere", "kapı", "balkon", "oda"])
        cm = r.choice([80, 90, 110, 120, 140, 160, 180, 200, 220])
        v = V2.kur_olcu2(cm, "", "cm")
        kat = r.choice(["alt katta", "üst katta", "yeni binada", "salonda"])
        return f"{kat} {k_soz} {ad} var ve her biri {v.sozlu} genişliğinde", f"{kat} {k_soz} {ad} var ve her biri {v.yazili} genişliğinde", False

    def _f2a19(r):
        k_soz = S.sayi_oku(r.choice(KUCUK_SAYILAR))
        ad = r.choice(["çalışan", "doktor", "öğretmen", "mühendis"])
        saat = r.choice([10, 12, 14, 16, 18, 20, 24, 30, 40])
        yer = r.choice(["serviste", "klinikte", "şubede", "merkezde"])
        return f"{yer} {k_soz} {ad} haftada {S.sayi_oku(saat)} saat nöbet tutuyor", f"{yer} {k_soz} {ad} haftada {saat} saat nöbet tutuyor", False

    def _f2a20(r):
        k_soz = S.sayi_oku(r.choice(KUCUK_SAYILAR))
        ad = r.choice(["ev", "daire", "dükkan", "ofis"])
        kw = r.choice([5, 10, 15, 20, 25, 30, 50])
        v = V2.kur_olcu2(kw, "", "kW")
        yer = r.choice(["sokaktaki", "sitedeki", "binadaki", "bloktaki"])
        return f"{yer} {k_soz} {ad} toplam {v.sozlu} enerji çekiyor", f"{yer} {k_soz} {ad} toplam {v.yazili} enerji çekiyor", False

    def _f2a21(r):
        k_soz = S.sayi_oku(r.choice(KUCUK_SAYILAR))
        ad = r.choice(["kitap", "tablo", "sandalye", "kutu", "kalem"])
        n = _tutar_sec(r, "yuzluk")
        py, ps = O.para_tl(n)
        return f"elimizdeki {k_soz} {ad} gerçekten {ps} ediyor mu", f"elimizdeki {k_soz} {ad} gerçekten {py} ediyor mu", True

    def _f2a22(r):
        k_soz1 = S.sayi_oku(r.choice(KUCUK_SAYILAR))
        ad1 = r.choice(["masa", "sandalye", "koltuk", "tabure"])
        n = r.choice([12, 15, 18, 20, 25, 30, 40])
        ad2 = r.choice(["kişi", "misafir", "katılımcı"])
        yer = r.choice(["bahçeye", "salona", "terasa", "avluya"])
        return f"{yer} {k_soz1} {ad1} koyduk ama {S.sayi_oku(n)} {ad2} geldi", f"{yer} {k_soz1} {ad1} koyduk ama {n} {ad2} geldi", False

    for fn in (_f2a1, _f2a2, _f2a3, _f2a4, _f2a5, _f2a6, _f2a7, _f2a8, _f2a9, _f2a10, _f2a11,
               _f2a12, _f2a13, _f2a14, _f2a15, _f2a16, _f2a17, _f2a18, _f2a19, _f2a20, _f2a21, _f2a22):
        ekle("f2_kucuk", "karisik", fn)

    # --- F2b: Sayısal pozitif + eş-yazımlı fiil / ad / zamir (22 şablon) ---
    def _f2b1(r):
        g = r.choice([150, 200, 250, 300, 400, 500, 600, 700, 750, 800, 900])
        v = V2.kur_olcu2(g, "", "g")
        oz = r.choice(OZNELER)
        return f"{oz} tek başına {v.sozlu} yedi", f"{oz} tek başına {v.yazili} yedi", False

    def _f2b2(r):
        g = r.choice([100, 150, 200, 250, 300, 400, 500, 700, 750])
        v = V2.kur_olcu2(g, "", "g")
        yiyecek = r.choice(["peynir", "ceviz", "fındık", "yoğurt", "bal", "zeytin", "köfte", "ekmek", "meyve"])
        z = r.choice(ZAMANLAR)
        return f"{z} {v.sozlu} {yiyecek} yedi", f"{z} {v.yazili} {yiyecek} yedi", False

    def _f2b3(r):
        n = _tutar_sec(r, "yuzluk")
        py, ps = O.para_tl(n)
        yiyecek = r.choice(["yemek", "döner", "kebap", "tatlı", "kahvaltı", "balık"])
        oz = r.choice(OZNELER)
        return f"{oz} {ps} ödeyip {yiyecek} yedi", f"{oz} {py} ödeyip {yiyecek} yedi", False

    def _f2b4(r):
        ss, sy = _saat_kur(r, ek="bulunma")
        oz = r.choice(OZNELER)
        yiyecek = r.choice(["akşam yemeğini", "çorbasını", "sandviçini", "elmasını", "tostunu", "tatlısını"])
        return f"{oz} {ss} {yiyecek} yedi", f"{oz} {sy} {yiyecek} yedi", False

    def _f2b5(r):
        z = r.choice(ZAMANLAR)
        sira = r.choice([2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 15])
        arac = r.choice(["otobüse", "tramvaya", "metroya", "dolmuşa", "trene"])
        fiil = r.choice(["indim", "indi", "indik"])
        return f"{z} {arac} binip {S.sira_oku(sira)} durakta {fiil}", f"{z} {arac} binip {sira}. durakta {fiil}", False

    def _f2b6(r):
        z = r.choice(ZAMANLAR)
        km = r.choice([15, 25, 40, 60, 85, 120, 150, 220, 350, 450])
        v = V2.kur_olcu2(km, "", "km")
        arac = r.choice(["trene", "otobüse", "arabaya", "feribota", "bisiklete"])
        return f"{z} {arac} binip {v.sozlu} gittik", f"{z} {arac} binip {v.yazili} gittik", False

    def _f2b7(r):
        oz = r.choice(OZNELER)
        n = _tutar_sec(r, "yuzluk")
        py, ps = O.para_tl(n)
        arac = r.choice(["taksiye", "vapura", "otobüse", "dolmuşa"])
        return f"{oz} {arac} binip {ps} ödedi", f"{oz} {arac} binip {py} ödedi", False

    def _f2b8(r):
        dk = r.choice([10, 12, 15, 20, 25, 30, 40, 45, 50])
        arac = r.choice(["otobüse", "taksiye", "trene", "arabaya", "tramvaya"])
        son = r.choice(["in", "bekle", "ara", "haber ver"])
        return f"hemen {arac} bin ve {S.sayi_oku(dk)} dakika sonra {son}", f"hemen {arac} bin ve {dk} dakika sonra {son}", False

    def _f2b9(r):
        z = r.choice(ZAMANLAR)
        m = r.choice([50, 100, 150, 200, 300, 400, 500, 750, 1000, 1500])
        v = V2.kur_olcu2(m, "", "m")
        yer = r.choice(["havuzda", "denizde", "koyda", "gölde", "parkurda"])
        fiil = r.choice(["yüzdü", "yüzdük", "yüzüyor", "yüzmüş"])
        return f"{z} {yer} {v.sozlu} {fiil}", f"{z} {yer} {v.yazili} {fiil}", False

    def _f2b10(r):
        oz = r.choice(OZNELER)
        p = r.choice([10, 15, 20, 25, 30, 40, 50])
        v = V.kur_yuzde(p)
        sebep = r.choice(["indirim", "zam", "fark", "kesinti", "artış"])
        son = r.choice(["kararını değiştirdi", "vazgeçti", "tekrar düşündü", "başka yer aradı"])
        return f"{oz} {v.sozlu} {sebep} yüzünden {son}", f"{oz} {v.yazili} {sebep} yüzünden {son}", False

    def _f2b11(r):
        oz = r.choice(OZNELER)
        n = _tutar_sec(r, "binlik")
        py, ps = O.para_tl(n)
        fiil = r.choice(["harcadı", "ödedi", "zarar etti", "borçlandı"])
        return f"{oz} o yüzden fazladan {ps} {fiil}", f"{oz} o yüzden fazladan {py} {fiil}", False

    def _f2b12(r):
        z = r.choice(ZAMANLAR)
        dk = r.choice([15, 20, 25, 30, 40, 45, 50, 60])
        fiil = r.choice(["konuştular", "görüştük", "tartıştılar", "toplantı yaptık"])
        return f"{z} yüz yüze gelip {S.sayi_oku(dk)} dakika {fiil}", f"{z} yüz yüze gelip {dk} dakika {fiil}", False

    def _f2b13(r):
        n = _tutar_sec(r, "orta")
        py, ps = O.para_tl(n)
        fiil = r.choice(["verdim", "gönderdim", "aktardım", "borç verdim", "ödedim"])
        z = r.choice(ZAMANLAR)
        return f"{z} ona {ps} {fiil}", f"{z} ona {py} {fiil}", False

    def _f2b14(r):
        z = r.choice(ZAMANLAR)
        ss, sy = _saat_kur(r, ek="bulunma")
        fiil = r.choice(["aradım", "gördüm", "karşıladım", "bekledim", "uyardım"])
        return f"{z} onu {ss} {fiil}", f"{z} onu {sy} {fiil}", False

    def _f2b15(r):
        z = r.choice(ZAMANLAR)
        b = r.choice(["kg", "g", "L", "m"])
        n = r.choice([2, 3, 5, 8, 10, 12]) if b != "g" else r.choice([200, 250, 300, 500, 750])
        v = V2.kur_olcu2(n, "", b, soz_idx=r.randrange(2))
        urun = {"kg": "elma", "g": "kahve", "L": "zeytinyağı", "m": "kablo"}[b]
        return f"{z} ondan {v.sozlu} {urun} aldım", f"{z} ondan {v.yazili} {urun} aldım", False

    def _f2b16(r):
        z = r.choice(ZAMANLAR)
        n = _tutar_sec(r, "binlik")
        py, ps = O.para_tl(n)
        tip = r.choice(["nakit", "bakiye", "limit", "birikim"])
        return f"{z} onda {ps} {tip} varmış", f"{z} onda {py} {tip} varmış", False

    def _f2b17(r):
        m2 = r.choice([75, 85, 95, 110, 120, 135, 150, 180, 220, 250])
        v = V2.kur_olcu2(m2, "", "m2")
        yer = r.choice(["evi", "ofisi", "dükkanı", "bahçesi", "deposu", "atölyesi"])
        il = r.choice(["merkezde", "sahilde", "caddede", "köyde", "mahallede"])
        return f"onun {il} {v.sozlu} genişliğinde {yer} var", f"onun {il} {v.yazili} genişliğinde {yer} var", False

    def _f2b18(r):
        z = r.choice(ZAMANLAR)
        ss, sy = _saat_kur(r, ek="bulunma")
        yer = r.choice(["havaalanına", "istasyona", "ofise", "eve", "toplantıya", "şubeye"])
        return f"{z} onlar {ss} {yer} ulaştı", f"{z} onlar {sy} {yer} ulaştı", False

    def _f2b19(r):
        n = r.choice([2, 3, 4, 5, 6, 8, 10, 12, 15])
        v = V2.kur_olcu2(n, "", "kg", soz_idx=r.randrange(2))
        yer = r.choice(["masanın altında", "tezgahın altında", "rafın altında", "dolabın altında", "merdivenin altında"])
        urun = r.choice(["elma", "patates", "soğan", "portakal", "un", "şeker"])
        return f"{yer} {v.sozlu} {urun} var", f"{yer} {v.yazili} {urun} var", False

    def _f2b20(r):
        z = r.choice(ZAMANLAR)
        dk = r.choice([15, 20, 25, 30, 35, 40, 45, 50])
        yer = r.choice(["ağacın altında", "çatının altında", "saçağın altında", "köprünün altında"])
        fiil = r.choice(["bekledik", "oturduk", "dinlendik", "sohbet ettik"])
        return f"{z} {yer} {S.sayi_oku(dk)} dakika {fiil}", f"{z} {yer} {dk} dakika {fiil}", False

    def _f2b21(r):
        z = r.choice(ZAMANLAR)
        n = _tutar_sec(r, "yuzluk")
        py, ps = O.para_tl(n)
        yer = r.choice(["kutunun altından", "halının altından", "yastığın altından", "dosyanın altından", "çekmecenin altından"])
        return f"{z} {yer} {ps} çıktı", f"{z} {yer} {py} çıktı", False

    def _f2b22(r):
        z = r.choice(ZAMANLAR)
        n = r.choice([20, 25, 30, 40, 45, 50, 60, 80, 100, 120, 150])
        kg = r.choice([30, 40, 50, 60, 75, 80, 90, 120])
        v = V2.kur_olcu2(kg, "", "kg", soz_idx=r.randrange(2))
        if r.random() < 0.45:
            return f"{z} çoban {S.sayi_oku(n)} koyunu kırktı", f"{z} çoban {n} koyunu kırktı", False
        return f"{z} çoban {S.sayi_oku(n)} koyunu kırkıp {v.sozlu} yün aldı", f"{z} çoban {n} koyunu kırkıp {v.yazili} yün aldı", False

    for fn in (_f2b1, _f2b2, _f2b3, _f2b4, _f2b5, _f2b6, _f2b7, _f2b8, _f2b9, _f2b10, _f2b11,
               _f2b12, _f2b13, _f2b14, _f2b15, _f2b16, _f2b17, _f2b18, _f2b19, _f2b20, _f2b21, _f2b22):
        ekle("f2_fiil", "karisik", fn)

    # --- F2c: Üleştirme + gerçek para / ölçü / süre (14 şablon) ---
    _ULESTIRME_BIRLESIK = [
        "yüz ellişerden", "yüz yirmişerden", "ikişer yüzden", "onar liradan",
        "yirmişer liradan", "ellişer liradan", "beşer liradan", "üçer liradan", "otuzar liradan",
    ]

    def _f2c1(r):
        z = r.choice(ZAMANLAR)
        ul = r.choice(["yüz ellişerden", "ellişerden", "yirmişerden", "onardan", "beşerden", "otuzardan", "yüzerden"])
        n = r.choice([3, 5, 8, 10, 15, 20, 30, 50, 80, 120, 250, 400, 600])
        py, ps = O.para_tl(n)
        son = r.choice(["hesaplandı", "kesildi", "ödendi", "yazıldı"])
        return f"{z} tanesi {ul} {ps} {son}", f"{z} tanesi {ul} {py} {son}", False

    def _f2c2(r):
        oz = r.choice(OZNELER)
        ul = r.choice(["onar liradan", "yirmişer liradan", "ellişer liradan", "beşer liradan", "otuzar liradan", "yüzer liradan"])
        n = r.choice([40, 60, 80, 100, 120, 150, 200, 300, 400, 500, 600, 800, 1200])
        py, ps = O.para_tl(n)
        son = r.choice(["topladı", "ödedi", "hesapladı", "çıkardı"])
        return f"{oz} {ul} toplam {ps} {son}", f"{oz} {ul} toplam {py} {son}", False

    def _f2c3(r):
        oz = r.choice(OZNELER)
        ul = r.choice(["ikişer", "üçer", "dörder", "beşer", "altışar"])
        n = r.choice([5, 6, 8, 10, 12, 15, 20, 25, 30])
        v = V2.kur_olcu2(n, "", "kg", soz_idx=r.randrange(2))
        fiil = r.choice(["tarttı", "aldı", "ayırdı", "istedi"])
        return f"{oz} {ul} kilo değil {v.sozlu} {fiil}", f"{oz} {ul} kilo değil {v.yazili} {fiil}", False

    def _f2c4(r):
        yer = r.choice(YERLER)
        ul = r.choice(["beşer", "onar", "yirmişer", "ellişer", "otuzar"])
        g = r.choice([50, 100, 150, 200, 250, 300, 400, 500, 750])
        v = V2.kur_olcu2(g, "", "g")
        fiil = r.choice(["ekledik", "koyduk", "tarttık", "kullandık"])
        return f"{yer} {ul} gram değil {v.sozlu} {fiil}", f"{yer} {ul} gram değil {v.yazili} {fiil}", False

    def _f2c5(r):
        oz = r.choice(OZNELER)
        ul = r.choice(["ikişer", "üçer", "dörder", "beşer", "onar"])
        m = r.choice([12, 15, 18, 20, 24, 30, 40, 50, 60])
        v = V2.kur_olcu2(m, "", "m")
        return f"{oz} {ul} metre kesip toplam {v.sozlu} kullandı", f"{oz} {ul} metre kesip toplam {v.yazili} kullandı", False

    def _f2c6(r):
        z = r.choice(ZAMANLAR)
        ul = r.choice(["beşer", "onar", "on beşer", "yirmişer"])
        s = r.choice([1, 2, 3, 4])
        dk = r.choice([10, 15, 20, 30, 45])
        v = V2.kur_bilesik([(s, "saat"), (dk, "dakika")])
        return f"{z} {ul} dakikalık molalarla {v.sozlu} çalıştık", f"{z} {ul} dakikalık molalarla {v.yazili} çalıştık", False

    def _f2c7(r):
        yer = r.choice(YERLER)
        ul = r.choice(["ikişer", "üçer", "beşer", "onar"])
        lt = r.choice([6, 8, 10, 12, 15, 20, 25, 30])
        v = V2.kur_olcu2(lt, "", "L")
        return f"{yer} bidonlara {ul} litre doldurup {v.sozlu} ayırdık", f"{yer} bidonlara {ul} litre doldurup {v.yazili} ayırdık", False

    def _f2c8(r):
        z = r.choice(ZAMANLAR)
        oz = r.choice(OZNELER)
        ul = r.choice(_ULESTIRME_BIRLESIK)
        n = r.choice([3, 5, 10, 25, 40, 80, 150, 300, 500, 1200])
        py, ps = O.para_tl(n)
        return f"{z} {oz} {ul} {ps} aldı", f"{z} {oz} {ul} {py} aldı", False

    def _f2c9(r):
        z = r.choice(ZAMANLAR)
        ul = r.choice(["ikişer", "üçer", "dörder", "beşer", "onar"])
        n = r.choice([20, 24, 30, 36, 40, 50, 60, 80, 100])
        ad = r.choice(["kişi", "öğrenci", "katılımcı", "sporcu"])
        return f"{z} salona {ul} {ul} girip {S.sayi_oku(n)} {ad} yerleştik", f"{z} salona {ul} {ul} girip {n} {ad} yerleştik", False

    def _f2c10(r):
        oz = r.choice(OZNELER)
        ul = r.choice(["ikişer", "üçer", "beşer", "onar", "yirmişer"])
        n = _tutar_sec(r, "yuzluk")
        py, ps = O.para_tl(n, ek="yonelme")
        return f"{oz} paketleri {ul} ayırıp {ps} sattı", f"{oz} paketleri {ul} ayırıp {py} sattı", False

    def _f2c11(r):
        oz = r.choice(OZNELER)
        ul = r.choice(["ikişer", "üçer", "dörder", "beşer"])
        cm = r.choice([20, 30, 40, 50, 60, 80, 100, 120])
        v = V2.kur_olcu2(cm, "", "cm", soz_idx=r.randrange(2))
        return f"{oz} çubukları {ul} santim kesince {v.sozlu} arttı", f"{oz} çubukları {ul} santim kesince {v.yazili} arttı", False

    def _f2c12(r):
        z = r.choice(ZAMANLAR)
        ul = r.choice(["onar", "yirmişer", "ellişer", "yüzer"])
        n = r.choice([100, 200, 300, 400, 500, 1000, 1500, 2000])
        py, ps = O.para_tl(n)
        return f"{z} herkes {ul} lira verince {ps} toplandı mı", f"{z} herkes {ul} lira verince {py} toplandı mı", True

    def _f2c13(r):
        yer = r.choice(YERLER)
        ul = r.choice(["ikişer", "üçer", "beşer", "onar"])
        n = r.choice([15, 20, 25, 30, 45, 60, 90, 120])
        ad = r.choice(["kutu", "paket", "dosya", "kitap", "parça"])
        return f"{yer} {ul} {ul} dizilen {S.sayi_oku(n)} {ad} sayıldı", f"{yer} {ul} {ul} dizilen {n} {ad} sayıldı", False

    def _f2c14(r):
        gr = r.choice(GIRISLER)
        ul = r.choice(["yüz ellişerden", "ellişerden", "yirmişerden", "onar liradan"])
        n = _tutar_sec(r, "orta")
        py, ps = O.para_tl(n)
        return f"{gr} {ul} toplam {ps} gelir elde edildi", f"{gr} {ul} toplam {py} gelir elde edildi", False

    for fn in (_f2c1, _f2c2, _f2c3, _f2c4, _f2c5, _f2c6, _f2c7, _f2c8, _f2c9, _f2c10, _f2c11, _f2c12, _f2c13, _f2c14):
        ekle("f2_ulestirme", "karisik", fn)

    return out


# ======================================================================================================
# 4. F3 · KELİME İÇİ SAYI ALT-DİZGİSİ TUZAKLARI (~4.500 train)
# ======================================================================================================

def _f3_sablonlari() -> list[Sablon]:
    out: list[Sablon] = []
    idx = 0

    def ekle(havuz: str, kat: str, yap: Callable[[random.Random], tuple[str, str, bool]]) -> None:
        nonlocal idx
        idx += 1
        def _fn(r: random.Random) -> tuple[str, str]:
            g, h, soru = yap(r)
            return bicimle(r, g, h, soru=soru)
        out.append(Sablon(f"v4f-f3-{idx:03d}", havuz, kat, _fn))

    # --- F3 Pozitif karma (26 şablon): yüksek çeşitlilikli özne/zaman/yer + tuzak + gerçek sayı ---
    def _f3p1(r):
        z = r.choice(ZAMANLAR)
        sd_s, sd_y = _saat_deyisi_kur(r)
        fiil = r.choice(["yaptık", "hazırladık", "bitirdik", "başlattık", "kurduk"])
        return f"{z} kahvaltıyı {sd_s} {fiil}", f"{z} kahvaltıyı {sd_y} {fiil}", False

    def _f3p2(r):
        oz = r.choice(OZNELER)
        g = r.choice([100, 150, 200, 250, 300, 350, 400, 500, 600])
        v = V2.kur_olcu2(g, "", "g")
        yiy = r.choice(["peynir", "zeytin", "bal", "tereyağı", "reçel", "domates", "sucuk"])
        return f"{oz} kahvaltıda {v.sozlu} {yiy} tüketti", f"{oz} kahvaltıda {v.yazili} {yiy} tüketti", False

    def _f3p3(r):
        b = r.choice(["V", "W", "kW"])
        n = r.choice([12, 24, 36, 48, 110, 220, 240, 380]) if b == "V" else r.choice([50, 100, 150, 250, 500, 750, 1000, 1500]) if b == "W" else r.choice([5, 10, 25, 50, 100, 150, 250])
        v = V2.kur_olcu2(n, "", b)
        arac = r.choice(["araç", "motor", "cihaz", "jeneratör", "sistem", "adaptör", "makine", "pompa"])
        hal = r.choice(["güçte çalışıyor", "güçte ölçülüyor", "güçte kaldı", "güçte test edildi", "güçte"])
        return f"{arac} {v.sozlu} {hal}", f"{arac} {v.yazili} {hal}", False

    def _f3p4(r):
        z = r.choice(ZAMANLAR)
        n = r.choice([40, 60, 85, 120, 150, 200, 250, 300, 450, 600, 750])
        yer = r.choice(["salonda", "salondan", "büyük salonda", "konferans salonunda", "toplantı salonunda"])
        if yer == "salondan":
            return f"{z} salondan {S.sayi_oku(n)} kişi ayrıldı", f"{z} salondan {n} kişi ayrıldı", False
        return f"{z} {yer} {S.sayi_oku(n)} kişi vardı", f"{z} {yer} {n} kişi vardı", False

    def _f3p5(r):
        n = r.choice([12, 16, 18, 24, 30, 36, 48, 54, 60])
        m2 = r.choice([120, 150, 200, 250, 300, 400, 450, 500, 650])
        v = V2.kur_olcu2(m2, "", "m2")
        sifat = r.choice(["yeni binada", "merkez binada", "eski binada", "yan binada", "binada"])
        return f"{sifat} {S.sayi_oku(n)} daire ve {v.sozlu} bahçe var", f"{sifat} {n} daire ve {v.yazili} bahçe var", False

    def _f3p6(r):
        z = r.choice(ZAMANLAR)
        b = r.choice(["mhz", "hz", "kW"])
        n = r.choice([10, 25, 50, 60, 100, 120, 250, 500, 750])
        v = V2.kur_olcu2(n, "", b)
        kel = r.choice(["türbinde", "kabinde", "türbinlerde", "kabinden"])
        return f"{z} {kel} {v.sozlu} ölçüm yapıldı", f"{z} {kel} {v.yazili} ölçüm yapıldı", False

    def _f3p7(r):
        z = r.choice(ZAMANLAR)
        oz = r.choice(OZNELER)
        dk = r.choice([15, 20, 25, 30, 35, 40, 45, 50, 60, 75])
        kel = r.choice(["telefonda", "mikrofonda"])
        fiil = r.choice(["konuştu", "bekledi", "görüştü", "anlattı"])
        return f"{z} {oz} {kel} {S.sayi_oku(dk)} dakika {fiil}", f"{z} {oz} {kel} {dk} dakika {fiil}", False

    def _f3p8(r):
        z = r.choice(ZAMANLAR)
        n = _tutar_sec(r, "binlik")
        py, ps = O.para_tl(n)
        kel = r.choice(["belediyede", "belediyeye"])
        islem = r.choice(["harç yatırdım", "ödeme yaptık", "fatura kestirdik", "vergi ödedik", "başvuru ücreti verdik"])
        return f"{z} {kel} {ps} {islem}", f"{z} {kel} {py} {islem}", False

    def _f3p9(r):
        z = r.choice(ZAMANLAR)
        kg = r.choice([500, 800, 1200, 1500, 2000, 2500, 3500, 4000, 5000, 6500])
        v = V2.kur_olcu2(kg, "", "kg", soz_idx=r.randrange(2))
        kel = r.choice(["kamyonda", "vagonda"])
        urun = r.choice(["yük", "malzeme", "koli", "kasa", "ürün"])
        return f"{z} {kel} {v.sozlu} {urun} vardı", f"{z} {kel} {v.yazili} {urun} vardı", False

    def _f3p10(r):
        oz = r.choice(OZNELER)
        n = _tutar_sec(r, "yuzluk")
        py, ps = O.para_tl(n, ek="yonelme")
        nes = r.choice(["pantolonu", "kombini", "hediyeyi", "yüzüğü", "baltayı", "şablonu"])
        fiil = r.choice(["aldı", "beğendi", "sipariş etti", "buldu", "satın aldı"])
        return f"{oz} {nes} {ps} {fiil}", f"{oz} {nes} {py} {fiil}", False

    def _f3p11(r):
        oz = r.choice(OZNELER)
        p = r.choice([10, 15, 20, 25, 30, 35, 40, 50])
        v = V.kur_yuzde(p)
        kel = r.choice(["kuponla", "yeni sezonda", "hediye kuponuyla", "özel kuponla"])
        return f"{oz} {kel} {v.sozlu} indirim kazandı", f"{oz} {kel} {v.yazili} indirim kazandı", False

    def _f3p12(r):
        z = r.choice(ZAMANLAR)
        n = r.choice([24, 32, 48, 56, 64, 72, 84, 96, 110])
        kel = r.choice(["vagonda", "salonda", "kabinde"])
        ad = r.choice(["yolcu", "kişi", "misafir", "koltuk", "seyirci"])
        return f"{z} {kel} {S.sayi_oku(n)} {ad} bulunuyordu", f"{z} {kel} {n} {ad} bulunuyordu", False

    def _f3p13(r):
        c = r.choice([16, 18, 20, 22, 24, 26, 28, 30, 32, 35, 38, 40])
        v = V2.kur_olcu2(c, "", r.choice(["C", "derece"]))
        kel = r.choice(["kabinde", "gündüz", "yüzeyde", "binada"])
        z = r.choice(["dün", "bugün", "pazartesi", "salı günü", "çarşamba", "cuma günü", "hafta sonu", "geçen hafta"]) if kel == "gündüz" else r.choice(ZAMANLAR)
        return f"{z} {kel} sıcaklık {v.sozlu} ölçüldü", f"{z} {kel} sıcaklık {v.yazili} ölçüldü", False

    def _f3p14(r):
        gr = r.choice(GIRISLER)
        mm = r.choice([5, 8, 10, 12, 15, 20, 25, 30, 40, 50])
        v = V2.kur_olcu2(mm, "", "mm")
        kel = r.choice(["yüzeyde", "betonda", "uçta"])
        nes = r.choice(["çatlak", "boşluk", "kayma", "sapma", "kalınlık"])
        return f"{gr} {kel} {v.sozlu} {nes} tespit edildi", f"{gr} {kel} {v.yazili} {nes} tespit edildi", False

    def _f3p15(r):
        oz = r.choice(OZNELER)
        n = _tutar_sec(r, "binlik")
        py, ps = O.para_tl(n, ek="lik")
        kel = r.choice(["yüzük", "telefon", "mikrofon", "pantolon", "kombin"])
        return f"{oz} hediye olarak {ps} {kel} aldı", f"{oz} hediye olarak {py} {kel} aldı", False

    def _f3p16(r):
        oz = r.choice(OZNELER)
        z = r.choice(ZAMANLAR)
        g = r.choice([150, 200, 250, 300, 400, 500, 600, 750, 1000])
        v = V2.kur_olcu2(g, "", "g")
        return f"{z} {oz} kediye {v.sozlu} mama aldı", f"{z} {oz} kediye {v.yazili} mama aldı", False

    def _f3p17(r):
        oz = r.choice(OZNELER)
        cm = r.choice([12, 18, 24, 30, 36, 42, 48, 60, 72, 84, 96])
        v = V2.kur_olcu2(cm, "", "cm", soz_idx=r.randrange(2))
        sekil = r.choice(["üçgenin", "dörtgenin", "beşgenin", "altıgenin"])
        return f"{oz} {sekil} çevresini {v.sozlu} olarak ölçtü", f"{oz} {sekil} çevresini {v.yazili} olarak ölçtü", False

    def _f3p18(r):
        yer = r.choice(YERLER)
        n = r.choice([20, 30, 40, 50, 75, 100, 150, 200, 250])
        kel = r.choice(["karton kutuda", "karton kolide", "karton pakette"])
        ad = r.choice(["balon", "limon", "kupon", "parça", "şablon"])
        return f"{yer} {kel} {S.sayi_oku(n)} {ad} var", f"{yer} {kel} {n} {ad} var", False

    def _f3p19(r):
        oz = r.choice(OZNELER)
        kg = r.choice([2, 3, 4, 5, 8, 10, 15])
        v = V2.kur_olcu2(kg, "", "kg", soz_idx=r.randrange(2))
        n = _tutar_sec(r, "kucuk")
        py, ps = O.para_tl(n)
        return f"{oz} limondan {v.sozlu} alıp {ps} ödedi", f"{oz} limondan {v.yazili} alıp {py} ödedi", False

    def _f3p20(r):
        gr = r.choice(GIRISLER)
        n = r.choice([18, 24, 30, 34, 38, 42, 46, 50, 56])
        etk = r.choice(["maç oynandı", "konser verildi", "etkinlik düzenlendi", "program yapıldı"])
        return f"{gr} yeni sezonda toplam {S.sayi_oku(n)} {etk}", f"{gr} yeni sezonda toplam {n} {etk}", False

    def _f3p21(r):
        oz = r.choice(OZNELER)
        cm = r.choice([120, 150, 200, 250, 300, 400, 450, 500])
        v = V2.kur_olcu2(cm, "", "cm", soz_idx=r.randrange(2))
        return f"{oz} beton duvarı {v.sozlu} uzunluğunda yaptı", f"{oz} beton duvarı {v.yazili} uzunluğunda yaptı", False

    def _f3p22(r):
        oz = r.choice(OZNELER)
        n = _tutar_sec(r, "binlik")
        py, ps = O.para_tl(n)
        return f"{oz} dertli görünüyordu çünkü {ps} borcu varmış", f"{oz} dertli görünüyordu çünkü {py} borcu varmış", False

    def _f3p23(r):
        gr = r.choice(GIRISLER)
        yil = r.choice([10, 12, 15, 18, 20, 24, 25])
        kel = r.choice(["o suçtan", "suçlu bulunan kişiye", "suçta adı geçen sanığa"])
        return f"{gr} {kel} {S.sayi_oku(yil)} yıl ceza verildi", f"{gr} {kel} {yil} yıl ceza verildi", False

    def _f3p24(r):
        z = r.choice(ZAMANLAR)
        oz = r.choice(OZNELER)
        n = r.choice([15, 20, 25, 30, 40, 50, 60])
        return f"{z} {oz} baltayla {S.sayi_oku(n)} odun kesip istifledi", f"{z} {oz} baltayla {n} odun kesip istifledi", False

    def _f3p25(r):
        z = r.choice(ZAMANLAR)
        ss, sy = _saat_kur(r, ek="bulunma")
        kel = r.choice(["ikizler", "üçüzler"])
        yer = r.choice(["okuldan", "kurstan", "antrenmandan", "parktan"])
        return f"{z} {kel} {ss} {yer} döndü", f"{z} {kel} {sy} {yer} döndü", False

    def _f3p26(r):
        oz = r.choice(OZNELER)
        n = r.choice([12, 15, 18, 25, 30, 40, 50, 65])
        return f"{oz} saltanat dönemiyle ilgili {S.sayi_oku(n)} belge inceledi", f"{oz} saltanat dönemiyle ilgili {n} belge inceledi", False

    for fn in (_f3p1, _f3p2, _f3p3, _f3p4, _f3p5, _f3p6, _f3p7, _f3p8, _f3p9, _f3p10, _f3p11,
               _f3p12, _f3p13, _f3p14, _f3p15, _f3p16, _f3p17, _f3p18, _f3p19, _f3p20, _f3p21,
               _f3p22, _f3p23, _f3p24, _f3p25, _f3p26):
        ekle("f3_poz", "karisik", fn)

    # --- F3 Negatif (24 şablon): yüksek kombinasyonlu, tamamen rakamsız doğal Türkçe ---
    def _n(g: str, soru: bool = False) -> tuple[str, str, bool]:
        return g, g, soru

    def _f3n1(r):
        z = r.choice(ZAMANLAR)
        oz = r.choice(OZNELER)
        yer = r.choice(["bahçede", "balkonda", "mutfakta", "terasta", "sahilde"])
        hal = r.choice(["kahvaltıyı", "kahvaltıda", "kahvaltıdan sonra"])
        if hal == "kahvaltıyı":
            return _n(f"{z} {oz} {yer} kahvaltıyı keyifle hazırladı")
        if hal == "kahvaltıda":
            yiy = r.choice(["sıcak çay", "taze ekmek", "ev reçeli", "peynir tabağı", "sıcak poğaça"])
            return _n(f"{z} {yer} kahvaltıda {yiy} ikram edildi")
        return _n(f"{oz} kahvaltıdan sonra {yer} biraz dinlendi")

    def _f3n2(r):
        z = r.choice(ZAMANLAR)
        oz = r.choice(OZNELER)
        kel = r.choice(["güçlü", "güçlükle", "güçte", "güçsüz", "gücünü"])
        if kel == "güçlü":
            olay = r.choice(["rüzgar sesi duyuldu", "bir akım ölçüldü", "bir fırtına esti", "bir alkış koptu"])
            return _n(f"{z} {r.choice(YERLER)} güçlü {olay}")
        if kel == "güçlükle":
            nes = r.choice(["ağır koliyi", "büyük masayı", "eski dolabı", "demir kapıyı", "çuvalları"])
            return _n(f"{oz} {z} {nes} güçlükle taşıdı")
        if kel == "güçte":
            cih = r.choice(["motor", "jeneratör", "türbin", "sistem", "kompresör"])
            return _n(f"{z} {cih} yüksek güçte sessiz çalıştı")
        if kel == "güçsüz":
            return _n(f"{oz} uzun yolculuktan sonra kendini biraz güçsüz hissetti")
        return _n(f"{z} rüzgar türbini bütün gücünü doğadan alıyor")

    def _f3n3(r):
        z = r.choice(ZAMANLAR)
        oz = r.choice(OZNELER)
        kel = r.choice(["uçta", "uçtan", "uçtu", "uçuş"])
        if kel == "uçta":
            nes = r.choice(["köprünün", "caddenin", "parkın", "sahilin", "pistin"])
            return _n(f"{z} {nes} öbür uçta duran tabelası yenilendi")
        if kel == "uçtan":
            nes = r.choice(["hattı", "koridoru", "bahçeyi", "salonu", "depoyu"])
            return _n(f"{oz} bir uçtan öbür uca bütün {nes} kontrol etti")
        if kel == "uçtu":
            nes = r.choice(["renkli balon", "kağıt uçak", "şapka", "yapraklar", "kuş sürüsü"])
            return _n(f"{z} rüzgar çıkınca {nes} gökyüzüne doğru uçtu")
        seb = r.choice(["sis yüzünden", "yağış nedeniyle", "rüzgar sebebiyle", "bakım için"])
        return _n(f"{z} planlanan uçuş {seb} ertelendi")

    def _f3n4(r):
        gr = r.choice(GIRISLER)
        oz = r.choice(OZNELER)
        kel = r.choice(["suçta", "suçlu", "suçsuz", "suçtan"])
        if kel == "suçta":
            return _n(f"{gr} o suçta adı geçen kimsenin bağlantısı bulunamadı")
        if kel == "suçlu":
            return _n(f"{gr} inceleme sonunda kimsenin suçlu olmadığı anlaşıldı")
        if kel == "suçsuz":
            return _n(f"{oz} mahkemede müvekkilinin suçsuz olduğunu savundu")
        return _n(f"{gr} eski bir suçtan dolayı dosya yeniden incelendi")

    def _f3n5(r):
        oz = r.choice(OZNELER)
        z = r.choice(ZAMANLAR)
        kel = r.choice(["dertli", "dertte", "dertten", "dertsiz"])
        if kel == "dertli":
            return _n(f"{oz} {z} {r.choice(YERLER)} oldukça dertli görünüyordu")
        if kel == "dertte":
            return _n(f"dostlar iyi günde de dertte de {oz} ile dayanışma gösterir")
        if kel == "dertten":
            seb = r.choice(["yeni sistem", "son düzenleme", "alınan önlem", "yapılan bakım"])
            return _n(f"{seb} sayesinde {z} o dertten kurtulduk")
        return _n(f"{oz} dertsiz başına gereksiz bir iş açtığını söyledi")

    def _f3n6(r):
        z = r.choice(ZAMANLAR)
        oz = r.choice(OZNELER)
        kel = r.choice(["kabinde", "türbinde", "kombinde", "binada", "kabinden", "binadan"])
        islem = r.choice(["ufak bir arıza giderildi", "detaylı temizlik yapıldı", "periyodik bakım sürüyor", "aydınlatma yenilendi", "kontrol tamamlandı"])
        return _n(f"{z} {oz} {kel} {islem} dedi")

    def _f3n7(r):
        z = r.choice(ZAMANLAR)
        oz = r.choice(OZNELER)
        kel = r.choice(["telefonu", "telefonda", "mikrofonu", "mikrofonda"])
        if kel == "telefonu":
            fiil = r.choice(["sessize aldı", "şarja taktı", "masaya bıraktı", "cebine koydu"])
            return _n(f"{z} {oz} toplantı öncesi telefonu {fiil}")
        if kel == "telefonda":
            hal = r.choice(["sesin kesik geliyor", "uzun uzun konuştuk", "detayları aktardı", "randevu aldı"])
            return _n(f"{z} {oz} telefonda {hal}")
        if kel == "mikrofonu":
            return _n(f"{z} {oz} salonda mikrofonu eline alıp konuşmaya başladı")
        return _n(f"{z} {r.choice(YERLER)} mikrofonda hafif bir cızırtı vardı")

    def _f3n8(r):
        z = r.choice(ZAMANLAR)
        oz = r.choice(OZNELER)
        kel = r.choice(["salonda", "salonu", "balonlar", "balonu"])
        if kel == "salonda":
            etk = r.choice(["sunumu izliyordu", "toplantı yapıyordu", "sessizce bekliyordu", "alkış tutuyordu"])
            return _n(f"{z} salonda herkes {etk}")
        if kel == "salonu":
            return _n(f"{z} {oz} etkinlik öncesi salonu özenle düzenledi")
        if kel == "balonlar":
            return _n(f"{z} çocuklar renkli balonlar görünce çok sevindi")
        renk = r.choice(["kırmızı", "mavi", "sarı", "yeşil", "beyaz"])
        return _n(f"{z} küçük çocuk elindeki {renk} balonu sıkıca tuttu")

    def _f3n9(r):
        z = r.choice(ZAMANLAR)
        oz = r.choice(OZNELER)
        kel = r.choice(["karton", "beton", "şablon", "limon"])
        if kel == "karton":
            return _n(f"{z} {oz} depodaki karton kutuları geri dönüşüme ayırdı")
        if kel == "beton":
            return _n(f"{z} gündüz dökülen beton akşama kadar iyice kurudu")
        if kel == "şablon":
            tur = r.choice(["rapor", "sunum", "afiş", "belge", "form"])
            return _n(f"{z} {oz} yeni {tur} için sade bir şablon hazırladı")
        yem = r.choice(["çorbanın", "salatanın", "balığın", "çayın"])
        return _n(f"{z} {oz} {yem} yanına taze limon dilimleri koydu")

    def _f3n10(r):
        z = r.choice(ZAMANLAR)
        oz = r.choice(OZNELER)
        kel = r.choice(["kamyonda", "vagonda", "pantolonu", "kuponu"])
        if kel == "kamyonda":
            yuk = r.choice(["meyve kasaları", "sebze çuvalları", "mobilya parçaları", "karton koliler"])
            return _n(f"{z} kamyonda taşınan {yuk} pazara indirildi")
        if kel == "vagonda":
            return _n(f"{z} vagonda pencere kenarındaki koltuklar hemen doldu")
        if kel == "pantolonu":
            renk = r.choice(["lacivert", "gri", "siyah", "bej", "kahverengi"])
            return _n(f"{z} {oz} ütülediği {renk} pantolonu dolaba astı")
        return _n(f"{z} {oz} indirim kuponu ile alışverişini tamamladı")

    def _f3n11(r):
        z = r.choice(ZAMANLAR)
        oz = r.choice(OZNELER)
        kel = r.choice(["hediye", "belediye", "kediye"])
        if kel == "hediye":
            nes = r.choice(["paketi", "kutusu", "sepeti", "çeki", "kitabı"])
            return _n(f"{z} {oz} arkadaşına güzel bir hediye {nes} hazırladı")
        if kel == "belediye":
            yer = r.choice(["yürüyüş yolunu", "çocuk parkını", "otobüs durağını", "kaldırımları"])
            return _n(f"{z} belediye ekipleri {yer} yeniledi")
        yiyecek = r.choice(["ılık süt", "taze su", "kuru mama", "biraz yoğurt"])
        return _n(f"{z} {oz} kapının önündeki küçük kediye {yiyecek} verdi")

    def _f3n12(r):
        z = r.choice(ZAMANLAR)
        oz = r.choice(OZNELER)
        kel = r.choice(["yüzük", "yüzey", "gündüz"])
        if kel == "yüzük":
            mad = r.choice(["gümüş", "altın", "eski", "ince", "taşlı"])
            yer = r.choice(["koltuğun altında", "çekmecede", "halının kenarında", "çantada"])
            return _n(f"{z} kaybolan {mad} yüzük {yer} bulundu")
        if kel == "yüzey":
            islem = r.choice(["zımparalandı", "temizlendi", "cilalandı", "kontrol edildi"])
            return _n(f"{z} boya yapmadan önce yüzey {oz} tarafından {islem}")
        dur = r.choice(["güneşliydi", "serindi", "rüzgarlıydı", "açıktı", "parçalı bulutluydu"])
        return _n(f"{z} gündüz hava {dur} ama akşam yağmur yağdı")

    def _f3n13(r):
        oz = r.choice(OZNELER)
        z = r.choice(ZAMANLAR)
        sek = r.choice(["üçgen", "dörtgen", "beşgen", "altıgen"])
        yer = r.choice(["tahtaya", "deftere", "kağıda", "ekrana", "şablona"])
        return _n(f"{z} {oz} {yer} düzgün bir {sek} çizip kenarlarını gösterdi")

    def _f3n14(r):
        z = r.choice(ZAMANLAR)
        yer = r.choice(["okul bahçesinde", "parkta", "salonda", "sahilde", "bahçede"])
        kel = r.choice(["ikizler", "üçüzler", "dörtnala"])
        if kel == "dörtnala":
            hay = r.choice(["genç atlar", "kısraklar", "taylar", "süvariler"])
            return _n(f"{z} {hay} geniş ovada dörtnala koşuyordu")
        etk = r.choice(["neşeyle oyun oynuyordu", "resim çiziyordu", "kitap okuyordu", "koşup eğleniyordu"])
        return _n(f"{z} {kel} {yer} {etk}")

    def _f3n15(r):
        z = r.choice(ZAMANLAR)
        oz = r.choice(OZNELER)
        kel = r.choice(["baltayı", "baltayla", "saltanat"])
        if kel == "saltanat":
            tur = r.choice(["belgeselde", "kitapta", "derste", "sergide", "seminerde"])
            return _n(f"{z} {tur} eski saltanat yılları detaylı anlatıldı")
        if kel == "baltayı":
            return _n(f"{z} {oz} keskin baltayı depodaki rafa yerleştirdi")
        return _n(f"{z} {oz} baltayla bahçedeki kuru dalları temizledi")

    def _f3n16(r):
        z = r.choice(ZAMANLAR)
        yer = r.choice(["mağazada", "şubede", "merkezde", "pasajda", "butikte", "reyonda", "çarşıda", "dükkanlarda"])
        urun = r.choice(["kıyafetler", "ayakkabılar", "çanta modelleri", "pantolonlar", "ürünler", "ceketler"])
        return _n(f"{z} yeni sezon {urun} {yer} vitrinlere dizildi")

    def _f3n17(r):
        oz = r.choice(OZNELER)
        yiy = r.choice(["limonlu çay", "sıcak poğaça", "taze simit", "ev yapımı reçel", "peynirli börek"])
        return _n(f"{oz} kahvaltıda {yiy} ister mi", soru=True)

    def _f3n18(r):
        z = r.choice(ZAMANLAR)
        islem = r.choice(["evrak işleri", "başvuru süreci", "randevu sistemi", "kayıt işlemleri", "harç ödemesi"])
        son = r.choice(["çok hızlı ilerledi", "sorunsuz tamamlandı", "kolayca halloldu", "erkenden bitti"])
        return _n(f"{z} belediyede {islem} {son}")

    def _f3n19(r):
        z = r.choice(ZAMANLAR)
        oz = r.choice(OZNELER)
        fiil = r.choice(["yaklaştı", "konuştu", "selam verdi", "duyuru yaptı"])
        return _n(f"{z} {oz} salonda telefonun sesini kısıp mikrofona {fiil}")

    def _f3n20(r):
        z = r.choice(ZAMANLAR)
        oz = r.choice(OZNELER)
        yer = r.choice(["depoya", "salona", "atölyeye", "şubeye", "odasına"])
        return _n(f"{z} kamyondan indirilen karton kutular {oz} ile binada {yer} taşındı")

    def _f3n21(r):
        z = r.choice(ZAMANLAR)
        oz = r.choice(OZNELER)
        fiil = r.choice(["kontrol edildi", "sulandı", "incelendi", "temizlendi"])
        return _n(f"{z} gündüz yüzeyi kuruyan beton {oz} tarafından {fiil}")

    def _f3n22(r):
        yer = r.choice(["mağazada", "şubede", "reyonda", "internet sitesinde"])
        urun = r.choice(["pantolon", "gömlek", "ayakkabı", "ceket", "kombin"])
        return _n(f"{yer} hediye kuponu {urun} alışverişinde geçerli mi", soru=True)

    def _f3n23(r):
        z = r.choice(ZAMANLAR)
        oz = r.choice(OZNELER)
        yer = r.choice(["türbin", "kabin", "bina", "vagon"])
        return _n(f"{z} {oz} {yer} kapısındaki şablonu dikkatle yeniledi")

    def _f3n24(r):
        z = r.choice(ZAMANLAR)
        oz = r.choice(OZNELER)
        nes = r.choice(["hediyeyi", "yüzüğü", "kuponu", "telefonu", "balonu"])
        return _n(f"{z} {oz} {nes} karton kutuya özenle yerleştirdi")

    for fn in (_f3n1, _f3n2, _f3n3, _f3n4, _f3n5, _f3n6, _f3n7, _f3n8, _f3n9, _f3n10, _f3n11, _f3n12,
               _f3n13, _f3n14, _f3n15, _f3n16, _f3n17, _f3n18, _f3n19, _f3n20, _f3n21, _f3n22, _f3n23, _f3n24):
        ekle("f3_neg", "negatif_dogal", fn)

    return out


# ======================================================================================================
# 5. F4 · EKSİK KALAN POZİTİFLER (~5.500 train)
# ======================================================================================================

_BIR_OLCULER = [
    ("kg", ["un", "elma", "şeker", "pirinç", "domates", "peynir", "patates", "çay"]),
    ("L", ["süt", "su", "zeytinyağı", "ayran", "meyve suyu", "benzin"]),
    ("m", ["kumaş", "kablo", "ip", "hortum", "şerit", "mesafe"]),
    ("g", ["altın", "safran", "tuz", "karabiber", "toz", "numune"]),
    ("GB", ["veri", "alan", "dosya", "kota", "hafıza", "yedek"]),
    ("MB", ["ek", "fotoğraf", "belge", "güncelleme"]),
    ("TB", ["disk", "depolama", "sunucu alanı"]),
    ("cm", ["kalınlık", "pay", "boşluk", "kenar"]),
    ("mm", ["sapma", "tolerans", "çizik", "boşluk"]),
    ("km", ["yol", "mesafe", "parkur", "hat"]),
    ("mL", ["şurup", "damla", "çözelti", "sıvı"]),
    ("m2", ["alan", "halı", "fayans", "cam"]),
    ("kW", ["güç", "tüketim", "kapasite"]),
    ("V", ["gerilim", "fark", "düşüş"]),
    ("mg", ["doz", "etken madde", "katkı"]),
]


def _f4_sablonlari() -> list[Sablon]:
    out: list[Sablon] = []
    idx = 0

    def ekle(havuz: str, kat: str, yap: Callable[[random.Random], tuple[str, str, bool]]) -> None:
        nonlocal idx
        idx += 1
        def _fn(r: random.Random) -> tuple[str, str]:
            g, h, soru = yap(r)
            return bicimle(r, g, h, soru=soru)
        out.append(Sablon(f"v4f-f4-{idx:03d}", havuz, kat, _fn))

    def _bir_birim(r, ek=None):
        b, adlar = r.choice(_BIR_OLCULER)
        v = V2.kur_olcu2(1, "", b, soz_idx=r.randrange(2), ek=ek)
        return v.sozlu, v.yazili, r.choice(adlar)

    # --- F4a pozitif: `bir` + ölçü / para / birim (10 şablon) ---
    def _f4a1(r):
        s, y, ad = _bir_birim(r)
        oz = r.choice(OZNELER)
        fiil = r.choice(["aldı", "istedi", "getirdi", "kullandı", "ölçtü", "tarttı"])
        return f"{oz} {s} {ad} {fiil}", f"{oz} {y} {ad} {fiil}", False

    def _f4a2(r):
        s, y, ad = _bir_birim(r)
        z = r.choice(ZAMANLAR)
        son = r.choice(["gerekiyor", "lazım", "yeterli olur", "ekledik", "ayırdık"])
        return f"{z} {s} {ad} {son}", f"{z} {y} {ad} {son}", False

    def _f4a3(r):
        z = r.choice(ZAMANLAR)
        s, y, _ = _bir_birim(r, ek="ayrilma")
        bas = r.choice(["ölçülen değer", "kalan miktar", "belirlenen sınır", "günlük tüketim", "toplam miktar"])
        son = r.choice(["fazla çıktı", "az kalmış", "eksik geldi", "başlıyor"])
        return f"{z} {bas} {s} {son}", f"{z} {bas} {y} {son}", False

    def _f4a4(r):
        yer = r.choice(YERLER)
        s, y, _ = _bir_birim(r, ek="lik")
        kap = r.choice(["paket", "kutu", "şişe", "rulo", "örnek", "bölüm", "poşet"])
        fiil = r.choice(["duruyor", "hazırlandı", "bulduk", "kaldı"])
        return f"{yer} {s} {kap} {fiil}", f"{yer} {y} {kap} {fiil}", False

    def _f4a5(r):
        z = r.choice(ZAMANLAR)
        oz = r.choice(OZNELER)
        ek = r.choice([None, "yonelme", "ayrilma", "belirtme", "lik"])
        py, ps = O.para_tl(1, ek=ek)
        if ek is None:
            return f"{z} kasada sadece {ps} bozukluk kaldı", f"{z} kasada sadece {py} bozukluk kaldı", False
        if ek == "yonelme":
            urun = r.choice(["su", "sakız", "poşet", "kalem", "silgi", "bilet"])
            return f"{oz} eskiden {urun} {ps} satılırdı dedi", f"{oz} eskiden {urun} {py} satılırdı dedi", False
        if ek == "ayrilma":
            return f"{z} etiket fiyatı {ps} fazla arttı", f"{z} etiket fiyatı {py} fazla arttı", False
        if ek == "belirtme":
            return f"{z} {oz} yerdeki {ps} alıp kasaya koydu", f"{z} {oz} yerdeki {py} alıp kasaya koydu", False
        return f"{z} {oz} cebinden {ps} madeni para çıkardı", f"{z} {oz} cebinden {py} madeni para çıkardı", False

    def _f4a6(r):
        z = r.choice(ZAMANLAR)
        b, adlar = r.choice(_BIR_OLCULER[:8])
        v = V2.kur_olcu2(1, "", b, soz_idx=r.randrange(2))
        ad = r.choice(adlar)
        bas = r.choice(["tarifte", "karışımda", "ölçümde", "deneyde", "hazırlıkta"])
        return f"{z} {bas} tam {v.sozlu} {ad} kullanıldı", f"{z} {bas} tam {v.yazili} {ad} kullanıldı", False

    def _f4a7(r):
        yer = r.choice(YERLER)
        b, adlar = r.choice(_BIR_OLCULER[:10])
        v = V2.kur_olcu2(1, "", b, soz_idx=r.randrange(2))
        ad = r.choice(adlar)
        return f"{yer} {v.sozlu} {ad} kaldı mı", f"{yer} {v.yazili} {ad} kaldı mı", True

    def _f4a8(r):
        z = r.choice(ZAMANLAR)
        gr = r.choice(GIRISLER)
        b = r.choice(["kg", "L", "m", "GB", "km", "kW", "V", "m2", "g", "mL"])
        v = V2.kur_olcu2(1, "", b, soz_idx=r.randrange(2), ek="yonelme")
        oz = r.choice(["tüketim", "miktar", "kayıp", "fark", "sapma", "hacim"])
        fiil = r.choice(["kadar düştü", "indi", "geriledi", "ulaştı"])
        return f"{z} {gr} {oz} {v.sozlu} {fiil}", f"{z} {gr} {oz} {v.yazili} {fiil}", False

    def _f4a9(r):
        z = r.choice(ZAMANLAR)
        py, ps = O.para_tl(1)
        b, adlar = r.choice(_BIR_OLCULER[:8])
        v = V2.kur_olcu2(1, "", b, soz_idx=r.randrange(2))
        ad = r.choice(adlar)
        return f"{z} fark sadece {ps} ve {v.sozlu} {ad} çıktı", f"{z} fark sadece {py} ve {v.yazili} {ad} çıktı", False

    def _f4a10(r):
        oz = r.choice(OZNELER)
        b, adlar = r.choice(_BIR_OLCULER)
        v = V2.kur_olcu2(1, "", b, soz_idx=r.randrange(2))
        ad = r.choice(adlar)
        return f"{oz} {v.sozlu} {ad} şimdilik işimizi görür dedi", f"{oz} {v.yazili} {ad} şimdilik işimizi görür dedi", False

    for fn in (_f4a1, _f4a2, _f4a3, _f4a4, _f4a5, _f4a6, _f4a7, _f4a8, _f4a9, _f4a10):
        ekle("f4_bir_poz", "olcu", fn)

    # --- F4a negatif: belirsiz tanımlık `bir` (6 şablon, yüksek çeşitlilik) ---
    def _f4an_wrap(fn):
        def _w(r):
            g, soru = fn(r)
            return g, g, soru
        return _w

    ekle("f4_bir_neg", "negatif_kalip", _f4an_wrap(lambda r: (f"{r.choice(ZAMANLAR)} {r.choice(YERLER)} bir {r.choice(['adam', 'kadın', 'çocuk', 'arkadaş', 'komşu', 'misafir', 'yazar'])} {r.choice(['kapıyı çaldı', 'adres sordu', 'selam verdi', 'oturup bekledi', 'not bıraktı'])}", False)))
    ekle("f4_bir_neg", "negatif_kalip", _f4an_wrap(lambda r: (f"{r.choice(OZNELER)} {r.choice(ZAMANLAR)} güzel bir {r.choice(['gün', 'akşam', 'sabah', 'hafta', 'tatil', 'kahve', 'sohbet'])} geçirdiğini anlattı", False)))
    ekle("f4_bir_neg", "negatif_kalip", _f4an_wrap(lambda r: (f"{r.choice(OZNELER)} sana önemli bir {r.choice(['şey', 'konu', 'soru', 'fikir', 'haber', 'öneri', 'detay'])} danışmak istiyor", False)))
    ekle("f4_bir_neg", "negatif_kalip", _f4an_wrap(lambda r: (f"{r.choice(ZAMANLAR)} {r.choice(YERLER)} eski bir {r.choice(['kitap', 'defter', 'masa', 'tablo', 'sandalye', 'mektup', 'harita'])} bulduk", False)))
    ekle("f4_bir_neg", "negatif_kalip", _f4an_wrap(lambda r: (f"{r.choice(OZNELER)} bir {r.choice(['süre', 'an', 'gün', 'akşam', 'hafta'])} sonra her şeyin yoluna girdiğini söyledi", False)))
    ekle("f4_bir_neg", "negatif_kalip", _f4an_wrap(lambda r: (f"{r.choice(OZNELER)} için yeni bir {r.choice(['fırsat', 'çözüm', 'plan', 'yol', 'seçenek', 'teklif'])} var mı", True)))

    # --- F4b: `bir buçuk` / `iki buçuk` / `üç buçuk` + süre / ölçü / para (12 şablon) ---
    def _bucuk_sure(r):
        tam = r.choice([1, 1, 1, 2, 2, 3, 4, 5])
        ad = r.choice(["ay", "yıl", "hafta", "saat", "gün", "dakika", "sene"])
        return f"{S.sayi_oku(tam)} buçuk {ad}", f"{tam},5 {ad}"

    def _f4b1(r):
        z = r.choice(ZAMANLAR)
        s, y = _bucuk_sure(r)
        oz = r.choice(["proje", "tedavi", "kurs", "yolculuk", "hazırlık", "onarım", "çalışma", "eğitim"])
        fiil = r.choice(["sürdü", "sürecek", "devam etti", "tamamlandı"])
        return f"{z} başlayan {oz} {s} {fiil}", f"{z} başlayan {oz} {y} {fiil}", False

    def _f4b2(r):
        oz = r.choice(OZNELER)
        tam = r.choice([1, 1, 2, 3, 4, 5])
        ad = r.choice(["ay", "yıl", "hafta", "gün"])
        ekli = ad + O.ek_parcasi(ad, "dir")
        fiil = r.choice(["bekliyor", "çalışıyor", "burada kalıyor", "hazırlanıyor", "uğraşıyor", "eğitim alıyor"])
        return f"{oz} {S.sayi_oku(tam)} buçuk {ekli} {fiil}", f"{oz} {tam},5 {ekli} {fiil}", False

    def _f4b3(r):
        z = r.choice(ZAMANLAR)
        tam = r.choice([1, 1, 2, 3, 4])
        ek = r.choice(["bulunma", "ayrilma", "lik"])
        ekli, _ = O.cek_tr("saat", ek)
        s, y = f"{S.sayi_oku(tam)} buçuk {ekli}", f"{tam},5 {ekli}"
        if ek == "lik":
            ad = r.choice(["film", "yol", "toplantı", "ders", "eğitim", "program", "belgesel"])
            return f"{z} {s} {ad} izledik", f"{z} {y} {ad} izledik", False
        if ek == "bulunma":
            etk = r.choice(["yol", "bakım", "temizlik", "montaj", "sunum"])
            return f"{z} {etk} {s} bitti", f"{z} {etk} {y} bitti", False
        return f"{z} toplantı {s} uzun sürdü", f"{z} toplantı {y} uzun sürdü", False

    def _f4b4(r):
        tam = r.choice([1, 1, 2, 3, 4, 5])
        bir = r.choice(["kg", "L", "m", "km", "GB"])
        v = V2.kur_olcu2(tam, "5", bir, soz_idx=r.randrange(2), bucuk=True)
        nes = {"kg": r.choice(["elma", "un", "domates", "peynir"]), "L": r.choice(["süt", "su", "yağ"]),
               "m": r.choice(["kumaş", "kablo", "ip"]), "km": "yol", "GB": "veri"}[bir]
        oz = r.choice(OZNELER)
        return f"{oz} {v.sozlu} {nes} aldı", f"{oz} {v.yazili} {nes} aldı", False

    def _f4b5(r):
        yer = r.choice(YERLER)
        tam = r.choice([1, 1, 2, 3, 4])
        bir = r.choice(["kg", "L", "m"])
        ek = r.choice(["lik", "ayrilma", "yonelme"])
        v = V2.kur_olcu2(tam, "5", bir, soz_idx=r.randrange(2), bucuk=True, ek=ek)
        if ek == "lik":
            kap = {"kg": "torba", "L": "şişe", "m": "parça"}[bir]
            return f"{yer} {v.sozlu} {kap} var", f"{yer} {v.yazili} {kap} var", False
        return f"{yer} miktar {v.sozlu} ulaştı", f"{yer} miktar {v.yazili} ulaştı", False

    def _f4b6(r):
        tam = r.choice([1, 1, 2, 3, 4, 5, 6])
        carpan = r.choice(["milyon", "milyar"])
        tur = r.choice(["TL", "kişi", "dolar", "avro"])
        if tur == "TL":
            s = f"{S.sayi_oku(tam)} buçuk {carpan} lira"
            y = f"{tam},5 {carpan} TL"
        else:
            s = f"{S.sayi_oku(tam)} buçuk {carpan} {tur}"
            y = f"{tam},5 {carpan} {tur}"
        gr = r.choice(GIRISLER)
        fiil = r.choice(["açıklandı", "kaydedildi", "bildirildi", "hedeflendi"])
        return f"{gr} toplam {s} {fiil}", f"{gr} toplam {y} {fiil}", False

    def _f4b7(r):
        s, y = _bucuk_sure(r)
        bas = r.choice(["aradan", "yaklaşık", "neredeyse", "tam", "toplamda"])
        son = r.choice(["geçti", "kaldı", "oldu", "sürdü"])
        z = r.choice(["bugün itibarıyla", "şimdiye kadar", "o günden beri", "hesabımıza göre", "kayıtlara göre"])
        return f"{z} {bas} {s} {son}", f"{z} {bas} {y} {son}", False

    def _f4b8(r):
        oz = r.choice(OZNELER)
        s, y = _bucuk_sure(r)
        sor = r.choice(["yeterli olur mu", "fazla mı gelir", "uygun mudur"])
        return f"{oz} için {s} {sor}", f"{oz} için {y} {sor}", True

    def _f4b9(r):
        oz = r.choice(OZNELER)
        tam = r.choice([1, 2, 3, 4])
        ad = r.choice(["ay", "yıl", "hafta", "gün"])
        ekli = ad + O.ek_parcasi(ad, "dir")
        nes = r.choice(["kararın çıkmasını", "sonucun gelmesini", "onayın verilmesini", "paketin ulaşmasını"])
        return f"{oz} {S.sayi_oku(tam)} buçuk {ekli} {nes} bekliyor", f"{oz} {tam},5 {ekli} {nes} bekliyor", False

    def _f4b10(r):
        gr = r.choice(GIRISLER)
        tam = r.choice([1, 2, 3, 4])
        ad = r.choice(["ay", "yıl", "hafta", "saat"])
        fiil = r.choice(["teslim edilecek", "açılacak", "bitecek", "tamamlanacak"])
        return f"{gr} önümüzdeki {S.sayi_oku(tam)} buçuk {ad} içinde {fiil}", f"{gr} önümüzdeki {tam},5 {ad} içinde {fiil}", False

    def _f4b11(r):
        tam = r.choice([1, 2, 3, 4, 5])
        ad = r.choice(["dakika", "saat", "ay", "yıl"])
        ekli, _ = O.cek_tr(ad, "bulunma")
        oz = r.choice(["sistem", "cihaz", "yazılım", "sunucu", "program", "makine"])
        fiil = r.choice(["kendini yeniliyor", "yedek alıyor", "rapor üretiyor", "güncelleniyor"])
        return f"{oz} {S.sayi_oku(tam)} buçuk {ekli} {fiil}", f"{oz} {tam},5 {ekli} {fiil}", False

    def _f4b12(r):
        oz = r.choice(OZNELER)
        tam = r.choice([1, 1, 2, 3, 4])
        ad = r.choice(["saat", "ay", "yıl", "hafta", "gün"])
        is_ad = r.choice(["yeni görev", "eğitim programı", "staj dönemi", "proje süreci", "kurs"])
        return f"{oz} {is_ad} {S.sayi_oku(tam)} buçuk {ad} sonra başlıyor dedi", f"{oz} {is_ad} {tam},5 {ad} sonra başlıyor dedi", False

    for fn in (_f4b1, _f4b2, _f4b3, _f4b4, _f4b5, _f4b6, _f4b7, _f4b8, _f4b9, _f4b10, _f4b11, _f4b12):
        ekle("f4_bucuk", "ondalik", fn)

    # --- F4c: Ekli yalın `bin`, onluklar ve cümle başı küçük ekli para tekrarlı (14 şablon) ---
    def _f4c1(r):
        n = r.choice([1000, 1000, 1000, 2000, 3000, 5000, 10000])
        y, s = O.sayi_ekli(n, "belirtme")
        son = r.choice(["aşar", "de aşar", "geçiyor", "buldu", "geçti", "rahatlıkla aşar"])
        bas = r.choice(["katılım", "sayı", "başvuru", "talep", "ziyaretçi", "okuyucu", "abone"])
        z = r.choice(ZAMANLAR)
        return f"{z} {bas} {s} {son}", f"{z} {bas} {y} {son}", False

    def _f4c2(r):
        z = r.choice(ZAMANLAR)
        n = r.choice([1000, 1000, 1000, 2000, 3000, 5000, 10000])
        y, s = O.sayi_ekli(n, "ayrilma")
        if r.random() < 0.5:
            ad = r.choice(["fazla kişi", "fazla üye", "fazla misafir", "fazla katılımcı"])
            fiil = r.choice(["geldi", "katıldı", "hazır bulundu"])
        else:
            ad = r.choice(["fazla başvuru", "fazla ürün", "az kayıt", "fazla dosya"])
            fiil = r.choice(["geldi", "listelendi", "onaylandı", "bulundu"])
        return f"{z} {s} {ad} {fiil}", f"{z} {y} {ad} {fiil}", False

    def _f4c3(r):
        gr = r.choice(GIRISLER)
        n = r.choice([1000, 1000, 2000, 5000, 10000])
        y, s = O.sayi_ekli(n, "ilgi")
        yon = r.choice(["üzerinde", "altında", "çok üzerinde", "hemen altında"])
        ad = r.choice(["imza toplandı", "katılımcı vardı", "dosya tarandı", "kayıt oluştu"])
        return f"{gr} {s} {yon} {ad}", f"{gr} {y} {yon} {ad}", False

    def _f4c4(r):
        oz = r.choice(OZNELER)
        n = r.choice([20, 30, 40, 50, 60, 70, 80, 90])
        y, s = O.sayi_ekli(n, "belirtme")
        fiil = r.choice(["söyle", "işaretle", "yaz", "seç", "geçti", "buldu", "aştı"])
        if fiil in ("söyle", "işaretle", "yaz", "seç"):
            yer = r.choice(["listeden", "tablodan", "karttan", "ekrandan"])
            return f"{yer} {s} {fiil}", f"{yer} {y} {fiil}", False
        return f"{oz} toplam sayı {s} {fiil} dedi", f"{oz} toplam sayı {y} {fiil} dedi", False

    def _f4c5(r):
        oz = r.choice(OZNELER)
        n = r.choice([20, 30, 40, 50, 60, 70, 80, 90])
        y, s = O.iyelik_hal(n, "ni")
        fiil = r.choice(["geçmiş", "devirdi", "aştı", "doldurdu", "buldu"])
        ad = r.choice(["yaşı", "tecrübesi", "sayısı", "puanı"])
        return f"{oz} {ad} {s} {fiil} dedi", f"{oz} {ad} {y} {fiil} dedi", False

    def _f4c6(r):
        oz = r.choice(OZNELER)
        n = r.choice([20, 30, 40, 50, 60, 70, 80, 90])
        y, s = O.iyelik_hal(n, "nden")
        son = r.choice(["sonra rahat etti", "sonra yeni işe başladı", "beri burada çalışıyor", "sonra spora başladı", "sonra şehre taşındı"])
        return f"{oz} {s} {son}", f"{oz} {y} {son}", False

    def _f4c7(r):
        oz = r.choice(["dedem", "amcam", "komşumuz", "ustamız", "hocamız", "yönetici", "müdürümüz"])
        n = r.choice([20, 30, 40, 50, 60, 70, 80, 90])
        y, s = O.iyelik_hal(n, "nde")
        son = r.choice(["emekli oldu", "kendi işini kurdu", "bu şehre taşındı", "mezun oldu", "ilk kitabını yazdı"])
        return f"{oz} {s} {son}", f"{oz} {y} {son}", False

    def _f4c8(r):
        yer = r.choice(YERLER)
        n = r.choice([20, 30, 40, 50, 60, 70, 80, 90])
        y, s = O.sayi_ekli(n, "ayrilma")
        ad = r.choice(["fazla kişi", "fazla soru", "az sayfa", "fazla kayıt", "fazla paket"])
        return f"{yer} {s} {ad} var", f"{yer} {y} {ad} var", False

    def _f4c9(r):
        oz = r.choice(["çalışma", "proje", "deneme", "bakım", "onarım", "test", "süreç"])
        n = r.choice([10, 12, 15, 20, 30, 40])
        ad = r.choice(["gününde", "gününden", "saatte", "dakikada"])
        son = r.choice(["sonuç alındı", "tamamlandı", "teslim edildi", "belli oldu"])
        return f"{oz} {S.sayi_oku(n)} {ad} {son}", f"{oz} {n} {ad} {son}", False

    def _f4c10(r):
        k = r.choice([2, 3, 4, 5, 6, 7, 8, 9])
        y1, s1 = O.para_tl(k, ek="belirtme")
        y2, s2 = O.para_tl(k, ek="ilgi")
        fiil = r.choice(["bulsak", "versek", "alsak", "ödesek", "kazansak"])
        son = r.choice(["hesabı olmaz", "lafı edilmez", "peşine düşmeyiz", "farkı kalmaz", "sözü olmaz"])
        return f"{s1} {fiil} {s2} {son}", f"{y1} {fiil} {y2} {son}", False

    def _f4c11(r):
        k1 = r.choice([2, 3, 4, 5, 6, 7])
        k2 = k1 + r.choice([1, 2, 3])
        y1, s1 = O.para_tl(k1, ek="yonelme")
        y2, s2 = O.para_tl(k2, ek="yonelme")
        fiil = r.choice(["alıp", "bulup", "getirip", "kiralayıp"])
        son = r.choice(["sattı", "verdi", "bıraktı", "devretti"])
        oz = r.choice(["esnaf", "satıcı", "kardeşim", "komşumuz", "tüccar"])
        return f"{s1} {fiil} {s2} {son} dedi {oz}", f"{y1} {fiil} {y2} {son} dedi {oz}", False

    def _f4c12(r):
        k1 = r.choice([2, 3, 4, 5, 6])
        k2 = k1 + r.choice([2, 3, 4])
        y1, s1 = O.para_tl(k1, ek="ayrilma")
        y2, s2 = O.para_tl(k2, ek="yonelme")
        urun = r.choice(["ekmek", "simit", "çay", "su", "bilet", "gazete", "poğaça", "ayran"])
        zarf = r.choice(["bir anda", "hızla", "tam", "doğrudan", "ansızın"])
        z = r.choice(ZAMANLAR)
        return f"{z} {urun} fiyatı {s1} {zarf} {s2} çıktı", f"{z} {urun} fiyatı {y1} {zarf} {y2} çıktı", False

    def _f4c13(r):
        k1 = r.choice([3, 4, 5, 6, 7, 8, 9])
        k2 = r.choice([2, 3, 4, 5, 6])
        y1, s1 = O.para_tl(k1, ek="belirtme")
        y2, s2 = O.para_tl(k2, ek="m")
        yer = r.choice(["cebimde", "cüzdanımda", "elimde", "çantamda"])
        return f"{s1} ödedikten sonra {yer} {s2} kaldı", f"{y1} ödedikten sonra {yer} {y2} kaldı", False

    def _f4c14(r):
        k1 = r.choice([2, 3, 4, 5, 6, 7, 8])
        k2 = k1 + r.choice([1, 2, 3])
        y1, s1 = O.para_tl(k1, ek="lik")
        y2, s2 = O.para_tl(k2, ek="yonelme")
        nes = r.choice(["kalem", "defter", "silgi", "su", "simit", "bilet", "dosya"])
        fiil = r.choice(["yükseldi", "çıktı", "satıldı", "fırladı"])
        return f"{s1} {nes} {s2} {fiil}", f"{y1} {nes} {y2} {fiil}", False

    for fn in (_f4c1, _f4c2, _f4c3, _f4c4, _f4c5, _f4c6, _f4c7, _f4c8, _f4c9,
               _f4c10, _f4c11, _f4c12, _f4c13, _f4c14):
        ekle("f4_ekli", "kardinal", fn)

    # --- F4d pozitif: Sıra sayısı + ad (8 şablon, zengin kombinasyon) ---
    _SIRA_SAYILAR = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 14, 15, 18, 20, 21]

    def _f4d1(r):
        oz = r.choice(OZNELER)
        n = r.choice([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12])
        nes = r.choice(["şehre", "müzeye", "toplantıya", "fuara", "şubeye", "salona"])
        fiil = r.choice(["geldi", "katıldı", "uğradı", "gitti"])
        return f"{oz} o {nes} {S.sira_oku(n)} kez {fiil}", f"{oz} o {nes} {n}. kez {fiil}", False

    def _f4d2(r):
        z = r.choice(ZAMANLAR)
        oz = r.choice(OZNELER)
        n = r.choice(_SIRA_SAYILAR[:12])
        yer = r.choice(["durakta", "istasyonda", "peronda", "kavşakta", "çıkışta"])
        fiil = r.choice(["indi", "bekliyor", "buluştu", "aktarma yaptı"])
        return f"{z} {oz} {S.sira_oku(n)} {yer} {fiil}", f"{z} {oz} {n}. {yer} {fiil}", False

    def _f4d3(r):
        oz = r.choice(OZNELER)
        n = r.choice(_SIRA_SAYILAR[:14])
        yer = r.choice(["katta", "sırada", "odada", "koridorda", "blokta"])
        fiil = r.choice(["oturuyor", "çalışıyor", "bekliyor", "toplantıda"])
        return f"{oz} {S.sira_oku(n)} {yer} {fiil}", f"{oz} {n}. {yer} {fiil}", False

    def _f4d4(r):
        belge = r.choice(["yönetmeliğin", "sözleşmenin", "raporun", "kitabın", "dosyanın", "belgenin"])
        n = r.choice(_SIRA_SAYILAR)
        ad = r.choice(["maddede", "sayfada", "bölümde", "soruda", "satırda"])
        fiil = r.choice(["açıklanıyor", "yer alıyor", "belirtilmiş", "detay var"])
        return f"{belge} {S.sira_oku(n)} {ad} {fiil}", f"{belge} {n}. {ad} {fiil}", False

    def _f4d5(r):
        oz = r.choice(["kardeşim", "oğlum", "kızım", "yeğenim", "komşunun çocuğu", "öğrencimiz", "torunum"])
        n = r.choice([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12])
        yer = r.choice(["okulda", "sınıfta", "şubede"])
        if yer == "sınıfta":
            return f"{oz} yeni dönemde {S.sira_oku(n)} sınıfta okuyor", f"{oz} yeni dönemde {n}. sınıfta okuyor", False
        return f"{oz} {S.sira_oku(n)} sınıfta eğitim görüyor", f"{oz} {n}. sınıfta eğitim görüyor", False

    def _f4d6(r):
        z = r.choice(ZAMANLAR)
        n = r.choice([5, 10, 12, 15, 18, 20, 25, 30, 35, 40, 45, 55, 60, 75, 85, 90])
        olay = r.choice(["gol geldi", "penaltı çalındı", "değişiklik yapıldı", "kart çıktı"])
        return f"{z} maçın {S.sira_oku(n)} dakikasında {olay}", f"{z} maçın {n}. dakikasında {olay}", False

    def _f4d7(r):
        gr = r.choice(GIRISLER)
        n = r.choice([16, 17, 18, 19, 20, 21])
        konu = r.choice(["iletişim", "ticaret", "bilim", "mimari", "ulaşım", "sanat", "eğitim"])
        fiil = r.choice(["hızla değişti", "büyük gelişme gösterdi", "yeniden şekillendi", "ivme kazandı"])
        return f"{gr} {S.sira_oku(n)} yüzyılda {konu} {fiil}", f"{gr} {n}. yüzyılda {konu} {fiil}", False

    def _f4d8(r):
        oz = r.choice(["yarışmacı", "takım", "sporcu", "aday", "ekip", "katılımcı"])
        n = r.choice([1, 2, 3, 4, 5, 6, 8, 10, 12])
        ad = r.choice(["turda", "etapta", "seferde", "denemede", "aşamada"])
        fiil = r.choice(["elendi mi", "geçti mi", "kazandı mı", "tamamladı mı"])
        return f"{oz} {S.sira_oku(n)} {ad} {fiil}", f"{oz} {n}. {ad} {fiil}", True

    for fn in (_f4d1, _f4d2, _f4d3, _f4d4, _f4d5, _f4d6, _f4d7, _f4d8):
        ekle("f4_sira_poz", "sira", fn)

    # --- F4d negatif: Sıra sayısı karşıtları (6 şablon, yüksek çeşitlilik) ---
    ekle("f4_sira_neg", "negatif_kalip", _f4an_wrap(lambda r: (f"{r.choice(OZNELER)} {r.choice(ZAMANLAR)} ikinci el {r.choice(['telefon', 'araç', 'kitap', 'bilgisayar', 'bisiklet', 'mobilya', 'kamera'])} aldı", False)))
    ekle("f4_sira_neg", "negatif_kalip", _f4an_wrap(lambda r: (f"{r.choice(ZAMANLAR)} yarışmada {r.choice(['takımımız', 'sporcumuz', 'öğrencimiz', 'ekibimiz', 'adayımız'])} {r.choice(['birinci oldu', 'ikinci geldi', 'üçüncü bitirdi', 'birinci seçildi', 'ikinci çıktı'])}", False)))
    ekle("f4_sira_neg", "negatif_kalip", _f4an_wrap(lambda r: (f"{r.choice(ZAMANLAR)} gemideki {r.choice(['ikinci kaptan', 'birinci yardımcı', 'ikinci mühendis', 'üçüncü zabit', 'ikinci başkan'])} {r.choice(['vardiya devraldı', 'raporu imzaladı', 'ekibi topladı', 'kontrole çıktı'])}", False)))
    ekle("f4_sira_neg", "negatif_kalip", _f4an_wrap(lambda r: (f"{r.choice(ZAMANLAR)} {r.choice(['üçüncü uykusuz gece', 'ikinci soğuk sabah', 'dördüncü zorlu hafta', 'ikinci uzun yolculuk', 'birinci büyük sınav', 'üçüncü yoğun gün'])} {r.choice(['geride kaldı', 'sona erdi', 'tamamlandı', 'bitti'])}", False)))
    ekle("f4_sira_neg", "negatif_kalip", _f4an_wrap(lambda r: (f"{r.choice(YERLER)} müşterilere {r.choice(['birinci sınıf hizmet', 'birinci kalite malzeme', 'ikinci elden bilgi', 'birinci dereceden destek'])} {r.choice(['sunuluyor', 'veriliyor', 'sağlanıyor'])}", False)))
    ekle("f4_sira_neg", "negatif_kalip", _f4an_wrap(lambda r: (f"{r.choice(OZNELER)} aldığı {r.choice(['araba', 'makine', 'koltuk', 'cihaz', 'bisiklet', 'telefon'])} ikinci el mi dedi", True)))

    # --- F4e: 3 haneli skorlar + küçük/berabere skorlar (8 şablon) ---
    _SKOR_3H = [
        (107, 101), (112, 105), (104, 98), (102, 99), (115, 108), (120, 114),
        (109, 103), (118, 111), (105, 100), (101, 97), (98, 96), (94, 89),
        (89, 84), (86, 82), (78, 72), (92, 88), (110, 106), (124, 119),
        (116, 112), (103, 95), (108, 104), (114, 109),
    ]
    _SKOR_KUCUK = [
        (0, 0), (1, 1), (2, 2), (3, 3), (1, 0), (2, 0), (2, 1), (3, 0),
        (3, 1), (3, 2), (4, 1), (4, 2), (4, 3), (5, 1), (5, 2), (0, 1), (1, 2),
    ]

    def _f4e1(r):
        z = r.choice(ZAMANLAR)
        a, b = r.choice(_SKOR_3H)
        etk = r.choice(["basketbol maçı", "final karşılaşması", "derbi", "playoff maçı", "mücadele"])
        son = r.choice(["bitti", "sona erdi", "tamamlandı"])
        return f"{z} {etk} {S.sayi_oku(a)} {S.sayi_oku(b)} {son}", f"{z} {etk} {a}-{b} {son}", False

    def _f4e2(r):
        z = r.choice(ZAMANLAR)
        a, b = r.choice(_SKOR_3H)
        takim = r.choice(["ev sahibi ekip", "konuk takım", "temsilcimiz", "takımımız", "milli takım"])
        fiil = r.choice(["kazandı", "galip geldi", "yendi", "üstünlük kurdu"])
        return f"{z} {takim} rakibini {S.sayi_oku(a)} {S.sayi_oku(b)} {fiil}", f"{z} {takim} rakibini {a}-{b} {fiil}", False

    def _f4e3(r):
        z = r.choice(ZAMANLAR)
        a, b = r.choice([(0, 0), (1, 1), (2, 2), (3, 3), (4, 4)])
        etk = r.choice(["maç", "derbi", "karşılaşma", "ilk yarı", "mücadele", "kupa maçı"])
        son = r.choice(["berabere bitti", "berabere kaldı", "eşitlikle sona erdi", "bitti"])
        return f"{z} {etk} {S.sayi_oku(a)} {S.sayi_oku(b)} {son}", f"{z} {etk} {a}-{b} {son}", False

    def _f4e4(r):
        z = r.choice(ZAMANLAR)
        a, b = r.choice(_SKOR_KUCUK)
        etk = r.choice(["maç", "derbi", "karşılaşma", "kupa maçı", "hazırlık maçı", "final"])
        son = "berabere bitti" if a == b else r.choice(["bitti", "sona erdi", "sonuçlandı"])
        return f"{z} {etk} {S.sayi_oku(a)} {S.sayi_oku(b)} {son}", f"{z} {etk} {a}-{b} {son}", False

    def _f4e5(r):
        z = r.choice(ZAMANLAR)
        a, b = r.choice([(1, 0), (2, 0), (2, 1), (3, 0), (3, 1), (3, 2), (4, 1), (4, 2), (5, 1)])
        takim = r.choice(["takımımız", "ev sahibi", "deplasman ekibi", "rakip takım"])
        fiil = r.choice(["kazandı", "galip ayrıldı", "yendi", "mağlup oldu"])
        return f"{z} {takim} sahadan {S.sayi_oku(a)} {S.sayi_oku(b)} {fiil}", f"{z} {takim} sahadan {a}-{b} {fiil}", False

    def _f4e6(r):
        z = r.choice(ZAMANLAR)
        a, b = r.choice(_SKOR_3H)
        yer = r.choice(["salonda", "stadyumda", "ekranda", "tabloda", "yayında"])
        return f"{z} {yer} skorbordda {S.sayi_oku(a)} {S.sayi_oku(b)} yazıyordu", f"{z} {yer} skorbordda {a}-{b} yazıyordu", False

    def _f4e7(r):
        z = r.choice(ZAMANLAR)
        a, b = r.choice(_SKOR_KUCUK)
        etk = r.choice(["maç", "derbi", "final", "karşılaşma"])
        se = soru_eki(S.sayi_kelimeleri(b)[-1])
        return f"{z} {etk} gerçekten {S.sayi_oku(a)} {S.sayi_oku(b)} {se} bitti", f"{z} {etk} gerçekten {a}-{b} {se} bitti", True

    def _f4e8(r):
        z = r.choice(ZAMANLAR)
        a, b = r.choice(_SKOR_3H)
        per = r.choice(["dördüncü çeyrek", "uzatma bölümü", "son periyot", "ikinci devre"])
        return f"{z} {per} sonunda skor {S.sayi_oku(a)} {S.sayi_oku(b)} oldu", f"{z} {per} sonunda skor {a}-{b} oldu", False

    for fn in (_f4e1, _f4e2, _f4e3, _f4e4, _f4e5, _f4e6, _f4e7, _f4e8):
        ekle("f4_skor", "skor", fn)

    return out


# ======================================================================================================
# 6. F5 · VİRGÜLLÜ SIRALI SAYILAR, KABA TUTARLAR & ÇOKLU PARA AYRIMI (~3.500 train)
# ======================================================================================================

def _f5_sablonlari() -> list[Sablon]:
    out: list[Sablon] = []
    idx = 0

    def ekle(havuz: str, kat: str, yap: Callable[[random.Random], tuple[str, str, bool]]) -> None:
        nonlocal idx
        idx += 1
        def _fn(r: random.Random) -> tuple[str, str]:
            g, h, soru = yap(r)
            return bicimle(r, g, h, soru=soru)
        out.append(Sablon(f"v4f-f5-{idx:03d}", havuz, kat, _fn))

    # --- F5a: Virgülle ayrılmış ama birleşmeyen iki sayı / tutar (12 şablon — dinamik sayı çiftleri!) ---
    def _v_kaba_bin(r: random.Random) -> tuple[int, int]:
        a = r.choice([20, 30, 40, 50, 60, 70, 80, 90, 100, 120, 150])
        b = (a + r.choice([10, 20, 30, 40, 50])) * 1000
        return a, b

    def _v_para_cift(r: random.Random) -> tuple[int, int]:
        kat = r.choice(["yuz", "bin", "onbin"])
        if kat == "yuz":
            a = r.choice([100, 150, 200, 250, 300, 400, 500, 600, 700, 800])
            b = a + r.choice([50, 100, 150, 200])
        elif kat == "bin":
            a = r.choice([1000, 1500, 2000, 2500, 3000, 4000, 5000, 6000, 8000])
            b = a + r.choice([500, 1000, 1500, 2000])
        else:
            a = r.choice([10000, 15000, 20000, 25000, 30000, 40000, 50000, 75000, 100000])
            b = a + r.choice([5000, 10000, 15000, 20000, 25000])
        return a, b

    def _f5a1(r):
        oz = r.choice(OZNELER)
        a, b = _v_kaba_bin(r)
        yb, sb = O.para_tl(b, ek="si")
        yer = r.choice(["hesabında", "kasasında", "birikiminde", "bütçesinde"])
        return f"{oz} {yer} {S.sayi_oku(a)}, {sb} vardı dedi", f"{oz} {yer} {S.yaz_sayi(a)}, {yb} vardı dedi", False

    def _f5a2(r):
        z = r.choice(ZAMANLAR)
        a, b = _v_para_cift(r)
        ek = r.choice([None, "yonelme", "ayrilma", "lik"])
        yb, sb = O.para_tl(b, ek=ek)
        if ek == "lik":
            ad = r.choice(["bütçe", "fatura", "harcama", "teklif", "ödeme"])
            return f"{z} ortalama {S.sayi_oku(a)}, {sb} {ad} çıkıyor", f"{z} ortalama {S.yaz_sayi(a)}, {yb} {ad} çıkıyor", False
        if ek is None:
            return f"{z} fiyatlar {S.sayi_oku(a)}, {sb} arasında", f"{z} fiyatlar {S.yaz_sayi(a)}, {yb} arasında", False
        if ek == "ayrilma":
            return f"{z} maliyet {S.sayi_oku(a)}, {sb} başlıyor", f"{z} maliyet {S.yaz_sayi(a)}, {yb} başlıyor", False
        return f"{z} maliyet {S.sayi_oku(a)}, {sb} doğru gidiyor", f"{z} maliyet {S.yaz_sayi(a)}, {yb} doğru gidiyor", False

    def _f5a3(r):
        z = r.choice(ZAMANLAR)
        a = r.choice([10, 15, 20, 25, 30, 40, 50, 60, 80, 100, 150, 200])
        b = a + r.choice([5, 10, 15, 20, 25, 50])
        ad = r.choice(["kişi", "öğrenci", "misafir", "katılımcı", "çalışan", "aile"])
        etk = r.choice(["etkinliğe", "toplantıya", "seminere", "fuara", "eğitime"])
        return f"{z} {etk} {S.sayi_oku(a)}, {S.sayi_oku(b)} {ad} katıldı", f"{z} {etk} {a}, {b} {ad} katıldı", False

    def _f5a4(r):
        oz = r.choice(OZNELER)
        a = r.choice([10, 15, 20, 25, 30, 35, 40, 45, 50, 60])
        b = a + r.choice([5, 10, 15, 20])
        ad = r.choice(["dakika", "gün", "sayfa", "paket", "kutu", "saat"])
        return f"{oz} işimiz {S.sayi_oku(a)}, {S.sayi_oku(b)} {ad} kadar sürer dedi", f"{oz} işimiz {a}, {b} {ad} kadar sürer dedi", False

    def _f5a5(r):
        gr = r.choice(GIRISLER)
        a = r.choice([10, 15, 20, 25, 30, 40, 50, 60, 80, 100, 150, 200])
        b = a + r.choice([5, 10, 15, 20, 50, 100])
        bir = r.choice(["km", "m", "kg", "g", "L", "m2"])
        vb = V2.kur_olcu2(b, "", bir, soz_idx=r.randrange(2))
        return f"{gr} miktar {S.sayi_oku(a)}, {vb.sozlu} civarında", f"{gr} miktar {a}, {vb.yazili} civarında", False

    def _f5a6(r):
        # yedi, sekiz yüz hanelik -> 7, 800 hanelik
        a = r.choice([2, 3, 4, 5, 6, 7, 8])
        b = (a + 1) * 100
        yer = r.choice(["bölgede", "ilçede", "sahada", "kampüste", "alanda", "merkezde"])
        ad = r.choice(["hanelik köy", "kişilik salon", "kişilik ekip", "sayfalık kitap", "araçlık otopark", "koltukluk tiyatro"])
        fiil = r.choice(["kuruluyor", "planlandı", "yapıldı", "hazırlandı"])
        return f"{yer} {S.sayi_oku(a)}, {S.sayi_oku(b)} {ad} {fiil}", f"{yer} {a}, {S.yaz_sayi(b)} {ad} {fiil}", False

    def _f5a7(r):
        z = r.choice(ZAMANLAR)
        a = r.choice([3, 4, 5, 6, 7, 8])
        b = (a + 1) * 1000
        yb, sb = O.para_tl(b, ek="lik")
        ad = r.choice(["bütçe", "teklif", "proje", "destek", "harcama", "ödenek"])
        return f"{z} ilk aşamada {S.sayi_oku(a)}, {sb} {ad} konuşuldu", f"{z} ilk aşamada {a}, {yb} {ad} konuşuldu", False

    def _f5a8(r):
        gr = r.choice(GIRISLER)
        a = r.choice([2, 3, 4, 5, 6, 7, 8])
        b = (a + 1) * 100
        bir = r.choice(["m", "m2", "g", "kg"])
        vb = V2.kur_olcu2(b, "", bir, ek="lik")
        nes = {"m": "hat", "m2": "alan", "g": "paket", "kg": "parti"}[bir]
        return f"{gr} {S.sayi_oku(a)}, {vb.sozlu} {nes} ayrıldı", f"{gr} {a}, {vb.yazili} {nes} ayrıldı", False

    def _f5a9(r):
        a, b = _v_para_cift(r)
        yb, sb = O.para_tl(b)
        oz = r.choice(OZNELER)
        fiil = r.choice(["bütçe istedi", "teklif sundu", "masraf çıkardı", "ödeme planladı"])
        return f"{oz} {S.sayi_oku(a)}, {sb} civarında {fiil}", f"{oz} {S.yaz_sayi(a)}, {yb} civarında {fiil}", False

    def _f5a10(r):
        a, b = _v_para_cift(r)
        yb, sb = O.para_tl(b)
        nes = r.choice(["paketin", "hizmetin", "ürünün", "biletin", "tamirin", "cihazın"])
        return f"{nes} fiyatı {S.sayi_oku(a)}, {sb} civarında mı", f"{nes} fiyatı {S.yaz_sayi(a)}, {yb} civarında mı", True

    def _f5a11(r):
        z = r.choice(ZAMANLAR)
        a, b = _v_kaba_bin(r)
        yb, sb = O.para_tl(b, ek="si")
        islem = r.choice(["peşin yatırıldı", "hesaba geçti", "nakit ödendi", "ayrıldı"])
        return f"{z} satıştan {S.sayi_oku(a)}, {sb} {islem}", f"{z} satıştan {a}, {yb} {islem}", False

    def _f5a12(r):
        yer = r.choice(YERLER)
        a = r.choice([10, 15, 20, 25, 30, 40, 50, 60, 80, 90])
        b = a + r.choice([5, 10, 15, 20])
        bir = r.choice(["kg", "km", "m", "L", "GB"])
        vb = V2.kur_olcu2(b, "", bir, soz_idx=r.randrange(2))
        return f"{yer} {S.sayi_oku(a)}, {vb.sozlu} yedek bulunuyor", f"{yer} {a}, {vb.yazili} yedek bulunuyor", False

    for fn in (_f5a1, _f5a2, _f5a3, _f5a4, _f5a5, _f5a6, _f5a7, _f5a8, _f5a9, _f5a10, _f5a11, _f5a12):
        ekle("f5_virgul_para", "karisik", fn)

    # --- F5b: Aynı cümlede iki ayrı para tutarı (14 şablon) ---
    def _cift_tutar(r):
        a = _tutar_sec(r, r.choice(["yuzluk", "binlik"]))
        fark = r.choice([150, 250, 500, 750, 1200, 2500, 4500, 8500, 12000])
        return a, a + fark

    def _f5b1(r):
        z = r.choice(ZAMANLAR)
        a, b = _cift_tutar(r)
        y1, s1 = O.para_tl(a, ek="ayrilma")
        y2, s2 = O.para_tl(b, ek="yonelme")
        nes = r.choice(["kira", "fiyat", "ücret", "aidat", "fatura", "tutar", "masraf"])
        zarf = r.choice(["hızla", "bir anda", "tam", "doğrudan", "yaklaşık"])
        fiil = r.choice(["çıktı", "yükseldi", "arttı", "geldi"])
        return f"{z} {nes} {s1} {zarf} {s2} {fiil}", f"{z} {nes} {y1} {zarf} {y2} {fiil}", False

    def _f5b2(r):
        z = r.choice(ZAMANLAR)
        a, b = _cift_tutar(r)
        y1, s1 = O.para_tl(b, ek="ayrilma")
        y2, s2 = O.para_tl(a, ek="yonelme")
        nes = r.choice(["etiket", "paket fiyatı", "teklif", "servis ücreti", "bilet bedeli"])
        zarf = r.choice(["hemen", "tam", "doğrudan", "yaklaşık", "hızla"])
        fiil = r.choice(["düştü", "indi", "geriledi"])
        return f"{z} indirimle {nes} {s1} {zarf} {s2} {fiil}", f"{z} indirimle {nes} {y1} {zarf} {y2} {fiil}", False

    def _f5b3(r):
        z = r.choice(ZAMANLAR)
        a, b = _cift_tutar(r)
        k1 = r.choice([25, 50, 75, 90])
        k2 = r.choice([10, 40, 50, 90, 95])
        y1, s1 = O.para_tl(a, kurus=k1, ek="ayrilma")
        y2, s2 = O.para_tl(b, kurus=k2, ek="yonelme")
        zarf = r.choice(["tam", "bir anda", "hızla", "doğrudan"])
        return f"{z} fatura {s1} {zarf} {s2} yükseldi", f"{z} fatura {y1} {zarf} {y2} yükseldi", False

    def _f5b4(r):
        oz = r.choice(OZNELER)
        a = r.choice([2000, 3000, 5000, 10000, 15000, 25000, 35000])
        b = r.choice([1200, 1500, 2000, 2500, 3500, 4500, 6000])
        y1, s1 = O.para_tl(a)
        y2, s2 = O.para_tl(b)
        return f"{oz} {s1} peşinat ve aylık {s2} taksit ödeyecek", f"{oz} {y1} peşinat ve aylık {y2} taksit ödeyecek", False

    def _f5b5(r):
        z = r.choice(ZAMANLAR)
        a, b = _cift_tutar(r)
        y1, s1 = O.para_tl(a)
        y2, s2 = O.para_tl(b)
        return f"{z} kasada {s1} yerine {s2} çektiler", f"{z} kasada {y1} yerine {y2} çektiler", False

    def _f5b6(r):
        oz = r.choice(OZNELER)
        b = _tutar_sec(r, "binlik")
        indirim = r.choice([100, 150, 200, 250, 500, 750, 1000, 1500, 2000, 2500])
        if indirim >= b // 2:
            indirim = b // 5
        a = b - indirim
        y1, s1 = O.para_tl(b, ek="lik")
        y2, s2 = O.para_tl(a, ek="yonelme")
        nes = r.choice(["aracı", "cihazı", "bilgisayarı", "koltuğu", "makineyi", "bisikleti"])
        return f"{oz} {s1} {nes} {s2} aldı", f"{oz} {y1} {nes} {y2} aldı", False

    def _f5b7(r):
        z = r.choice(ZAMANLAR)
        a = r.choice([100, 200, 250, 500, 750, 1000, 1500, 2000])
        b = _tutar_sec(r, "binlik")
        dov = r.choice(["dolar", "avro", "euro", "sterlin"])
        vd = V.kur_para(lira=a, birim=dov)
        y2, s2 = O.para_tl(b)
        return f"{z} toplamda {vd.sozlu} ile {s2} ödedik", f"{z} toplamda {vd.yazili} ile {y2} ödedik", False

    def _f5b8(r):
        z = r.choice(ZAMANLAR)
        a = r.choice([15000, 20000, 30000, 45000, 60000, 80000])
        b = r.choice([5000, 10000, 15000, 25000, 35000])
        y1, s1 = O.para_tl(a, ek="si")
        y2, s2 = O.para_tl(b, ek="si")
        return f"{z} ödemenin {s1} nakit {s2} kartla yapıldı", f"{z} ödemenin {y1} nakit {y2} kartla yapıldı", False

    def _f5b9(r):
        a, b = _cift_tutar(r)
        y1, s1 = O.para_tl(a)
        y2, s2 = O.para_tl(b)
        yer = r.choice(["şubede", "mağazada", "serviste", "firmada"])
        return f"ilk {yer} {s1} ikinci {yer} {s2} dediler", f"ilk {yer} {y1} ikinci {yer} {y2} dediler", False

    def _f5b10(r):
        oz = r.choice(OZNELER)
        a, b = _cift_tutar(r)
        y1, s1 = O.para_tl(a, ek="belirtme")
        y2, s2 = O.para_tl(b, ek="belirtme")
        return f"{oz} {s1} bugün {s2} gelecek hafta yatıracak", f"{oz} {y1} bugün {y2} gelecek hafta yatıracak", False

    def _f5b11(r):
        z = r.choice(ZAMANLAR)
        a = _tutar_sec(r, "yuzluk")
        b = _tutar_sec(r, "yuzluk")
        if a == b:
            b += 150
        y1, s1 = O.para_tl(a)
        y2, s2 = O.para_tl(b)
        return f"{z} yemek {s1} içecekler de {s2} tuttu", f"{z} yemek {y1} içecekler de {y2} tuttu", False

    def _f5b12(r):
        oz = r.choice(OZNELER)
        a, b = _cift_tutar(r)
        y1, s1 = O.para_tl(a, ek="ayrilma")
        y2, s2 = O.para_tl(b, ek="yonelme")
        zarf = r.choice(["toplam", "yaklaşık", "en fazla", "doğrudan"])
        return f"{oz} bütçeyi {s1} {zarf} {s2} çıkarmak mümkün mü dedi", f"{oz} bütçeyi {y1} {zarf} {y2} çıkarmak mümkün mü dedi", True

    def _f5b13(r):
        gr = r.choice(GIRISLER)
        a = r.choice([1000, 2500, 4000, 6500, 12000, 20000, 35000])
        b = r.choice([500, 750, 1500, 3000, 5500, 8000, 14000])
        y1, s1 = O.para_tl(a)
        y2, s2 = O.para_tl(b)
        return f"{gr} gelir {s1} gider ise {s2} kaydedildi", f"{gr} gelir {y1} gider ise {y2} kaydedildi", False

    def _f5b14(r):
        z = r.choice(ZAMANLAR)
        a, b = _cift_tutar(r)
        y1, s1 = O.para_tl(a, ek="lik")
        y2, s2 = O.para_tl(b, ek="lik")
        return f"{z} {s1} siparişin yanında {s2} iade işlendi", f"{z} {y1} siparişin yanında {y2} iade işlendi", False

    for fn in (_f5b1, _f5b2, _f5b3, _f5b4, _f5b5, _f5b6, _f5b7, _f5b8, _f5b9, _f5b10,
               _f5b11, _f5b12, _f5b13, _f5b14):
        ekle("f5_cift_tutar", "para", fn)

    # --- F5c: Üçlü virgüllü sıralı sayılar & ondalık karşıtları (10 şablon) ---
    def _f5c1(r):
        yer = r.choice(YERLER)
        a, b, c = r.choice([(10, 20, 30), (20, 40, 60), (50, 100, 200), (100, 250, 500), (500, 1000, 1500), (1000, 2000, 3000)])
        yc, sc = O.para_tl(c)
        return f"{yer} seçenekler {S.sayi_oku(a)}, {S.sayi_oku(b)}, {sc} şeklinde", f"{yer} seçenekler {S.yaz_sayi(a)}, {S.yaz_sayi(b)}, {yc} şeklinde", False

    def _f5c2(r):
        yer = r.choice(YERLER)
        a, b, c = r.choice([(50, 100, 200), (100, 200, 500), (50, 100, 250), (250, 500, 750), (200, 400, 800)])
        vc = V2.kur_olcu2(c, "", "g", ek="lik")
        kap = r.choice(["paketler", "kutular", "kavanozlar", "poşetler"])
        return f"{yer} {S.sayi_oku(a)}, {S.sayi_oku(b)}, {vc.sozlu} {kap} var", f"{yer} {a}, {b}, {vc.yazili} {kap} var", False

    def _f5c3(r):
        z = r.choice(ZAMANLAR)
        a, b, c = r.choice([(10, 15, 20), (15, 20, 25), (20, 30, 40), (30, 40, 50), (40, 50, 60)])
        ad = r.choice(["kişilik gruplar", "dakikalık seanslar", "sayfalık bölümler", "soruluk testler"])
        return f"{z} programda {S.sayi_oku(a)}, {S.sayi_oku(b)}, {S.sayi_oku(c)} {ad} var", f"{z} programda {a}, {b}, {c} {ad} var", False

    def _f5c4(r):
        urun = r.choice(["telefon", "tablet", "dizüstü", "cihaz", "model", "bellek"])
        a, b, c = r.choice([(16, 32, 64), (32, 64, 128), (64, 128, 256), (128, 256, 512)])
        vc = V2.kur_olcu2(c, "", "GB")
        return f"yeni {urun} {S.sayi_oku(a)}, {S.sayi_oku(b)}, {vc.sozlu} seçenekleriyle geliyor", f"yeni {urun} {a}, {b}, {vc.yazili} seçenekleriyle geliyor", False

    def _f5c5(r):
        yer = r.choice(YERLER)
        a, b, c = r.choice([(5, 10, 15), (10, 20, 30), (20, 30, 50), (15, 25, 40)])
        vc = V2.kur_olcu2(c, "", r.choice(["kg", "L", "m"]), soz_idx=r.randrange(2))
        return f"{yer} stokta {S.sayi_oku(a)}, {S.sayi_oku(b)}, {vc.sozlu} hazır", f"{yer} stokta {a}, {b}, {vc.yazili} hazır", False

    def _f5c6(r):
        z = r.choice(ZAMANLAR)
        tam = r.randint(1, 95)
        kes = r.choice(["5", "25", "75", "14", "2", "4", "8", "05"])
        bir = r.choice(["kg", "L", "cm", "m", "km"])
        v = V2.kur_olcu2(tam, kes, bir, soz_idx=r.randrange(2), bucuk=False)
        return f"{z} ölçüm sonucu tam {v.sozlu} çıktı", f"{z} ölçüm sonucu tam {v.yazili} çıktı", False

    def _f5c7(r):
        gr = r.choice(GIRISLER)
        tam = r.randint(0, 60)
        kes = r.choice(["14", "5", "25", "75", "3", "6", "8", "15", "05"])
        s = S.ondalik_oku(tam, kes)
        y = S.yaz_ondalik(tam, kes)
        return f"{gr} oran {s} olarak belirlendi", f"{gr} oran {y} olarak belirlendi", False

    def _f5c8(r):
        gr = r.choice(GIRISLER)
        tam = r.randint(1, 50)
        kes = r.choice(["5", "25", "75", "2", "8", "15"])
        v = V.kur_yuzde(tam, kes, bucuk=False)
        don = r.choice(["son çeyrekte", "yıl sonunda", "ilk yarıda", "geçen dönemde"])
        return f"{gr} {don} büyüme {v.sozlu} düzeyinde kaldı", f"{gr} {don} büyüme {v.yazili} düzeyinde kaldı", False

    def _f5c9(r):
        z = r.choice(ZAMANLAR)
        tam = r.randint(10, 99)
        kes = r.choice(["25", "50", "75", "90", "95"])
        v = V.kur_para(lira=tam, kurus=int(kes), virgullu=True)
        return f"{z} ürünün birim fiyatı {v.sozlu} oldu", f"{z} ürünün birim fiyatı {v.yazili} oldu", False

    def _f5c10(r):
        yer = r.choice(["listede", "depoda", "katalogda", "envanterde", "tabloda"])
        a = r.choice([20, 30, 40, 50, 60, 80, 100, 200, 300, 500])
        b = a + r.choice([10, 20, 50, 100])
        ad = r.choice(["kalem ürün", "farklı parça", "çeşit malzeme", "ayrı kayıt"])
        se = soru_eki(ad.split()[-1])
        return f"{yer} {S.sayi_oku(a)}, {S.sayi_oku(b)} {ad} {se} var", f"{yer} {a}, {b} {ad} {se} var", True

    for fn in (_f5c1, _f5c2, _f5c3, _f5c4, _f5c5, _f5c6, _f5c7, _f5c8, _f5c9, _f5c10):
        ekle("f5_uclu_ondalik", "karisik", fn)

    return out


# ======================================================================================================
# 7. F6 · UZUN YİNELENEN KODLAR, ÇİFT UZUN VARLIK & 4+ HANELİ EKLİ YARI-NORMALLEŞMİŞ (~4.000 train)
# ======================================================================================================

def _tekrarli_kod_uret(rng: random.Random, min_uz: int = 6, max_uz: int = 11, ilk_sifirsiz: bool = False) -> str:
    """En az bir adet 3–7 ardışık tekrarlı rakam bloğu içeren kod (ör. 000668635, 56666648862)."""
    uz = rng.randint(min_uz, max_uz)
    ds = [rng.choice("0123456789") for _ in range(uz)]
    blok1 = rng.randint(3, min(7, uz - 1))
    poz1 = rng.randint(0, uz - blok1)
    d1 = rng.choice("0123456789")
    ds[poz1 : poz1 + blok1] = [d1] * blok1
    if rng.random() < 0.45 and uz - blok1 >= 2:
        blok2 = rng.randint(2, min(4, uz - blok1))
        if poz1 >= blok2:
            poz2 = rng.randint(0, poz1 - blok2)
            d2 = rng.choice([c for c in "0123456789" if c != d1])
            ds[poz2 : poz2 + blok2] = [d2] * blok2
        elif uz - (poz1 + blok1) >= blok2:
            poz2 = rng.randint(poz1 + blok1, uz - blok2)
            d2 = rng.choice([c for c in "0123456789" if c != d1])
            ds[poz2 : poz2 + blok2] = [d2] * blok2
    if ilk_sifirsiz and ds[0] == "0":
        ds[0] = rng.choice("123456789")
    return "".join(ds)


def _guvenli_tel_uret(rng: random.Random) -> tuple[str, str]:
    """Tek ayrışımlı, belirsiz olmayan (sozlu, yazili) telefon üretir."""
    v = V2.ornekle_tel(rng)
    return v.sozlu, v.yazili


def _posta_kodu_uret(rng: random.Random) -> tuple[str, str]:
    il = f"{rng.randint(1, 81):02d}"
    kalan = "".join(rng.choice("0123456789") for _ in range(3))
    kod = il + kalan
    return S.rakam_rakam_oku(kod), kod


def _f6_sablonlari() -> list[Sablon]:
    out: list[Sablon] = []
    idx = 0

    def ekle(havuz: str, kat: str, yap: Callable[[random.Random], tuple[str, str, bool]]) -> None:
        nonlocal idx
        idx += 1
        def _fn(r: random.Random) -> tuple[str, str]:
            g, h, soru = yap(r)
            return bicimle(r, g, h, soru=soru)
        out.append(Sablon(f"v4f-f6-{idx:03d}", havuz, kat, _fn))

    # --- F6a: 3–7 ardışık tekrarlı 6–11 haneli kodlar (12 şablon) ---
    _KOD_ETIKET = [
        "takip kodu", "sipariş numarası", "abone numarası", "müşteri kodu", "referans numarası",
        "onay kodu", "seri numarası", "fatura numarası", "kargo kodu", "rezervasyon kodu",
        "işlem numarası", "başvuru kodu", "poliçe numarası", "hesap kodu", "doğrulama kodu",
    ]

    def _f6a1(r):
        k = _tekrarli_kod_uret(r, 6, 11)
        et = r.choice(_KOD_ETIKET)
        return f"{et} {S.rakam_rakam_oku(k)}", f"{et} {k}", False

    def _f6a2(r):
        k = _tekrarli_kod_uret(r, 6, 11)
        et = r.choice(_KOD_ETIKET)
        fiil = r.choice(["olarak kaydedildi", "şeklinde iletildi", "olarak görünüyor", "diye okundu"])
        return f"{et} {S.rakam_rakam_oku(k)} {fiil}", f"{et} {k} {fiil}", False

    def _f6a3(r):
        k = _tekrarli_kod_uret(r, 6, 10)
        et = r.choice(_KOD_ETIKET)
        return f"yeni {et} {S.rakam_rakam_oku(k)} oldu", f"yeni {et} {k} oldu", False

    def _f6a4(r):
        k = _tekrarli_kod_uret(r, 11, 11, ilk_sifirsiz=True)
        return f"kimlik numarası {S.rakam_rakam_oku(k)} olarak girildi", f"kimlik numarası {k} olarak girildi", False

    def _f6a5(r):
        k = _tekrarli_kod_uret(r, 6, 10)
        return f"lütfen {S.rakam_rakam_oku(k)} kodunu not alın", f"lütfen {k} kodunu not alın", False

    def _f6a6(r):
        k = _tekrarli_kod_uret(r, 6, 11)
        et = r.choice(["kargo", "sipariş", "abone", "müşteri", "fatura", "poliçe"])
        return f"{et} no {S.rakam_rakam_oku(k)} olarak onaylandı", f"{et} no {k} olarak onaylandı", False

    def _f6a7(r):
        k = _tekrarli_kod_uret(r, 6, 10)
        et = r.choice(_KOD_ETIKET)
        return f"sistemde {et} {S.rakam_rakam_oku(k)} çıkıyor", f"sistemde {et} {k} çıkıyor", False

    def _f6a8(r):
        k = _tekrarli_kod_uret(r, 6, 10)
        et = r.choice(_KOD_ETIKET)
        return f"gelen mesajdaki {et} {S.rakam_rakam_oku(k)}", f"gelen mesajdaki {et} {k}", False

    def _f6a9(r):
        k = _tekrarli_kod_uret(r, 6, 10)
        return f"barkod numarası {S.rakam_rakam_oku(k)} diye yazıyor", f"barkod numarası {k} diye yazıyor", False

    def _f6a10(r):
        k = _tekrarli_kod_uret(r, 6, 10)
        et = r.choice(_KOD_ETIKET)
        return f"sizin {et} {S.rakam_rakam_oku(k)} değil mi", f"sizin {et} {k} değil mi", True

    def _f6a11(r):
        k = _tekrarli_kod_uret(r, 7, 11)
        return f"belgedeki kayıt numarası {S.rakam_rakam_oku(k)}", f"belgedeki kayıt numarası {k}", False

    def _f6a12(r):
        k = _tekrarli_kod_uret(r, 6, 9)
        return f"ekrana {S.rakam_rakam_oku(k)} şifresini girdim", f"ekrana {k} şifresini girdim", False

    for fn in (_f6a1, _f6a2, _f6a3, _f6a4, _f6a5, _f6a6, _f6a7, _f6a8, _f6a9, _f6a10, _f6a11, _f6a12):
        ekle("f6_tekrar_kod", "kod", fn)

    # --- F6b: Çift uzun varlık: telefon + posta kodu veya iki uzun kod (12 şablon, ≤ 180 bayt) ---
    def _f6b1(r):
        ts, ty = _guvenli_tel_uret(r)
        ps, py = _posta_kodu_uret(r)
        return f"tel {ts} posta kodu {ps}", f"tel {ty} posta kodu {py}", False

    def _f6b2(r):
        ts, ty = _guvenli_tel_uret(r)
        ps, py = _posta_kodu_uret(r)
        return f"numaram {ts} posta kodu {ps}", f"numaram {ty} posta kodu {py}", False

    def _f6b3(r):
        ts, ty = _guvenli_tel_uret(r)
        ps, py = _posta_kodu_uret(r)
        return f"posta kodu {ps} telefon {ts}", f"posta kodu {py} telefon {ty}", False

    def _f6b4(r):
        ts, ty = _guvenli_tel_uret(r)
        k = _tekrarli_kod_uret(r, 5, 7)
        return f"telefon {ts} abone no {S.rakam_rakam_oku(k)}", f"telefon {ty} abone no {k}", False

    def _f6b5(r):
        ts, ty = _guvenli_tel_uret(r)
        k = _tekrarli_kod_uret(r, 5, 7)
        return f"sipariş kodu {S.rakam_rakam_oku(k)} tel {ts}", f"sipariş kodu {k} tel {ty}", False

    def _f6b6(r):
        ts, ty = _guvenli_tel_uret(r)
        ps, py = _posta_kodu_uret(r)
        return f"iletişim {ts} adres kodu {ps}", f"iletişim {ty} adres kodu {py}", False

    def _f6b7(r):
        k1 = _tekrarli_kod_uret(r, 6, 8)
        k2 = _tekrarli_kod_uret(r, 5, 8)
        return f"sipariş no {S.rakam_rakam_oku(k1)} takip kodu {S.rakam_rakam_oku(k2)}", f"sipariş no {k1} takip kodu {k2}", False

    def _f6b8(r):
        k1 = _tekrarli_kod_uret(r, 6, 8)
        k2 = _tekrarli_kod_uret(r, 5, 7)
        return f"müşteri kodu {S.rakam_rakam_oku(k1)} fatura no {S.rakam_rakam_oku(k2)}", f"müşteri kodu {k1} fatura no {k2}", False

    def _f6b9(r):
        k1 = _tekrarli_kod_uret(r, 6, 8)
        k2 = _tekrarli_kod_uret(r, 6, 8)
        return f"eski kod {S.rakam_rakam_oku(k1)} yeni kod {S.rakam_rakam_oku(k2)}", f"eski kod {k1} yeni kod {k2}", False

    def _f6b10(r):
        k1 = _tekrarli_kod_uret(r, 6, 8)
        ps, py = _posta_kodu_uret(r)
        return f"kargo kodu {S.rakam_rakam_oku(k1)} posta kodu {ps}", f"kargo kodu {k1} posta kodu {py}", False

    def _f6b11(r):
        k1 = _tekrarli_kod_uret(r, 6, 8)
        k2 = _tekrarli_kod_uret(r, 5, 7)
        return f"referans {S.rakam_rakam_oku(k1)} onay kodu {S.rakam_rakam_oku(k2)}", f"referans {k1} onay kodu {k2}", False

    def _f6b12(r):
        ts, ty = _guvenli_tel_uret(r)
        k = "".join(r.choice("0123456789") for _ in range(5))
        return f"hat {ts} dahili kod {S.rakam_rakam_oku(k)}", f"hat {ty} dahili kod {k}", False

    for b_i, fn in enumerate((_f6b1, _f6b2, _f6b3, _f6b4, _f6b5, _f6b6, _f6b7, _f6b8, _f6b9, _f6b10, _f6b11, _f6b12), 1):
        ekle("f6_cift_varlik", "telefon" if b_i in (1, 2, 3, 4, 5, 6, 12) else "kod", fn)

    # --- F6c pozitif: 4–7 haneli ekli yarı-normalleşmiş binlik noktası (8 şablon) ---
    def _yari_sayi(r: random.Random) -> int:
        tur = r.choices(["4h", "5h", "6h", "7h"], [42, 30, 18, 10])[0]
        if tur == "4h":
            return r.randint(2200, 9999)
        if tur == "5h":
            return r.choice([10500, 12500, 14200, 15000, 18450, 22500, 25000, 32400, 45000, 58750, 75000, 84200]) if r.random() < 0.3 else r.randint(10000, 99999)
        if tur == "6h":
            return r.choice([120000, 150000, 245000, 350000, 480000, 625000, 850000]) if r.random() < 0.3 else r.randint(100000, 999999)
        return r.choice([1200000, 1500000, 2400000, 3500000, 4800000]) if r.random() < 0.3 else r.randint(1000000, 9999999)

    def _yari_ekli(n: int, ek: str) -> tuple[str, str]:
        son = S.sayi_kelimeleri(n)[-1]
        p = written_suffix(son, ek)
        return f"{n}'{p}", f"{S.yaz_sayi(n)}'{p}"

    def _f6c1(r):
        n = _yari_sayi(r)
        g, h = _yari_ekli(n, "ilgi")
        yon = r.choice(["üzerinde", "altında", "yarısı", "tamamı", "yaklaşık yarısı"])
        bas = r.choice(["raporda", "tabloda", "listede", "belgede", "özette"])
        return f"{bas} {g} {yon} görünüyor", f"{bas} {h} {yon} görünüyor", False

    def _f6c2(r):
        n = _yari_sayi(r)
        g, h = _yari_ekli(n, "ayrilma")
        son = r.choice(["fazla kayıt var", "az değil", "başlıyor", "sonra artıyor", "itibaren geçerli"])
        bas = r.choice(["toplam miktar", "gelen sayı", "yıllık hacim", "kayıt adedi"])
        return f"{bas} {g} {son}", f"{bas} {h} {son}", False

    def _f6c3(r):
        z = r.choice(ZAMANLAR)
        n = _yari_sayi(r)
        g, h = _yari_ekli(n, "yonelme")
        son = r.choice(["ulaştı", "çıktı", "yaklaştı", "yükseldi", "kadar indi"])
        return f"{z} sayı {g} {son}", f"{z} sayı {h} {son}", False

    def _f6c4(r):
        n = _yari_sayi(r)
        g, h = _yari_ekli(n, "belirtme")
        son = r.choice(["geçti", "aştı", "buldu", "gördü"])
        bas = r.choice(["katılımcı sayısı", "sipariş adedi", "talep", "üretim", "satış"])
        return f"{bas} {g} {son}", f"{bas} {h} {son}", False

    def _f6c5(r):
        gr = r.choice(GIRISLER)
        n = _yari_sayi(r)
        g, h = _yari_ekli(n, "bulunma")
        son = r.choice(["sabitlendi", "kaldı", "durdu", "kapandı"])
        return f"{gr} gösterge {g} {son}", f"{gr} gösterge {h} {son}", False

    def _f6c6(r):
        z = r.choice(ZAMANLAR)
        n = _yari_sayi(r)
        g, h = _yari_ekli(n, "lik")
        ad = r.choice(["kota", "kapasite", "bütçe", "hacim", "limit"])
        return f"{z} {g} {ad} tanımlandı", f"{z} {h} {ad} tanımlandı", False

    def _f6c7(r):
        oz = r.choice(OZNELER)
        n = _yari_sayi(r)
        ek = r.choice(["yonelme", "ayrilma", "belirtme", "lik"])
        soz_ek = O.ek_parcasi("lira", ek)
        yaz_ek = O.ek_parcasi("tele", ek)
        if ek == "lik":
            ad = r.choice(["fatura", "harcama", "teklif", "sipariş"])
            return f"{oz} {n} lira{soz_ek} {ad} onayladı", f"{oz} {S.yaz_sayi(n)} TL'{yaz_ek} {ad} onayladı", False
        fiil = {"yonelme": "yükseldi", "ayrilma": "başlıyor", "belirtme": "aştı"}[ek]
        return f"{oz} tutar {n} lira{soz_ek} {fiil} dedi", f"{oz} tutar {S.yaz_sayi(n)} TL'{yaz_ek} {fiil} dedi", False

    def _f6c8(r):
        n = _yari_sayi(r)
        g, h = _yari_ekli(n, "vasita")
        bas = r.choice(["sistem", "şirket", "ekip", "platform", "şube"])
        return f"{bas} {g} rekor kırdı mı", f"{bas} {h} rekor kırdı mı", True

    for fn in (_f6c1, _f6c2, _f6c3, _f6c4, _f6c5, _f6c6, _f6c7, _f6c8):
        ekle("f6_yari_poz", "yari", fn)

    # --- F6c negatif: Yıl noktasız kalır + zaten noktalı idempotent (6 şablon, yüksek çeşitlilik) ---
    def _yil_ekli(yil: int, ek: str) -> str:
        son = S.sayi_kelimeleri(yil)[-1]
        return f"{yil}'{written_suffix(son, ek)}"

    def _f6n1(r):
        yil = r.randint(1920, 2035)
        t = _yil_ekli(yil, "bulunma")
        kur = r.choice(["kurum", "okul", "hastane", "fabrika", "müze", "kütüphane", "dernek", "tesis"])
        olay = r.choice(["kuruldu", "açıldı", "tamamlandı", "başladı", "hizmete girdi", "yenilendi"])
        return f"merkez {kur} {t} {olay}", f"merkez {kur} {t} {olay}", False

    def _f6n2(r):
        oz = r.choice(["ailem", "şirketimiz", "ekibimiz", "komşumuz", "ustamız", "derneğimiz"])
        yil = r.randint(1950, 2026)
        t = _yil_ekli(yil, "ayrilma")
        son = r.choice(["beri burada yaşıyor", "beri bu alanda çalışıyor", "itibaren yürürlükte", "sonra büyüdü"])
        return f"{oz} {t} {son}", f"{oz} {t} {son}", False

    def _f6n3(r):
        yil = r.randint(1970, 2032)
        ek = r.choice(["ilgi", "yonelme", "belirtme", "bulunma_ki"])
        t = _yil_ekli(yil, ek)
        if ek == "ilgi":
            don = r.choice(["ilk yarısında", "son çeyreğinde", "başında", "sonunda"])
            return f"{t} {don} büyüme hızlandı", f"{t} {don} büyüme hızlandı", False
        if ek == "yonelme":
            return f"planlama {t} kadar uzatıldı", f"planlama {t} kadar uzatıldı", False
        if ek == "belirtme":
            return f"rapor {t} kapsamlı biçimde inceliyor", f"rapor {t} kapsamlı biçimde inceliyor", False
        return f"{t} düzenleme hala geçerliliğini koruyor", f"{t} düzenleme hala geçerliliğini koruyor", False

    def _f6n4(r):
        yil = r.choice([1950, 1960, 1970, 1980, 1990, 2000, 2010])
        ek = r.choice(["cogul_bulunma", "cogul"])
        t = _yil_ekli(yil, ek)
        yer = r.choice(["mahalle", "cadde", "şehir", "ilçe", "sahil", "semt", "meydan", "park"])
        if ek == "cogul_bulunma":
            sifat = r.choice(["çok daha sakindi", "bambaşka görünüyordu", "hep hareketliydi", "daha yeşildi"])
            return f"{t} o {yer} {sifat}", f"{t} o {yer} {sifat}", False
        alan = r.choice(["müzik", "sinema", "edebiyat", "spor", "mimari", "teknoloji"])
        return f"{t} {alan} açısından unutulmaz yıllardı", f"{t} {alan} açısından unutulmaz yıllardı", False

    def _f6n5(r):
        n = _yari_sayi(r)
        ek = r.choice(["ilgi", "ayrilma", "yonelme", "belirtme", "bulunma"])
        _, h = _yari_ekli(n, ek)
        bas = r.choice(["kayıtlarda", "listede", "raporda", "tabloda"])
        son = {"ilgi": "yarısı ayrıldı", "ayrilma": "fazla kişi geldi", "yonelme": "kadar çıktı",
               "belirtme": "geçti", "bulunma": "sabitlendi"}[ek]
        return f"{bas} {h} {son}", f"{bas} {h} {son}", False

    def _f6n6(r):
        yil = r.randint(1960, 2030)
        t = _yil_ekli(yil, "bulunma")
        nes = r.choice(["bina", "köprü", "istasyon", "kule", "stadyum", "müze", "fabrika"])
        se = soru_eki(t)
        return f"o {nes} gerçekten {t} {se} yapıldı", f"o {nes} gerçekten {t} {se} yapıldı", True

    for fn in (_f6n1, _f6n2, _f6n3, _f6n4, _f6n5, _f6n6):
        ekle("f6_yil_neg", "negatif_yazili", fn)

    return out


# ======================================================================================================
# 8. ŞABLON BÖLÜMLEME VE ÜRETİM MOTORU
# ======================================================================================================

# Train = 28.000 için alt-havuz hedefleri (val/test oransal ölçeklenir)
HAVUZ_PAYLARI: dict[str, int] = {
    # F1: 5.000 (2.500 poz + 2.500 neg)
    "f1_kucuk": 600,
    "f1_orta": 600,
    "f1_binlik": 450,
    "f1_ekli": 450,
    "f1_bucuk": 400,
    "f1_neg": 2500,
    # F2: 5.500
    "f2_kucuk": 2200,
    "f2_fiil": 2100,
    "f2_ulestirme": 1200,
    # F3: 4.500 (2.475 poz + 2.025 neg)
    "f3_poz": 2475,
    "f3_neg": 2025,
    # F4: 5.500
    "f4_bir_poz": 980,
    "f4_bir_neg": 420,
    "f4_bucuk": 1100,
    "f4_ekli": 1100,
    "f4_sira_poz": 700,
    "f4_sira_neg": 300,
    "f4_skor": 900,
    # F5: 3.500
    "f5_virgul_para": 1400,
    "f5_cift_tutar": 1200,
    "f5_uclu_ondalik": 900,
    # F6: 4.000
    "f6_tekrar_kod": 1400,
    "f6_cift_varlik": 1200,
    "f6_yari_poz": 980,
    "f6_yil_neg": 420,
}
assert sum(HAVUZ_PAYLARI.values()) == 28000


def tum_sablonlar() -> list[Sablon]:
    return (
        _f1_sablonlari()
        + _f2_sablonlari()
        + _f3_sablonlari()
        + _f4_sablonlari()
        + _f5_sablonlari()
        + _f6_sablonlari()
    )


def sablonlari_bol(sablonlar: list[Sablon], seed: int) -> dict[str, dict[str, list[Sablon]]]:
    """Her alt-havuzun şablonlarını ayrık olarak (train, validation, test) bölümlerine dağıtır.

    Toplamda ≥%15 şablon yalnız testte, ≥%8 şablon yalnız doğrulamada kalır.
    """
    rng = random.Random(seed ^ 0x5F3759DF)
    gruplar: dict[str, list[Sablon]] = {}
    for s in sablonlar:
        gruplar.setdefault(s.havuz, []).append(s)

    sonuc: dict[str, dict[str, list[Sablon]]] = {"train": {}, "validation": {}, "test": {}}
    for havuz, liste in sorted(gruplar.items()):
        sirali = list(liste)
        rng.shuffle(sirali)
        m = len(sirali)
        n_test = max(1, round(m * 0.18))
        n_val = max(1, round(m * 0.12))
        if m - n_test - n_val < 2:
            n_val = 1
            n_test = 1
        sonuc["test"][havuz] = sirali[:n_test]
        sonuc["validation"][havuz] = sirali[n_test : n_test + n_val]
        sonuc["train"][havuz] = sirali[n_test + n_val :]
    return sonuc


def _hedef_sayilari(toplam: int) -> dict[str, int]:
    """`HAVUZ_PAYLARI` oranlarına göre tam `toplam` satırlık tamsayı hedefleri hesaplar."""
    taban = sum(HAVUZ_PAYLARI.values())
    ham = {h: (pay * toplam) / taban for h, pay in HAVUZ_PAYLARI.items()}
    tam = {h: int(v) for h, v in ham.items()}
    fark = toplam - sum(tam.values())
    if fark > 0:
        sirali = sorted(HAVUZ_PAYLARI, key=lambda h: -(ham[h] - tam[h]))
        for h in sirali[:fark]:
            tam[h] += 1
    return tam


def uret_kaynak_f(
    seed: int = 4401,
    n_train: int = 28000,
    n_val: int = 1000,
    n_test: int = 1000,
    haric_md5: set[str] | None = None,
    haric_4gram: set[str] | None = None,
) -> tuple[dict[str, list[dict]], Counter]:
    """Kaynak F için (bolumler, elenen_sayaci) döndürür."""
    if haric_md5 is None:
        haric_md5 = O.haric_md5_yukle()
    if haric_4gram is None:
        haric_4gram = O.haric_4gram_yukle()

    rng = random.Random(seed)
    sablonlar = tum_sablonlar()
    bolunmus = sablonlari_bol(sablonlar, seed)

    gorulen_girdi: set[str] = set()
    gorulen_girdi_ozet: set[str] = set()
    gorulen_poz_hedef: set[str] = set()
    elenen: Counter = Counter()

    bolumler: dict[str, list[dict]] = {"train": [], "validation": [], "test": []}
    hedefler = {"test": _hedef_sayilari(n_test), "validation": _hedef_sayilari(n_val), "train": _hedef_sayilari(n_train)}

    # Test -> validation -> train sırasıyla üret: test/val hiçbir zaman tükenmez, ayrılık garanti!
    for bolum in ("test", "validation", "train"):
        satirlar: list[dict] = []
        bolum_toplam = sum(hedefler[bolum].values())
        sablon_tavan = max(25, int(bolum_toplam * 0.012)) if bolum == "train" else max(50, bolum_toplam)
        sablon_say: Counter = Counter()

        for havuz, hedef in hedefler[bolum].items():
            havuz_sablonlari = bolunmus[bolum][havuz]
            uretilen = 0
            deneme = 0
            max_deneme = max(4000, hedef * 40)
            s_idx = 0

            while uretilen < hedef and deneme < max_deneme:
                deneme += 1
                sb = havuz_sablonlari[s_idx % len(havuz_sablonlari)]
                s_idx += 1
                if bolum == "train" and sablon_say[sb.kimlik] >= sablon_tavan:
                    uygun = [x for x in havuz_sablonlari if sablon_say[x.kimlik] < sablon_tavan]
                    if not uygun:
                        break
                    sb = uygun[deneme % len(uygun)]

                g, h = sb.uret(rng)
                if g in gorulen_girdi:
                    elenen["yinelenen_girdi"] += 1
                    continue
                go = O.ozet(g)
                if go in gorulen_girdi_ozet:
                    elenen["yinelenen_girdi_ozet"] += 1
                    continue
                pozitif = g != h
                if pozitif and h in gorulen_poz_hedef:
                    elenen["yinelenen_poz_hedef"] += 1
                    continue
                if V2.telefon_satiri_belirsiz(g, h):
                    elenen["belirsiz_telefon"] += 1
                    continue
                ok, neden = O.satir_gecerli_mi(g, h, haric_md5, haric_4gram, koru_zorunlu=True)
                if not ok:
                    elenen[neden] += 1
                    continue

                gorulen_girdi.add(g)
                gorulen_girdi_ozet.add(go)
                if pozitif:
                    gorulen_poz_hedef.add(h)
                sablon_say[sb.kimlik] += 1
                satirlar.append({
                    "girdi": g,
                    "hedef": h,
                    "kategori": sb.kategori,
                    "sablon": sb.kimlik,
                })
                uretilen += 1

            if uretilen < hedef:
                elenen[f"eksik_{bolum}_{havuz}"] += hedef - uretilen

        rng.shuffle(satirlar)
        bolumler[bolum] = satirlar

    return bolumler, elenen


def main() -> None:
    ap = argparse.ArgumentParser(description="Megazeka-Sayı v4 Kaynak F (v3 hata onarımı) üreteci")
    ap.add_argument("--seed", type=int, default=4401)
    ap.add_argument("--out", type=Path, default=KOK / "data" / "v4")
    ap.add_argument("--train", type=int, default=28000)
    ap.add_argument("--validation", type=int, default=1000)
    ap.add_argument("--test", type=int, default=1000)
    args = ap.parse_args()

    haric_md5 = O.haric_md5_yukle()
    haric_4gram = O.haric_4gram_yukle()

    bolumler, elenen = uret_kaynak_f(
        seed=args.seed,
        n_train=args.train,
        n_val=args.validation,
        n_test=args.test,
        haric_md5=haric_md5,
        haric_4gram=haric_4gram,
    )

    out_dir: Path = args.out
    out_dir.mkdir(parents=True, exist_ok=True)
    for b in ("train", "validation", "test"):
        O.yaz_jsonl(out_dir / f"f-{b}.jsonl", bolumler[b])

    rapor = O.kaynak_raporu("f", bolumler, haric_md5, haric_4gram, min_sablon=220)
    alt_dagilim = {}
    for b, rows in bolumler.items():
        alt_dagilim[b] = dict(sorted(Counter(r["sablon"].split("-")[1] for r in rows).items()))
    rapor["alt_olgu_dagilimi"] = alt_dagilim
    rapor["elenen"] = dict(sorted(elenen.items()))
    rapor["seed"] = args.seed

    (out_dir / "f-rapor.json").write_text(
        json.dumps(rapor, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(json.dumps(rapor, ensure_ascii=False, indent=2))
    if not rapor["hepsi_gecti"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
