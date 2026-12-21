"""Megazeka-Sayı v4 · Kaynak G (`v4_atasozu_deyim`) birim ve kalite testleri."""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

import pytest

KOK = Path(__file__).resolve().parent.parent
if str(KOK / "src") not in sys.path:
    sys.path.insert(0, str(KOK / "src"))
if str(KOK / "training") not in sys.path:
    sys.path.insert(0, str(KOK / "training"))

import v4_atasozu_deyim as G  # noqa: E402
from megazeka_sayi.turkce import lower_tr  # noqa: E402
from v4_ortak import (  # noqa: E402
    haric_4gram_yukle,
    haric_atasozu_3gram_yukle,
    haric_md5_yukle,
    kaynak_raporu,
    oku_jsonl,
)

V4_DIR = KOK / "data" / "v4"


def _yukle_bolumler() -> dict[str, list[dict]]:
    return {b: oku_jsonl(V4_DIR / f"g-{b}.jsonl") for b in ("train", "validation", "test")}


def test_dosyalar_ve_sema() -> None:
    bolumler = _yukle_bolumler()
    assert len(bolumler["train"]) == 22000
    assert len(bolumler["validation"]) == 800
    assert len(bolumler["test"]) == 800
    rapor = json.loads((V4_DIR / "g-rapor.json").read_text(encoding="utf-8"))
    assert rapor["hepsi_gecti"] is True
    for b, satirlar in bolumler.items():
        for r in satirlar:
            assert set(r.keys()) == {"girdi", "hedef", "kategori", "sablon"}
            assert r["sablon"].startswith(("v4g-g1-", "v4g-g2-", "v4g-g3-"))
            assert max(len(r["girdi"].encode("utf-8")), len(r["hedef"].encode("utf-8"))) <= 180
            assert "§" not in r["girdi"] and "§" not in r["hedef"], r


def test_kaynak_raporu_tum_esikler() -> None:
    bolumler = _yukle_bolumler()
    rapor = kaynak_raporu(
        "g",
        bolumler,
        haric_md5=haric_md5_yukle(),
        haric_4gram=haric_4gram_yukle(),
        haric_atasozu_3gram=haric_atasozu_3gram_yukle(),
        min_sablon=250,
        max_sablon_payi=0.015,
        max_ilk_sozcuk_payi=0.06,
    )
    assert rapor["hepsi_gecti"] is True, rapor["esikler"]
    for anahtar in (
        "koru_hatasi_sifir",
        "morfo_hatasi_sifir",
        "bayt_siniri",
        "celiski_sifir",
        "md5_cakisma_sifir",
        "gram4_cakisma_sifir",
        "atasozu_gram3_cakisma_sifir",
        "test_sablon_ayrik",
        "test_girdi_ayrik",
        "val_girdi_ayrik",
    ):
        assert rapor["esikler"][anahtar]["deger"] == 0, anahtar


def test_determinizm() -> None:
    h_md5 = haric_md5_yukle()
    h_4 = haric_4gram_yukle()
    h_a3 = haric_atasozu_3gram_yukle()
    b1, r1 = G.uret(seed=1234, n_train=400, n_val=80, n_test=80, haric_md5=h_md5, haric_4gram=h_4, haric_ata3=h_a3)
    b2, r2 = G.uret(seed=1234, n_train=400, n_val=80, n_test=80, haric_md5=h_md5, haric_4gram=h_4, haric_ata3=h_a3)
    assert b1 == b2
    assert r1 == r2


def test_g1_soz_zenginligi_ve_ayriklik() -> None:
    rapor = json.loads((V4_DIR / "g-rapor.json").read_text(encoding="utf-8"))
    g1_info = rapor["g1_benzersiz_soz"]
    assert g1_info["toplam_temiz"] >= 400
    assert g1_info["test"] / g1_info["toplam_temiz"] >= 0.15
    assert g1_info["validation"] / g1_info["toplam_temiz"] >= 0.08
    # Tüm G1/G2/G3 şablon ayrıklığı
    for alt in ("G1", "G2", "G3"):
        say = rapor["sablon_ayrim"][alt]
        top = sum(say.values())
        assert say["test"] / top >= 0.15, f"{alt} test oranı düşük: {say}"
        assert say["validation"] / top >= 0.08, f"{alt} val oranı düşük: {say}"


def test_alt_olgu_dagilimi_ve_kategoriler() -> None:
    bolumler = _yukle_bolumler()
    for b, satirlar in bolumler.items():
        g1 = [r for r in satirlar if r["sablon"].startswith("v4g-g1-")]
        g2 = [r for r in satirlar if r["sablon"].startswith("v4g-g2-")]
        g3 = [r for r in satirlar if r["sablon"].startswith("v4g-g3-")]
        assert all(r["girdi"] == r["hedef"] and r["kategori"] == "negatif_kalip" for r in g1)
        assert all(r["girdi"] != r["hedef"] for r in g2)
        assert all(r["girdi"] == r["hedef"] and r["kategori"] == "negatif_es" for r in g3)
        # G2'nin tüm sayısal kategorileri her bölümde temsil edilmeli
        g2_kat = {r["kategori"] for r in g2}
        assert {"olcu", "para", "kardinal", "yuzde", "saat", "tarih", "buyuk", "ondalik", "sira"} <= g2_kat, (b, g2_kat)


def test_g2_tdk_kisaltma_sira_noktasi_ve_karsit_sayilar() -> None:
    train = oku_jsonl(V4_DIR / "g-train.jsonl")
    g2 = [r for r in train if r["sablon"].startswith("v4g-g2-")]
    bozuk_tl = re.compile(r"\btl\b")
    bozuk_ml = re.compile(r"\bml\b")
    sira_eksik = re.compile(r"\b\d+\s+(?:kat|madde|sınıf|sıra|durak|daire|bölüm|şube)\b")
    bulunan_sayilar: set[str] = set()
    for r in g2:
        h = r["hedef"]
        assert not bozuk_tl.search(h), h
        assert not bozuk_ml.search(h), h
        if r["kategori"] == "sira":
            assert not sira_eksik.search(h), h
            assert re.search(r"\b\d+\.\s+", h), h
        assert "birlik" not in lower_tr(h), h
        for tok in ("40", "70", "32", "100", "1.000", "500", "150", "90", "50", "20", "15", "400"):
            if re.search(rf"(?<!\d){re.escape(tok)}(?!\d)", h):
                bulunan_sayilar.add(tok)
    assert bulunan_sayilar == {"40", "70", "32", "100", "1.000", "500", "150", "90", "50", "20", "15", "400"}


def test_g3_zor_es_yazimli_kapsam() -> None:
    train = oku_jsonl(V4_DIR / "g-train.jsonl")
    g3 = [r for r in train if r["sablon"].startswith("v4g-g3-")]
    assert len(g3) == 4500
    metinler = [lower_tr(r["girdi"]) for r in g3]
    assert sum(" yedi" in f" {m}" for m in metinler) >= 1000
    assert sum(" bin" in f" {m}" or "bindi" in m or "binecek" in m or "biniyor" in m for m in metinler) >= 700
    assert sum(" altı" in f" {m}" for m in metinler) >= 500
    assert sum(" yüz" in f" {m}" for m in metinler) >= 450
    for m in metinler:
        if "yürüme" in m:
            assert "uçağa" not in m and "gemiye" not in m and "kayığa" not in m, m
        if "boyadı" in m or "anahtar" in m or "kedi" in m or "süpürdü" in m:
            for v in ("dilinin", "tırnağının", "gözünün", "burnunun", "kaşının", "dudağının", "kulağının"):
                assert v not in m, m


def test_bicim_cesitliligi_ve_yasakli_ifadeler() -> None:
    train = oku_jsonl(V4_DIR / "g-train.jsonl")
    duz = sum(r["girdi"] == lower_tr(r["girdi"]) and not r["girdi"].endswith(".") for r in train)
    oran = duz / len(train)
    assert 0.45 <= oran <= 0.65, f"düz ASR oranı beklenti dışı: {oran:.3f}"
    yasak = re.compile(r"\b(?:saatta|saatlık|ocaka|aralıkı|yüzde seksen birlik)\b", re.IGNORECASE)
    for r in train:
        assert not yasak.search(r["girdi"]), r
        assert not yasak.search(r["hedef"]), r
        assert "§" not in r["girdi"] and "§" not in r["hedef"], r


def test_haric_atasozu_3gram_elemesi() -> None:
    # Sentetik 3-gram hash'i verildiğinde ilgili atasözü kesinlikle elenmeli
    ornek_3gram = hashlib.md5("kırk yılda bir".encode("utf-8")).hexdigest()
    sozler, istat = G._g1_soz_listesi_hazirla(set(), set(), {ornek_3gram})
    assert istat.get("elendi_atasozu_3gram", 0) >= 1
    assert all("kırk yılda bir" not in lower_tr(s["metin"]) for s in sozler)


def test_hedef_duzlestir_koruma() -> None:
    assert G._hedef_duzlestir("Kaba 40 mL su döküldü.") == "kaba 40 mL su döküldü"
    assert G._hedef_duzlestir("Toplam 1.500 TL ödedim.") == "toplam 1.500 TL ödedim"
    assert G._hedef_duzlestir("Gündemdeki 70. kat onaylandı.") == "gündemdeki 70. kat onaylandı"
    assert G._hedef_duzlestir("Başvurular 14 Ocak'ta bitiyor.") == "başvurular 14 Ocak'ta bitiyor"
    assert G._hedef_duzlestir("Depoya 100 L su dolduruldu.") == "depoya 100 L su dolduruldu"
    assert G._hedef_duzlestir("Sıcaklık 40 °C ölçüldü.") == "sıcaklık 40 °C ölçüldü"
