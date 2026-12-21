"""Megazeka-Sayı v4 · Kaynak H (`training/v4_modern_asr.py`) birim testleri."""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

import pytest

KOK = Path(__file__).resolve().parent.parent
if str(KOK / "src") not in sys.path:
    sys.path.insert(0, str(KOK / "src"))
if str(KOK / "training") not in sys.path:
    sys.path.insert(0, str(KOK / "training"))

import v4_modern_asr as H  # noqa: E402
from megazeka_sayi.cikarim import koru  # noqa: E402
from v4_ortak import (  # noqa: E402
    BAYT_SINIRI,
    haric_4gram_yukle,
    haric_md5_yukle,
    oku_jsonl,
    satir_gecerli_mi,
)

DATA_DIR = KOK / "data" / "v4"


def test_deterministik_uretim():
    b1, r1 = H.uret_kaynak_h(seed=4403, train_hedef=400, val_hedef=80, test_hedef=80)
    b2, r2 = H.uret_kaynak_h(seed=4403, train_hedef=400, val_hedef=80, test_hedef=80)
    assert b1 == b2
    assert r1["bolumler"] == r2["bolumler"]


def test_sablon_yapisi_ve_ayrimi():
    sablonlar = H.tum_sablonlari_kur()
    assert len(sablonlar) >= 280
    ids = [s.id for s in sablonlar]
    assert len(ids) == len(set(ids))
    assert all(re.fullmatch(r"v4h-h[1-5]-\d{3}", sid) for sid in ids)

    bol = H.sablonlari_bol(sablonlar, 4403)
    tr, va, te = set(), set(), set()
    for alt in H.ALT_KOTALAR:
        assert len(bol[alt]["train"]) > 0
        assert len(bol[alt]["validation"]) > 0
        assert len(bol[alt]["test"]) > 0
        tr |= {s.id for s in bol[alt]["train"]}
        va |= {s.id for s in bol[alt]["validation"]}
        te |= {s.id for s in bol[alt]["test"]}
    assert not (tr & va)
    assert not (tr & te)
    assert not (va & te)
    assert len(te) / len(sablonlar) >= 0.15
    assert len(va) / len(sablonlar) >= 0.08


def test_birim_ve_tl_cekimi_dogru():
    g_kwh, h_kwh = H._birim_kisalt(120, "kWh", ek="lik")
    assert g_kwh == "yüz yirmi kilovatsaatlik"
    assert h_kwh == "120 kWh'lik"
    assert koru(g_kwh, h_kwh) == (h_kwh, [])

    g_kwh2, h_kwh2 = H._birim_kisalt(120, "kWh", ek="bulunma", varyant=True)
    assert g_kwh2 == "yüz yirmi kilovat saatte"
    assert h_kwh2 == "120 kWh'te"
    assert koru(g_kwh2, h_kwh2) == (h_kwh2, [])

    h_tl, g_tl = H.para_tl(18500, None, "ayrilma")
    assert h_tl == "18.500 TL'den"
    assert g_tl == "on sekiz bin beş yüz liradan"
    assert koru(g_tl, h_tl) == (h_tl, [])

    h_tl2, g_tl2 = H.para_tl(1299, 90, None)
    assert h_tl2 == "1.299,90 TL"
    assert g_tl2 == "bin iki yüz doksan dokuz lira doksan kuruş"
    assert koru(g_tl2, h_tl2) == (h_tl2, [])


def test_duzlestir_hedef_sira_ve_kisaltma_korur():
    s = "Toplantı 15 Mayıs 2027'de 1. katta 32 GB bellek ve 120 kWh ile 1.250 TL tuttu."
    out = H._duzlestir_hedef(s)
    assert "15 Mayıs" in out
    assert "1. katta" in out
    assert "32 GB" in out
    assert "120 kWh" in out
    assert "1.250 TL" in out
    assert out.startswith("toplantı")
    assert not out.endswith(".")


def test_uretilen_dosyalar_ve_rapor():
    rapor_yolu = DATA_DIR / "h-rapor.json"
    assert rapor_yolu.exists(), "data/v4/h-rapor.json eksik"
    rapor = json.loads(rapor_yolu.read_text(encoding="utf-8"))
    assert rapor["kaynak"] == "h"
    assert rapor["hepsi_gecti"] is True
    assert rapor["bolumler"]["train"]["satir"] == 32000
    assert rapor["bolumler"]["validation"]["satir"] == 1200
    assert rapor["bolumler"]["test"]["satir"] == 1200
    assert 0.15 <= rapor["train_negatif_payi"] <= 0.25
    assert rapor["toplam_sablon_tanim"] >= 280
    assert rapor["test_sablon_orani"] >= 0.15
    assert rapor["val_sablon_orani"] >= 0.08
    for ad, val in rapor["esikler"].items():
        assert val["gecti"] is True, f"Eşik geçmedi: {ad}={val}"


def test_uretilen_kalite_ve_izolasyon():
    h_md5 = haric_md5_yukle()
    h_4g = haric_4gram_yukle()
    train = oku_jsonl(DATA_DIR / "h-train.jsonl")
    val = oku_jsonl(DATA_DIR / "h-validation.jsonl")
    test = oku_jsonl(DATA_DIR / "h-test.jsonl")

    # Bölüm izolasyonu
    tr_s = {r["sablon"] for r in train}
    va_s = {r["sablon"] for r in val}
    te_s = {r["sablon"] for r in test}
    assert not (te_s & (tr_s | va_s))
    assert not (va_s & tr_s)

    tr_g = {r["girdi"] for r in train}
    va_g = {r["girdi"] for r in val}
    te_g = {r["girdi"] for r in test}
    assert not (te_g & (tr_g | va_g))
    assert not (va_g & tr_g)

    # Alt olgu kapsamı
    alt_say = Counter(r["sablon"].split("-")[1] for r in train)
    assert set(alt_say.keys()) == {"h1", "h2", "h3", "h4", "h5"}
    assert alt_say["h1"] == 7500
    assert alt_say["h2"] == 5500
    assert alt_say["h3"] == 6500
    assert alt_say["h4"] == 6500
    assert alt_say["h5"] == 6000

    # Düz / noktalı oranı ~%55 / %45
    duz_oran = sum(1 for r in train if r["girdi"][0].islower()) / len(train)
    assert 0.45 <= duz_oran <= 0.65

    # Val + test tamamı ve train'de biçim/morfoloji/koru/yasak desen kontrolü
    bozuk_re = re.compile(r"\b(?:saatta|saatlık|ocaka|aralıkı|metreymış|mymış)\b", re.IGNORECASE)
    sira_kayip_re = re.compile(r"\b\d+\s+(?:katta|dakikada|turda|seti|maddenin|fıkrası|sınıfta)\b")
    garip_tarih_re = re.compile(r"\b\d{1,2}\s+[A-ZÇĞİÖŞÜ][a-zçğıöşü]+'[ıiuü]\s+(?:bitiyor|başlıyor|duyuruldu|yayımlandı)\b")
    kucuk_kis_re = re.compile(r"\b\d+\s+(?:tl|gb|mb|tb|hz|mhz|khz|kwh|ml|kw|w|v|l)\b")
    kucuk_ay_re = re.compile(r"\b\d+\s+(?:ocak|şubat|mart|nisan|mayıs|haziran|temmuz|ağustos|eylül|ekim|kasım|aralık)\b")

    for rows in (val, test):
        for r in rows:
            g, h = r["girdi"], r["hedef"]
            ok, neden = satir_gecerli_mi(g, h, h_md5, h_4g, koru_zorunlu=True)
            assert ok, f"{neden}: {g} => {h}"

    for r in train:
        g, h = r["girdi"], r["hedef"]
        assert max(len(g.encode("utf-8")), len(h.encode("utf-8"))) <= BAYT_SINIRI
        assert not bozuk_re.search(g) and not bozuk_re.search(h), (g, h)
        assert not sira_kayip_re.search(h), f"Sıra noktası kayıp: {h}"
        assert not garip_tarih_re.search(h), f"Garip tarih eki: {h}"
        assert not kucuk_kis_re.search(h), f"Küçük kısaltma: {h}"
        assert "°c" not in h, f"Küçük °c: {h}"
        assert not kucuk_ay_re.search(h), f"Küçük ay adı: {h}"
        assert not (h.startswith("Tutar ") and " tuttu" in h), f"Tutar tuttu: {h}"
        assert "qzs" not in h.lower(), f"Yer tutucu sızdı: {h}"
        assert "GB'la bellekle" not in h and "gigabaytla bellekle" not in g, f"Çift -la/-le: {g} => {h}"
        assert not re.search(r"\b(?:Murat|Burak|Can|Fatma|Pınar|Oğuz|Hakan|Kaan|Yusuf|Derya|Seda)\s+de\b", h, re.I), f"Kalın ünlü + de: {h}"
        assert "birlik" not in h.lower().split(), f"birlik geçti: {h}"

    # Küçük taksit sözcük kalır, ≥10 taksit rakam olur
    assert any(re.search(r"\b(?:iki|üç|dört|beş|altı|yedi|sekiz|dokuz)\s+taksit\b", r["hedef"]) and r["girdi"] == r["hedef"] for r in train)
    assert any(re.search(r"\b(?:10|12|14|15|16|18|20|24|30|36)\s+taksit\b", r["hedef"]) and r["girdi"] != r["hedef"] for r in train)

    # Tüm 24 birim kısaltması veri setinin tamamında (train + val + test) mevcut
    tum = train + val + test
    for tok in ["TL", "GB", "MB", "TB", "Hz", "MHz", "kHz", "W", "kW", "V", "kWh", "kg", "g", "mg", "km", "m", "cm", "mm", "L", "mL", "m²", "m³", "km²", "°C"]:
        pat = re.escape(tok) if tok in ("°C", "m²", "m³", "km²") else r"\b" + re.escape(tok) + r"(?='|\s|[.,?]|$)"
        assert any(re.search(pat, r["hedef"]) for r in tum), f"Eksik kısaltma: {tok}"
