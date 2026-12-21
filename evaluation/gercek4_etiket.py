"""Gerçek 4 kümesinin elle yazılmış etiketleri ve kümeyi kuran betik (2026-12-21).

    python evaluation/gercek4_etiket.py --aday evaluation/gercek4-aday.jsonl

Adaylar `gercek_ornekle.sec` ile seçildi (tohum 20261221, kotalar 14/25/25). Dışlananlar:
gercek.jsonl, gercek2.jsonl, gercek3.jsonl ve mevcut tüm eğitim/doğrulama/test dosyalarında
(cv_duz biçimiyle) geçen Common Voice cümleleri. Satır 5 (`Koz çek, yirmiyi söylediye...`)
gercek.jsonl #147'nin bozuk OCR kopyası olduğu için çıkarıldı (169 cümle).

Etiketler SPEC.md, SPEC-v2.md ve SPEC-v3-kararlar.md'ye göre model çıktısına bakılmadan yazıldı.
`hedef` None ise cümle değişmez. Üçüncü öğe kabul edilen öteki yazımlardır.
"""
import argparse
import json
from pathlib import Path

KOK = Path(__file__).resolve().parents[1]

DUSUR = {5}

E = {
    1: ("aralik", "Öndekilerle arası 25, 30 adım kadar açılmıştı.",
        ["Öndekilerle arası 25-30 adım kadar açılmıştı."]),
    2: ("atasozu", None),
    3: ("atasozu", None),
    4: ("kardinal", "Beş dakika, 10 dakika, 20 dakika bekledik.",
        ["5 dakika, 10 dakika, 20 dakika bekledik."]),
    # 5: DUSUR (gercek.jsonl #147 OCR kopyası)
    6: ("kalip", None),
    7: ("kucuk_sayi", None),
    8: ("aralik", "Her yıl en aşağı 7-800 bangonot ekin satıp alırdı; vişnesi, üzümü başka.",
        ["Her yıl en aşağı 700-800 bangonot ekin satıp alırdı; vişnesi, üzümü başka.",
         "Her yıl en aşağı yedi 800 bangonot ekin satıp alırdı; vişnesi, üzümü başka."]),
    9: ("atasozu", None),
    10: ("atasozu", None),
    11: ("atasozu", None),
    12: ("saat", "Bütün dükkânlar kapandığına göre saat 9'u geçmiş olacaktı."),
    13: ("kalip", None),
    14: ("kucuk_sayi", None,
         ["En çoğu 7 sene alır, teşebbüs halinde kaldığı için iner, birkaç seneyle yakayı kurtarırdı."]),
    15: ("sira", "Vaka Miladi 7. asırda ve Çin'in payitahtlarından birinde geçer."),
    16: ("kucuk_sayi", None),
    17: ("atasozu", None),
    18: ("es_yazim", None),
    19: ("kalip", None),
    20: ("kalip", None, ["7 köye hükmeden eşraf bana gelip:"]),
    21: ("es_yazim", None),
    22: ("atasozu", None),
    23: ("es_yazim", None),
    24: ("atasozu", None),
    25: ("kalip", None, ["Okurdu 1.000 serenad."]),
    26: ("es_yazim", None),
    27: ("atasozu", None),
    28: ("kardinal", "Kolejin seneliği 2.000'e çıktı…"),
    29: ("atasozu", None),
    30: ("es_yazim", None),
    31: ("atasozu", None, ["1.000'in yarısı 500 o da ben de yok."]),
    32: ("es_yazim", None),
    33: ("es_yazim", None),
    34: ("kucuk_sayi", None,
         ["Yanlarına gelen reis, binanın 2 seneden beri aralarında yaşayan bir beyaza ait olduğunu söyledi."]),
    35: ("es_yazim", None),
    36: ("kalip", None),
    37: ("kucuk_sayi", None, ["6 ay sonraydı, köye üç tahsildarlar geldi."]),
    38: ("kucuk_sayi", None, ["\"İnsan 6 ayda ne görür, ne öğrenir ki?\" diye zihninden geçirdi…"]),
    39: ("es_yazim", None),
    40: ("saat", "Dükkânlardan birinin önünde sallanan kocaman saat 6'yı gösteriyordu."),
    41: ("kucuk_sayi", None, ["6 ay mı?"]),
    42: ("es_yazim", None),
    43: ("kucuk_sayi", None,
         ["Ve genç şair 6 ay memleketin üretken ve bakir sanatkarları arasında seyahat etti."]),
    44: ("es_yazim", None),
    45: ("kucuk_sayi", None),
    46: ("kucuk_sayi", None, ["6 ay önce."]),
    47: ("kucuk_sayi", None, ["İki saat sürdüğü söylenen yolu, 6 saatten beri bitir emiyorduk.",
                              "2 saat sürdüğü söylenen yolu, 6 saatten beri bitir emiyorduk."]),
    48: ("kucuk_sayi", None,
         ["Bu 6 senede onun kalbinin bana karşı bir kere bile yumuşadığını görmedim."]),
    49: ("es_yazim", None),
    50: ("es_yazim", None),
    51: ("kucuk_sayi", None, ["4 senedir müzik dinlemedim!"]),
    52: ("kucuk_sayi", None),
    53: ("kalip", None),
    54: ("kucuk_sayi", None,
         ["Orada Küçük Ali beni bıçakladı da 4 ay hastanede yattım ya!"]),
    55: ("kalip", None),
    56: ("kucuk_sayi", None, ["4 kâğıt lirası vardı."]),
    57: ("atasozu", None),
    58: ("kucuk_sayi", None, ["4 seneden beri beraberdiler…"]),
    59: ("kalip", None),
    60: ("kucuk_sayi", None),
    61: ("kucuk_sayi", None, ["4 gün sonra, bir gece yarısı kasabaya girdiler…"]),
    62: ("kardinal", "Öteki öküzle arabayı da sat, belki 400'ü tamamlarsın."),
    63: ("kucuk_sayi", None, ["4 sene evvel ölen kendi babasını hatırladı."]),
    64: ("kucuk_sayi", None,
         ["Evvela 4 senelik mahsulünü, sonra kökünü satar, alır başını gider."]),
    65: ("kucuk_sayi", None, ["Böylece 5 gün geçti."]),
    66: ("kucuk_sayi", None, ["5 saniyen var."]),
    67: ("kucuk_sayi", None, ["Bana 5 dakika ver."]),
    68: ("para", "5 kuruşa, arabalar 5 kuruşa.."),
    69: ("atasozu", None),
    70: ("kalip", None, ["3 gün, 5 gün, eri sonunda kız Kemal'e kaçtı…"]),
    71: ("kucuk_sayi", None, ["5 dakika sonra atı ayağına getirilmişti."]),
    72: ("kalip", None),
    73: ("aralik", "Zaten çok da kalmadılar, 3-5, gün sonra çekip Bursa'ya gittiler.",
         ["Zaten çok da kalmadılar, üç beş, gün sonra çekip Bursa'ya gittiler.",
          "Zaten çok da kalmadılar, 3-5 gün sonra çekip Bursa'ya gittiler."]),
    74: ("para", "Arabalar 5 kuruşa!"),
    75: ("atasozu", None),
    76: ("es_yazim", None),
    77: ("atasozu", None),
    78: ("atasozu", None),
    79: ("kucuk_sayi", None),
    80: ("sira", "3. perde başladı."),
    81: ("kucuk_sayi", None),
    82: ("sira", "3. gün son postası harp ediyordu.",
         ["Üçüncü gün son postası harp ediyordu."]),
    83: ("saat", "Saat 3.30'a geliyordu."),
    84: ("kucuk_sayi", None, ["3 gün oldu."]),
    85: ("kucuk_sayi", None,
         ["Kaz çaldığı için kasabada muhakeme edildi ve 3 aya mahkum oldu."]),
    86: ("saat", "Saat sabahın 3'ü."),
    87: ("kucuk_sayi", None,
         ["3 ay evvel babasının ölümüne ağladığı gibi sessiz, isyansız gözyaşları döküyordu."]),
    88: ("kalip", None),
    89: ("atasozu", None),
    90: ("kucuk_sayi", None, ["3 ay mı?"]),
    91: ("atasozu", None),
    92: ("atasozu", None),
    93: ("es_yazim", None),
    94: ("es_yazim", None),
    95: ("es_yazim", None),
    96: ("es_yazim", None),
    97: ("es_yazim", None),
    98: ("es_yazim", None),
    99: ("es_yazim", None),
    100: ("es_yazim", None),
    101: ("es_yazim", None),
    102: ("es_yazim", None),
    103: ("es_yazim", None),
    104: ("es_yazim", None),
    105: ("es_yazim", None),
    106: ("es_yazim", None),
    107: ("kalip", None),
    108: ("kucuk_sayi", None),
    109: ("kucuk_sayi", None),
    110: ("kucuk_sayi", None),
    111: ("kalip", None),
    112: ("kucuk_sayi", None, ["Genç adam dalgınlıktan 2 gündür tıraş bile olmamıştı."]),
    113: ("kalip", None),
    114: ("kucuk_sayi", None, ["2 ay sonra yol, mektep, köprü yapılmıştı."]),
    115: ("kucuk_sayi", None),
    116: ("kucuk_sayi", None),
    117: ("kucuk_sayi", None),
    118: ("kalip", None),
    119: ("kalip", None),
    120: ("es_yazim", None),
    121: ("zamir", None),
    122: ("atasozu", None),
    123: ("es_yazim", None),
    124: ("zamir", None),
    125: ("zamir", None),
    126: ("zamir", None),
    127: ("es_yazim", None),
    128: ("atasozu", None),
    129: ("zamir", None),
    130: ("zamir", None),
    131: ("zamir", None),
    132: ("es_yazim", None),
    133: ("es_yazim", None),
    134: ("atasozu", None),
    135: ("zamir", None),
    136: ("zamir", None),
    137: ("zamir", None),
    138: ("zamir", None),
    139: ("es_yazim", None),
    140: ("zamir", None),
    141: ("saat", "Saat 10'u çaldı…"),
    142: ("zamir", None),
    143: ("zamir", None),
    144: ("zamir", None),
    145: ("es_yazim", None),
    146: ("kalip", None),
    147: ("kalip", None),
    148: ("kalip", None),
    149: ("kalip", None),
    150: ("kalip", None),
    151: ("kalip", None),
    152: ("kalip", None),
    153: ("kucuk_sayi", None, ["1 saat oldu."]),
    154: ("kalip", None),
    155: ("kalip", None),
    156: ("kalip", None),
    157: ("kalip", None),
    158: ("kalip", None),
    159: ("kalip", None),
    160: ("kalip", None),
    161: ("kalip", None),
    162: ("kalip", None),
    163: ("kalip", None),
    164: ("kalip", None),
    165: ("kalip", None),
    166: ("kalip", None),
    167: ("kalip", None),
    168: ("kalip", None),
    169: ("kalip", None),
    170: ("kalip", None),
}


def ana():
    ap = argparse.ArgumentParser()
    ap.add_argument("--aday", default=str(KOK / "evaluation" / "gercek4-aday.jsonl"))
    ap.add_argument("--cikti", default=str(KOK / "evaluation" / "gercek4.jsonl"))
    a = ap.parse_args()
    adaylar = [json.loads(s) for s in Path(a.aday).read_text(encoding="utf-8").splitlines() if s.strip()]
    satirlar = []
    for i, aday in enumerate(adaylar, 1):
        if i in DUSUR:
            continue
        bilgi = E[i]
        kat, hedef = bilgi[0], bilgi[1]
        r = {
            "girdi": aday["girdi"],
            "hedef": aday["girdi"] if hedef is None else hedef,
            "kategori": kat,
            "sablon": "gercek4-cv",
            "katman": aday["katman"],
        }
        if len(bilgi) > 2:
            r["kabul"] = bilgi[2]
        satirlar.append(r)
    Path(a.cikti).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in satirlar), encoding="utf-8")
    poz = sum(r["girdi"] != r["hedef"] for r in satirlar)
    print(f"gercek4.jsonl yazıldı: {len(satirlar)} satır ({poz} pozitif, {len(satirlar) - poz} negatif)")


if __name__ == "__main__":
    ana()
