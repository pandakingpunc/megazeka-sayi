"""Megazeka-Sayı v4 · Kaynak H: Modern Türkçe alanları, Whisper/ASR akışı ve çok cümleli dikte.

Alt olgular (docs/SPEC-v4-veri.md):
  H1  Finans, ekonomi, piyasa, e-ticaret, fatura, yarı-normalleşmiş finans ASR (~7.500 train)
  H2  Teknoloji, yazılım, donanım, internet, elektrik (~5.500 train)
  H3  Haber, hava durumu, sağlık, spor, trafik, resmî/eğitim (~6.500 train)
  H4  Whisper/ASR konuşma akışı: tekrar, düzeltme, dolgu sözcükleri + negatif konuşma dili (~6.500 train)
  H5  Çok cümleli dikte pasajları (2–3 kısa cümle, <= 180 bayt) (~6.000 train)

Kullanım:
  python training/v4_modern_asr.py --seed 4403 --out data/v4 --train 32000 --validation 1200 --test 1200
"""
from __future__ import annotations

import argparse
import calendar
import json
import random
import re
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
from megazeka_sayi.turkce import lower_tr, written_suffix  # noqa: E402
from v4_ortak import (  # noqa: E402
    ae,
    bas_harf,
    cek_tr,
    duzlestir_bicim,
    ek_parcasi,
    haric_4gram_yukle,
    haric_md5_yukle,
    iyelik_hal,
    kaynak_raporu,
    para_tl,
    satir_gecerli_mi,
    son_unlu,
    yaz_jsonl,
)

# ======================================================================================
# Sabitler ve zengin Türkçe bağlam sözlükleri
# ======================================================================================

ALT_KOTALAR = {
    "h1": 7500,
    "h2": 5500,
    "h3": 6500,
    "h4": 6500,
    "h5": 6000,
}

ZAMANLAR = [
    "bugün", "yarın", "dün", "bu sabah", "akşamüstü", "geçen hafta", "bu ay",
    "gelecek ay", "hafta sonu", "sabahleyin", "öğleden sonra", "gece yarısı",
    "pazartesi", "salı günü", "çarşamba günü", "perşembe günü", "cuma akşamı",
    "ayın başında", "yıl sonunda", "ilk çeyrekte", "son raporda", "dün akşam",
    "bu hafta", "geçen ay", "ikinci çeyrekte", "bugün öğlen", "sabah erkenden",
]
SEHIRLER_DA = [
    "İstanbul'da", "Ankara'da", "İzmir'de", "Bursa'da", "Antalya'da", "Adana'da",
    "Konya'da", "Kayseri'de", "Eskişehir'de", "Trabzon'da", "Samsun'da", "Mersin'de",
    "Erzurum'da", "Kocaeli'de", "Muğla'da", "Aydın'da", "Bolu'da", "Van'da",
    "Gaziantep'te", "Denizli'de", "Malatya'da", "Sakarya'da", "Sivas'ta", "Edirne'de",
]
KISILER = [
    "Ahmet", "Mehmet", "Ayşe", "Fatma", "Zeynep", "Elif", "Can", "Emre",
    "Selin", "Deniz", "Burak", "Ece", "Mert", "Derya", "Kaan", "İrem",
    "Hakan", "Pınar", "Murat", "Seda", "Yusuf", "Gizem", "Oğuz", "Buse",
    "Tarık", "Nazlı", "Cem", "Aslı", "Kerem", "Melis", "Onur", "Tuğçe",
]
KISILER_LOC = [
    "Ahmet", "Mehmet", "Ayşe", "Zeynep", "Elif", "Can", "Emre", "Selin",
    "Deniz", "Burak", "Ece", "Mert", "Derya", "Kaan", "Hakan", "Pınar",
    "Murat", "Seda", "Yusuf", "Gizem", "Oğuz", "Buse", "Kerem", "Melis",
]
URUNLER = [
    "telefon", "bilgisayar", "televizyon", "buzdolabı", "çamaşır makinesi",
    "tablet", "kulaklık", "monitör", "klavye", "çanta", "mont", "ayakkabı",
    "koltuk", "süpürge", "kahve makinesi", "yazıcı", "akıllı saat", "klima",
    "bulaşık makinesi", "oyun konsolu", "fotoğraf makinesi", "mikrodalga fırın",
    "modem", "kamera", "bisiklet", "hoparlör", "projeksiyon cihazı", "tarayıcı",
]
DONANIMLAR = [
    "laptop", "masaüstü bilgisayar", "dizüstü bilgisayar", "tablet", "akıllı telefon",
    "iş istasyonu", "oyun bilgisayarı", "mini bilgisayar", "ev sunucusu",
    "kayıt cihazı", "medya oynatıcı", "ağ cihazı", "test sistemi", "ofis bilgisayarı",
]
SIRKET_ISIMLERI = [
    "şirket", "banka", "holding", "kurum", "mağaza", "platform", "ajans",
    "üretici", "belediye", "bakanlık", "hastane", "fakülte", "kooperatif",
    "vakıf", "dernek", "yatırım fonu", "girişim", "fabrika", "operatör",
]
YERLER = [
    "ofiste", "evde", "şubede", "mağazada", "depoda", "serviste", "laboratuvarda",
    "salonda", "fabrikada", "merkezde", "stüdyoda", "kampüste", "bahçede", "markette",
]
BANKA_KONU = [
    "konut kredisi", "ihtiyaç kredisi", "taşıt kredisi", "ticari kredi",
    "vadeli mevduat", "katılım hesabı", "kredi kartı", "yatırım hesabı",
]
EYLEM_GORUS = [
    "görünüyor", "kaydedildi", "paylaşıldı", "açıklandı", "belirlendi",
    "listelendi", "güncellendi", "bildirildi", "yayımlandı", "duyuruldu",
]
AYLAR = V.AYLAR
AY_EKLERI_GUVENLI = {
    "Ocak": ["bulunma"],
    "Şubat": ["bulunma"],
    "Mart": ["bulunma"],
    "Nisan": ["bulunma"],
    "Mayıs": ["bulunma"],
    "Haziran": ["bulunma"],
    "Temmuz": ["bulunma"],
    "Ağustos": ["bulunma"],
    "Eylül": ["bulunma"],
    "Ekim": ["bulunma"],
    "Kasım": ["bulunma"],
    "Aralık": ["bulunma"],
}
DOVIZ_BIRIM = ["dolar", "avro", "euro", "sterlin"]
KURUS_HAVUZ = [5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80, 85, 90, 95, 99]
TAM_KUCUK_TAKSIT = [2, 3, 4, 5, 6, 7, 8, 9]
TAM_BUYUK_TAKSIT = [10, 12, 14, 15, 16, 18, 20, 24, 30, 36]
SAAT_EK_KONU = ["toplantı", "ders", "randevu", "yayın", "uçuş", "sunum", "görüşme", "sınav", "eğitim", "servis", "film", "etkinlik"]
ES_MEKAN = ["masanın", "dolabın", "koltuğun", "kitabın", "defterin", "sehpanın", "sandalyenin", "rafın", "tezgâhın", "halının"]
ES_NESNE = ["anahtar", "kalem", "dosya", "fatura", "defter", "kart", "cüzdan", "gözlük", "şarj kablosu", "zarf", "not kâğıdı", "çanta"]

TEKNIK_KISALT = {
    "GB": ("GB", "gigabayt", "gigabayt"),
    "MB": ("MB", "megabayt", "megabayt"),
    "TB": ("TB", "terabayt", "terabayt"),
    "Hz": ("Hz", "hertz", "hertz"),
    "MHz": ("MHz", "megahertz", "megahertz"),
    "kHz": ("kHz", "kilohertz", "kilohertz"),
    "W": ("W", "vat", "vat"),
    "kW": ("kW", "kilovat", "kilovat"),
    "V": ("V", "volt", "volt"),
    "kWh": ("kWh", "kilovatsaat", "kilovatsaat"),
    "kg": ("kg", "kilogram", "kilogram"),
    "g": ("g", "gram", "gram"),
    "mg": ("mg", "miligram", "miligram"),
    "km": ("km", "kilometre", "kilometre"),
    "m": ("m", "metre", "metre"),
    "cm": ("cm", "santimetre", "santimetre"),
    "mm": ("mm", "milimetre", "milimetre"),
    "L": ("L", "litre", "litre"),
    "mL": ("mL", "mililitre", "mililitre"),
    "m2": ("m²", "metrekare", "metrekare"),
    "m3": ("m³", "metreküp", "metreküp"),
    "km2": ("km²", "kilometrekare", "kilometrekare"),
    "C": ("°C", "derece", "derece santigrat"),
}

# Hedef düzleştirmede özgün büyük harfi korunacak kısaltmalar
_KORU_KISALTMA = {
    "tl": "TL", "gb": "GB", "mb": "MB", "tb": "TB", "hz": "Hz",
    "mhz": "MHz", "khz": "kHz", "w": "W", "kw": "kW", "v": "V",
    "kwh": "kWh", "l": "L", "ml": "mL", "°c": "°C",
}
_AY_BUYUK_HARITA = {lower_tr(a): a for a in AYLAR}
_KISALTMA_RE = re.compile(
    r"(?<![A-Za-zÇĞİÖŞÜçğıöşü])(tl|gb|mb|tb|hz|mhz|khz|kwh|kw|ml|°c|w|v|l)(?='|\s|$)",
    re.IGNORECASE,
)
_TARIH_AY_RE = re.compile(
    r"(\b\d{1,2}\s+)(" + "|".join(re.escape(lower_tr(a)) for a in AYLAR) + r")(?='|\s|$)"
)


# ======================================================================================
# Düşük düzey Türkçe yardımcı kurucular
# ======================================================================================

def _sec(rng: random.Random, seq):
    return seq[rng.randrange(len(seq))]


def _kota(toplam: int, agirlik: dict[str, int]) -> dict[str, int]:
    t = sum(agirlik.values())
    ham = {k: toplam * w / t for k, w in agirlik.items()}
    sonuc = {k: int(v) for k, v in ham.items()}
    kalan = toplam - sum(sonuc.values())
    for k in sorted(ham, key=lambda x: (-(ham[x] - sonuc[x]), x))[:kalan]:
        sonuc[k] += 1
    return sonuc


def _duzlestir_hedef(metin: str) -> str:
    """Küçük harfli düz ASR modunda hedefi düzleştirir; TDK birim kısaltmalarını, sıra noktalarını ve belirli tarih ay adlarını korur."""
    # Sıra sayısının noktasını düzleştirmeden önce koru (ör. 15. katta, 12. maddenin, 90. dakikada)
    korunmus = re.sub(r"\b(\d+)\.(?=\s+[A-Za-zÇĞİÖŞÜçğıöşü])", r"\1qzsirazq", metin)
    s = duzlestir_bicim(korunmus)
    s = s.replace("qzsirazq", ".")
    # Kısaltmaların özgün büyük harfini geri koy (yalnız sayı/rakam veya kesme komşusunda ya da bağımsız birim)
    def _kis_rep(m: re.Match) -> str:
        k = lower_tr(m.group(1))
        once = s[: m.start()]
        # Tek harfli w/v/l yalnız öncesinde rakam varsa kısaltma kabul et
        if k in {"w", "v", "l"}:
            if not re.search(r"\d\s*$", once):
                return m.group(1)
        return _KORU_KISALTMA[k]

    s = _KISALTMA_RE.sub(_kis_rep, s)
    # Belirli tarih: gün + ay adı büyük harfle yazılır (15 Mayıs, 14 Ocak'ta)
    s = _TARIH_AY_RE.sub(lambda m: m.group(1) + _AY_BUYUK_HARITA[m.group(2)], s)
    return s


def _bicimle(
    rng: random.Random,
    girdi: str,
    hedef: str,
    noktalama: str = ".",
    duz_orani: float = 0.55,
) -> tuple[str, str]:
    """Yaklaşık %55 küçük harf düz ASR, %45 büyük harf + noktalı."""
    if rng.random() < duz_orani:
        if girdi == hedef:
            d = _duzlestir_hedef(girdi)
            return d, d
        g = _duzlestir_hedef(girdi) if re.search(r"\d\s*(?:TL|GB|MB|TB|Hz|MHz|kHz|W|kW|V|kWh|L|mL|°C)\b", girdi) else duzlestir_bicim(girdi)
        h = _duzlestir_hedef(hedef)
        return g, h
    g = bas_harf(girdi.strip())
    h = bas_harf(hedef.strip())
    if g and g[-1] not in ".?!":
        g += noktalama
    if h and h[-1] not in ".?!":
        h += noktalama
    return g, h


def _ondalik(tam: int, kesir: str, bucuk: bool = False, ek: str | None = None) -> tuple[str, str]:
    v = V.kur_ondalik(tam, kesir, bucuk=bucuk, ek=ek)
    return v.sozlu, v.yazili


def _ondalik_cift_kesir(rng: random.Random, lo: int, hi: int) -> tuple[str, str, int, str]:
    tam = rng.randint(lo, hi)
    kesir = f"{rng.randint(1, 99):02d}"
    g, h = _ondalik(tam, kesir, bucuk=False)
    return g, h, tam, kesir


def _yuzde(tam: int, kesir: str = "", bucuk: bool = False, ek: str | None = None) -> tuple[str, str]:
    v = V.kur_yuzde(tam, kesir, bucuk=bucuk, ek=ek)
    return v.sozlu, v.yazili


def _birim_kisalt(
    tam: int,
    kod: str,
    kesir: str = "",
    bucuk: bool = False,
    ek: str | None = None,
    varyant: bool = False,
) -> tuple[str, str]:
    kis, kan, soz_ad = TEKNIK_KISALT[kod]
    if kod == "kg" and varyant:
        birim_soz = "kilo"
    elif kod == "cm" and varyant:
        birim_soz = "santim"
    elif kod == "kWh" and varyant:
        birim_soz = "kilovat saat"
    else:
        birim_soz = soz_ad
    num_soz = " ".join(S.ondalik_kelimeleri(tam, kesir, bucuk)) if kesir else S.sayi_oku(tam)
    num_yaz = S.yaz_ondalik(tam, kesir) if kesir else S.yaz_sayi(tam)
    if ek:
        soz_son = birim_soz.split()[-1]
        if kod == "kWh":
            yaz_ek = cek_tr("saat", ek)[1]
            soz_ek = cek_tr("saat", ek)[1]
        else:
            yaz_ek = written_suffix(kan, ek)
            soz_ek = written_suffix(soz_son, ek)
        return f"{num_soz} {birim_soz}{soz_ek}", f"{num_yaz} {kis}'{yaz_ek}"
    return f"{num_soz} {birim_soz}", f"{num_yaz} {kis}"


def _birim_sozcuk(
    tam: int,
    birim: str,
    kesir: str = "",
    bucuk: bool = False,
    ek: str | None = None,
) -> tuple[str, str]:
    num_soz = " ".join(S.ondalik_kelimeleri(tam, kesir, bucuk)) if kesir else S.sayi_oku(tam)
    num_yaz = S.yaz_ondalik(tam, kesir) if kesir else S.yaz_sayi(tam)
    if ek:
        ek_p = ek_parcasi(birim, ek)
        return f"{num_soz} {birim}{ek_p}", f"{num_yaz} {birim}{ek_p}"
    return f"{num_soz} {birim}", f"{num_yaz} {birim}"


def _buyuk_para(tam: int, kesir: str, olcek: str, para: str, bucuk: bool = False, ek: str | None = None) -> tuple[str, str]:
    num_soz = " ".join(S.ondalik_kelimeleri(tam, kesir, bucuk)) if kesir else S.sayi_oku(tam)
    num_yaz = S.yaz_ondalik(tam, kesir) if kesir else S.yaz_sayi(tam)
    if para == "TL":
        if ek:
            yaz_ek = ek_parcasi("tele", ek)
            soz_ek = ek_parcasi("lira", ek)
            return f"{num_soz} {olcek} lira{soz_ek}", f"{num_yaz} {olcek} TL'{yaz_ek}"
        return f"{num_soz} {olcek} lira", f"{num_yaz} {olcek} TL"
    if ek:
        ek_p = ek_parcasi(para, ek)
        return f"{num_soz} {olcek} {para}{ek_p}", f"{num_yaz} {olcek} {para}{ek_p}"
    return f"{num_soz} {olcek} {para}", f"{num_yaz} {olcek} {para}"


def _para_doviz(miktar: int, birim: str, ek: str | None = None) -> tuple[str, str]:
    if birim == "TL":
        h, g = para_tl(miktar, None, ek)
        return g, h
    num_soz = S.sayi_oku(miktar)
    num_yaz = S.yaz_sayi(miktar)
    if ek:
        ek_p = ek_parcasi(birim, ek)
        return f"{num_soz} {birim}{ek_p}", f"{num_yaz} {birim}{ek_p}"
    return f"{num_soz} {birim}", f"{num_yaz} {birim}"


def _saat_ifad(h: int, m: int = 0, bucuk: bool = False, ek: str | None = None) -> tuple[str, str]:
    bicim = "tam" if m == 0 else "dk"
    v = V.kur_saat(h, m, bucuk=bucuk, bicim=bicim, ek=ek)
    return v.sozlu, v.yazili


def _tarih_guvenli(rng: random.Random, yilli: bool | None = None, ekli: bool | None = None) -> tuple[str, str]:
    ay = rng.randint(1, 12)
    ay_ad = AYLAR[ay - 1]
    yil = rng.randint(2015, 2035)
    gun = rng.randint(2, calendar.monthrange(yil, ay)[1])
    if yilli is None:
        yilli = rng.random() < 0.55
    if ekli is None:
        ekli = rng.random() < 0.6
    if yilli:
        ek = _sec(rng, ["bulunma", "ayrilma", "bulunma_ki"]) if ekli else None
        v = V.kur_tarih(gun, ay, yil, ek=ek, ay_buyuk=False)
        return v.sozlu, v.yazili
    if ekli:
        ek = _sec(rng, AY_EKLERI_GUVENLI[ay_ad])
        v = V.kur_tarih(gun, ay, None, ek=ek, ay_buyuk=False)
        return v.sozlu, v.yazili
    v = V.kur_tarih(gun, ay, None, ek=None, ay_buyuk=False)
    return v.sozlu, v.yazili


def _gruplu_yari(n: int) -> str:
    toks = []
    for deger, ad in S.BASAMAKLAR:
        g, n = divmod(n, deger)
        if g:
            toks.append("bin" if (ad == "bin" and g == 1) else f"{g} {ad}")
    if n:
        toks.append(str(n))
    return " ".join(toks)


def _ayin_gunu(gun: int, hal: str) -> tuple[str, str]:
    yaz, soz = iyelik_hal(gun, hal)
    return soz, yaz


# ======================================================================================
# Şablon yapısı
# ======================================================================================

@dataclass(frozen=True)
class Sablon:
    id: str
    alt: str
    kategori: str
    uret: Callable[[random.Random], tuple[str, str]]
    negatif: bool = False


def _ekle_liste(hedef: list[Sablon], alt: str, kalemler: list[tuple[str, Callable, bool]]) -> None:
    bas = sum(1 for s in hedef if s.alt == alt) + 1
    for i, (kat, fn, neg) in enumerate(kalemler):
        hedef.append(Sablon(f"v4h-{alt}-{bas + i:03d}", alt, kat, fn, neg))


# ======================================================================================
# H1 · Finans, ekonomi, piyasa, e-ticaret, fatura (~7.500 train)
# ======================================================================================

def _h1_sablonlari() -> list[Sablon]:
    s: list[Sablon] = []

    def doviz_kur(rng):
        ad = _sec(rng, DOVIZ_BIRIM)
        lo, hi = (30, 52) if ad != "sterlin" else (38, 64)
        g, h, _, _ = _ondalik_cift_kesir(rng, lo, hi)
        z = _sec(rng, ZAMANLAR)
        kalip = _sec(rng, [
            (f"{ad} {g}", f"{ad} {h}"),
            (f"{z} {ad} {g} oldu", f"{z} {ad} {h} oldu"),
            (f"serbest piyasada {ad} {g}", f"serbest piyasada {ad} {h}"),
            (f"güncel {ad} satış fiyatı {g}", f"güncel {ad} satış fiyatı {h}"),
            (f"bankada {ad} alış {g}", f"bankada {ad} alış {h}"),
        ])
        return _bicimle(rng, kalip[0], kalip[1])

    def doviz_kur_ekli(rng):
        ad = _sec(rng, ["dolar", "avro", "sterlin"])
        lo, hi = (30, 52) if ad != "sterlin" else (38, 64)
        tam = rng.randint(lo, hi)
        kesir = f"{rng.randint(10, 99):02d}"
        ek = _sec(rng, ["yonelme", "bulunma", "ayrilma"])
        g, h = _ondalik(tam, kesir, ek=ek)
        fiil = {"yonelme": "çıktı", "bulunma": "sabit kaldı", "ayrilma": "geriledi"}[ek]
        z = _sec(rng, ["bugün", "sabah", "öğlen", "dün", "hafta başında"])
        return _bicimle(rng, f"{z} {ad} {g} {fiil}", f"{z} {ad} {h} {fiil}")

    def enflasyon_oran(rng):
        donem = _sec(rng, ["yıllık", "aylık", "çekirdek", "üretici", "tüketici", "on iki aylık"])
        dg, dh = ("on iki aylık", "12 aylık") if donem == "on iki aylık" else (donem, donem)
        tam = rng.randint(1, 75) if donem != "aylık" else rng.randint(1, 12)
        kesir = f"{rng.randint(1, 99):02d}"
        g, h = _yuzde(tam, kesir)
        son = _sec(rng, ["", " oldu", " açıklandı", " olarak ölçüldü"])
        return _bicimle(rng, f"{dg} enflasyon {g}{son}", f"{dh} enflasyon {h}{son}")

    def faiz_oran(rng):
        ek = _sec(rng, ["yonelme", "ayrilma", "bulunma"])
        tam = rng.randint(6, 55)
        g, h = _yuzde(tam, ek=ek)
        fiil = {"yonelme": "çıktı", "ayrilma": "düştü", "bulunma": "sabit tutuldu"}[ek]
        tur = _sec(rng, ["politika faizi", "faiz", "mevduat faizi", "kredi faizi", "reeskont faizi", "gecelik faiz"])
        return _bicimle(rng, f"{tur} {g} {fiil}", f"{tur} {h} {fiil}")

    def buyume_oran(rng):
        tam = rng.randint(1, 12)
        kesir = str(rng.randint(1, 9))
        g, h = _yuzde(tam, kesir, bucuk=(kesir == "5" and rng.random() < 0.45))
        etiket = _sec(rng, ["büyüme", "ekonomik büyüme", "ihracat artışı", "sanayi üretimi artışı", "reel büyüme", "üretim artışı"])
        z = _sec(rng, ["yıl genelinde", "ilk çeyrekte", "son dönemde", "bu yıl", "geçen yıl"])
        return _bicimle(rng, f"{z} {etiket} {g}", f"{z} {etiket} {h}")

    def buyume_ekli(rng):
        tam = rng.randint(1, 18)
        kesir = str(rng.randint(1, 9))
        ek = _sec(rng, ["yonelme", "ayrilma"])
        g, h = _yuzde(tam, kesir, ek=ek)
        fiil = "yükseldi" if ek == "yonelme" else "geriledi"
        konu = _sec(rng, ["tahminler", "beklentiler", "öngörüler", "hedefler", "oranlar"])
        return _bicimle(rng, f"{konu} {g} {fiil}", f"{konu} {h} {fiil}")

    def butce_buyuk(rng):
        olcek = _sec(rng, ["milyon", "milyar", "trilyon"])
        para = "TL" if rng.random() < 0.55 else _sec(rng, DOVIZ_BIRIM[:3])
        tam = rng.randint(1, 15) if olcek == "trilyon" else rng.randint(1, 850)
        kesir = _sec(rng, ["", "", str(rng.randint(1, 9))])
        bucuk = kesir == "5" and rng.random() < 0.6
        g, h = _buyuk_para(tam, kesir, olcek, para, bucuk=bucuk)
        ad = _sec(rng, ["yıllık bütçe", "toplam ciro", "yeni yatırım", "ihracat hedefi", "proje tutarı", "fon büyüklüğü", "kamu harcaması"])
        return _bicimle(rng, f"{ad} {g}", f"{ad} {h}")

    def butce_ekli(rng):
        olcek = _sec(rng, ["milyon", "milyar", "trilyon"])
        para = "TL" if rng.random() < 0.55 else _sec(rng, ["dolar", "avro"])
        tam = rng.randint(1, 12) if olcek == "trilyon" else rng.randint(2, 500)
        kesir = _sec(rng, ["", "5", "4", "8", "2"])
        bucuk = kesir == "5" and rng.random() < 0.5
        ek = _sec(rng, ["lik", "ayrilma", "yonelme"])
        g, h = _buyuk_para(tam, kesir, olcek, para, bucuk=bucuk, ek=ek)
        kuyruk = {"lik": "yatırım açıklandı", "ayrilma": "başladı", "yonelme": "ulaştı"}[ek]
        return _bicimle(rng, f"{g} {kuyruk}", f"{h} {kuyruk}")

    def butce_duz_milyon(rng):
        tam = rng.randint(10, 950)
        para = _sec(rng, ["TL", "dolar", "avro"])
        g, h = _buyuk_para(tam, "", "milyon", para)
        sirket = _sec(rng, SIRKET_ISIMLERI)
        fiil = _sec(rng, ["destek aldı", "hibe kazandı", "kaynak aktardı", "bütçe ayırdı"])
        return _bicimle(rng, f"{sirket} {g} {fiil}", f"{sirket} {h} {fiil}")

    def alisveris_kuruslu(rng):
        lira = rng.randint(19, 18999)
        kurus = _sec(rng, KURUS_HAVUZ)
        h, g = para_tl(lira, kurus, None)
        urun = _sec(rng, URUNLER)
        return _bicimle(rng, f"{urun} fiyatı {g}", f"{urun} fiyatı {h}")

    def fatura_kuruslu(rng):
        lira = rng.randint(85, 8900)
        kurus = _sec(rng, KURUS_HAVUZ)
        h, g = para_tl(lira, kurus, None)
        tur = _sec(rng, ["elektrik faturası", "doğal gaz faturası", "su faturası", "internet faturası", "telefon faturası", "apartman aidatı", "site aidatı"])
        return _bicimle(rng, f"bu ayki {tur} {g} geldi", f"bu ayki {tur} {h} geldi")

    def sepet_indirim(rng):
        tam = rng.randint(5, 75)
        g, h = _yuzde(tam)
        yer = _sec(rng, ["sepette", "kasada", "ikinci üründe", "online alışverişte", "mobil uygulamada", "tüm ürünlerde", "sezon sonunda"])
        urun = _sec(rng, ["", " " + _sec(rng, URUNLER) + " ürünlerinde"])
        return _bicimle(rng, f"{yer}{urun} {g} indirim var", f"{yer}{urun} {h} indirim var")

    def indirim_kdv_soru(rng):
        tam = rng.randint(5, 70)
        g, h = _yuzde(tam)
        urun = _sec(rng, URUNLER)
        return _bicimle(rng, f"bu {urun} için {g} indirim geçerli mi", f"bu {urun} için {h} indirim geçerli mi", noktalama="?")

    def taksit_buyuk(rng):
        n = _sec(rng, TAM_BUYUK_TAKSIT)
        soz, yaz = S.sayi_oku(n), S.yaz_sayi(n)
        urun = _sec(rng, URUNLER)
        kalip = _sec(rng, [
            (f"{urun} için {soz} taksit yapılıyor", f"{urun} için {yaz} taksit yapılıyor"),
            (f"{urun} ödemesi {soz} taksit olarak bölündü", f"{urun} ödemesi {yaz} taksit olarak bölündü"),
            (f"kampanya kapsamında {urun} alımında {soz} taksit imkânı var", f"kampanya kapsamında {urun} alımında {yaz} taksit imkânı var"),
            (f"kartla {urun} alışverişinde {soz} taksit seçeneği", f"kartla {urun} alışverişinde {yaz} taksit seçeneği"),
        ])
        return _bicimle(rng, kalip[0], kalip[1])

    def taksit_kucuk_neg(rng):
        n = _sec(rng, TAM_KUCUK_TAKSIT)
        soz = S.sayi_oku(n)
        urun = _sec(rng, URUNLER)
        yer = _sec(rng, ["mağazada", "sitede", "uygulamada", "şubede", "kasada"])
        kalip = _sec(rng, [
            f"{yer} {urun} için {soz} taksit seçeneği var",
            f"{urun} alımında sadece {soz} taksit yapılabiliyor",
            f"kredi kartıyla {urun} için {soz} taksit seçtim",
            f"vade farksız {soz} taksit ile {urun} aldım",
        ])
        return _bicimle(rng, kalip, kalip)

    def altin_fiyat(rng):
        tur = _sec(rng, ["çeyrek altın", "yarım altın", "tam altın", "cumhuriyet altını", "gram altın"])
        if tur == "çeyrek altın":
            lira = rng.randint(4500, 7200)
        elif tur == "yarım altın":
            lira = rng.randint(9000, 14500)
        elif tur == "gram altın":
            lira = rng.randint(2800, 4600)
        else:
            lira = rng.randint(18500, 29000)
        h, g = para_tl(lira, None, None)
        yer = _sec(rng, ["", "kapalıçarşıda ", "kuyumcuda ", "serbest piyasada ", "ekranda "])
        return _bicimle(rng, f"{yer}{tur} {g}", f"{yer}{tur} {h}")

    def altin_ekli(rng):
        tur = _sec(rng, ["çeyrek altın", "yarım altın", "gram altın"])
        lira = {"çeyrek altın": 5400, "yarım altın": 10800, "gram altın": 3300}[tur] + rng.randint(-600, 1200)
        ek = _sec(rng, ["yonelme", "ayrilma", "bulunma"])
        h, g = para_tl(lira, None, ek)
        fiil = {"yonelme": "çıktı", "ayrilma": "başlıyor", "bulunma": "işlem görüyor"}[ek]
        return _bicimle(rng, f"{tur} {g} {fiil}", f"{tur} {h} {fiil}")

    def yari_binli_tl(rng):
        binlik = rng.randint(2, 180)
        kalan = rng.choice(list(range(100, 999, 50)))
        toplam = binlik * 1000 + kalan
        g = _gruplu_yari(toplam) + " lira"
        h = f"{S.yaz_sayi(toplam)} TL"
        urun = _sec(rng, URUNLER)
        ad = _sec(rng, ["fiyatı", "ücreti", "maliyeti", "teklifi", "tutarı"])
        return _bicimle(rng, f"{urun} {ad} {g}", f"{urun} {ad} {h}")

    def yari_bitisik_rakam_tl(rng):
        toplam = rng.randint(1100, 350000)
        ek = _sec(rng, [None, None, "yonelme", "ayrilma", "lik"])
        if ek:
            h, _ = para_tl(toplam, None, ek)
            g = f"{toplam} lira{ek_parcasi('lira', ek)}"
            kuyruk = {"yonelme": "satıldı", "ayrilma": "düştü", "lik": "bütçe ayrıldı"}[ek]
            return _bicimle(rng, f"{g} {kuyruk}", f"{h} {kuyruk}")
        return _bicimle(rng, f"toplam tutar {toplam} lira", f"toplam tutar {S.yaz_sayi(toplam)} TL")

    def yari_yuzde(rng):
        tam = rng.randint(1, 80)
        kesir = _sec(rng, ["", "", str(rng.randint(1, 9)), f"{rng.randint(1, 9)}5"])
        if kesir:
            g, h = f"yüzde {tam},{kesir}", f"%{tam},{kesir}"
        else:
            g, h = f"yüzde {tam}", f"%{tam}"
        ad = _sec(rng, ["yıllık oran", "komisyon", "indirim", "artış", "vergi oranı", "faiz", "büyüme tahmini"])
        return _bicimle(rng, f"{ad} {g} olarak hesaplandı", f"{ad} {h} olarak hesaplandı")

    def yari_bucuk_milyon(rng):
        tam = rng.randint(1, 60)
        olcek = _sec(rng, ["milyon", "milyar"])
        para = _sec(rng, ["TL", "dolar", "avro"])
        soz_para = "lira" if para == "TL" else para
        ad = _sec(rng, ["bütçe", "yatırım", "ciro", "fon", "ödenek"])
        return _bicimle(rng, f"{tam} buçuk {olcek} {soz_para} {ad}", f"{tam},5 {olcek} {para} {ad}")

    def yari_aralik_tl(rng):
        a = rng.randint(10, 65) * 1000 + rng.choice([0, 250, 500, 750])
        b = a + rng.randint(2, 25) * 1000
        g = f"{a} liradan {b} liraya"
        h = f"{S.yaz_sayi(a)} TL'den {S.yaz_sayi(b)} TL'ye"
        ad = _sec(rng, ["kira", "maaş", "fiyat", "ücret", "bütçe", "aidat"])
        return _bicimle(rng, f"{ad} {g} yükseldi", f"{ad} {h} yükseldi")

    def idempotent_finans_neg(rng):
        lira = rng.randint(120, 185000)
        kurus = _sec(rng, [None, 25, 50, 75, 90, 99])
        h, _ = para_tl(lira, kurus, None)
        urun = _sec(rng, URUNLER)
        ey = _sec(rng, EYLEM_GORUS)
        metin = _sec(rng, [
            f"{urun} faturası {h} olarak {ey}",
            f"ödeme ekranında {urun} tutarı {h} yazıyor",
            f"hesaptan {urun} için {h} kesinti yapıldı",
        ])
        return _bicimle(rng, metin, metin)

    def sayisiz_finans_neg(rng):
        z = _sec(rng, ZAMANLAR)
        sh = _sec(rng, SIRKET_ISIMLERI)
        kr = _sec(rng, BANKA_KONU)
        metin = _sec(rng, [
            f"{z} {sh} tarafından {kr} raporu yayımlandı",
            f"{z} liranın değeri {sh} gündeminde tartışıldı",
            f"{kr} başvuruları {z} sistem üzerinden alındı",
            f"enflasyon beklentisi {z} piyasalarda yakından izlendi",
            f"dolar kuru hakkında {sh} yeni açıklama yaptı",
            f"fatura ödemeleri {z} otomatik talimata bağlandı",
        ])
        return _bicimle(rng, metin, metin)

    def fiyat_fark_tl(rng):
        a = rng.randint(120, 9000)
        b = a + rng.randint(30, 3500)
        ha, ga = para_tl(a, None, "ayrilma")
        hb, gb = para_tl(b, None, "yonelme")
        urun = _sec(rng, URUNLER)
        return _bicimle(rng, f"{urun} {ga} {gb} çıktı", f"{urun} {ha} {hb} çıktı")

    def kdv_haric(rng):
        lira = rng.randint(10, 12000)
        h, g = para_tl(lira, None, None)
        urun = _sec(rng, URUNLER)
        return _bicimle(rng, f"{urun} hizmet bedeli {g} artı vergi", f"{urun} hizmet bedeli {h} artı vergi")

    def maas_zam(rng):
        tam = rng.randint(10, 60)
        lira = rng.randint(17000, 95000)
        yg, yh = _yuzde(tam)
        ph, pg = para_tl(lira, None, None)
        return _bicimle(rng, f"{yg} artışla yeni maaş {pg} oldu", f"{yh} artışla yeni maaş {ph} oldu")

    def euro_dolar_parite(rng):
        kesir = f"{rng.randint(1, 35):02d}"
        g, h = _ondalik(1, kesir)
        z = _sec(rng, ["sabah", "öğlen", "akşam", "bugün", "dün"])
        return _bicimle(rng, f"{z} avro dolar paritesi {g} seviyesinde", f"{z} avro dolar paritesi {h} seviyesinde")

    def kargo_bedeli(rng):
        esik = rng.randint(2, 30) * 100
        kargo = rng.randint(25, 145)
        he, ge = para_tl(esik, None, None)
        hk, gk = para_tl(kargo, None, None)
        return _bicimle(rng, f"{ge} üzeri kargo ücretsiz aksi hâlde {gk}", f"{he} üzeri kargo ücretsiz aksi hâlde {hk}")

    def kurus_kucuk_para(rng):
        kurus = rng.randint(10, 95)
        ek = _sec(rng, [None, "yonelme", "ayrilma"])
        if ek:
            ek_p = ek_parcasi("kuruş", ek)
            g = f"{S.sayi_oku(kurus)} kuruş{ek_p}"
            h = f"{kurus} kuruş{ek_p}"
            kuyruk = "artış yapıldı" if ek == "yonelme" else "fazla değil"
            return _bicimle(rng, f"paket başına {g} {kuyruk}", f"paket başına {h} {kuyruk}")
        return _bicimle(rng, f"işlem ücreti {S.sayi_oku(kurus)} kuruş", f"işlem ücreti {kurus} kuruş")

    def bir_lira_fark(rng):
        h, g = para_tl(1, None, _sec(rng, [None, "lik", "yonelme"]))
        urun = _sec(rng, URUNLER)
        kalip = _sec(rng, [
            f"{urun} kasada sadece {g} fark çıktı",
            f"{urun} poşet ücreti {g} olarak yansıtıldı",
            f"{urun} fiyatına {g} ek ücret kondu",
        ])
        return _bicimle(rng, kalip, kalip.replace(g, h))

    def yari_ekli_bin(rng):
        toplam = rng.randint(3, 95) * 1000 + rng.choice([0, 250, 500, 750])
        ek = _sec(rng, ["yonelme", "ayrilma", "lik"])
        h, _ = para_tl(toplam, None, ek)
        g = f"{_gruplu_yari(toplam)} lira{ek_parcasi('lira', ek)}"
        kuyruk = {"yonelme": "yaklaştı", "ayrilma": "başlıyor", "lik": "harcama yaptık"}[ek]
        return _bicimle(rng, f"kampanya {g} {kuyruk}", f"kampanya {h} {kuyruk}")

    def idempotent_yuzde_neg(rng):
        tam = rng.randint(2, 85)
        kesir = _sec(rng, ["", str(rng.randint(1, 9)), f"{rng.randint(10, 95)}"])
        y = f"%{tam},{kesir}" if kesir else f"%{tam}"
        konu = _sec(rng, ["oran", "indirim", "faiz", "vergi", "artış", "büyüme", "komisyon"])
        ey = _sec(rng, EYLEM_GORUS)
        metin = f"raporda {konu} {y} olarak {ey}"
        return _bicimle(rng, metin, metin)

    def kupon_kodu(rng):
        kod = "".join(rng.choice("0123456789") for _ in range(rng.choice([4, 5, 6])))
        tam = rng.randint(5, 50)
        yg, yh = _yuzde(tam)
        return _bicimle(rng, f"onay kodu {S.rakam_rakam_oku(kod)} ile {yg} indirim kazandınız", f"onay kodu {kod} ile {yh} indirim kazandınız")

    _ekle_liste(s, "h1", [
        ("para", doviz_kur, False),
        ("para", doviz_kur_ekli, False),
        ("yuzde", enflasyon_oran, False),
        ("yuzde", faiz_oran, False),
        ("yuzde", buyume_oran, False),
        ("yuzde", buyume_ekli, False),
        ("buyuk", butce_buyuk, False),
        ("buyuk", butce_ekli, False),
        ("buyuk", butce_duz_milyon, False),
        ("para", alisveris_kuruslu, False),
        ("para", fatura_kuruslu, False),
        ("yuzde", sepet_indirim, False),
        ("yuzde", indirim_kdv_soru, False),
        ("kardinal", taksit_buyuk, False),
        ("negatif_kalip", taksit_kucuk_neg, True),
        ("para", altin_fiyat, False),
        ("para", altin_ekli, False),
        ("yari", yari_binli_tl, False),
        ("yari", yari_bitisik_rakam_tl, False),
        ("yari", yari_yuzde, False),
        ("yari", yari_bucuk_milyon, False),
        ("yari", yari_aralik_tl, False),
        ("negatif_yazili", idempotent_finans_neg, True),
        ("negatif_dogal", sayisiz_finans_neg, True),
        ("para", fiyat_fark_tl, False),
        ("para", kdv_haric, False),
        ("karisik", maas_zam, False),
        ("ondalik", euro_dolar_parite, False),
        ("para", kargo_bedeli, False),
        ("para", kurus_kucuk_para, False),
        ("para", bir_lira_fark, False),
        ("yari", yari_ekli_bin, False),
        ("negatif_yazili", idempotent_yuzde_neg, True),
        ("karisik", kupon_kodu, False),
    ])

    ek_finans_kalip = [
        ("para", "piyasada {z} {dv} {on} işlem gördü"),
        ("para", "ekranlarda {dv} satış fiyatı {on} olarak yazıyor"),
        ("para", "merkez bülteninde {dv} {on} seviyesinde kapandı"),
        ("para", "döviz bürosunda {dv} {on} bozduruldu"),
        ("para", "bugünkü raporda {dv} beklentisi {on} oldu"),
        ("yuzde", "yıllık fiyat artışı {yz} olarak duyuruldu"),
        ("yuzde", "son çeyrekte {ur} maliyetleri {yz} arttı"),
        ("yuzde", "komisyon kesintisi {yz} düzeyinde tutuldu"),
        ("yuzde", "hisseler güne {yz} değer kazancıyla başladı"),
        ("yuzde", "kira artış sınırı {yz} olarak belirlendi"),
        ("yuzde", "kâr marjı bu dönemde {yz} geriledi"),
        ("yuzde", "online {ur} siparişlerinde {yz} nakit iade var"),
        ("yuzde", "peşin alımlarda {yz} ekstra indirim uygulanır"),
        ("para", "{ur} sepet toplamı {tlk} olarak göründü"),
        ("para", "yıllık abonelik ücreti {tlk} oldu"),
        ("para", "{ur} kart ekstresi {tlk} geldi"),
        ("para", "iade edilen {ur} tutarı {tlk} hesaba yattı"),
        ("para", "{ur} peşinatı olarak {tl} ödendi"),
        ("para", "depozito tutarı {tl} olarak belirlendi"),
        ("para", "{ur} servis ücreti {tl} tuttu"),
        ("para", "yeni vergi tutarı {tl} açıklandı"),
        ("buyuk", "{sh} {by} bütçe ayırdı"),
        ("buyuk", "yılın ilk yarısında {by} ihracat yapıldı"),
        ("buyuk", "{sh} {by} altyapı yatırımı planlıyor"),
        ("buyuk", "yeni fabrika için {by} kredi kullanıldı"),
        ("buyuk", "turizm geliri {by} seviyesine ulaştı"),
        ("buyuk", "{sh} piyasa değeri {by} olarak hesaplandı"),
        ("buyuk", "projeye {by} ek kaynak aktarıldı"),
        ("para", "{yr} çeyrek altın {altin_c} satıldı"),
        ("para", "düğün için yarım altın {altin_y} aldık"),
        ("para", "{yr} gram altın {altin_g} gösteriyor"),
        ("para", "eski müşterilere {dv_tam} indirim tanımlandı"),
        ("para", "yurtdışı kargo bedeli {dv_tam} tuttu"),
        ("kardinal", "{sh} {ur} için {tk_b} taksit seçeneği sunuyor"),
        ("kardinal", "bu {ur} alımında {tk_b} taksit geçerli mi"),
        ("yari", "{ur} ilan fiyatı {yr_tl} olarak güncellendi"),
        ("yari", "peşin {ur} satışında {yr_bin} ödeniyor"),
        ("yari", "kampanya {yr_yz} avantaj sağlıyor"),
        ("yari", "bütçe taslağında {yr_ml} ayrıldı"),
        ("yari", "kira bedeli {yr_tl} oldu"),
        ("para", "yeni tarife {tl_den} {tl_ye} yükseldi"),
        ("para", "havale ücreti {tl} olarak çekildi"),
        ("para", "son {ur} alışverişinde {tlk} harcadık"),
        ("para", "hesabımda şu an {tl} kaldı"),
        ("negatif_kalip", "{ur} paketinde sadece {tk_k} taksit var"),
        ("negatif_kalip", "{ur} alırken yalnız {tk_k} taksit seçtim"),
        ("negatif_kalip", "{sh} {tk_k} taksitli ödeme kampanyası başlattı"),
        ("negatif_dogal", "{ur} fatura kesim tarihi {z} değişti"),
        ("negatif_dogal", "{z} piyasalarda işlem hacmi oldukça düşüktü"),
        ("negatif_dogal", "{ur} sepet indirimi ödeme adımında yansıyor"),
        ("negatif_yazili", "{ur} faturasında {id_tl} toplam tutar yazıyor"),
        ("negatif_yazili", "{sh} yıllık artışı {id_yz} olarak duyurdu"),
        ("negatif_yazili", "yatırım bedeli {id_ml} seviyesinde kaldı"),
        ("negatif_yazili", "{yr} ödeme tutarı {id_tl} görünüyor"),
        ("negatif_kalip", "müşteri {ur} için {tk_k} aylık plan istedi"),
        ("negatif_dogal", "{ks} {z} {ur} faturasını zamanında ödedi"),
    ]

    def _yap_finans(kat: str, metin: str) -> Sablon:
        neg = kat.startswith("negatif")
        nok = "?" if metin.endswith("mi") else "."

        def _fn(rng: random.Random) -> tuple[str, str]:
            g = h = metin
            if "{z}" in g:
                v = _sec(rng, ZAMANLAR); g, h = g.replace("{z}", v), h.replace("{z}", v)
            if "{sh}" in g:
                v = _sec(rng, SIRKET_ISIMLERI); g, h = g.replace("{sh}", v), h.replace("{sh}", v)
            if "{ur}" in g:
                v = _sec(rng, URUNLER); g, h = g.replace("{ur}", v), h.replace("{ur}", v)
            if "{yr}" in g:
                v = _sec(rng, YERLER); g, h = g.replace("{yr}", v), h.replace("{yr}", v)
            if "{ks}" in g:
                v = _sec(rng, KISILER_LOC); g, h = g.replace("{ks}", v), h.replace("{ks}", v)
            if "{ks_de}" in g:
                v = _sec(rng, KISILER_LOC)
                bag = f"{v} d{ae(son_unlu(v))}"
                g, h = g.replace("{ks_de}", bag), h.replace("{ks_de}", bag)
            if "{dv}" in g:
                v = _sec(rng, DOVIZ_BIRIM); g, h = g.replace("{dv}", v), h.replace("{dv}", v)
            if "{on}" in g:
                og, oh, _, _ = _ondalik_cift_kesir(rng, 30, 58)
                g, h = g.replace("{on}", og), h.replace("{on}", oh)
            if "{yz}" in g:
                tam = rng.randint(1, 75)
                kesir = _sec(rng, ["", "", str(rng.randint(1, 9)), f"{rng.randint(10, 95)}"])
                yg, yh = _yuzde(tam, kesir, bucuk=(kesir == "5" and rng.random() < 0.45))
                g, h = g.replace("{yz}", yg), h.replace("{yz}", yh)
            if "{tlk}" in g:
                ph, pg = para_tl(rng.randint(49, 14999), _sec(rng, KURUS_HAVUZ), None)
                g, h = g.replace("{tlk}", pg), h.replace("{tlk}", ph)
            if "{tl}" in g:
                ph, pg = para_tl(rng.randint(1, 45000), None, None)
                g, h = g.replace("{tl}", pg), h.replace("{tl}", ph)
            if "{tl_den}" in g:
                a = rng.randint(1000, 35000)
                b = a + rng.randint(250, 12000)
                ha, ga = para_tl(a, None, "ayrilma")
                hb, gb = para_tl(b, None, "yonelme")
                g, h = g.replace("{tl_den}", ga).replace("{tl_ye}", gb), h.replace("{tl_den}", ha).replace("{tl_ye}", hb)
            if "{by}" in g:
                olcek = _sec(rng, ["milyon", "milyar", "trilyon"])
                para = "TL" if rng.random() < 0.55 else _sec(rng, ["dolar", "avro"])
                tam = rng.randint(1, 14) if olcek == "trilyon" else rng.randint(2, 650)
                kesir = _sec(rng, ["", str(rng.randint(1, 9))])
                bg, bh = _buyuk_para(tam, kesir, olcek, para, bucuk=(kesir == "5" and rng.random() < 0.5))
                g, h = g.replace("{by}", bg), h.replace("{by}", bh)
            if "{altin_c}" in g:
                ph, pg = para_tl(rng.randint(4600, 7200), None, None)
                g, h = g.replace("{altin_c}", pg), h.replace("{altin_c}", ph)
            if "{altin_y}" in g:
                ph, pg = para_tl(rng.randint(9200, 14400), None, None)
                g, h = g.replace("{altin_y}", pg), h.replace("{altin_y}", ph)
            if "{altin_g}" in g:
                ph, pg = para_tl(rng.randint(2800, 4600), None, None)
                g, h = g.replace("{altin_g}", pg), h.replace("{altin_g}", ph)
            if "{dv_tam}" in g:
                dg, dh = _para_doviz(rng.randint(10, 950), _sec(rng, DOVIZ_BIRIM))
                g, h = g.replace("{dv_tam}", dg), h.replace("{dv_tam}", dh)
            if "{tk_b}" in g:
                n = _sec(rng, TAM_BUYUK_TAKSIT)
                g, h = g.replace("{tk_b}", S.sayi_oku(n)), h.replace("{tk_b}", S.yaz_sayi(n))
            if "{tk_k}" in g:
                s_n = S.sayi_oku(_sec(rng, TAM_KUCUK_TAKSIT))
                g, h = g.replace("{tk_k}", s_n), h.replace("{tk_k}", s_n)
            if "{yr_tl}" in g:
                n = rng.randint(1200, 290000)
                g, h = g.replace("{yr_tl}", f"{n} lira"), h.replace("{yr_tl}", f"{S.yaz_sayi(n)} TL")
            if "{yr_bin}" in g:
                n = rng.randint(5, 98) * 1000 + rng.choice([250, 500, 750])
                g, h = g.replace("{yr_bin}", f"{_gruplu_yari(n)} lira"), h.replace("{yr_bin}", f"{S.yaz_sayi(n)} TL")
            if "{yr_yz}" in g:
                tam = rng.randint(3, 65)
                kesir = _sec(rng, ["", "5", "25", str(rng.randint(1, 9))])
                yg = f"yüzde {tam},{kesir}" if kesir else f"yüzde {tam}"
                yh = f"%{tam},{kesir}" if kesir else f"%{tam}"
                g, h = g.replace("{yr_yz}", yg), h.replace("{yr_yz}", yh)
            if "{yr_ml}" in g:
                tam = rng.randint(1, 45)
                olcek = _sec(rng, ["milyon", "milyar"])
                g, h = g.replace("{yr_ml}", f"{tam} buçuk {olcek} lira"), h.replace("{yr_ml}", f"{tam},5 {olcek} TL")
            if "{id_tl}" in g:
                ph, _ = para_tl(rng.randint(250, 165000), _sec(rng, [None, 25, 50, 90]), None)
                g, h = g.replace("{id_tl}", ph), h.replace("{id_tl}", ph)
            if "{id_yz}" in g:
                tam = rng.randint(5, 72)
                kesir = _sec(rng, ["", "5", str(rng.randint(1, 9))])
                y = f"%{tam},{kesir}" if kesir else f"%{tam}"
                g, h = g.replace("{id_yz}", y), h.replace("{id_yz}", y)
            if "{id_ml}" in g:
                y = f"{rng.randint(1, 35)},{rng.randint(1, 9)} {_sec(rng, ['milyon', 'milyar'])} TL"
                g, h = g.replace("{id_ml}", y), h.replace("{id_ml}", y)
            return _bicimle(rng, g, h, noktalama=nok)

        return Sablon("", "h1", kat, _fn, neg)

    idx = len(s) + 1
    for i, (kat, metin) in enumerate(ek_finans_kalip):
        sb = _yap_finans(kat, metin)
        s.append(Sablon(f"v4h-h1-{idx + i:03d}", "h1", sb.kategori, sb.uret, sb.negatif))
    return s


# ======================================================================================
# H2 · Teknoloji, yazılım, donanım, internet, elektrik (~5.500 train)
# ======================================================================================

def _h2_sablonlari() -> list[Sablon]:
    s: list[Sablon] = []

    ek_tek_kalip = [
        ("olcu", "{dn} üzerinde {gb} bellek bulunuyor"),
        ("olcu", "{yr} yeni telefonun depolama alanı {gb} olarak satılıyor"),
        ("olcu", "oyun güncellemesi {dn} diskinde {gb} yer kapladı"),
        ("olcu", "bulut sunucu {z} {gb} trafik tüketti"),
        ("olcu", "{ks} tarafından gönderilen dosya {mb} boyutundaydı"),
        ("olcu", "{dn} fotoğraf arşivi {mb} tutuyor"),
        ("olcu", "uygulama paketi {yr} sadece {mb} büyüklüğünde"),
        ("olcu", "{dn} için harici disk {tb} kapasiteye sahip"),
        ("olcu", "{z} yedekleme için {tb} alan açtık"),
        ("olcu", "yeni {dn} {gb_ekli} geliyor"),
        ("olcu", "proje arşivi {tb_ekli} fazla yer istiyor"),
        ("olcu", "{yr} oyuncu monitörü {hz} yenileme hızına sahip"),
        ("olcu", "{ks} ekran ayarını {hz} seviyesine çekti"),
        ("olcu", "stüdyo kaydı {z} {khz} kalitesinde alındı"),
        ("olcu", "mikrofon {dn} üzerinde {khz_ekli} örnekleme destekliyor"),
        ("olcu", "{dn} ses kartı {khz} örnekleme hızıyla çalışıyor"),
        ("olcu", "podcast kaydı {yr} {khz_ekli} biçimde kaydedildi"),
        ("olcu", "yayıncı kulaklığı {khz} ses desteği sunuyor"),
        ("olcu", "{dn} işlemci belleği {mhz} hızında çalışıyor"),
        ("olcu", "yerel radyo yayını {mhz} frekansında devam ediyor"),
        ("olcu", "{yr} anakart belleği {mhz} hızına çıkarıldı"),
        ("olcu", "{dn} kutu içinden {w} hızlı şarj adaptörü çıktı"),
        ("olcu", "güç kaynağı {dn} için {w_ekli} kapasitede seçildi"),
        ("olcu", "{yr} şarj istasyonu {kw} çıkış gücü veriyor"),
        ("olcu", "güneş paneli sistemi {z} {kw} üretim sağladı"),
        ("olcu", "{yr} priz hattında {v} gerilim ölçüldü"),
        ("olcu", "batarya modülü {dn} içinde {v} ile çalışıyor"),
        ("olcu", "{yr} aylık tüketim {kwh} olarak okundu"),
        ("olcu", "elektrikli araç {kwh_ekli} bataryaya sahip"),
        ("olcu", "tesiste {z} {kwh_varyant} enerji harcandı"),
        ("olcu", "{dn} içinde {mah} pil bulunuyor"),
        ("olcu", "taşınabilir şarj cihazı {mah_ekli} kapasiteli"),
        ("olcu", "{yr} fiber abonelikte {mbit} indirme hızı var"),
        ("olcu", "ofis bağlantısı {z} {mbit_ekli} pakete geçti"),
        ("olcu", "{yr} {inc} genişliğinde monitör duruyor"),
        ("olcu", "yeni {dn} {inc_ekli} bir panel kullanıyor"),
        ("olcu", "kameranın çözünürlüğü {dn} ekranında {px} genişliğinde"),
        ("olcu", "görsel boyutu {z} {px} olarak dışa aktarıldı"),
        ("olcu", "{yr} sunucu gecikmesi {ms} seviyesine indi"),
        ("olcu", "{z} bağlantıda {ms} gecikme ölçüldü"),
        ("olcu", "{yr} elektrik panosunda {amp} sigorta takılı"),
        ("olcu", "sistem {yr} {bar} basınç altında test edildi"),
        ("olcu", "yeni rüzgâr santrali {mw} kurulu güçte"),
        ("yuzde", "{z} çıktığımda {dn} cihazında {bat} batarya kalmıştı"),
        ("yuzde", "{dn} işlemci kullanımı {cpu} seviyesine çıktı"),
        ("yuzde", "{dn} diskinin {cpu} bölümü dolmuş durumda"),
        ("yari", "yeni {dn} {yr_gb} bellekle satışta"),
        ("yari", "{dn} kutusunda {yr_w} adaptör bulunuyor"),
        ("yari", "{yr} harici sürücü {yr_tb} kapasitede"),
        ("yari", "{dn} ekran hızı {yr_hz} olarak ayarlandı"),
        ("yari", "{yr} aylık kullanım {yr_kwh} olarak kaydedildi"),
        ("yari", "{dn} pili {yr_mah} kapasitesinde"),
        ("olcu", "{dn} {gb} ve {tb} seçenekleriyle satılıyor"),
        ("olcu", "bu {dn} modelinde {hz} ekran mı var"),
        ("olcu", "{dn} adaptörü {w} destekliyor mu"),
        ("olcu", "{yr} bağlantı hızı {mbit} oluyor mu"),
        ("olcu", "{dn} kablo uzunluğu {cm} ölçüldü"),
        ("olcu", "{dn} kasa kalınlığı {mm} olarak üretildi"),
        ("olcu", "{yr} yeni batarya {kw} değil daha güçlü"),
        ("negatif_kalip", "{dn} kasasında toplam {kucuk_don} port bulunuyor"),
        ("negatif_kalip", "bu {dn} adaptöründe {kucuk_don} çıkış var"),
        ("negatif_kalip", "{yr} eski kasada {kucuk_don} fan yuvası kaldı"),
        ("negatif_kalip", "{ks} masaya {kucuk_don} kablo daha bıraktı"),
        ("negatif_dogal", "{z} gigabayt fiyatı kampanyayla birlikte geriledi"),
        ("negatif_dogal", "{dn} batarya ömrü güncelleme sonrası biraz uzadı"),
        ("negatif_dogal", "{ks} ekran yenileme hızını ayar menüsünden değiştirdi"),
        ("negatif_yazili", "{dn} üzerinde {id_gb} bellek aktif görünüyor"),
        ("negatif_yazili", "{yr} kutu üzerinde {id_w} ibaresi yer alıyor"),
        ("negatif_yazili", "{dn} monitörü {id_hz} modunda çalışıyor"),
        ("negatif_yazili", "{z} dosya boyutu {id_mb} olarak listelendi"),
        ("negatif_yazili", "{ks} sunucuda {id_tb} boş alan gördü"),
        ("negatif_dogal", "{dn} sürücü güncellemesi {z} başarıyla tamamlandı"),
    ]

    def _yap_tek(kat: str, metin: str) -> Sablon:
        neg = kat.startswith("negatif")
        nok = "?" if (" mı " in metin or metin.endswith("mu")) else "."

        def _fn(rng: random.Random) -> tuple[str, str]:
            g = h = metin
            if "{dn}" in g:
                v = _sec(rng, DONANIMLAR); g, h = g.replace("{dn}", v), h.replace("{dn}", v)
            if "{yr}" in g:
                v = _sec(rng, YERLER); g, h = g.replace("{yr}", v), h.replace("{yr}", v)
            if "{z}" in g:
                v = _sec(rng, ZAMANLAR); g, h = g.replace("{z}", v), h.replace("{z}", v)
            if "{ks}" in g:
                v = _sec(rng, KISILER_LOC); g, h = g.replace("{ks}", v), h.replace("{ks}", v)
            if "{ks_de}" in g:
                v = _sec(rng, KISILER_LOC)
                bag = f"{v} d{ae(son_unlu(v))}"
                g, h = g.replace("{ks_de}", bag), h.replace("{ks_de}", bag)
            if "{gb}" in g:
                bg, bh = _birim_kisalt(rng.choice([4, 6, 8, 12, 16, 24, 32, 48, 64, 96, 128, 256, 512]), "GB")
                g, h = g.replace("{gb}", bg), h.replace("{gb}", bh)
            if "{gb_ekli}" in g:
                ek_gb = _sec(rng, ["lik", "vasita"])
                bg, bh = _birim_kisalt(rng.choice([8, 12, 16, 24, 32, 48, 64, 128, 256]), "GB", ek=ek_gb)
                if ek_gb == "lik":
                    bg, bh = f"{bg} bellekle", f"{bh} bellekle"
                g, h = g.replace("{gb_ekli}", bg), h.replace("{gb_ekli}", bh)
            if "{mb}" in g:
                bg, bh = _birim_kisalt(rng.randint(8, 980), "MB")
                g, h = g.replace("{mb}", bg), h.replace("{mb}", bh)
            if "{tb}" in g:
                bg, bh = _birim_kisalt(rng.randint(1, 20), "TB")
                g, h = g.replace("{tb}", bg), h.replace("{tb}", bh)
            if "{tb_ekli}" in g:
                bg, bh = _birim_kisalt(rng.randint(1, 12), "TB", ek="ayrilma")
                g, h = g.replace("{tb_ekli}", bg), h.replace("{tb_ekli}", bh)
            if "{hz}" in g:
                bg, bh = _birim_kisalt(rng.choice([50, 60, 75, 90, 100, 120, 144, 165, 180, 240, 360]), "Hz")
                g, h = g.replace("{hz}", bg), h.replace("{hz}", bh)
            if "{khz}" in g:
                bg, bh = _birim_kisalt(rng.choice([16, 22, 24, 32, 44, 48, 88, 96, 192]), "kHz")
                g, h = g.replace("{khz}", bg), h.replace("{khz}", bh)
            if "{khz_ekli}" in g:
                bg, bh = _birim_kisalt(rng.choice([24, 44, 48, 96, 192]), "kHz", ek="lik")
                g, h = g.replace("{khz_ekli}", bg), h.replace("{khz_ekli}", bh)
            if "{mhz}" in g:
                bg, bh = _birim_kisalt(rng.choice([88, 98, 104, 108, 1600, 2133, 2400, 2666, 3200, 3600, 4400, 4800, 5200, 5600]), "MHz")
                g, h = g.replace("{mhz}", bg), h.replace("{mhz}", bh)
            if "{w}" in g:
                bg, bh = _birim_kisalt(rng.choice([15, 18, 20, 25, 30, 33, 45, 60, 65, 67, 85, 90, 100, 120, 140, 450, 550, 650, 750, 850, 1000]), "W")
                g, h = g.replace("{w}", bg), h.replace("{w}", bh)
            if "{w_ekli}" in g:
                bg, bh = _birim_kisalt(rng.choice([33, 45, 65, 90, 100, 120, 550, 650, 750, 850]), "W", ek="lik")
                g, h = g.replace("{w_ekli}", bg), h.replace("{w_ekli}", bh)
            if "{kw}" in g:
                bg, bh = _birim_kisalt(rng.randint(2, 220), "kW")
                g, h = g.replace("{kw}", bg), h.replace("{kw}", bh)
            if "{v}" in g:
                bg, bh = _birim_kisalt(rng.choice([3, 5, 9, 12, 15, 19, 20, 24, 36, 48, 110, 220, 230, 380, 400]), "V")
                g, h = g.replace("{v}", bg), h.replace("{v}", bh)
            if "{kwh}" in g:
                bg, bh = _birim_kisalt(rng.randint(40, 750), "kWh")
                g, h = g.replace("{kwh}", bg), h.replace("{kwh}", bh)
            if "{kwh_ekli}" in g:
                bg, bh = _birim_kisalt(rng.randint(45, 150), "kWh", ek="lik")
                g, h = g.replace("{kwh_ekli}", bg), h.replace("{kwh_ekli}", bh)
            if "{kwh_varyant}" in g:
                bg, bh = _birim_kisalt(rng.randint(60, 850), "kWh", varyant=True)
                g, h = g.replace("{kwh_varyant}", bg), h.replace("{kwh_varyant}", bh)
            if "{mah}" in g:
                bg, bh = _birim_sozcuk(rng.choice([2500, 3000, 3500, 4000, 4200, 4500, 4800, 5000, 5200, 5500, 6000, 8000, 10000, 15000, 20000, 30000]), "miliamper")
                g, h = g.replace("{mah}", bg), h.replace("{mah}", bh)
            if "{mah_ekli}" in g:
                bg, bh = _birim_sozcuk(rng.choice([4000, 5000, 6000, 10000, 15000, 20000]), "miliamper", ek="lik")
                g, h = g.replace("{mah_ekli}", bg), h.replace("{mah_ekli}", bh)
            if "{mbit}" in g:
                bg, bh = _birim_sozcuk(rng.choice([16, 24, 35, 50, 75, 100, 150, 200, 250, 300, 500, 1000]), "megabit")
                g, h = g.replace("{mbit}", bg), h.replace("{mbit}", bh)
            if "{mbit_ekli}" in g:
                bg, bh = _birim_sozcuk(rng.choice([35, 50, 100, 200, 500, 1000]), "megabit", ek="lik")
                g, h = g.replace("{mbit_ekli}", bg), h.replace("{mbit_ekli}", bh)
            if "{inc}" in g:
                bg, bh = _birim_sozcuk(rng.choice([11, 13, 14, 15, 16, 17, 21, 24, 27, 32, 34, 43, 50, 55, 65, 75]), "inç")
                g, h = g.replace("{inc}", bg), h.replace("{inc}", bh)
            if "{inc_ekli}" in g:
                bg, bh = _birim_sozcuk(rng.choice([13, 14, 15, 16, 24, 27, 32, 43, 55, 65]), "inç", ek="lik")
                g, h = g.replace("{inc_ekli}", bg), h.replace("{inc_ekli}", bh)
            if "{px}" in g:
                bg, bh = _birim_sozcuk(rng.choice([480, 720, 960, 1080, 1280, 1440, 1600, 1920, 2160, 2560, 3440, 3840]), "piksel")
                g, h = g.replace("{px}", bg), h.replace("{px}", bh)
            if "{ms}" in g:
                bg, bh = _birim_sozcuk(rng.randint(1, 95), "milisaniye")
                g, h = g.replace("{ms}", bg), h.replace("{ms}", bh)
            if "{amp}" in g:
                bg, bh = _birim_sozcuk(rng.choice([10, 16, 20, 25, 32, 40, 50, 60, 63, 80, 100]), "amper")
                g, h = g.replace("{amp}", bg), h.replace("{amp}", bh)
            if "{bar}" in g:
                tam = rng.randint(1, 12)
                kesir = _sec(rng, ["", str(rng.randint(1, 9))])
                bg, bh = _birim_sozcuk(tam, "bar", kesir=kesir, bucuk=(kesir == "5" and rng.random() < 0.5))
                g, h = g.replace("{bar}", bg), h.replace("{bar}", bh)
            if "{mw}" in g:
                bg, bh = _birim_sozcuk(rng.randint(3, 450), "megavat")
                g, h = g.replace("{mw}", bg), h.replace("{mw}", bh)
            if "{cm}" in g:
                bg, bh = _birim_kisalt(rng.randint(15, 300), "cm", varyant=rng.random() < 0.5)
                g, h = g.replace("{cm}", bg), h.replace("{cm}", bh)
            if "{mm}" in g:
                bg, bh = _birim_kisalt(rng.randint(2, 45), "mm")
                g, h = g.replace("{mm}", bg), h.replace("{mm}", bh)
            if "{bat}" in g:
                yg, yh = _yuzde(rng.randint(3, 99))
                g, h = g.replace("{bat}", yg), h.replace("{bat}", yh)
            if "{cpu}" in g:
                yg, yh = _yuzde(rng.randint(5, 99))
                g, h = g.replace("{cpu}", yg), h.replace("{cpu}", yh)
            if "{yr_gb}" in g:
                n = rng.choice([8, 12, 16, 24, 32, 48, 64, 128, 256, 512])
                g, h = g.replace("{yr_gb}", f"{n} gigabayt"), h.replace("{yr_gb}", f"{n} GB")
            if "{yr_w}" in g:
                n = rng.choice([18, 25, 33, 45, 65, 90, 100, 120, 140])
                g, h = g.replace("{yr_w}", f"{n} vat"), h.replace("{yr_w}", f"{n} W")
            if "{yr_tb}" in g:
                n = rng.randint(1, 16)
                g, h = g.replace("{yr_tb}", f"{n} terabayt"), h.replace("{yr_tb}", f"{n} TB")
            if "{yr_hz}" in g:
                n = rng.choice([60, 75, 90, 120, 144, 165, 240])
                g, h = g.replace("{yr_hz}", f"{n} hertz"), h.replace("{yr_hz}", f"{n} Hz")
            if "{yr_kwh}" in g:
                n = rng.randint(50, 600)
                g, h = g.replace("{yr_kwh}", f"{n} kilovatsaat"), h.replace("{yr_kwh}", f"{n} kWh")
            if "{yr_mah}" in g:
                n = rng.choice([3000, 4000, 4500, 5000, 5500, 6000, 10000, 20000])
                g, h = g.replace("{yr_mah}", f"{n} miliamper"), h.replace("{yr_mah}", f"{S.yaz_sayi(n)} miliamper")
            if "{kucuk_don}" in g:
                soz = S.sayi_oku(rng.randint(2, 8))
                g, h = g.replace("{kucuk_don}", soz), h.replace("{kucuk_don}", soz)
            if "{id_gb}" in g:
                y = f"{rng.choice([4, 8, 16, 32, 64, 128])} GB"
                g, h = g.replace("{id_gb}", y), h.replace("{id_gb}", y)
            if "{id_w}" in g:
                y = f"{rng.choice([25, 33, 45, 65, 90, 100, 120])} W"
                g, h = g.replace("{id_w}", y), h.replace("{id_w}", y)
            if "{id_hz}" in g:
                y = f"{rng.choice([60, 75, 90, 120, 144, 165, 240])} Hz"
                g, h = g.replace("{id_hz}", y), h.replace("{id_hz}", y)
            if "{id_mb}" in g:
                y = f"{rng.randint(12, 950)} MB"
                g, h = g.replace("{id_mb}", y), h.replace("{id_mb}", y)
            if "{id_tb}" in g:
                y = f"{rng.randint(1, 12)} TB"
                g, h = g.replace("{id_tb}", y), h.replace("{id_tb}", y)
            return _bicimle(rng, g, h, noktalama=nok)

        return Sablon("", "h2", kat, _fn, neg)

    for i, (kat, metin) in enumerate(ek_tek_kalip, 1):
        sb = _yap_tek(kat, metin)
        s.append(Sablon(f"v4h-h2-{i:03d}", "h2", sb.kategori, sb.uret, sb.negatif))
    return s


# ======================================================================================
# H3 · Haber, hava durumu, sağlık, spor, trafik, resmî/eğitim (~6.500 train)
# ======================================================================================

def _h3_sablonlari() -> list[Sablon]:
    s: list[Sablon] = []

    ek_h3_kalip = [
        # Hava / çevre
        ("eksi", "{z} gece sıcaklık {eksi_d} kadar düşecek"),
        ("eksi", "{seh_da} {z} termometreler {eksi_d} gösterdi"),
        ("olcu", "{seh_da} öğle saatlerinde hava {derece_c} olacak"),
        ("olcu", "{seh_da} sahilde sıcaklık {derece_d} ölçüldü"),
        ("yuzde", "{seh_da} sabah saatlerinde nem {yz_int} seviyesindeydi"),
        ("olcu", "{seh_da} rüzgâr saatte {km} hızla esecek"),
        ("olcu", "{seh_da} orman yangınında {hektar} alan etkilendi"),
        ("olcu", "{seh_da} {donum} arazi sulamaya açıldı"),
        ("yuzde", "{seh_da} baraj doluluğu {yz_ond} olarak açıklandı"),
        ("olcu", "{seh_da} metrekareye {mm_yag} yağış düştü"),
        ("olcu", "taşkın sonrası {seh_da} {km2} alan kontrol edildi"),
        ("olcu", "tarım raporu {seh_da} {km2} bölgeyi kapsıyor"),
        ("olcu", "yeni koruma alanı {seh_da} {km2} büyüklüğünde"),
        ("olcu", "{seh_da} yeni bina {m2} kullanım alanına sahip"),
        ("olcu", "{yr} depo hacmi {m3} olarak hesaplandı"),
        ("olcu", "yeni havuz {seh_da} {m3} su kapasitesine sahip"),
        ("olcu", "soğuk hava deposu {seh_da} {m3} olarak inşa edildi"),
        # Sağlık
        ("ondalik", "{ks} adlı çocuğun ateşi {ates} derece ölçüldü"),
        ("olcu", "doktor {ks} için {mg} tablet yazdı"),
        ("olcu", "ilaç kutusunda {mg_ekli} kapsüller var"),
        ("olcu", "yemekten sonra {ml} şurup içmesi gerekiyor"),
        ("olcu", "şişeden {ml_ekli} fazla almayın"),
        ("kardinal", "reçetede {ks} için {gun_b} gün tedavi önerildi"),
        ("olcu", "muayenede {ks} kilosu {kg_ond} çıktı"),
        ("ondalik", "hastanın boyu {boy} olarak kaydedildi"),
        ("ondalik", "basketbolcunun boyu {boy} değilmiş"),
        ("olcu", "{ks} günlük diyetinde {kal} sınırı var"),
        ("olcu", "bir porsiyon tatlı {kal} içeriyor"),
        ("olcu", "bebek {z} {kg_bir} geldi"),
        ("olcu", "sporcu günde {l_su} su içiyor"),
        # Spor
        ("olcu", "{seh_da} atlet {km_mar} maraton parkurunu tamamladı"),
        ("sira", "ev sahibi ekip {dak_sira} dakikada gol buldu"),
        ("sira", "tenisçi {ks} {set_sira} seti kazandı"),
        ("skor", "{z} heyecanlı maç {skor_f} bitti"),
        ("skor", "{seh_da} karşılaşma {skor_f} sonuçlandı"),
        ("skor", "{z} basketbolda {skor_b} kazandılar"),
        ("skor", "salon maçında {seh_da} skor {skor_b} oldu"),
        ("olcu", "yüzücü {ks} {m_yuz} yarışında birinci oldu"),
        ("kardinal", "{seh_da} tribünde yaklaşık {bin_sey} taraftar vardı"),
        ("sira", "yarışçı {ks} {sira_gen} turda pit alanına girdi"),
        # Trafik / araç
        ("olcu", "{seh_da} otoyolda hız sınırı saatte {km_hiz} oldu"),
        ("olcu", "tır {seh_da} {ton} yük taşıyordu"),
        ("olcu", "bu yeni araç {bg} motor gücüne sahip"),
        ("olcu", "otobüs {km} yol gittikten sonra mola verdi"),
        ("olcu", "araç deposu {l_yakit} yakıt alıyor"),
        ("olcu", "{seh_da} virajda görüş mesafesi {m_gor} kadar düştü"),
        ("olcu", "mücevherde {karat} taş kullanılmış"),
        # Resmî / eğitim
        ("tarih", "{seh_da} sınav takvimi {tarih_y} tarihinde yayımlandı"),
        ("tarih", "yeni dönem {tarih_g} başlıyor"),
        ("tarih", "başvurular {tarih_o} sona erecek"),
        ("tarih", "teslim tarihi {tarih_a} olarak duyuruldu"),
        ("sira", "yönetmeliğin {madde_s} maddenin {fikra_s} fıkrası değişti"),
        ("kardinal", "bu yıl {seh_da} sınava {ogr} öğrenci katıldı"),
        ("yuzde", "seçimde {yz_baraj} baraj kuralı tartışıldı"),
        ("sira", "bu bölümün dersliği {kat_s} katta bulunuyor"),
        ("sira", "toplantı {seh_da} {kat_bir} katta yapılacak"),
        ("kardinal", "{seh_da} konferansa {katilim} uzman kayıt yaptırdı"),
        ("tarih", "rapor {tarih_s} kadar kuruma iletilmeli"),
        ("tarih", "meclis oturumu {tarih_y} gerçekleşecek"),
        ("olcu", "çiftçi {seh_da} tarlasında {ton} buğday üretti"),
        ("olcu", "yaklaşık {m_uz} mesafeden sonra sağa dönün"),
        ("olcu", "belediye {seh_da} {hektar} park alanını yeniledi"),
        ("olcu", "{seh_da} rüzgâr hızı saatte {km} oldu mu"),
        ("tarih", "{seh_da} toplantı {tarih_o} yapılacak mı"),
        ("yuzde", "{seh_da} barajlardaki doluluk {yz_ond} çıktı"),
        ("olcu", "spor salonunda koşu mesafesi {km_mar} olarak girildi"),
        ("olcu", "saatte {km_hiz} hızla giden araç durduruldu"),
        ("sira", "okulda {sira_gen} sınıfta ders işleniyor"),
        ("olcu", "yeni yüzükte {karat} pırlanta bulunuyor"),
        # Karşıt ve negatif (geniş slotlu!)
        ("negatif_kalip", "doktor {ks} için {kucuk_gun} gün dinlenme önerdi"),
        ("negatif_kalip", "final öncesinde {seh_da} {kucuk_gun} maç kaldı"),
        ("negatif_kalip", "{ks} {z} yarışı ikinci bitirdi"),
        ("negatif_es", "yorgun {ks} {z} akşam yemeğini yedi"),
        ("negatif_es", "hakem kararından sonra {ks} sarı kart yedi"),
        ("negatif_es", "{em} altında {en} duruyordu"),
        ("negatif_es", "{ks} soğukta yüzünü yıkayıp içeri girdi"),
        ("negatif_es", "tüm öğrenciler {z} okulun bahçesine indi"),
        ("negatif_dogal", "{seh_da} hava durumu raporu {z} yayımlanacak"),
        ("negatif_dogal", "{ks} sınav giriş belgesini {z} sistemden indirdi"),
        ("negatif_dogal", "{seh_da} trafik ekipleri {z} denetim yaptı"),
        ("negatif_yazili", "{seh_da} hava sıcaklığı bugün {id_c} olarak ölçüldü"),
        ("negatif_yazili", "{ks} sabah {id_mg} ilaç aldı"),
        ("negatif_yazili", "{seh_da} karşılaşma {id_skor} sona erdi"),
        ("negatif_yazili", "{seh_da} maraton parkuru {id_km} uzunluğunda"),
        ("negatif_yazili", "{seh_da} doluluk oranı {id_yz} seviyesine geriledi"),
    ]

    def _yap_h3(kat: str, metin: str) -> Sablon:
        neg = kat.startswith("negatif")
        nok = "?" if (" mı" in metin or " mu" in metin or metin.endswith("mı") or metin.endswith("mu")) else "."

        def _fn(rng: random.Random) -> tuple[str, str]:
            g = h = metin
            if "{z}" in g:
                v = _sec(rng, ZAMANLAR); g, h = g.replace("{z}", v), h.replace("{z}", v)
            if "{seh_da}" in g:
                v = _sec(rng, SEHIRLER_DA); g, h = g.replace("{seh_da}", v), h.replace("{seh_da}", v)
            if "{yr}" in g:
                v = _sec(rng, YERLER); g, h = g.replace("{yr}", v), h.replace("{yr}", v)
            if "{ks}" in g:
                v = _sec(rng, KISILER_LOC); g, h = g.replace("{ks}", v), h.replace("{ks}", v)
            if "{ks_de}" in g:
                v = _sec(rng, KISILER_LOC)
                bag = f"{v} d{ae(son_unlu(v))}"
                g, h = g.replace("{ks_de}", bag), h.replace("{ks_de}", bag)
            if "{em}" in g:
                v = _sec(rng, ES_MEKAN); g, h = g.replace("{em}", v), h.replace("{em}", v)
            if "{en}" in g:
                v = _sec(rng, ES_NESNE); g, h = g.replace("{en}", v), h.replace("{en}", v)
            if "{eksi_d}" in g:
                tam = rng.randint(1, 28)
                kesir = _sec(rng, ["", "", "5", str(rng.randint(1, 9))])
                v = V.kur_eksi(tam, kesir, "derece", bucuk=(kesir == "5" and rng.random() < 0.5))
                g, h = g.replace("{eksi_d}", v.sozlu), h.replace("{eksi_d}", v.yazili)
            if "{derece_c}" in g:
                bg, bh = _birim_kisalt(rng.randint(2, 44), "C")
                g, h = g.replace("{derece_c}", bg), h.replace("{derece_c}", bh)
            if "{derece_d}" in g:
                tam = rng.randint(4, 42)
                kesir = _sec(rng, ["", "5", str(rng.randint(1, 9))])
                bg, bh = _birim_sozcuk(tam, "derece", kesir=kesir, bucuk=(kesir == "5" and rng.random() < 0.5))
                g, h = g.replace("{derece_d}", bg), h.replace("{derece_d}", bh)
            if "{yz_int}" in g:
                yg, yh = _yuzde(rng.randint(20, 98))
                g, h = g.replace("{yz_int}", yg), h.replace("{yz_int}", yh)
            if "{yz_ond}" in g:
                tam = rng.randint(15, 92)
                kesir = str(rng.randint(1, 9))
                yg, yh = _yuzde(tam, kesir, bucuk=(kesir == "5" and rng.random() < 0.4))
                g, h = g.replace("{yz_ond}", yg), h.replace("{yz_ond}", yh)
            if "{yz_baraj}" in g:
                yg, yh = _yuzde(rng.choice([5, 7, 10, 15, 20, 25, 30, 40, 50, 60, 65]))
                g, h = g.replace("{yz_baraj}", yg), h.replace("{yz_baraj}", yh)
            if "{km}" in g:
                bg, bh = _birim_kisalt(rng.randint(20, 240), "km")
                g, h = g.replace("{km}", bg), h.replace("{km}", bh)
            if "{km_hiz}" in g:
                bg, bh = _birim_kisalt(rng.choice([30, 40, 50, 60, 70, 82, 90, 100, 110, 120, 130, 140, 150]), "km")
                g, h = g.replace("{km_hiz}", bg), h.replace("{km_hiz}", bh)
            if "{km_mar}" in g:
                bg, bh = _birim_kisalt(rng.choice([5, 10, 15, 21, 30, 42]), "km")
                g, h = g.replace("{km_mar}", bg), h.replace("{km_mar}", bh)
            if "{hektar}" in g:
                bg, bh = _birim_sozcuk(rng.randint(10, 1500), "hektar")
                g, h = g.replace("{hektar}", bg), h.replace("{hektar}", bh)
            if "{donum}" in g:
                bg, bh = _birim_sozcuk(rng.randint(5, 450), "dönüm")
                g, h = g.replace("{donum}", bg), h.replace("{donum}", bh)
            if "{mm_yag}" in g:
                bg, bh = _birim_kisalt(rng.randint(8, 140), "mm")
                g, h = g.replace("{mm_yag}", bg), h.replace("{mm_yag}", bh)
            if "{km2}" in g:
                bg, bh = _birim_kisalt(rng.randint(4, 480), "km2")
                g, h = g.replace("{km2}", bg), h.replace("{km2}", bh)
            if "{m2}" in g:
                bg, bh = _birim_kisalt(rng.randint(60, 1800), "m2")
                g, h = g.replace("{m2}", bg), h.replace("{m2}", bh)
            if "{m3}" in g:
                bg, bh = _birim_kisalt(rng.randint(15, 750), "m3")
                g, h = g.replace("{m3}", bg), h.replace("{m3}", bh)
            if "{ates}" in g:
                tam = rng.choice([36, 37, 38, 39, 40])
                kesir = str(rng.randint(1, 9))
                og, oh = _ondalik(tam, kesir, bucuk=(kesir == "5" and rng.random() < 0.35))
                g, h = g.replace("{ates}", og), h.replace("{ates}", oh)
            if "{mg}" in g:
                bg, bh = _birim_kisalt(rng.choice([50, 100, 150, 200, 250, 300, 400, 500, 600, 750, 800, 1000]), "mg")
                g, h = g.replace("{mg}", bg), h.replace("{mg}", bh)
            if "{mg_ekli}" in g:
                bg, bh = _birim_kisalt(rng.choice([100, 250, 400, 500, 750, 1000]), "mg", ek="lik")
                g, h = g.replace("{mg_ekli}", bg), h.replace("{mg_ekli}", bh)
            if "{ml}" in g:
                bg, bh = _birim_kisalt(rng.choice([5, 7, 10, 12, 15, 20, 25, 30, 50, 75, 100, 150, 200, 250]), "mL")
                g, h = g.replace("{ml}", bg), h.replace("{ml}", bh)
            if "{ml_ekli}" in g:
                bg, bh = _birim_kisalt(rng.choice([5, 10, 15, 20, 25, 30]), "mL", ek="ayrilma")
                g, h = g.replace("{ml_ekli}", bg), h.replace("{ml_ekli}", bh)
            if "{gun_b}" in g:
                n = rng.randint(10, 45)
                g, h = g.replace("{gun_b}", S.sayi_oku(n)), h.replace("{gun_b}", S.yaz_sayi(n))
            if "{kg_ond}" in g:
                tam = rng.randint(45, 110)
                kesir = _sec(rng, ["", "5", str(rng.randint(1, 9))])
                bg, bh = _birim_kisalt(tam, "kg", kesir=kesir, bucuk=(kesir == "5" and rng.random() < 0.6))
                g, h = g.replace("{kg_ond}", bg), h.replace("{kg_ond}", bh)
            if "{kg_bir}" in g:
                bg, bh = _birim_kisalt(rng.randint(2, 9), "kg", kesir="5", bucuk=True)
                g, h = g.replace("{kg_bir}", bg), h.replace("{kg_bir}", bh)
            if "{boy}" in g:
                cm = rng.randint(52, 99)
                g, h = g.replace("{boy}", f"bir {S.sayi_oku(cm)}"), h.replace("{boy}", f"1,{cm}")
            if "{kal}" in g:
                bg, bh = _birim_sozcuk(rng.choice(list(range(120, 2600, 20))), "kalori")
                g, h = g.replace("{kal}", bg), h.replace("{kal}", bh)
            if "{l_su}" in g:
                bg, bh = _birim_kisalt(rng.randint(1, 4), "L", kesir="5" if rng.random() < 0.5 else "", bucuk=True)
                g, h = g.replace("{l_su}", bg), h.replace("{l_su}", bh)
            if "{l_yakit}" in g:
                bg, bh = _birim_kisalt(rng.randint(35, 95), "L")
                g, h = g.replace("{l_yakit}", bg), h.replace("{l_yakit}", bh)
            if "{dak_sira}" in g:
                n = rng.randint(2, 95)
                g, h = g.replace("{dak_sira}", S.sira_oku(n)), h.replace("{dak_sira}", f"{n}.")
            if "{set_sira}" in g:
                n = rng.randint(1, 5)
                g, h = g.replace("{set_sira}", S.sira_oku(n)), h.replace("{set_sira}", f"{n}.")
            if "{skor_f}" in g:
                v = V.kur_skor(rng.randint(0, 6), rng.randint(0, 6))
                g, h = g.replace("{skor_f}", v.sozlu), h.replace("{skor_f}", v.yazili)
            if "{skor_b}" in g:
                a = rng.randint(65, 118)
                b = a + rng.choice([-1, 1]) * rng.randint(1, 22)
                v = V.kur_skor(a, b)
                g, h = g.replace("{skor_b}", v.sozlu), h.replace("{skor_b}", v.yazili)
            if "{m_yuz}" in g:
                bg, bh = _birim_kisalt(rng.choice([50, 100, 200, 400, 800, 1500]), "m")
                g, h = g.replace("{m_yuz}", bg), h.replace("{m_yuz}", bh)
            if "{m_gor}" in g:
                bg, bh = _birim_kisalt(rng.randint(15, 400), "m")
                g, h = g.replace("{m_gor}", bg), h.replace("{m_gor}", bh)
            if "{m_uz}" in g:
                bg, bh = _birim_kisalt(rng.randint(100, 950), "m")
                g, h = g.replace("{m_uz}", bg), h.replace("{m_uz}", bh)
            if "{bin_sey}" in g:
                n = rng.randint(5, 65) * 1000 + rng.choice([0, 250, 500, 750])
                g, h = g.replace("{bin_sey}", S.sayi_oku(n)), h.replace("{bin_sey}", S.yaz_sayi(n))
            if "{sira_gen}" in g:
                n = rng.randint(2, 24)
                g, h = g.replace("{sira_gen}", S.sira_oku(n)), h.replace("{sira_gen}", f"{n}.")
            if "{ton}" in g:
                bg, bh = _birim_sozcuk(rng.randint(3, 180), "ton")
                g, h = g.replace("{ton}", bg), h.replace("{ton}", bh)
            if "{bg}" in g:
                bg, bh = _birim_sozcuk(rng.choice([75, 90, 100, 110, 120, 130, 150, 170, 180, 200, 220, 250, 300, 340]), "beygir")
                g, h = g.replace("{bg}", bg), h.replace("{bg}", bh)
            if "{karat}" in g:
                bg, bh = _birim_sozcuk(rng.randint(2, 24), "karat")
                g, h = g.replace("{karat}", bg), h.replace("{karat}", bh)
            if "{tarih_y}" in g:
                tg, th = _tarih_guvenli(rng, yilli=True, ekli=True)
                g, h = g.replace("{tarih_y}", tg), h.replace("{tarih_y}", th)
            if "{tarih_g}" in g:
                tg, th = _tarih_guvenli(rng, yilli=False, ekli=True)
                g, h = g.replace("{tarih_g}", tg), h.replace("{tarih_g}", th)
            if "{tarih_o}" in g:
                v = V.kur_tarih(rng.randint(2, 28), 1, None, ek="bulunma", ay_buyuk=False)
                g, h = g.replace("{tarih_o}", v.sozlu), h.replace("{tarih_o}", v.yazili)
            if "{tarih_a}" in g:
                v = V.kur_tarih(rng.randint(2, 28), 12, None, ek="bulunma", ay_buyuk=False)
                g, h = g.replace("{tarih_a}", v.sozlu), h.replace("{tarih_a}", v.yazili)
            if "{tarih_s}" in g:
                ay = rng.choice([2, 3, 4, 5, 6, 7, 8, 9, 10, 11])
                v = V.kur_tarih(rng.randint(2, 28), ay, None, ek="yonelme", ay_buyuk=False)
                g, h = g.replace("{tarih_s}", v.sozlu), h.replace("{tarih_s}", v.yazili)
            if "{madde_s}" in g:
                n = rng.randint(2, 60)
                g, h = g.replace("{madde_s}", S.sira_oku(n)), h.replace("{madde_s}", f"{n}.")
            if "{fikra_s}" in g:
                n = rng.randint(1, 8)
                g, h = g.replace("{fikra_s}", S.sira_oku(n)), h.replace("{fikra_s}", f"{n}.")
            if "{ogr}" in g:
                n = rng.randint(80, 990) * 1000
                g, h = g.replace("{ogr}", S.sayi_oku(n)), h.replace("{ogr}", S.yaz_sayi(n))
            if "{katilim}" in g:
                n = rng.randint(110, 2400)
                g, h = g.replace("{katilim}", S.sayi_oku(n)), h.replace("{katilim}", S.yaz_sayi(n))
            if "{kat_s}" in g:
                n = rng.randint(2, 16)
                g, h = g.replace("{kat_s}", S.sira_oku(n)), h.replace("{kat_s}", f"{n}.")
            if "{kat_bir}" in g:
                g, h = g.replace("{kat_bir}", "birinci"), h.replace("{kat_bir}", "1.")
            if "{kucuk_gun}" in g:
                soz = S.sayi_oku(rng.randint(2, 8))
                g, h = g.replace("{kucuk_gun}", soz), h.replace("{kucuk_gun}", soz)
            if "{id_c}" in g:
                y = f"{rng.randint(4, 39)} °C"
                g, h = g.replace("{id_c}", y), h.replace("{id_c}", y)
            if "{id_mg}" in g:
                y = f"{rng.choice([100, 250, 400, 500, 750, 1000])} mg"
                g, h = g.replace("{id_mg}", y), h.replace("{id_mg}", y)
            if "{id_skor}" in g:
                y = f"{rng.randint(0, 6)}-{rng.randint(0, 6)}"
                g, h = g.replace("{id_skor}", y), h.replace("{id_skor}", y)
            if "{id_km}" in g:
                y = f"{rng.randint(5, 65)} km"
                g, h = g.replace("{id_km}", y), h.replace("{id_km}", y)
            if "{id_yz}" in g:
                y = f"%{rng.randint(10, 92)}"
                g, h = g.replace("{id_yz}", y), h.replace("{id_yz}", y)
            return _bicimle(rng, g, h, noktalama=nok)

        return Sablon("", "h3", kat, _fn, neg)

    for i, (kat, metin) in enumerate(ek_h3_kalip, 1):
        sb = _yap_h3(kat, metin)
        s.append(Sablon(f"v4h-h3-{i:03d}", "h3", sb.kategori, sb.uret, sb.negatif))
    return s


# ======================================================================================
# H4 · Whisper/ASR konuşma akışı: tekrar, düzeltme, dolgu sözcükleri (~6.500 train)
# ======================================================================================

def _h4_sablonlari() -> list[Sablon]:
    s: list[Sablon] = []

    def saat_tekrar(rng):
        h = rng.randint(1, 22)
        g1, y1 = _saat_ifad(h, 0, False, None)
        g2, y2 = _saat_ifad(h, 30, h <= 12, "bulunma")
        ac = _sec(rng, ["", "yani ", "şey ", "bak ", "ıı "])
        son = _sec(rng, [" buluşalım", " orada olacağım", " çıkıyoruz", " başlar", " yetişiriz"])
        return _bicimle(rng, f"{ac}saat {g1} saat {g2}{son}", f"{ac}saat {y1} saat {y2}{son}")

    def saat_pardon(rng):
        h = rng.randint(1, 22)
        dk = _sec(rng, [10, 15, 20, 25, 30, 40, 45, 50])
        duz = _sec(rng, ["pardon", "hayır", "yok yani", "düzeltiyorum"])
        g1, y1 = _saat_ifad(h, 0, False, None)
        g2, y2 = _saat_ifad(h, dk, dk == 30 and h <= 12, "bulunma")
        konu = _sec(rng, SAAT_EK_KONU)
        return _bicimle(rng, f"{konu} saat {g1} {duz} saat {g2}", f"{konu} saat {y1} {duz} saat {y2}")

    def tutar_degil(rng):
        a = rng.randint(120, 4800)
        b = a + rng.randint(40, 1800)
        ga, ya = S.sayi_oku(a), S.yaz_sayi(a)
        hb, gb = para_tl(b, None, None)
        ba = _sec(rng, ["değil", "yok pardon", "yani"])
        ac = _sec(rng, ["", "işte ", "fiyatı ", "toplam ", "ücreti "])
        return _bicimle(rng, f"{ac}{ga} {ba} {gb} tutuyor", f"{ac}{ya} {ba} {hb} tutuyor")

    def yuzde_tekrar(rng):
        a = rng.randint(5, 55)
        b = a + rng.randint(3, 20)
        ga, ya = _yuzde(a)
        gb, yb = _yuzde(b)
        son = _sec(rng, ["arası", "civarında", "falan"])
        fiil = _sec(rng, ["bekliyoruz", "tahmin ediyoruz", "olur diyorlar", "çıkar bence"])
        return _bicimle(rng, f"{ga} {gb} {son} {fiil}", f"{ya} {yb} {son} {fiil}")

    def kilo_pardon(rng):
        tam = rng.randint(1, 12)
        g1, y1 = _birim_kisalt(tam, "kg", varyant=True)
        g2, y2 = _birim_kisalt(tam, "kg", kesir="5", bucuk=True, varyant=True)
        urun = _sec(rng, ["domates", "elma", "patates", "soğan", "biber", "muz", "portakal", "kiraz"])
        kuyruk = _sec(rng, ["alayım", "yeterli olur", "tartar mısın", "verir misin"])
        soru = kuyruk.endswith("mısın") or kuyruk.endswith("misin")
        return _bicimle(rng, f"{g1} pardon {g2} {urun} {kuyruk}", f"{y1} pardon {y2} {urun} {kuyruk}", noktalama="?" if soru else ".")

    def ayin_gunu_degil(rng):
        a = rng.randint(2, 26)
        b = a + rng.randint(1, 4)
        ga, ya = _ayin_gunu(a, "nde")
        gb, yb = _ayin_gunu(b, "nde")
        bag = _sec(rng, ["değil", "yok pardon", "hayır"])
        konu = _sec(rng, ["teslim", "ödeme", "toplantı", "sınav", "başvuru", "kargo"])
        return _bicimle(rng, f"{konu} ayın {ga} {bag} ayın {gb}", f"{konu} ayın {ya} {bag} ayın {yb}")

    def ayin_gunu_tekrar(rng):
        a = rng.randint(2, 28)
        b = rng.randint(2, 28)
        ga, ya = _ayin_gunu(a, "nde")
        gb, yb = _ayin_gunu(b, "ne")
        return _bicimle(rng, f"yani ayın {ga} işte ayın {gb} kadar", f"yani ayın {ya} işte ayın {yb} kadar")

    def mesafe_pardon(rng):
        a = rng.randint(5, 120)
        b = a + rng.randint(5, 35)
        g1, y1 = _birim_kisalt(a, "km")
        g2, y2 = _birim_kisalt(b, "km")
        return _bicimle(rng, f"yaklaşık {g1} pardon {g2} yol kaldı", f"yaklaşık {y1} pardon {y2} yol kaldı")

    def dolgu_para(rng):
        lira = rng.randint(150, 9500)
        h, g = para_tl(lira, _sec(rng, [None, 25, 50, 75, 90]), None)
        d1 = _sec(rng, ["şey", "yani", "ıı", "işte"])
        d2 = _sec(rng, ["falan", "civarında", "yaklaşık"])
        return _bicimle(rng, f"{d1} fatura {g} {d2} geldi", f"{d1} fatura {h} {d2} geldi")

    def dolgu_saat(rng):
        h = rng.randint(2, 22)
        m = _sec(rng, [0, 15, 20, 30, 40, 45])
        sg, sy = _saat_ifad(h, m, m == 30 and h <= 12, "bulunma")
        d1 = _sec(rng, ["bak", "dur", "hadi", "yani"])
        konu = _sec(rng, SAAT_EK_KONU)
        return _bicimle(rng, f"{d1} {konu} saat {sg} başlıyor falan", f"{d1} {konu} saat {sy} başlıyor falan")

    def dolgu_yuzde(rng):
        tam = rng.randint(5, 75)
        yg, yh = _yuzde(tam)
        d1 = _sec(rng, ["bayağı", "yaklaşık", "yani işte", "şey"])
        konu = _sec(rng, ["indirim", "artış", "zam", "düşüş", "kesinti"])
        return _bicimle(rng, f"{d1} {yg} falan {konu} olmuş", f"{d1} {yh} falan {konu} olmuş")

    def dolgu_olcu(rng):
        tam = rng.randint(2, 40)
        bir = _sec(rng, ["kg", "L", "m", "km"])
        bg, bh = _birim_kisalt(tam, bir, varyant=(bir == "kg"))
        return _bicimle(rng, f"yani ıı {bg} civarında aldım işte", f"yani ıı {bh} civarında aldım işte")

    def sayi_duzeltme_kardinal(rng):
        a = rng.randint(12, 95)
        b = a + rng.randint(2, 25)
        ad = _sec(rng, ["kişi", "öğrenci", "misafir", "katılımcı", "yolcu", "çalışan"])
        return _bicimle(rng, f"ıı {S.sayi_oku(a)} değil {S.sayi_oku(b)} {ad} gelecekmiş", f"ıı {a} değil {b} {ad} gelecekmiş")

    def gb_pardon(rng):
        a = rng.choice([4, 8, 12, 16, 32, 64, 128])
        b = a * 2
        ga, ya = _birim_kisalt(a, "GB")
        gb, yb = _birim_kisalt(b, "GB")
        return _bicimle(rng, f"bak {ga} değil {gb} alalım bence", f"bak {ya} değil {yb} alalım bence")

    def litre_pardon(rng):
        a = rng.randint(1, 10)
        ga, ya = _birim_kisalt(a, "L")
        gb, yb = _birim_kisalt(a + rng.randint(1, 3), "L")
        sivi = _sec(rng, ["süt", "su", "meyve suyu", "ayran", "yağ", "benzin"])
        return _bicimle(rng, f"hadi {ga} yok {gb} {sivi} alalım bari", f"hadi {ya} yok {yb} {sivi} alalım bari")

    _ekle_liste(s, "h4", [
        ("saat", saat_tekrar, False),
        ("saat", saat_pardon, False),
        ("para", tutar_degil, False),
        ("yuzde", yuzde_tekrar, False),
        ("olcu", kilo_pardon, False),
        ("tarih", ayin_gunu_degil, False),
        ("tarih", ayin_gunu_tekrar, False),
        ("olcu", mesafe_pardon, False),
        ("para", dolgu_para, False),
        ("saat", dolgu_saat, False),
        ("yuzde", dolgu_yuzde, False),
        ("olcu", dolgu_olcu, False),
        ("kardinal", sayi_duzeltme_kardinal, False),
        ("olcu", gb_pardon, False),
        ("olcu", litre_pardon, False),
    ])

    ek_h4_kalip = [
        ("saat", "şey {st1} yani {st2} {yr} olurum"),
        ("saat", "pardon {st1} değil {st2} {yr} buluşalım"),
        ("saat", "ıı {sk} {st1} yok {st2} başlıyormuş"),
        ("saat", "hadi {st1} civarında işte {st2} çıkalım"),
        ("saat", "bak {sk} {st1} değil {st2} bitiyor"),
        ("para", "{ur} toplam {tl1} pardon {tl2} ödedik"),
        ("para", "ıı kargo dahil {tl1} değil {tl2} oldu"),
        ("para", "yani bana {ur} için {tl1} falan lazım"),
        ("para", "dur {tl1} mıydı yoksa {tl2} mıydı"),
        ("para", "bayağı pahalı yani {ur} {tl1} civarında"),
        ("para", "{ur} fiyatı {tl1} {tl2} arası değişiyor"),
        ("para", "şey kiraya {tl1} yerine {tl2} istiyorlar"),
        ("yuzde", "bak zam {yz1} değil {yz2} olacakmış"),
        ("yuzde", "yani yaklaşık {yz1} falan arttı"),
        ("yuzde", "indirim {yz1} {yz2} civarında olur"),
        ("yuzde", "ıı batarya {yz1} kalmış dur şarja takayım"),
        ("yuzde", "şey faiz {yz1} değil {yz2} çıktı diyorlar"),
        ("olcu", "pazarda {kg1} değil {kg2} domates aldım"),
        ("olcu", "yani {kg1} falan yeterli olur bence"),
        ("olcu", "ıı {gr1} değil {gr2} kıyma tartıver"),
        ("olcu", "işte yol {km1} pardon {km2} sürüyormuş"),
        ("olcu", "bak {ml1} yerine {ml2} şurup vereceksin"),
        ("olcu", "şey {mg1} değil {mg2} tablet yazmış doktor"),
        ("olcu", "yani adaptör {w1} değil {w2} alayım"),
        ("olcu", "dur bellek {gb1} değil {gb2} olsun"),
        ("olcu", "ekran {hz1} pardon {hz2} yenileme hızlıymış"),
        ("olcu", "şey {lt1} değil {lt2} süt alayım"),
        ("tarih", "{sk} ayın {ag1} değil ayın {ag2} olacak"),
        ("tarih", "yani ayın {ag1} gibi işte kesinleşir"),
        ("tarih", "bak teslimat ayın {ag1} pardon ayın {ag2}"),
        ("kardinal", "sınıfta {kr1} değil {kr2} öğrenci var"),
        ("kardinal", "yani yaklaşık {kr1} kişi falan geldi"),
        ("kardinal", "ıı kuyrukta {kr1} kişi bekliyor işte"),
        ("yari", "{ur} faturası {yr_tl} civarında geldi yani"),
        ("yari", "bak {yr_yz} falan indirim varmış"),
        ("yari", "yani disk {yr_gb} değil {yr_gb2} olsun"),
        ("olcu", "şey mesafe {mt1} pardon {mt2} olarak ölçülmüş"),
        ("olcu", "hadi {cm1} değil {cm2} keselim kumaşı"),
        # Negatif konuşma dili (geniş slotlu — sıfır tekrar, sağlıklı negatif payı!)
        ("negatif_es", "şey ona {z} {ks} haber verdi zaten"),
        ("negatif_es", "yani ıı ona sormadan {sk} için karar vermeyelim"),
        ("negatif_es", "bak {z} {ks} ile yemeği birlikte yedik işte"),
        ("negatif_es", "hadi {em} altından şu {en} kutusunu al"),
        ("negatif_kalip", "yani bi {kucuk} gün falan {yr} bekleyeceğiz"),
        ("negatif_kalip", "şey {ks} bende {kucuk} tane fazladan bıraktı"),
        ("negatif_kalip", "bayağı güzel bi {kucuk} saat süren yürüyüş oldu"),
        ("negatif_kalip", "ıı bi {kucuk} dakika sonra {ks} geri döner"),
        ("negatif_kalip", "dur bi {kucuk} kişi daha {sk} için katılacakmış"),
        ("negatif_kalip", "bak {yr} bi {kucuk} {en} daha lazım olacak"),
        ("negatif_yazili", "fatura {id_tl} geldi yani {ur} beklediğimden pahalı"),
        ("negatif_yazili", "şey {dn} ekranında {id_yz} yazıyor işte"),
        ("negatif_yazili", "bak {sk} {id_st} başlayacak falan"),
        ("negatif_yazili", "{dn} {id_gb} yani gayet yeterli bence"),
        ("negatif_yazili", "ıı {yr} cihaz {id_w} adaptörle çalışıyor"),
        ("negatif_dogal", "yani açıkçası {ks_de} {z} çok şaşırdı"),
        ("negatif_dogal", "şey {z} {yr} {ks} ile konuşuruz artık"),
        ("negatif_dogal", "hadi geç kalmadan {ks} ile hazırlanıp çıkalım"),
        ("negatif_dogal", "ıı bi saniye {en} için notlarıma bakayım"),
        ("negatif_dogal", "bayağı yoğun bir gündü işte {yr} dinlenelim"),
    ]

    def _yap_h4(kat: str, metin: str) -> Sablon:
        neg = kat.startswith("negatif")
        nok = "?" if "mıydı" in metin else "."

        def _fn(rng: random.Random) -> tuple[str, str]:
            g = h = metin
            if "{z}" in g:
                v = _sec(rng, ZAMANLAR); g, h = g.replace("{z}", v), h.replace("{z}", v)
            if "{yr}" in g:
                v = _sec(rng, YERLER); g, h = g.replace("{yr}", v), h.replace("{yr}", v)
            if "{ks}" in g:
                v = _sec(rng, KISILER_LOC); g, h = g.replace("{ks}", v), h.replace("{ks}", v)
            if "{ks_de}" in g:
                v = _sec(rng, KISILER_LOC)
                bag = f"{v} d{ae(son_unlu(v))}"
                g, h = g.replace("{ks_de}", bag), h.replace("{ks_de}", bag)
            if "{ur}" in g:
                v = _sec(rng, URUNLER); g, h = g.replace("{ur}", v), h.replace("{ur}", v)
            if "{dn}" in g:
                v = _sec(rng, DONANIMLAR); g, h = g.replace("{dn}", v), h.replace("{dn}", v)
            if "{sk}" in g:
                v = _sec(rng, SAAT_EK_KONU); g, h = g.replace("{sk}", v), h.replace("{sk}", v)
            if "{em}" in g:
                v = _sec(rng, ES_MEKAN); g, h = g.replace("{em}", v), h.replace("{em}", v)
            if "{en}" in g:
                v = _sec(rng, ES_NESNE); g, h = g.replace("{en}", v), h.replace("{en}", v)
            if "{st1}" in g:
                h1 = rng.randint(1, 21)
                g1, y1 = _saat_ifad(h1, 0, False, "bulunma")
                g2, y2 = _saat_ifad(h1, _sec(rng, [15, 30, 45]), h1 <= 12, "bulunma")
                g = g.replace("{st1}", f"saat {g1}").replace("{st2}", f"saat {g2}")
                h = h.replace("{st1}", f"saat {y1}").replace("{st2}", f"saat {y2}")
            if "{tl1}" in g:
                a = rng.randint(120, 4500)
                b = a + rng.randint(30, 1400)
                ha, ga = para_tl(a, None, None)
                hb, gb = para_tl(b, None, None)
                g, h = g.replace("{tl1}", ga).replace("{tl2}", gb), h.replace("{tl1}", ha).replace("{tl2}", hb)
            if "{yz1}" in g:
                a = rng.randint(5, 55)
                b = a + rng.randint(3, 20)
                ga, ya = _yuzde(a)
                gb, yb = _yuzde(b)
                g, h = g.replace("{yz1}", ga).replace("{yz2}", gb), h.replace("{yz1}", ya).replace("{yz2}", yb)
            if "{kg1}" in g:
                a = rng.randint(1, 10)
                ga, ya = _birim_kisalt(a, "kg", varyant=True)
                gb, yb = _birim_kisalt(a, "kg", kesir="5", bucuk=True, varyant=True)
                g, h = g.replace("{kg1}", ga).replace("{kg2}", gb), h.replace("{kg1}", ya).replace("{kg2}", yb)
            if "{gr1}" in g:
                a = rng.choice([150, 200, 250, 300, 350, 400, 500, 600, 750])
                b = a + rng.choice([100, 150, 200, 250])
                ga, ya = _birim_kisalt(a, "g")
                gb, yb = _birim_kisalt(b, "g")
                g, h = g.replace("{gr1}", ga).replace("{gr2}", gb), h.replace("{gr1}", ya).replace("{gr2}", yb)
            if "{km1}" in g:
                a = rng.randint(5, 110)
                b = a + rng.randint(5, 35)
                ga, ya = _birim_kisalt(a, "km")
                gb, yb = _birim_kisalt(b, "km")
                g, h = g.replace("{km1}", ga).replace("{km2}", gb), h.replace("{km1}", ya).replace("{km2}", yb)
            if "{ml1}" in g:
                a = rng.choice([5, 10, 15, 20, 25])
                ga, ya = _birim_kisalt(a, "mL")
                gb, yb = _birim_kisalt(a + 5, "mL")
                g, h = g.replace("{ml1}", ga).replace("{ml2}", gb), h.replace("{ml1}", ya).replace("{ml2}", yb)
            if "{mg1}" in g:
                a = rng.choice([100, 250, 500])
                ga, ya = _birim_kisalt(a, "mg")
                gb, yb = _birim_kisalt(a * 2, "mg")
                g, h = g.replace("{mg1}", ga).replace("{mg2}", gb), h.replace("{mg1}", ya).replace("{mg2}", yb)
            if "{w1}" in g:
                a = rng.choice([20, 25, 33, 45, 65])
                b = a + rng.choice([20, 30, 35, 55])
                ga, ya = _birim_kisalt(a, "W")
                gb, yb = _birim_kisalt(b, "W")
                g, h = g.replace("{w1}", ga).replace("{w2}", gb), h.replace("{w1}", ya).replace("{w2}", yb)
            if "{gb1}" in g:
                a = rng.choice([4, 8, 12, 16, 32, 64])
                ga, ya = _birim_kisalt(a, "GB")
                gb, yb = _birim_kisalt(a * 2, "GB")
                g, h = g.replace("{gb1}", ga).replace("{gb2}", gb), h.replace("{gb1}", ya).replace("{gb2}", yb)
            if "{hz1}" in g:
                a = rng.choice([60, 75, 90, 120, 144])
                b = a + rng.choice([30, 45, 60, 96])
                ga, ya = _birim_kisalt(a, "Hz")
                gb, yb = _birim_kisalt(b, "Hz")
                g, h = g.replace("{hz1}", ga).replace("{hz2}", gb), h.replace("{hz1}", ya).replace("{hz2}", yb)
            if "{lt1}" in g:
                a = rng.randint(1, 8)
                ga, ya = _birim_kisalt(a, "L")
                gb, yb = _birim_kisalt(a + rng.randint(1, 3), "L")
                g, h = g.replace("{lt1}", ga).replace("{lt2}", gb), h.replace("{lt1}", ya).replace("{lt2}", yb)
            if "{ag1}" in g:
                a = rng.randint(2, 26)
                ga, ya = _ayin_gunu(a, "nde")
                gb, yb = _ayin_gunu(a + rng.randint(1, 3), "nde")
                g, h = g.replace("{ag1}", ga).replace("{ag2}", gb), h.replace("{ag1}", ya).replace("{ag2}", yb)
            if "{kr1}" in g:
                a = rng.randint(11, 80)
                b = a + rng.randint(3, 25)
                g, h = g.replace("{kr1}", S.sayi_oku(a)).replace("{kr2}", S.sayi_oku(b)), h.replace("{kr1}", str(a)).replace("{kr2}", str(b))
            if "{yr_tl}" in g:
                n = rng.randint(1100, 95000)
                g, h = g.replace("{yr_tl}", f"{n} lira"), h.replace("{yr_tl}", f"{S.yaz_sayi(n)} TL")
            if "{yr_yz}" in g:
                tam = rng.randint(5, 65)
                g, h = g.replace("{yr_yz}", f"yüzde {tam},5"), h.replace("{yr_yz}", f"%{tam},5")
            if "{yr_gb}" in g:
                a = rng.choice([8, 16, 32, 64, 128])
                g, h = g.replace("{yr_gb}", f"{a} gigabayt").replace("{yr_gb2}", f"{a*2} gigabayt"), h.replace("{yr_gb}", f"{a} GB").replace("{yr_gb2}", f"{a*2} GB")
            if "{mt1}" in g:
                a = rng.randint(15, 180)
                ga, ya = _birim_kisalt(a, "m")
                gb, yb = _birim_kisalt(a + rng.randint(10, 40), "m")
                g, h = g.replace("{mt1}", ga).replace("{mt2}", gb), h.replace("{mt1}", ya).replace("{mt2}", yb)
            if "{cm1}" in g:
                a = rng.randint(20, 160)
                ga, ya = _birim_kisalt(a, "cm", varyant=True)
                gb, yb = _birim_kisalt(a + rng.randint(10, 40), "cm", varyant=True)
                g, h = g.replace("{cm1}", ga).replace("{cm2}", gb), h.replace("{cm1}", ya).replace("{cm2}", yb)
            if "{kucuk}" in g:
                s_k = S.sayi_oku(rng.randint(2, 8))
                g, h = g.replace("{kucuk}", s_k), h.replace("{kucuk}", s_k)
            if "{id_tl}" in g:
                ph, _ = para_tl(rng.randint(250, 28000), _sec(rng, [None, 25, 50, 90]), None)
                g, h = g.replace("{id_tl}", ph), h.replace("{id_tl}", ph)
            if "{id_yz}" in g:
                y = f"%{rng.randint(8, 85)}"
                g, h = g.replace("{id_yz}", y), h.replace("{id_yz}", y)
            if "{id_st}" in g:
                y = f"saat {rng.randint(8, 22)}.{rng.choice(['05', '15', '30', '45'])}'te"
                # 15/45 -> 'te, 05 -> 'te, 30 -> 'da
                dak = rng.choice([("05", "te"), ("15", "te"), ("30", "da"), ("45", "te")])
                y = f"saat {rng.randint(8, 22)}.{dak[0]}'{dak[1]}"
                g, h = g.replace("{id_st}", y), h.replace("{id_st}", y)
            if "{id_gb}" in g:
                y = f"{rng.choice([8, 16, 32, 64, 128])} GB"
                g, h = g.replace("{id_gb}", y), h.replace("{id_gb}", y)
            if "{id_w}" in g:
                y = f"{rng.choice([25, 33, 45, 65, 90, 120])} W"
                g, h = g.replace("{id_w}", y), h.replace("{id_w}", y)
            return _bicimle(rng, g, h, noktalama=nok)

        return Sablon("", "h4", kat, _fn, neg)

    idx = len(s) + 1
    for i, (kat, metin) in enumerate(ek_h4_kalip):
        sb = _yap_h4(kat, metin)
        s.append(Sablon(f"v4h-h4-{idx + i:03d}", "h4", sb.kategori, sb.uret, sb.negatif))
    return s


# ======================================================================================
# H5 · Çok cümleli dikte pasajları (2–3 kısa cümle, <= 180 bayt) (~6.000 train)
# ======================================================================================

def _h5_cumle_havuzu() -> dict[str, Callable[[random.Random], tuple[str, str]]]:
    def p_saat(rng):
        h = rng.randint(7, 22)
        m = _sec(rng, [0, 10, 15, 20, 30, 40, 45, 50])
        sg, sy = _saat_ifad(h, m, m == 30 and h <= 12, "bulunma")
        ad = _sec(rng, SAAT_EK_KONU).capitalize()
        if ad[0] == "i":
            ad = "İ" + ad[1:]
        return f"{ad} saat {sg}.", f"{ad} saat {sy}."

    def p_sure(rng):
        n = rng.randint(12, 95)
        ad = _sec(rng, ["Yaklaşık", "Toplamda", "En fazla", "Tahminen", "Ortalama"])
        return f"{ad} {S.sayi_oku(n)} dakika sürer.", f"{ad} {n} dakika sürer."

    def p_para(rng):
        lira = rng.randint(85, 14500)
        kurus = _sec(rng, [None, 25, 50, 75, 90, 99])
        ph, pg = para_tl(lira, kurus, None)
        ad = _sec(rng, ["Fiyatı", "Toplamı", "Ücreti", "Bedeli", "Sipariş"])
        return f"{ad} {pg} tuttu.", f"{ad} {ph} tuttu."

    def p_yuzde(rng):
        tam = rng.randint(5, 75)
        yg, yh = _yuzde(tam)
        ad = _sec(rng, ["Bugün", "Bu hafta", "Sepette", "Kasada", "Sitede"])
        return f"{ad} {yg} indirim var.", f"{ad} {yh} indirim var."

    def p_olcu(rng):
        tur = _sec(rng, ["g", "kg", "mL", "mg", "km", "GB", "W", "Hz"])
        if tur == "g":
            bg, bh = _birim_kisalt(rng.choice(list(range(100, 950, 50))), "g")
            mey = _sec(rng, ["kiraz", "çilek", "biber", "ceviz", "fındık", "zeytin"])
            return f"Bugün de {bg} {mey} aldı.", f"Bugün de {bh} {mey} aldı."
        if tur == "kg":
            bg, bh = _birim_kisalt(rng.randint(1, 9), "kg", kesir="5" if rng.random() < 0.45 else "", bucuk=True, varyant=True)
            mey = _sec(rng, ["elma", "armut", "domates", "patates", "portakal"])
            return f"Marketten {bg} {mey} aldım.", f"Marketten {bh} {mey} aldım."
        if tur == "mL":
            bg, bh = _birim_kisalt(rng.choice([5, 10, 15, 20, 25, 50, 100]), "mL")
            return f"Akşam {bg} şurup içecek.", f"Akşam {bh} şurup içecek."
        if tur == "mg":
            bg, bh = _birim_kisalt(rng.choice([100, 250, 400, 500, 750, 1000]), "mg")
            return f"Sabah {bg} tablet aldı.", f"Sabah {bh} tablet aldı."
        if tur == "km":
            bg, bh = _birim_kisalt(rng.randint(5, 160), "km")
            return f"Yolda {bg} mesafe kaldı.", f"Yolda {bh} mesafe kaldı."
        if tur == "GB":
            bg, bh = _birim_kisalt(rng.choice([8, 16, 32, 64, 128, 256]), "GB")
            return f"Cihazda {bg} bellek var.", f"Cihazda {bh} bellek var."
        if tur == "W":
            bg, bh = _birim_kisalt(rng.choice([25, 33, 45, 65, 90, 120]), "W")
            return f"Kutudan {bg} adaptör çıktı.", f"Kutudan {bh} adaptör çıktı."
        bg, bh = _birim_kisalt(rng.choice([60, 75, 90, 120, 144, 165, 240]), "Hz")
        return f"Ekranı {bg} ayarladım.", f"Ekranı {bh} ayarladım."

    def p_tarih(rng):
        tg, th = _tarih_guvenli(rng, yilli=False, ekli=True)
        ad = _sec(rng, ["Başvuru", "Teslimat", "Kayıt", "Kampanya", "Süreç"])
        return f"{ad} {tg} bitiyor.", f"{ad} {th} bitiyor."

    def p_sira(rng):
        n = rng.randint(1, 18)
        yer = _sec(rng, ["Ofis", "Derslik", "Salon", "Klinik", "Birim"])
        return f"{yer} {S.sira_oku(n)} katta yer alıyor.", f"{yer} {n}. katta yer alıyor."

    def p_yari(rng):
        n = rng.randint(5, 65)
        ad = _sec(rng, ["İndirim", "Artış", "Oran", "Kesinti", "Komisyon"])
        return f"{ad} yüzde {n} oldu.", f"{ad} %{n} oldu."

    def p_hava(rng):
        bg, bh = _birim_kisalt(rng.randint(2, 40), "C")
        v = _sec(rng, ["Sabah", "Öğlen", "Akşam", "Yarın"])
        return f"{v} hava {bg} olacak.", f"{v} hava {bh} olacak."

    def n_ona(rng):
        ks = _sec(rng, KISILER_LOC)
        z = _sec(rng, ["dün", "sabah", "akşam", "geçen gün"])
        metin = _sec(rng, [
            f"Ona {z} mesaj attım.",
            f"Ona {z} haber verdim.",
            f"{z.capitalize()} ona uğradım.",
            f"Onu {z} {ks} ile gördüm.",
            f"Ondan {z} yanıt bekledik.",
        ])
        return metin, metin

    def n_fiil_yedi(rng):
        ks = _sec(rng, KISILER_LOC)
        z = _sec(rng, ["dün", "sabah", "öğlen", "akşam"])
        yem = _sec(rng, ["elmayı", "simidi", "yemeği", "çorbayı", "pastayı", "börek", "salatayı"])
        if yem == "börek":
            return f"{ks} {z} sıcak börek yedi.", f"{ks} {z} sıcak börek yedi."
        return f"{ks} {z} {yem} yedi.", f"{ks} {z} {yem} yedi."

    def n_diger_es(rng):
        em = _sec(rng, ES_MEKAN)
        en = _sec(rng, ES_NESNE)
        ks = _sec(rng, KISILER_LOC)
        metin = _sec(rng, [
            f"{en.capitalize()} {em} altında kaldı.",
            f"{ks} soğuk suyla yüzünü yıkadı.",
            f"{ks} akşamüstü otobüse bindi.",
            f"{ks} yarışı ikinci bitirdi.",
        ])
        return metin, metin

    def n_genel(rng):
        ks = _sec(rng, KISILER_LOC)
        yr = _sec(rng, YERLER)
        metin = _sec(rng, [
            f"{ks} ile yemek yedik.",
            f"Sonra {yr} uzun konuştuk.",
            f"Yarın {yr} tekrar görüşürüz.",
            f"Planlarda şimdilik değişiklik yok.",
            f"Bu konu akşam netleşecek.",
            f"Dosyaları {yr} bıraktım.",
            f"Hava bugün oldukça açıktı.",
            f"Kargo henüz elimize ulaşmadı.",
            f"{ks} notları kontrol etti.",
        ])
        return metin, metin

    def n_kucuk(rng):
        s_k = S.sayi_oku(rng.randint(2, 8))
        metin = _sec(rng, [
            f"Elimizde {s_k} bilet kaldı.",
            f"Yalnız {s_k} gün bekleyeceğiz.",
            f"Masada {s_k} kişi oturuyordu.",
            f"Dolapta {s_k} kutu duruyor.",
        ])
        return metin, metin

    def n_idemp(rng):
        metin = _sec(rng, [
            f"Fatura {S.yaz_sayi(rng.randint(250, 24000))} TL geldi.",
            f"Oran %{rng.randint(8, 82)} olarak yazıyor.",
            f"Cihaz {rng.choice([8, 16, 32, 64, 128])} GB bellekle geliyor.",
        ])
        return metin, metin

    return {
        "p_saat": p_saat, "p_sure": p_sure, "p_para": p_para, "p_yuzde": p_yuzde,
        "p_olcu": p_olcu, "p_tarih": p_tarih, "p_sira": p_sira, "p_yari": p_yari, "p_hava": p_hava,
        "n_ona": n_ona, "n_yedi": n_fiil_yedi, "n_es": n_diger_es,
        "n_genel": n_genel, "n_kucuk": n_kucuk, "n_idemp": n_idemp,
    }


def _h5_sablonlari() -> list[Sablon]:
    s: list[Sablon] = []
    havuz = _h5_cumle_havuzu()

    kombinasyonlar = [
        # Pozitif + Pozitif (2 cümle)
        ("karisik", ("p_saat", "p_sure")),
        ("karisik", ("p_saat", "p_para")),
        ("karisik", ("p_saat", "p_yuzde")),
        ("karisik", ("p_saat", "p_olcu")),
        ("karisik", ("p_saat", "p_tarih")),
        ("karisik", ("p_saat", "p_sira")),
        ("karisik", ("p_para", "p_yuzde")),
        ("karisik", ("p_para", "p_olcu")),
        ("karisik", ("p_para", "p_tarih")),
        ("karisik", ("p_para", "p_sure")),
        ("karisik", ("p_olcu", "p_yuzde")),
        ("karisik", ("p_olcu", "p_hava")),
        ("karisik", ("p_tarih", "p_sira")),
        ("karisik", ("p_tarih", "p_para")),
        ("karisik", ("p_hava", "p_sure")),
        ("karisik", ("p_yari", "p_para")),
        ("karisik", ("p_yari", "p_olcu")),
        ("karisik", ("p_sira", "p_saat")),
        ("karisik", ("p_yuzde", "p_sure")),
        ("karisik", ("p_hava", "p_olcu")),
        # Negatif + Pozitif (2 cümle)
        ("karisik", ("n_ona", "p_saat")),
        ("karisik", ("n_ona", "p_para")),
        ("karisik", ("n_ona", "p_tarih")),
        ("karisik", ("n_ona", "p_yuzde")),
        ("karisik", ("n_genel", "p_saat")),
        ("karisik", ("n_genel", "p_olcu")),
        ("karisik", ("n_genel", "p_para")),
        ("karisik", ("n_es", "p_saat")),
        ("karisik", ("n_es", "p_olcu")),
        ("karisik", ("n_kucuk", "p_para")),
        ("karisik", ("n_kucuk", "p_saat")),
        ("karisik", ("n_idemp", "p_yuzde")),
        # Pozitif + Negatif (2 cümle)
        ("karisik", ("p_saat", "n_genel")),
        ("karisik", ("p_para", "n_ona")),
        ("karisik", ("p_olcu", "n_genel")),
        ("karisik", ("p_yuzde", "n_kucuk")),
        ("karisik", ("p_tarih", "n_genel")),
        ("karisik", ("p_hava", "n_es")),
        # Fiil + Sayı (2 cümle)
        ("karisik", ("n_yedi", "p_olcu")),
        ("karisik", ("n_yedi", "p_para")),
        ("karisik", ("n_yedi", "p_saat")),
        ("karisik", ("n_yedi", "p_sure")),
        ("karisik", ("p_olcu", "n_yedi")),
        ("karisik", ("p_para", "n_yedi")),
        # 3 cümleli dikte pasajları (<= 180 bayt)
        ("karisik", ("n_ona", "p_saat", "p_sure")),
        ("karisik", ("n_yedi", "p_olcu", "n_genel")),
        ("karisik", ("p_saat", "p_sira", "n_genel")),
        ("karisik", ("n_genel", "p_para", "p_yuzde")),
        ("karisik", ("p_hava", "n_kucuk", "p_saat")),
        ("karisik", ("p_tarih", "n_genel", "p_para")),
        ("karisik", ("n_es", "p_saat", "p_sure")),
        ("karisik", ("p_olcu", "n_ona", "p_tarih")),
        ("karisik", ("p_yuzde", "p_para", "n_genel")),
        ("karisik", ("n_genel", "p_saat", "p_olcu")),
        # Tamamen negatif iki cümle
        ("negatif_es", ("n_ona", "n_genel")),
        ("negatif_es", ("n_ona", "n_es")),
        ("negatif_es", ("n_yedi", "n_genel")),
        ("negatif_es", ("n_es", "n_genel")),
        ("negatif_kalip", ("n_kucuk", "n_genel")),
        ("negatif_kalip", ("n_ona", "n_kucuk")),
        ("negatif_yazili", ("n_idemp", "n_genel")),
        ("negatif_yazili", ("n_genel", "n_idemp")),
        ("negatif_dogal", ("n_genel", "n_genel")),
        ("negatif_es", ("n_yedi", "n_ona")),
        ("negatif_kalip", ("n_kucuk", "n_es")),
    ]

    def _yap_h5(kat: str, parcalar: tuple[str, ...]) -> Sablon:
        neg = kat.startswith("negatif")

        def _fn(rng: random.Random) -> tuple[str, str]:
            gs, hs = [], []
            for p in parcalar:
                g_c, h_c = havuz[p](rng)
                gs.append(g_c)
                hs.append(h_c)
            g = " ".join(gs)
            h = " ".join(hs)
            if rng.random() < 0.55:
                if g == h:
                    d = _duzlestir_hedef(g)
                    return d, d
                gd = _duzlestir_hedef(g) if re.search(r"\d\s*(?:TL|GB|MB|TB|Hz|MHz|kHz|W|kW|V|kWh|L|mL|°C)\b", g) else duzlestir_bicim(g)
                return gd, _duzlestir_hedef(h)
            return g, h

        return Sablon("", "h5", kat, _fn, neg)

    for i, (kat, parcalar) in enumerate(kombinasyonlar, 1):
        sb = _yap_h5(kat, parcalar)
        s.append(Sablon(f"v4h-h5-{i:03d}", "h5", sb.kategori, sb.uret, sb.negatif))
    return s


# ======================================================================================
# Üretim motoru (deterministik, katmanlı ayrık şablon bölmeleri)
# ======================================================================================

def tum_sablonlari_kur() -> list[Sablon]:
    sablonlar = (
        _h1_sablonlari()
        + _h2_sablonlari()
        + _h3_sablonlari()
        + _h4_sablonlari()
        + _h5_sablonlari()
    )
    ids = [s.id for s in sablonlar]
    assert len(ids) == len(set(ids)), "Yinelenen şablon kimliği!"
    return sablonlar


def sablonlari_bol(sablonlar: list[Sablon], seed: int) -> dict[str, dict[str, list[Sablon]]]:
    """Her alt olgu içinde şablonların ~%17'si teste, ~%10'u doğrulamaya, kalanı eğitime ayrılır.
    Her bölümde en az 1 negatif şablon bulunmasını garanti eder."""
    rng = random.Random(seed + 919)
    sonuc: dict[str, dict[str, list[Sablon]]] = {}
    for alt in ALT_KOTALAR:
        grup_poz = [s for s in sablonlar if s.alt == alt and not s.negatif]
        grup_neg = [s for s in sablonlar if s.alt == alt and s.negatif]
        rng.shuffle(grup_poz)
        rng.shuffle(grup_neg)

        def _bol(liste: list[Sablon], te_min: int, va_min: int):
            n = len(liste)
            nt = max(te_min, round(n * 0.17)) if n >= 3 else 1
            nv = max(va_min, round(n * 0.10)) if n >= 3 else 1
            return liste[:nt], liste[nt : nt + nv], liste[nt + nv :]

        te_p, va_p, tr_p = _bol(grup_poz, 3, 2)
        te_n, va_n, tr_n = _bol(grup_neg, 1, 1)
        sonuc[alt] = {
            "test": te_p + te_n,
            "validation": va_p + va_n,
            "train": tr_p + tr_n,
        }
    return sonuc


def uret_kaynak_h(
    seed: int = 4403,
    train_hedef: int = 32000,
    val_hedef: int = 1200,
    test_hedef: int = 1200,
) -> tuple[dict[str, list[dict]], dict]:
    haric_md5 = haric_md5_yukle()
    haric_4gram = haric_4gram_yukle()
    tum_sablonlar = tum_sablonlari_kur()
    bolunmus = sablonlari_bol(tum_sablonlar, seed)

    hedefler = {"test": test_hedef, "validation": val_hedef, "train": train_hedef}
    bolumler: dict[str, list[dict]] = {"train": [], "validation": [], "test": []}
    gorulen_girdi: set[str] = set()
    gorulen_hedef_poz: set[str] = set()
    elenen = Counter()
    rng = random.Random(seed)

    neg_oran_alt = {"h1": 0.16, "h2": 0.14, "h3": 0.18, "h4": 0.25, "h5": 0.19}

    for bolum_ad in ("test", "validation", "train"):
        toplam = hedefler[bolum_ad]
        alt_kotalar = _kota(toplam, ALT_KOTALAR)
        max_sablon = max(12, int(toplam * 0.014)) if bolum_ad == "train" else toplam
        max_ilk = max(20, int(toplam * 0.055)) if bolum_ad == "train" else toplam
        ilk_say: Counter[str] = Counter()
        sab_say: Counter[str] = Counter()

        for alt in ALT_KOTALAR:
            kota_alt = alt_kotalar[alt]
            adaylar = bolunmus[alt][bolum_ad]
            poz_aday = [s for s in adaylar if not s.negatif]
            neg_aday = [s for s in adaylar if s.negatif]
            neg_hedef = round(kota_alt * neg_oran_alt[alt]) if neg_aday else 0
            poz_hedef = kota_alt - neg_hedef

            for is_neg, alt_kota in ((True, neg_hedef), (False, poz_hedef)):
                havuz = neg_aday if is_neg else poz_aday
                if not havuz or alt_kota <= 0:
                    continue
                uretilen = 0
                deneme = 0
                max_deneme = max(alt_kota * 60, 4000)
                while uretilen < alt_kota and deneme < max_deneme:
                    deneme += 1
                    uygun = [x for x in havuz if sab_say[x.id] < max_sablon]
                    if not uygun:
                        break
                    sb = uygun[rng.randrange(len(uygun))]
                    g, h = sb.uret(rng)
                    g = re.sub(r"\s+", " ", g).strip()
                    h = re.sub(r"\s+", " ", h).strip()
                    if not g or not h:
                        elenen["bos"] += 1
                        continue
                    if g in gorulen_girdi:
                        elenen["tekrar_girdi"] += 1
                        continue
                    if g != h and h in gorulen_hedef_poz:
                        elenen["tekrar_hedef_poz"] += 1
                        continue
                    ilk = lower_tr(g.split()[0])
                    if ilk_say[ilk] >= max_ilk:
                        elenen["ilk_sozcuk_tavan"] += 1
                        continue
                    ok, neden = satir_gecerli_mi(g, h, haric_md5, haric_4gram, koru_zorunlu=True)
                    if not ok:
                        elenen[neden] += 1
                        continue
                    gorulen_girdi.add(g)
                    if g != h:
                        gorulen_hedef_poz.add(h)
                    ilk_say[ilk] += 1
                    sab_say[sb.id] += 1
                    bolumler[bolum_ad].append({
                        "girdi": g,
                        "hedef": h,
                        "kategori": sb.kategori,
                        "sablon": sb.id,
                    })
                    uretilen += 1

                # Eksik kalırsa karşı taraftan tamamlama (aynı alt olgu içinde)
                if is_neg and uretilen < alt_kota:
                    poz_hedef += (alt_kota - uretilen)

        rng.shuffle(bolumler[bolum_ad])

    rapor = kaynak_raporu("h", bolumler, haric_md5, haric_4gram, min_sablon=250)
    rapor["seed"] = seed
    rapor["alt_olgu_sayilari"] = {
        bolum: dict(sorted(Counter(r["sablon"].split("-")[1] for r in rows).items()))
        for bolum, rows in bolumler.items()
    }
    rapor["toplam_sablon_tanim"] = len(tum_sablonlar)
    rapor["bolunmus_sablon_sayisi"] = {
        b: sum(len(bolunmus[alt][b]) for alt in ALT_KOTALAR) for b in ("train", "validation", "test")
    }
    rapor["test_sablon_orani"] = round(rapor["bolunmus_sablon_sayisi"]["test"] / len(tum_sablonlar), 4)
    rapor["val_sablon_orani"] = round(rapor["bolunmus_sablon_sayisi"]["validation"] / len(tum_sablonlar), 4)
    rapor["elenen"] = dict(sorted(elenen.items()))
    return bolumler, rapor


def main() -> None:
    ap = argparse.ArgumentParser(description="Megazeka-Sayı v4 · Kaynak H (modern Türkçe & ASR)")
    ap.add_argument("--seed", type=int, default=4403)
    ap.add_argument("--out", type=Path, default=KOK / "data" / "v4")
    ap.add_argument("--train", type=int, default=32000)
    ap.add_argument("--validation", type=int, default=1200)
    ap.add_argument("--test", type=int, default=1200)
    args = ap.parse_args()

    bolumler, rapor = uret_kaynak_h(
        seed=args.seed,
        train_hedef=args.train,
        val_hedef=args.validation,
        test_hedef=args.test,
    )
    args.out.mkdir(parents=True, exist_ok=True)
    for b in ("train", "validation", "test"):
        yaz_jsonl(args.out / f"h-{b}.jsonl", bolumler[b])
    rapor_yolu = args.out / "h-rapor.json"
    rapor_yolu.write_text(json.dumps(rapor, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps({
        "kaynak": rapor["kaynak"],
        "satirlar": {b: rapor["bolumler"][b]["satir"] for b in ("train", "validation", "test")},
        "negatif_payi": {b: rapor["bolumler"][b]["negatif_payi"] for b in ("train", "validation", "test")},
        "toplam_sablon": rapor["toplam_sablon_tanim"],
        "test_sablon_orani": rapor["test_sablon_orani"],
        "val_sablon_orani": rapor["val_sablon_orani"],
        "hepsi_gecti": rapor["hepsi_gecti"],
        "elenen": rapor["elenen"],
    }, ensure_ascii=False, indent=2))
    if not rapor["hepsi_gecti"]:
        basarisiz = {k: v for k, v in rapor["esikler"].items() if not v["gecti"]}
        print("BAŞARISIZ EŞİKLER:", json.dumps(basarisiz, ensure_ascii=False, indent=2), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
