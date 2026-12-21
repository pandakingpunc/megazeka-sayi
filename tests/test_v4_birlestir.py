"""v4_ortak ve v4_birlestir birim testleri."""
from __future__ import annotations

import sys
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KOK / "src"))
sys.path.insert(0, str(KOK / "training"))

import v4_birlestir as VB  # noqa: E402
import v4_ortak as V4  # noqa: E402


def test_cek_tr_saat_ince():
    assert V4.cek_tr("saat", "bulunma")[0] == "saatte"
    assert V4.cek_tr("saat", "ayrilma")[0] == "saatten"
    assert V4.cek_tr("saat", "yonelme")[0] == "saate"
    assert V4.cek_tr("saat", "lik")[0] == "saatlik"
    assert V4.cek_tr("iki saat", "bulunma")[0] == "iki saatte"


def test_morfoloji_denetimi():
    assert V4.morfoloji_hatasi_var_mi("saatta 120 km", "saatta 120 km")
    assert V4.morfoloji_hatasi_var_mi("iki saatlık yol", "iki saatlık yol")
    assert V4.morfoloji_hatasi_var_mi("14 ocaka kadar", "14 Ocak'a kadar")
    assert V4.morfoloji_hatasi_var_mi("bin iki yüz bin beş yüz lira", "1200-1500 TL")
    assert not V4.morfoloji_hatasi_var_mi("saatte yüz yirmi kilometre", "saatte 120 km")
    assert not V4.morfoloji_hatasi_var_mi("üç saatlik yolculuk", "3 saatlik yolculuk")
    assert not V4.morfoloji_hatasi_var_mi("1990-2000 yılları", "1990-2000 yılları")


def test_birlestir_temizler_ve_izole_eder():
    eski = {
        "train": [
            {"girdi": "saatta yüz kilometre", "hedef": "saatta 100 km", "kategori": "olcu", "sablon": "old-1", "kaynak": "a"},
            {"girdi": "dışlanacak cümle burada duruyor", "hedef": "dışlanacak cümle burada duruyor", "kategori": "negatif_dogal", "sablon": "old-2", "kaynak": "d"},
            {"girdi": "yirmi lira verdim", "hedef": "20 TL verdim", "kategori": "para", "sablon": "old-3", "kaynak": "v1.1"},
            {"girdi": "test cümlesi kırk lira", "hedef": "test cümlesi 40 TL", "kategori": "para", "sablon": "old-4", "kaynak": "a"},
        ],
        "validation": [
            {"girdi": "elli lira kaldı", "hedef": "50 TL kaldı", "kategori": "para", "sablon": "old-v", "kaynak": "v1.1"},
        ],
    }
    bos = {"train": [], "validation": [], "test": []}
    yeni = {
        "f": {
            "train": [
                {"girdi": "bir buçuk ay sürdü", "hedef": "1,5 ay sürdü", "kategori": "ondalik", "sablon": "v4f-1"},
            ],
            "validation": [
                {"girdi": "iki kilo un aldım", "hedef": "2 kg un aldım", "kategori": "olcu", "sablon": "v4f-2"},
            ],
            "test": [
                {"girdi": "test cümlesi kırk lira", "hedef": "test cümlesi 40 TL", "kategori": "para", "sablon": "v4f-t1"},
            ],
        },
        "g": bos,
        "h": bos,
        "i": bos,
    }
    haric_md5 = {V4.ozet("dışlanacak cümle burada duruyor")}
    temiz, rapor = VB.birlestir(eski, yeni, set(), haric_md5, set(), seed=4400)

    train_g = {r["girdi"] for r in temiz["train"]}
    val_g = {r["girdi"] for r in temiz["validation"]}
    test_g = {r["girdi"] for r in temiz["test-v4"]}

    assert "saatta yüz kilometre" not in train_g
    assert "dışlanacak cümle burada duruyor" not in train_g
    assert "test cümlesi kırk lira" in test_g
    assert "test cümlesi kırk lira" not in train_g
    assert "bir buçuk ay sürdü" in train_g
    assert "yirmi lira verdim" in train_g
    assert "iki kilo un aldım" in val_g
    assert len(train_g & test_g) == 0
    assert len(val_g & test_g) == 0
    assert rapor["bolumler"]["train"]["elemeler"]["eski_morfoloji"] == 1
    assert rapor["bolumler"]["train"]["elemeler"]["eski_haric_md5"] == 1
