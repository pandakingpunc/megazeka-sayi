"""Megazeka-Sayı v4 · Kaynak F (`training/v4_hatalar.py`) birim ve kalite testleri."""
from __future__ import annotations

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

from megazeka_sayi.cikarim import koru  # noqa: E402
import v2_sayisal as V2  # noqa: E402
import v4_hatalar as F  # noqa: E402
import v4_ortak as O  # noqa: E402

DATA_V4 = KOK / "data" / "v4"


def test_sablon_havuzu_ve_bolumleme():
    sablonlar = F.tum_sablonlar()
    kimlikler = [s.kimlik for s in sablonlar]
    assert len(kimlikler) == len(set(kimlikler)), "Yinelenen şablon kimliği var"
    assert len(sablonlar) >= 240, f"En az 240 şablon gerekli, mevcut: {len(sablonlar)}"
    for k in kimlikler:
        assert re.fullmatch(r"v4f-f[1-6]-\d{3}", k), f"Geçersiz şablon kimliği: {k}"

    bol = F.sablonlari_bol(sablonlar, seed=4401)
    tr = {s.kimlik for lst in bol["train"].values() for s in lst}
    va = {s.kimlik for lst in bol["validation"].values() for s in lst}
    te = {s.kimlik for lst in bol["test"].values() for s in lst}
    assert not (te & (tr | va)), "Test şablonları train/val ile çakışıyor"
    assert not (va & tr), "Validation şablonları train ile çakışıyor"
    assert len(te) / len(sablonlar) >= 0.15, "Test şablon payı %15 altında"
    assert len(va) / len(sablonlar) >= 0.08, "Validation şablon payı %8 altında"


def test_determinizm_ve_kucuk_uretim():
    md5 = O.haric_md5_yukle()
    g4 = O.haric_4gram_yukle()
    b1, _ = F.uret_kaynak_f(seed=7701, n_train=600, n_val=80, n_test=80, haric_md5=md5, haric_4gram=g4)
    b2, _ = F.uret_kaynak_f(seed=7701, n_train=600, n_val=80, n_test=80, haric_md5=md5, haric_4gram=g4)
    assert b1 == b2, "Üretim deterministik değil"
    assert len(b1["train"]) == 600
    assert len(b1["validation"]) == 80
    assert len(b1["test"]) == 80

    for bolum, rows in b1.items():
        for r in rows:
            ok, neden = O.satir_gecerli_mi(r["girdi"], r["hedef"], md5, g4, koru_zorunlu=True)
            assert ok, f"{bolum} geçersiz satır ({neden}): {r}"
            assert not V2.telefon_satiri_belirsiz(r["girdi"], r["hedef"])


def test_yardimcilar_ve_soru_eki():
    assert F.soru_eki("kayıt") == "mı"
    assert F.soru_eki("ürün") == "mü"
    assert F.soru_eki("malzeme") == "mi"
    assert F.soru_eki("dokuz") == "mu"
    assert F.soru_eki("1995'te") == "mi"
    assert F.soru_eki("2026'da") == "mı"


@pytest.mark.skipif(not (DATA_V4 / "f-train.jsonl").exists(), reason="data/v4/f-*.jsonl henüz üretilmemiş")
def test_uretilen_dosyalar_ve_rapor():
    rapor = json.loads((DATA_V4 / "f-rapor.json").read_text(encoding="utf-8"))
    assert rapor["hepsi_gecti"] is True
    for ad, esik in rapor["esikler"].items():
        assert esik["gecti"] is True, f"Eşik geçmedi: {ad} -> {esik}"

    train = O.oku_jsonl(DATA_V4 / "f-train.jsonl")
    val = O.oku_jsonl(DATA_V4 / "f-validation.jsonl")
    test = O.oku_jsonl(DATA_V4 / "f-test.jsonl")
    assert len(train) == 28000
    assert len(val) == 1000
    assert len(test) == 1000

    # Alt olgu dağılımı eksiksiz ve hedefe uygun
    alt_say = {}
    for r in train:
        alt = r["sablon"].split("-")[1]
        alt_say[alt] = alt_say.get(alt, 0) + 1
    assert alt_say == {"f1": 5000, "f2": 5500, "f3": 4500, "f4": 5500, "f5": 3500, "f6": 4000}

    # Biçim oranı: ~%55 düz ASR / ~%45 büyük harf + noktalı
    buyuk = sum(1 for r in train if r["girdi"][0].isupper() and r["girdi"][-1] in ".?!")
    oran_buyuk = buyuk / len(train)
    assert 0.38 <= oran_buyuk <= 0.52, f"Büyük+noktalı oranı beklenmeyen aralıkta: {oran_buyuk:.3f}"

    # Pozitif hedefler ve girdiler bölümler arasında benzersiz
    tum = train + val + test
    assert len({r["girdi"] for r in tum}) == len(tum), "Yinelenen girdi var"
    poz_hedefler = [r["hedef"] for r in tum if r["girdi"] != r["hedef"]]
    assert len(set(poz_hedefler)) == len(poz_hedefler), "Yinelenen pozitif hedef var"

    # Telefon belirsizliği sıfır, morfoloji temiz ve soru ekleri girdidekiyle aynı
    for r in tum:
        g, h = r["girdi"], r["hedef"]
        assert not V2.telefon_satiri_belirsiz(g, h), f"Belirsiz telefon: {r}"
        assert not O.morfoloji_hatasi_var_mi(g, h), f"Morfoloji hatası: {r}"
        assert not re.search(r"\b(?:saatta|saattan|saata|saatlık|ocaka|aralıkı)\b", O.lower_tr(g + " " + h))
        g_soru = re.findall(r"\b(mı|mi|mu|mü)\b", O.lower_tr(g))
        h_soru = re.findall(r"\b(mı|mi|mu|mü)\b", O.lower_tr(h))
        assert g_soru == h_soru, f"Soru eki değişmiş: {g} -> {h}"


@pytest.mark.skipif(not (DATA_V4 / "f-train.jsonl").exists(), reason="data/v4/f-*.jsonl henüz üretilmemiş")
def test_alt_olgu_icerik_garantileri():
    train = O.oku_jsonl(DATA_V4 / "f-train.jsonl")
    by_alt = {f"f{i}": [r for r in train if r["sablon"].startswith(f"v4f-f{i}-")] for i in range(1, 7)}

    # F1: binlik noktalı aralıklar, ekli aralıklar, buçuklu aralıklar ve negatif kalıplar
    f1_h = [r["hedef"] for r in by_alt["f1"]]
    assert any(re.search(r"\b\d{1,3}\.\d{3}-\d{1,3}\.\d{3}\b", h) for h in f1_h), "F1 binlik noktalı aralık eksik"
    assert any(re.search(r"\b\d+-\d+'[a-zçğıöşü]+\b", h) for h in f1_h), "F1 ekli aralık eksik"
    assert any(re.search(r"\b\d,5-\d\b", h) for h in f1_h), "F1 buçuklu aralık eksik"
    f1_neg = [r["girdi"].lower() for r in by_alt["f1"] if r["girdi"] == r["hedef"]]
    for kalip in ("dört dörtlük", "dört bir yan", "beş para", "on para", "iki çeyrek", "bir iki",
                  "ikide bir", "bire bir", "dörtte üç", "bin bir", "birden", "dört nala", "bir bir"):
        assert any(kalip in s for s in f1_neg), f"F1 negatif kalıp eksik: {kalip}"

    # F2: karma küçük sayı, eş-yazımlı fiil/zamir, üleştirme
    f2_poz = [r for r in by_alt["f2"] if r["girdi"] != r["hedef"]]
    assert len(f2_poz) == len(by_alt["f2"])
    assert any(re.search(r"\b(iki|üç|dört|beş|altı|yedi|sekiz|dokuz)\b", r["hedef"].lower()) for r in f2_poz)
    assert any(" yedi" in r["hedef"].lower() for r in f2_poz)
    assert any("binip" in r["hedef"].lower() or " bin " in r["hedef"].lower() for r in f2_poz)
    assert any("yüzdü" in r["hedef"].lower() or "yüzünden" in r["hedef"].lower() for r in f2_poz)
    assert any(re.search(r"\b(ona|onu|onda|ondan)\b", r["hedef"].lower()) for r in f2_poz)
    assert any(re.search(r"\b(ikişer|üçer|beşer|onar|ellişer)\b", r["hedef"].lower()) for r in f2_poz)

    # F3: kelime içi sayı alt-dizgisi tuzakları bozulmamalı
    f3_tum = by_alt["f3"]
    assert any(r["girdi"] == r["hedef"] for r in f3_tum)
    assert any(r["girdi"] != r["hedef"] for r in f3_tum)
    for r in f3_tum:
        assert not re.search(r"[a-zçğıöşü]+\d+[a-zçğıöşü]*", r["hedef"].lower()), f"Kelime içi rakam bölünmesi: {r}"

    # F4: 1 kg/L/m/TL, 1,5 ay/saat, 1.000'i/1.000'den, 40'ını/50'sinden, sıra+ad + karşıt, 3 haneli & 1-1/0-0 skor
    f4_h = [r["hedef"] for r in by_alt["f4"]]
    assert any(re.search(r"\b1 (kg|L|m|g|GB|TL)\b", h) for h in f4_h)
    assert any(re.search(r"\b1,5 (ay|yıl|hafta|saat|gün)", h) for h in f4_h)
    assert any("1.000'" in h for h in f4_h)
    assert any(re.search(r"\b(20|30|40|50|60|70|80|90)'", h) for h in f4_h)
    assert any(re.search(r"\b\d+\. (kez|durakta|sırada|katta|maddede|sınıfta)", h) for h in f4_h)
    assert any(re.search(r"\b1\d{2}-\d{2,3}\b", h) for h in f4_h)
    assert any("1-1" in h or "0-0" in h for h in f4_h)
    f4_neg = [r["girdi"].lower() for r in by_alt["f4"] if r["girdi"] == r["hedef"]]
    assert any("ikinci el" in s for s in f4_neg)
    assert any("bir " in s for s in f4_neg)

    # F5: virgüllü sıralı sayılar boşluklu ayrılmalı, asla 80,100.000 gibi birleşmemeli
    f5_h = [r["hedef"] for r in by_alt["f5"]]
    assert any(re.search(r"\b\d+, \d{1,3}\.\d{3} TL", h) for h in f5_h)
    assert any(h.count("TL") >= 2 for h in f5_h)
    for h in f5_h:
        assert not re.search(r"\d+,\d+\.\d{3}", h), f"Virgüllü sayı hatalı birleşmiş: {h}"

    # F6: 3+ ardışık tekrarlı uzun kod, çift uzun varlık, 4-7 haneli yarı-normalleşmiş ekli & yıl karşıtı
    f6_poz = [r for r in by_alt["f6"] if r["girdi"] != r["hedef"]]
    f6_neg = [r for r in by_alt["f6"] if r["girdi"] == r["hedef"]]
    assert any(re.search(r"(\d)\1\1", r["hedef"]) for r in f6_poz), "F6 ardışık yinelenen kod eksik"
    assert any(re.search(r"\b0\d{3} \d{3} \d{2} \d{2}\b", r["hedef"]) for r in f6_poz), "F6 telefon+kod eksik"
    assert any(re.search(r"\b\d{4,7}'", r["girdi"]) and re.search(r"\b\d{1,3}\.\d{3}", r["hedef"]) for r in f6_poz)
    assert any(re.search(r"\b(19|20)\d{2}'", r["hedef"]) for r in f6_neg), "F6 yıl karşıtı eksik"
