"""Megazeka-Sayı v4 · Kaynak I (`v4_gercek_cv`) birim ve kalite sözleşmesi testleri."""
from __future__ import annotations

import json
import random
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
from uret import SAYI_KOKLERI, cv_duz  # noqa: E402
import v2_sayisal as V2  # noqa: E402
import v3_birlestir as V3B  # noqa: E402
import v3_gercek as V3  # noqa: E402
import v4_gercek_cv as I  # noqa: E402
import v4_ortak as O  # noqa: E402


@pytest.fixture(scope="module")
def uretim():
    # Hızlı ve tam kapsamlı doğrulama: 3.000 / 400 / 400 ölçeği + ayrıca diskteki tam çıktı kontrolü.
    return I.uret_hepsi(seed=4404, train_kota=3000, val_kota=400, test_kota=400)


@pytest.fixture(scope="module")
def bolumler(uretim):
    return uretim[0]


@pytest.fixture(scope="module")
def rapor(uretim):
    return uretim[1]


def _hepsi(bolumler):
    return [r for b in I.BOLUMLER for r in bolumler[b]]


# ======================================================================================================
# 1. ŞEMA, BAYT, RAPOR VE KORUMA UYUMU
# ======================================================================================================


def test_rapor_tum_esikler_gecer(rapor):
    assert rapor["hepsi_gecti"] is True, rapor["esikler"]
    for ad, e in rapor["esikler"].items():
        assert e["gecti"] is True, (ad, e)
    assert rapor["esikler"]["koru_hatasi_sifir"]["deger"] == 0
    assert rapor["esikler"]["morfo_hatasi_sifir"]["deger"] == 0
    assert rapor["esikler"]["celiski_sifir"]["deger"] == 0
    assert rapor["esikler"]["md5_cakisma_sifir"]["deger"] == 0
    assert rapor["esikler"]["gram4_cakisma_sifir"]["deger"] == 0


def test_satir_sozlesmesi_bayt_ve_sablon_oneki(bolumler):
    for r in _hepsi(bolumler):
        assert set(r) == {"girdi", "hedef", "kategori", "sablon"}
        assert all(isinstance(v, str) and v for v in r.values())
        assert re.match(r"^v4i-(?:cvk-[0-9a-f]{8}|cvd-[0-9a-f]{8}|karma-\d{3})$", r["sablon"]), r
        assert len(r["girdi"].encode("utf-8")) <= O.BAYT_SINIRI, r
        assert len(r["hedef"].encode("utf-8")) <= O.BAYT_SINIRI, r
        c, u = koru(r["girdi"], r["hedef"])
        assert c == r["hedef"] and not u, (r, c, u)


def test_bolumler_arasi_ayriklik_ve_celiskisizlik(bolumler):
    for alan in ("girdi", "sablon"):
        kumeler = {b: {r[alan] for r in bolumler[b]} for b in I.BOLUMLER}
        for i, b1 in enumerate(I.BOLUMLER):
            for b2 in I.BOLUMLER[i + 1 :]:
                assert not (kumeler[b1] & kumeler[b2]), (alan, b1, b2)
    # Pozitif hedefler bölümler arasında yinelenmez
    poz_hedefler = {b: {r["hedef"] for r in bolumler[b] if r["girdi"] != r["hedef"]} for b in I.BOLUMLER}
    for i, b1 in enumerate(I.BOLUMLER):
        for b2 in I.BOLUMLER[i + 1 :]:
            assert not (poz_hedefler[b1] & poz_hedefler[b2]), (b1, b2)
    # Aynı girdi farklı hedeflere gitmez
    esleme: dict[str, set[str]] = {}
    for r in _hepsi(bolumler):
        esleme.setdefault(r["girdi"], set()).add(r["hedef"])
    assert all(len(v) == 1 for v in esleme.values())


def test_determinizm():
    b1, r1 = I.uret_hepsi(seed=4404, train_kota=600, val_kota=120, test_kota=120)
    b2, r2 = I.uret_hepsi(seed=4404, train_kota=600, val_kota=120, test_kota=120)
    assert b1 == b2
    assert r1 == r2


# ======================================================================================================
# 2. I1: KULLANILMAMIŞ COMMON VOICE TR CC0 DENETİMİ
# ======================================================================================================


def test_i1_kullanilmamis_ve_md5_kovasi_uyumlu(bolumler):
    kullanilan = I.kullanilan_cv_duz_yukle()
    haric_md5 = O.haric_md5_yukle()
    haric_4gram = O.haric_4gram_yukle()
    sahip: dict[str, str] = {}

    i1a_say = i1b_say = 0
    for b in I.BOLUMLER:
        for r in bolumler[b]:
            if r["sablon"].startswith(("v4i-cvk-", "v4i-cvd-")):
                assert r["girdi"] == r["hedef"]
                assert r["kategori"] == "negatif_dogal"
                d = cv_duz(r["girdi"])
                assert d not in kullanilan, r
                oz = O.ozet(r["girdi"])
                assert not O.dislanmali_mi(r["girdi"], r["hedef"], haric_md5, haric_4gram), r
                assert sahip.setdefault(oz, b) == b
                assert I.cv_bolum_kovasi(oz) == b
                assert r["sablon"].endswith(oz[:8])
                if r["sablon"].startswith("v4i-cvk-"):
                    assert V3.d1_grubu(r["girdi"]) is not None, r
                    i1a_say += 1
                else:
                    assert I.i1b_uygun_mu(r["girdi"]), r
                    tk = V3.sozcukler(r["girdi"])
                    assert len(tk) >= 4
                    assert not any(w.startswith(SAYI_KOKLERI) for w in tk)
                    i1b_say += 1
    assert i1a_say > 0 and i1b_say > 0


def test_i1_havuz_dislama_birim(tmp_path):
    cv = tmp_path / "cv.txt"
    c1 = "Ona sessizce baktım ama bir şey söylemedim."
    c2 = "Sabah erkenden yürüyüşe çıkıp serin havayı içimize çektik."
    c3 = "Köyün meydanında yaşlı çınar ağacı gölge yapıyordu."
    c4 = "Akşam eve dönünce sıcak çorba içip biraz dinlendik."
    cv.write_text("\n".join([c1, c2, c3, c4]) + "\n", encoding="utf-8")

    kullanilan = {cv_duz(c3)}
    haric_md5 = {O.ozet(c1)}
    haric_4gram = O.ngram_hashleri(c2, 4)

    havuz, sayim = I.i1_havuz_yukle(cv, kullanilan, haric_md5, haric_4gram, seed=42)
    kalan = [t for b in I.BOLUMLER for g in ("i1a", "i1b") for _, t, _ in havuz[b][g]]
    assert kalan == [c4]
    assert sayim["daha_once_kullanilmis"] == 1
    assert sayim["haric_dislandi"] == 2


# ======================================================================================================
# 3. I2: MORFOLOJİ, ÇOK VARLIK, TELEFON VE KÜÇÜK SAYI POLİTİKASI
# ======================================================================================================


def test_i2_sablon_sayisi_ve_bolum_paylari():
    assert len(I.SABLONLAR_I2) >= 180
    assert len({s.id for s in I.SABLONLAR_I2}) == len(I.SABLONLAR_I2)
    bol = I.sablonlari_bol(seed=4404)
    n = len(I.SABLONLAR_I2)
    assert len(bol["test"]) / n >= 0.15
    assert len(bol["validation"]) / n >= 0.08
    ids = {b: {s.id for s in bol[b]} for b in I.BOLUMLER}
    assert not (ids["train"] & ids["test"])
    assert not (ids["train"] & ids["validation"])
    assert not (ids["validation"] & ids["test"])


def test_ince_saat_ve_ay_morfolojisi():
    for ek, beklenen in (
        ("bulunma", "saatte"),
        ("ayrilma", "saatten"),
        ("yonelme", "saate"),
        ("lik", "saatlik"),
        ("belirtme", "saati"),
        ("ilgi", "saatin"),
        ("vasita", "saatle"),
    ):
        v = I.kur_ince_saat_suresi(12, "", ek)
        assert v.yazili == f"12 {beklenen}"
        assert v.sozlu == f"on iki {beklenen}"
        assert not O.morfoloji_hatasi_var_mi(v.sozlu, v.yazili)
        c, u = koru(v.sozlu, v.yazili)
        assert c == v.yazili and not u

    # Slot üreticisi tek sözcüklük 0-9 tam sayı + saat* üretmez (yalnız >=10 veya ondalıklı)
    rng = random.Random(77)
    for spec in ("saat_lik", "saat_te", "saat_ten", "saat_e", "saat_i", "saat_in", "saat_le"):
        for _ in range(40):
            v = I._slot_uret(spec, rng)
            r = {"girdi": v.sozlu, "hedef": v.yazili, "kategori": "olcu", "sablon": "v4i-karma-001"}
            assert V3B.eski_karar_ihlali(r) is None, r

    # Ocak / Aralık yumuşama tuzağına düşmez
    for ay_idx, ay_ad in ((0, "Ocak"), (11, "Aralık")):
        for ek in ("bulunma", "ayrilma", "bulunma_ki", "yonelme", "belirtme", "ilgi"):
            v = I.kur_ay_ekli_tarih(14, ay_idx, None, ek)
            assert not O.morfoloji_hatasi_var_mi(v.sozlu, v.yazili)
            assert ay_ad in v.yazili
            c, u = koru(v.sozlu, v.yazili)
            assert c == v.yazili and not u


def test_birimler_ve_birlik_yasagi():
    rng = random.Random(123)
    for b, ek, ornek_ek in (
        ("khz", "bulunma", "kHz'de"),
        ("kwh", "lik", "kWh'lik"),
        ("C", "bulunma", "°C'de"),
        ("m2", "lik", "m²'lik"),
        ("mL", "yonelme", "mL'ye"),
        ("L", "lik", "L'lik"),
        ("kg", "ayrilma", "kg'dan"),
    ):
        v = I.ornekle_birim_ekli_i2(rng, birim=b, ek=ek)
        assert ornek_ek in v.yazili, v
        assert not O.morfoloji_hatasi_var_mi(v.sozlu, v.yazili)
        c, u = koru(v.sozlu, v.yazili)
        assert c == v.yazili and not u

    # Ekli ondalık ve yüzdede asla `birlik` üretilmez
    for _ in range(150):
        v1 = I.kur_ekli_ondalik(rng, "lik")
        v2 = I.kur_ekli_yuzde(rng, "lik")
        assert "birlik" not in v1.sozlu
        assert "birlik" not in v2.sozlu
        assert koru(v1.sozlu, v1.yazili) == (v1.yazili, [])
        assert koru(v2.sozlu, v2.yazili) == (v2.yazili, [])


def test_eski_karar_ihlali_sifir(bolumler):
    for r in _hepsi(bolumler):
        assert V3B.eski_karar_ihlali(r) is None, r


def test_belirsiz_telefon_yok_ve_idempotent_payi(bolumler):
    for r in _hepsi(bolumler):
        assert not V2.telefon_satiri_belirsiz(r["girdi"], r["hedef"]), r
        assert not re.search(r"\b(?:saatta|saattan|saata|saatlık|ocaka|aralıkı)\b", O.lower_tr(r["girdi"])), r
        assert not re.search(r"\b(?:saatta|saattan|saata|saatlık|ocaka|aralıkı)\b", O.lower_tr(r["hedef"])), r
        assert not re.search(r"\bbirlik\b", O.lower_tr(r["girdi"])) or r["girdi"] == r["hedef"], r

    tr_i2 = [r for r in bolumler["train"] if r["sablon"].startswith("v4i-karma-")]
    idem_payi = sum(r["girdi"] == r["hedef"] for r in tr_i2) / len(tr_i2)
    assert 0.12 <= idem_payi <= 0.18, idem_payi


def test_soru_eki_korunumu():
    rng = random.Random(99)
    soru_sablonlar = [s for s in I.SABLONLAR_I2 if s.soru]
    assert len(soru_sablonlar) >= 8
    for sb in soru_sablonlar:
        for buyuk in (False, True):
            r = I.i2_satir_render(sb, rng, buyuk_harf=buyuk, idempotent=False)
            g_son = r["girdi"].rstrip("?").split()[-1]
            h_son = r["hedef"].rstrip("?").split()[-1]
            assert g_son in {"mı", "mi", "mu", "mü"}, r
            assert g_son == h_son, r
            assert koru(r["girdi"], r["hedef"]) == (r["hedef"], [])


def test_korluk_kurali_kod_denetimi():
    kod = (KOK / "training" / "v4_gercek_cv.py").read_text(encoding="utf-8")
    # Yorum/docstring dışındaki kod satırlarında evaluation kelimesi geçmemeli
    kod_satirlari = [
        s for s in kod.splitlines()
        if not s.strip().startswith("#") and "evaluation/" not in s
    ]
    assert all("evaluation" not in s.lower() for s in kod_satirlari)


def test_uretilmis_tam_dosyalar_gecerli():
    """`data/v4/i-{train,validation,test}.jsonl` ve `i-rapor.json` varsa tam doğrulama."""
    out_dir = KOK / "data" / "v4"
    rapor_yolu = out_dir / "i-rapor.json"
    if not rapor_yolu.exists():
        pytest.skip("data/v4/i-rapor.json henüz üretilmemiş")
    rep = json.loads(rapor_yolu.read_text(encoding="utf-8"))
    assert rep["hepsi_gecti"] is True, rep["esikler"]
    assert rep["bolumler"]["train"]["satir"] >= 17500
    assert rep["bolumler"]["validation"]["satir"] >= 750
    assert rep["bolumler"]["test"]["satir"] >= 750
    for ad in ("i-train.jsonl", "i-validation.jsonl", "i-test.jsonl"):
        for satir in (out_dir / ad).read_text(encoding="utf-8").splitlines():
            r = json.loads(satir)
            assert V3B.eski_karar_ihlali(r) is None, (ad, r)
