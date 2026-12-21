"""Megazeka-Sayı v4 · Kaynak G: Geniş atasözü/deyim/halk takvimi, karşıt sayısal cümle ve zor fiil/ad negatifleri.

    python training/v4_atasozu_deyim.py --seed 4402 --out data/v4 --train 22000 --validation 800 --test 800

Alt olgular:
  G1 (~%54,5): Gerçek, yaygın Türkçe atasözü, deyim, halk takvimi ve abartılı mecazlar (negatif, girdi = hedef).
               Atasözlerinin en az %15'i yalnız testte, en az %8'i yalnız doğrulamada yer alır.
               `haric-md5.txt`, `haric-4gram.txt` ve `haric-atasozu-3gram.txt` ile kör sızıntı elemesi yapılır.
  G2 (~%25,0): Karşıt gerçek sayısal cümleler (pozitif). Atasözlerinde sık geçen sayı sözcükleri
               (kırk, yetmiş, otuz iki, yüz, yüz elli, bin, doksan, elli, yirmi, on beş, dört yüz, beş yüz vb.)
               gerçek ölçüm, para, yaş, süre, mesafe, yüzde, saat, tarih, ondalık, büyük sayı ve sıra+ad
               bağlamında rakama çevrilir.
  G3 (~%20,5): Zor fiil `yedi` (somut ve mecazi), kısa/orta `bin` emir/istek/çekim, ad `altı` ve ad/fiil `yüz`
               negatifleri (negatif, girdi = hedef).

Körlük kuralı: `evaluation/*` dosyaları asla açılmaz; yalnız `training/v4_ortak.py` hashli dışlama listeleri kullanılır.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

KOK = Path(__file__).resolve().parent.parent
if str(KOK / "src") not in sys.path:
    sys.path.insert(0, str(KOK / "src"))
if str(KOK / "training") not in sys.path:
    sys.path.insert(0, str(KOK / "training"))

from megazeka_sayi import sayilar as S  # noqa: E402
from megazeka_sayi.turkce import lower_tr  # noqa: E402
from v4_ortak import (  # noqa: E402
    bas_harf,
    duzlestir_bicim,
    ek_parcasi,
    haric_4gram_yukle,
    haric_atasozu_3gram_yukle,
    haric_md5_yukle,
    iyelik_hal,
    kaynak_raporu,
    ngram_hashleri,
    ozet,
    para_tl,
    satir_gecerli_mi,
    sayi_ekli,
    yaz_jsonl,
)

BOLUMLER = ("train", "validation", "test")

# ---------------------------------------------------------------------------
# Ortak Türkçe söz varlığı
# ---------------------------------------------------------------------------

OZNELER = (
    "Annem", "Babam", "Dedem", "Ninem", "Teyzem", "Dayım", "Amcam", "Halam",
    "Kardeşim", "Ağabeyim", "Ablam", "Kuzenim", "Komşumuz", "Müdürümüz", "Ustamız",
    "Öğretmenimiz", "Doktorumuz", "Avukatımız", "Koçumuz", "Şefimiz", "Patronumuz",
    "Arkadaşım", "Eşim", "Ortağım", "Ev sahibi", "Esnaf", "Taksici", "Kurye",
    "Muhtar", "Bakkal", "Terzi", "Berber", "Fırıncı", "Manav", "Kasap",
    "Ayşe", "Mehmet", "Zeynep", "Emre", "Elif", "Can", "Burak", "Deniz",
    "Selin", "Murat", "Fatma", "Hasan", "Hatice", "Ömer", "Merve", "Kerem",
    "Leyla", "Yusuf", "Ebru", "Tarık", "Gül", "Hakan", "Nihal", "Kemal",
    "Seda", "Volkan", "Pınar", "Cem", "Derya", "Kaan", "İrem", "Serkan",
    "Melis", "Bora", "Aslı", "Onur", "Gamze", "Tolga", "Şeyma", "Sinan",
)

ZAMAN_ZARF = (
    "bugün", "dün", "geçen hafta", "geçen ay", "geçen yıl", "bu sabah", "dün akşam",
    "az önce", "sabahleyin", "akşamüstü", "öğleden sonra", "toplantıdan sonra",
    "tatilde", "bayramda", "düğünde", "yolda", "kahvaltıda", "işten dönerken",
    "çay içerken", "sohbet sırasında", "mahallede", "ofiste", "pazarda", "evde",
    "köyde", "memlekette", "yemekte", "kahvede", "telefonda", "yazın", "kışın",
    "baharda", "sonbaharda", "yıllar önce", "o gün", "ertesi gün", "sonunda",
)

ULASIM_ZAMAN = (
    "bugün", "dün", "bu sabah", "dün akşam", "az önce", "sabahleyin", "akşamüstü",
    "öğleden sonra", "toplantıdan sonra", "işten çıkınca", "evden çıkarken",
    "okuldan dönerken", "yağmur başlayınca", "geçen hafta", "ertesi gün", "sonunda",
)

YEMEK_ZAMAN = (
    "bugün", "dün", "bu sabah", "dün akşam", "az önce", "sabahleyin", "akşamüstü",
    "öğleden sonra", "yolda", "mutfakta", "ofiste", "evde", "köyde", "balkonda",
    "işten dönerken", "spordan sonra", "toplantıdan önce", "sonunda",
)

SOYLEM_GIRIS = (
    "Dedem hep derdi ki",
    "Ninemin sık tekrarladığı söz şuydu",
    "Babam sinirlenince şöyle der",
    "Annem sofrada hemen hatırlattı",
    "Ustamız her çırakla konuşurken derdi ki",
    "Eski mahalleli bu durum için şöyle der",
    "Bizim köyde bu hâle kısaca şunu derler",
    "Öğretmenimiz derste örnek vererek söyledi",
    "Radyodaki spiker yayında aynen şunu kullandı",
    "Konuşmacı salondakilere gülümseyerek dedi ki",
    "Komşumuz balkondan seslenip şunu söyledi",
    "Muhtar toplantıda söze girerken dedi ki",
    "Teyzem çayını yudumlarken ekledi",
    "Halam mektubunun sonuna şunu yazmış",
    "Dayım her yaz bu lafı ağzından düşürmez",
    "Amcam kahvede otururken birden hatırlattı",
    "Arkadaşım mesajında bana şöyle yazmış",
    "Yazar kitabın önsözünde şu deyişe yer vermiş",
    "Edebiyat hocamız defterimize yazdırdı",
    "Çocukken büyüklerimizden hep duyardık",
    "İhtiyarlar meclisinde en çok geçen sözdür",
    "Anadolu'nun pek çok yöresinde şöyle denir",
    "Böyle bir zamanda akla hemen o söz gelir",
    "Sözün burasında hepimizin aklına geldi",
    "Haber bülteninin sonunda şu ifade geçti",
    "Köşe yazısında tam da bu ifadeyi okumuşum",
    "Röportajda konuk hiç duraksamadan söyledi",
    "Podcast yayınında sunucu şunu dile getirdi",
    "Sohbet uzayınca ablam dönüp şöyle dedi",
    "Kardeşim şakayla karışık bana söyledi",
)

SORU_KUYRUK = (
    "ne demek bilir misin",
    "sözünü hiç duydun mu",
    "demek tam da bu değil mi",
    "diye bir söz var mıydı",
    "ifadesini sen de kullanır mısın",
    "lafını kim çıkardı acaba",
    "türünden sözleri seviyor musun",
    "sence de çok doğru değil mi",
    "gerçekten bu kadar yaygın mı",
    "burada yerinde kullanılmış mı",
)

KONUSMA_BAGLAC = (
    "açıkçası", "doğrusu", "vallahi", "bence", "sanırım", "gerçekten",
    "elbette", "aslında", "sonuçta", "ne yazık ki", "iyi ki", "neyse ki",
    "kısacası", "özetle", "bir bakıma", "şaka maka", "ister istemez",
)

SEHIRLER = (
    "İstanbul", "Ankara", "İzmir", "Bursa", "Antalya", "Adana", "Konya", "Gaziantep",
    "Kayseri", "Trabzon", "Samsun", "Eskişehir", "Mersin", "Diyarbakır", "Erzurum",
    "Malatya", "Denizli", "Balıkesir", "Çanakkale", "Muğla", "Rize", "Sivas",
    "Hatay", "Tekirdağ", "Kocaeli", "Sakarya", "Manisa", "Bolu", "Amasya", "Kars",
)

AY_TARIH_EKLER = (
    ("Ocak", "ocak", "Ocak'ta", "ocakta"),
    ("Şubat", "şubat", "Şubat'ta", "şubatta"),
    ("Mart", "mart", "Mart'ta", "martta"),
    ("Nisan", "nisan", "Nisan'da", "nisanda"),
    ("Mayıs", "mayıs", "Mayıs'ta", "mayısta"),
    ("Haziran", "haziran", "Haziran'da", "haziranda"),
    ("Temmuz", "temmuz", "Temmuz'da", "temmuzda"),
    ("Ağustos", "ağustos", "Ağustos'ta", "ağustosta"),
    ("Eylül", "eylül", "Eylül'de", "eylülde"),
    ("Ekim", "ekim", "Ekim'de", "ekimde"),
    ("Kasım", "kasım", "Kasım'da", "kasımda"),
    ("Aralık", "aralık", "Aralık'ta", "aralıkta"),
)

# Hedefte büyük harfi korunacak TDK birim/para kısaltmaları
_TDK_KISALTMALAR = (
    "TL", "mL", "L", "GB", "MB", "TB", "kWh", "kW", "W", "V", "MHz", "kHz", "Hz", "°C",
)

# ---------------------------------------------------------------------------
# G1: Gerçek, yaygın Türkçe atasözleri, deyimler, halk takvimi ve mecazlar
# Biçim: (tur, metin)
#   tur == "tam"   : Tam yargılı atasözü / halk sözü / kalıp cümle
#   tur == "isim"  : Ad/sıfat/zarf öbeği veya kalıp ifade
#   tur == "mastar": -mak/-mek mastarlı deyim (sözdizimsel açıdan ek uyumlu taşıyıcılarda!)
#   tur == "takvim": Halk takvimi / mevsim / gelenek sözü
#
# NOT: `yüzde yüz` (ITN'de %100 olabilir) ve saat/tarihle doğrudan çakışan
#      `on ikiye çeyrek kala`, `ayın on dördü` gibi belirsizler bilinçli olarak alınmaz.
# ---------------------------------------------------------------------------

G1_HAM_SOZLER: list[tuple[str, str]] = [
    # --- Kırk (40) merkezli ---
    ("tam", "bir fincan kahvenin kırk yıl hatırı vardır"),
    ("tam", "bir deli kuyuya taş atar kırk akıllı çıkaramaz"),
    ("tam", "kırkından sonra azanı teneşir paklar"),
    ("tam", "kırk gün taban eti bir gün av eti"),
    ("tam", "kırk katır mı kırk satır mı"),
    ("tam", "kırk gün kırk gece düğün dernek kuruldu"),
    ("tam", "bir yiğit kırk yılda meydana gelir"),
    ("tam", "kırk yılın başı bir iş istedik"),
    ("tam", "kırk yıl sırtında taşısan bir gün yere koysan kötü olursun"),
    ("tam", "kırkı bir arada olsa biri eksik çıkar"),
    ("tam", "kırk gün söylersen olurmuş"),
    ("tam", "kırk evin kedisi gibi kapı kapı dolaşır"),
    ("tam", "kırk yıl düşünsem aklıma gelmezdi"),
    ("tam", "kırk yılda bir gelen misafir baş tacıdır"),
    ("tam", "kırk yıllık yağız at olsa da yorulur"),
    ("tam", "kırk kapı gezdi ama çözüm bulamadı"),
    ("tam", "kırk günlük yol gitmiş gibi yoruldum"),
    ("tam", "kırk kapı aşındırıp ancak işini gördü"),
    ("tam", "kırk yıllık dostluğa yakışmadı"),
    ("tam", "kırk fırın ekmek yemen lazım daha"),
    ("tam", "kırk tarakta bezi var onun"),
    ("tam", "bir fincan kahvenin kırk yıl hatırı var"),
    ("tam", "bir deli kuyuya taş atmış kırk akıllı çıkaramamış"),
    ("isim", "kırk gün kırk gece"),
    ("isim", "kırk yılın başı"),
    ("isim", "kırk yılda bir"),
    ("isim", "kırk yıllık dost"),
    ("isim", "kırk yıllık hatır"),
    ("isim", "kırk yamalı bohça"),
    ("isim", "kırk evin kedisi"),
    ("isim", "kırk ikindi yağmurları"),
    ("isim", "kırk ambar"),
    ("isim", "kırk kanatlı"),
    ("isim", "kırk haramiler"),
    ("isim", "kırk düğüm"),
    ("isim", "kırk pare"),
    ("isim", "kırk boğum"),
    ("isim", "kırk kulplu kazan"),
    ("isim", "kırk yıl ömür"),
    ("isim", "kırk yıllık sirke"),
    ("isim", "kırkı çıkmamış bebek"),
    ("isim", "kırklara karışmış"),
    ("isim", "üçler yediler kırklar"),
    ("isim", "kırk ayak"),
    ("isim", "kırkayak"),
    ("isim", "kırk satır"),
    ("isim", "kırk katır"),
    ("isim", "kırk ikindiler"),
    ("isim", "kırk gün günahkar bir gün tövbekar"),
    ("isim", "kırk mevlidi"),
    ("isim", "kırk hamamı"),
    ("isim", "kırk yıllık alışkanlık"),
    ("isim", "kırk yıllık çınar"),
    ("isim", "kırk yıllık emektar"),
    ("isim", "kırk çeşit baharat"),
    ("isim", "kırk dereden su"),
    ("mastar", "kırk dereden su getirmek"),
    ("mastar", "kırk tarakta bezi olmak"),
    ("mastar", "kırk kapının ipini çekmek"),
    ("mastar", "kırk fırın ekmek yemek"),
    ("mastar", "kırk yalan söylemek"),
    ("mastar", "kırk takla atmak"),
    ("mastar", "kırk düğüm atmak"),
    ("mastar", "kırk yarıp bir etmek"),
    ("mastar", "kırkını çıkarmak"),
    ("mastar", "kırk uçurmak"),
    ("mastar", "bir ayak üstünde kırk yalan söylemek"),
    ("mastar", "kırk dereden su getirip ikna etmek"),
    ("mastar", "kırk yıllık dostuna sırt çevirmek"),
    ("mastar", "kırk köye haber salmak"),
    ("mastar", "kırk parçaya bölünmek"),
    ("mastar", "kırk gün kırk gece kutlamak"),
    ("mastar", "kırkından sonra saz çalmak"),
    ("mastar", "kırklara karışmak"),
    ("mastar", "ağzından kırk çeşit laf çıkmak"),
    ("mastar", "kırk kere ölçüp bir kere biçmek"),

    # --- Yetmiş (70) / Yetmiş iki (72) / Altmış (60) / Seksen (80) / Doksan (90) / On / Otuz ---
    ("tam", "yetmiş iki millete bir gözle bakmak gerek"),
    ("tam", "yedisinden yetmişine herkes oradaydı"),
    ("tam", "altmışına gelen elini eteğini çeker"),
    ("tam", "doksanından sonra akıl başa gelmez"),
    ("tam", "sekseninde bile öğrenmenin yaşı yoktur"),
    ("tam", "yetmiş yaşından sonra yeni kapı açılmaz"),
    ("tam", "otuz iki kısım tekmili birden"),
    ("tam", "otuz iki dişini birden göstermek"),
    ("tam", "on beşinde kız ya erde gerek ya yerde"),
    ("tam", "on parmağında on marifet var"),
    ("tam", "on parmağında on marifet olan usta"),
    ("tam", "on parmağında on kara"),
    ("tam", "on para kıymeti kalmamış bu sözün"),
    ("tam", "onlarca kez anlattık aynı şeyi"),
    ("tam", "otuz iki dişini gösterip güldü"),
    ("tam", "yetmiş iki milletten insan vardı çarşıda"),
    ("isim", "yetmiş iki millet"),
    ("isim", "yetmiş iki buçuk millet"),
    ("isim", "yedisinden yetmişine"),
    ("isim", "yetmiş dereden su"),
    ("isim", "otuz iki dişi meydanda"),
    ("isim", "otuz iki diş"),
    ("isim", "on parmağında on marifet"),
    ("isim", "on para etmez"),
    ("isim", "on kapılı han"),
    ("isim", "on sekiz ayar"),
    ("isim", "elli dirhem"),
    ("isim", "elli çeşit bahane"),
    ("isim", "altmışlık çınar"),
    ("isim", "altmış yıllık hatıra"),
    ("isim", "yetmişlik dede"),
    ("isim", "seksenlik ninem"),
    ("isim", "doksanlık çınar"),
    ("isim", "yirmi günlük dünya"),
    ("isim", "otuz yıllık birikim"),
    ("isim", "on iki imam"),
    ("isim", "on iki ada"),
    ("isim", "on iki burç"),
    ("isim", "tam on ikiden"),
    ("isim", "on parmak"),
    ("isim", "onbaşı"),
    ("isim", "onlarca dert"),
    ("isim", "onlarca sebep"),
    ("mastar", "yetmiş dereden su getirmek"),
    ("mastar", "otuz iki dişini göstermek"),
    ("mastar", "tam on ikiden vurmak"),
    ("mastar", "on paralık etmek"),
    ("mastar", "on paralık olmak"),
    ("mastar", "on parmağını da ısırmak"),
    ("mastar", "yetmiş iki milleti dolaşmak"),
    ("mastar", "onun üzerine gül koklamamak"),
    ("mastar", "yüzünü ona çevirmemek"),
    ("mastar", "elli türlü bahane bulmak"),
    ("mastar", "altmışından sonra saz çalmak"),

    # --- Bin (1.000) / Bin bir (1.001) merkezli ---
    ("tam", "bin bilsen de bir bilene danış"),
    ("tam", "bin nasihatten bir musibet yeğdir"),
    ("tam", "bir musibet bin nasihatten iyidir"),
    ("tam", "bin dost az bir düşman çok"),
    ("tam", "bin tasa bir borç ödemez"),
    ("tam", "bin atın varsa inişte in bir atın varsa yokuşta bin"),
    ("tam", "bin düşünüp bir söylemek gerekir"),
    ("tam", "bir dirhem et bin ayıp örter"),
    ("tam", "bir selam bin hatır yapar"),
    ("tam", "bir akçelik eşeğin bin akçelik sıpası olur"),
    ("tam", "bir felaket bin nasihatten yeğdir"),
    ("tam", "bir dokun bin ah işit"),
    ("tam", "yüzünden düşen bin parça"),
    ("tam", "bin ölç bir biç demişler"),
    ("tam", "bin iyilik bir hatada unutulur"),
    ("tam", "bin bir gece masalları gibiydi"),
    ("tam", "bin şükür bu hâlimize"),
    ("tam", "bin beter olsun demeye dilim varmıyor"),
    ("tam", "bin yıl düşünsem aklıma gelmezdi"),
    ("tam", "bin can ile razı oldum"),
    ("tam", "bin yaşa emi"),
    ("tam", "bin bilsen de bir bilene sormaktan çekinme"),
    ("tam", "bir kulak bin dil dinler"),
    ("tam", "bin ah edip bir nefes aldık"),
    ("tam", "bin yıllık mesele gibi uzattılar"),
    ("tam", "binlerce kez teşekkür etsem az kalır"),
    ("tam", "bir anlık öfke bin pişmanlık getirir"),
    ("tam", "binlerce insan aynı duyguda buluştu"),
    ("tam", "bir koyup bin almak isteme"),
    ("tam", "bin dereden su getirsen yine inanmaz"),
    ("tam", "bin bir gece anlatsan bitmez bu hikâye"),
    ("isim", "bin dereden su"),
    ("isim", "bin bir güçlük"),
    ("isim", "bin bir gece"),
    ("isim", "bin bir çeşit"),
    ("isim", "bin bir türlü"),
    ("isim", "bin bir surat"),
    ("isim", "bin bir emek"),
    ("isim", "bin bir naz"),
    ("isim", "bin bir zahmet"),
    ("isim", "bin bir heves"),
    ("isim", "bin bir bela"),
    ("isim", "bin bir rica"),
    ("isim", "bin dert"),
    ("isim", "bin bela"),
    ("isim", "bin şükür"),
    ("isim", "bin pişman"),
    ("isim", "bin ah"),
    ("isim", "bin beter"),
    ("isim", "bin derde deva"),
    ("isim", "bin can ile"),
    ("isim", "bin parça"),
    ("isim", "bin yıllık gelenek"),
    ("isim", "bin yıllık çınar"),
    ("isim", "bin yıllık dostluk"),
    ("isim", "binbaşı"),
    ("isim", "binlerce teşekkür"),
    ("isim", "binlerce özür"),
    ("isim", "binbir gece"),
    ("isim", "binbir suratlı"),
    ("isim", "binbir türlü bahane"),
    ("isim", "binbir güçlükle"),
    ("isim", "bin ah çeken"),
    ("mastar", "bin dereden su getirmek"),
    ("mastar", "bin pişman olmak"),
    ("mastar", "bin tarakta bezi olmak"),
    ("mastar", "bin kalıba girmek"),
    ("mastar", "bin düşünüp bir söylemek"),
    ("mastar", "bin bir dereden su getirmek"),
    ("mastar", "bin parçaya ayrılmak"),
    ("mastar", "bin ah işitmek"),
    ("mastar", "bin derde deva olmak"),
    ("mastar", "bin bir türlü bahane uydurmak"),
    ("mastar", "bin bir güçlükle başarmak"),
    ("mastar", "bin bir nazla kabul etmek"),
    ("mastar", "bin yıl sürse unutmamak"),
    ("mastar", "bin bir surat olmak"),
    ("mastar", "bin teşekkür etmek"),
    ("mastar", "bin bela savuşturmak"),
    ("mastar", "bin bir emekle büyütmek"),
    ("mastar", "bin bir zahmete katlanmak"),
    ("mastar", "yüzünü bin parçaya bölmek"),

    # --- Yüz (100 / surat / yüzmek) merkezli ---
    ("tam", "yüzüne tükürseler yağmur yağıyor sanır"),
    ("tam", "yüz bulunca astarını ister"),
    ("tam", "yüzü kasap süngeriyle silinmiş"),
    ("tam", "yüz göz olmaya gelmez"),
    ("tam", "yüz yüze bakacak hâlimiz kalsın"),
    ("tam", "yüz akıyla çıktı bu işten"),
    ("tam", "yüz yıl geçse unutulmaz"),
    ("tam", "yüz akıyla eve dönmek her şeye bedeldir"),
    ("tam", "yüzlerce kez uyardık ama dinlemedi"),
    ("tam", "yüzünün akıyla çıktı zorlu sınavdan"),
    ("tam", "yüz karası olmaktan hep korktu"),
    ("isim", "yüz karası"),
    ("isim", "yüz akı"),
    ("isim", "yüz suyu"),
    ("isim", "yüz görümlüğü"),
    ("isim", "yüz kızartıcı suç"),
    ("isim", "yüz yüze"),
    ("isim", "yüzüstü"),
    ("isim", "yüzsüzlük"),
    ("isim", "yüzbaşı"),
    ("isim", "yüzlerce kez"),
    ("isim", "yüzlerce yıllık"),
    ("isim", "yüzük taşı"),
    ("isim", "yüz yıllık mesele"),
    ("isim", "yüz yıllık çınar"),
    ("isim", "yüz akıyla"),
    ("isim", "iki yüzlü"),
    ("isim", "güler yüzlü"),
    ("isim", "soğuk yüzlü"),
    ("isim", "asık yüzlü"),
    ("isim", "acı yüzlü"),
    ("isim", "kara yüzlü"),
    ("isim", "yüzü yerde"),
    ("isim", "yüzü pek"),
    ("isim", "yüzü yumuşak"),
    ("isim", "yüzü sıcak"),
    ("isim", "yüzü soğuk"),
    ("isim", "yüzünde nur var"),
    ("isim", "yüzünden okunan"),
    ("isim", "yüzü güleç"),
    ("isim", "yüz nakli"),
    ("isim", "yüz germe"),
    ("mastar", "yüz suyu dökmek"),
    ("mastar", "yüzüne gözüne bulaştırmak"),
    ("mastar", "yüz vermemek"),
    ("mastar", "yüz bulmak"),
    ("mastar", "yüz çevirmek"),
    ("mastar", "yüz göz olmak"),
    ("mastar", "yüzü tutmamak"),
    ("mastar", "yüzü kalmamak"),
    ("mastar", "yüzü gülmek"),
    ("mastar", "yüzü düşmek"),
    ("mastar", "yüzü kızarmak"),
    ("mastar", "yüzü yerde olmak"),
    ("mastar", "yüzüne bakmamak"),
    ("mastar", "yüzüne vurmak"),
    ("mastar", "yüzüne gülmek"),
    ("mastar", "yüzüne kapıyı kapatmak"),
    ("mastar", "yüzüne hasret kalmak"),
    ("mastar", "yüzüne karşı söylemek"),
    ("mastar", "yüzünü ağartmak"),
    ("mastar", "yüzünü kara çıkarmak"),
    ("mastar", "yüzünü ekşitmek"),
    ("mastar", "yüzünü görmemek"),
    ("mastar", "yüzünden düşen bin parça olmak"),
    ("mastar", "yüzünden okunmak"),
    ("mastar", "yüzüne renk gelmek"),
    ("mastar", "yüzüne kan gelmek"),
    ("mastar", "yüz bulunca astarını istemek"),
    ("mastar", "yüzüstü bırakmak"),
    ("mastar", "yüzüstü kalmak"),
    ("mastar", "yüzüstü kapaklanmak"),
    ("mastar", "yüzsüzlük etmek"),
    ("mastar", "yüzüne bakacak hâli olmamak"),
    ("mastar", "yüzünü buruşturmak"),
    ("mastar", "yüzünü asmak"),
    ("mastar", "yüzüne çarpmak"),
    ("mastar", "yüzünü dönmek"),
    ("mastar", "yüz yüze görüşmek"),
    ("mastar", "yüzü suyu hürmetine affetmek"),

    # --- Dokuz (9) / Sekiz (8) / Yedi (7) merkezli ---
    ("tam", "dokuz ölç bir biç"),
    ("tam", "doğru söyleyeni dokuz köyden kovarlar"),
    ("tam", "dokuz doğurdum beklerken"),
    ("tam", "dokuz canlıymış kedi gibi"),
    ("tam", "dokuz yorgan eskitmiş bu evde"),
    ("tam", "dokuz canlı değil ki insan bu kadar dayansın"),
    ("tam", "dokuz canlıymış meğer bu proje"),
    ("tam", "yedi düvele karşı durdular"),
    ("tam", "yedi iklim dört bucak dolaştı"),
    ("tam", "yedi mahalle duydu meseleyi"),
    ("tam", "yedi kat yerin dibine girdim"),
    ("tam", "yedi cihanda nam salmış"),
    ("tam", "yedi göbek buralıyız"),
    ("tam", "yedi kat yabancı gibi davrandı"),
    ("tam", "yediği önünde yemediği arkasında"),
    ("tam", "yediği kaba pisleme"),
    ("tam", "yedi köye haber gitti o akşam"),
    ("tam", "yedi iklimde eşi benzeri yokmuş"),
    ("tam", "yedi sülalesi toplanmış avluda"),
    ("tam", "sekiz köşe kasketle gezerdi"),
    ("isim", "dokuz canlı"),
    ("isim", "dokuz köyden kovulmuş"),
    ("isim", "dokuz taş"),
    ("isim", "dokuz yorgan"),
    ("isim", "dokuz kardeş"),
    ("isim", "dokuz aylık emek"),
    ("isim", "dokuz katlı düğün"),
    ("isim", "sekiz köşe"),
    ("isim", "sekiz köşe kasket"),
    ("isim", "sekizgen"),
    ("isim", "yedi iklim"),
    ("isim", "yedi iklim dört bucak"),
    ("isim", "yedi cihan"),
    ("isim", "yedi göbek"),
    ("isim", "yedi kat yerin dibi"),
    ("isim", "yedi kat gök"),
    ("isim", "yedi mahalle"),
    ("isim", "yedi düvel"),
    ("isim", "yedi kat yabancı"),
    ("isim", "yedi sülale"),
    ("isim", "yedi ceddine rahmet"),
    ("isim", "yedi kocalı hürmüz"),
    ("isim", "yedi uyurlar"),
    ("isim", "yedi başlı ejderha"),
    ("isim", "yedi renkli gökkuşağı"),
    ("isim", "yedi harika"),
    ("isim", "yedi tepe"),
    ("isim", "yedi tepe şehir"),
    ("isim", "yedi veren gül"),
    ("isim", "yedi veren limon"),
    ("mastar", "dokuz doğurmak"),
    ("mastar", "dokuz köyden kovulmak"),
    ("mastar", "dokuz yorgan eskitmek"),
    ("mastar", "dokuz takla atmak"),
    ("mastar", "dokuz ölçüp bir biçmek"),
    ("mastar", "sekiz köşe olmak"),
    ("mastar", "yedi cihana duyurmak"),
    ("mastar", "yedi kat yerin dibine geçmek"),
    ("mastar", "yedi sülalesini saymak"),
    ("mastar", "yedi mahalleye duyurmak"),
    ("mastar", "yedi ceddine sövmek"),
    ("mastar", "yediği naneye bakmak"),
    ("mastar", "yediği kaba pislemek"),
    ("mastar", "yedi düveli karşısına almak"),

    # --- Altı (6) / Beş (5) / Dört (4) merkezli ---
    ("tam", "altı kaval üstü şişhane"),
    ("tam", "altı üstü bir bardak çay içtik"),
    ("tam", "altı üstü iki satır yazacaktık"),
    ("tam", "beş parmağın beşi bir olmaz"),
    ("tam", "beş para etmez o mal"),
    ("tam", "beş vakit namazında niyazında"),
    ("tam", "beş aşağı beş yukarı aynı hesap"),
    ("tam", "beş paralık itibar bırakmadılar"),
    ("tam", "beş kuruş fazla ver ama kaliteli al"),
    ("tam", "beş paralık adamlarla oturulmaz"),
    ("tam", "beşikte öğrenilen mezarda unutulmaz"),
    ("tam", "dört dörtlük bir ev sahibi"),
    ("tam", "dört başı mamur bir eser"),
    ("tam", "dört duvar arasında ömür geçmez"),
    ("tam", "dört ayak üstüne düştün yine"),
    ("tam", "dört gözle yolunu bekliyoruz"),
    ("tam", "dört elle sarıldık işe"),
    ("tam", "dört bir yana haber saldık"),
    ("tam", "dört kol çengi eğlendiler"),
    ("tam", "dört nala koşuyor atlar"),
    ("tam", "dört bir yandan sıkıştırdılar"),
    ("tam", "dört başı mamur sofrayı kurdular"),
    ("tam", "altın yere düşmekle pul olmaz"),
    ("tam", "altın anahtar her kapıyı açar"),
    ("isim", "altı üstü"),
    ("isim", "altıgen"),
    ("isim", "altın bilezik"),
    ("isim", "altın çağ"),
    ("isim", "altın kalpli"),
    ("isim", "altın tepsi"),
    ("isim", "altın değerinde"),
    ("isim", "altın kural"),
    ("isim", "altın günü"),
    ("isim", "altın oran"),
    ("isim", "beş vakit"),
    ("isim", "beş para etmez"),
    ("isim", "beş parasız"),
    ("isim", "beş benzemez"),
    ("isim", "beş paralık"),
    ("isim", "beş aşağı beş yukarı"),
    ("isim", "beş parmak"),
    ("isim", "beş taş"),
    ("isim", "beş duyu"),
    ("isim", "beşgen"),
    ("isim", "beşik kertmesi"),
    ("isim", "dört dörtlük"),
    ("isim", "dört başı mamur"),
    ("isim", "dört duvar arası"),
    ("isim", "dört kol çengi"),
    ("isim", "dört yol ağzı"),
    ("isim", "dört bir yan"),
    ("isim", "dört mevsim"),
    ("isim", "dört köşe"),
    ("isim", "dört nala"),
    ("isim", "dört yapraklı yonca"),
    ("isim", "dört dörtlük insan"),
    ("isim", "dört dörtlük iş"),
    ("isim", "dörtgen"),
    ("isim", "dörtnala"),
    ("isim", "dört gözle"),
    ("isim", "dört elle"),
    ("mastar", "altını üstüne getirmek"),
    ("mastar", "altından çapanoğlu çıkmak"),
    ("mastar", "altından girip üstünden çıkmak"),
    ("mastar", "altını çizmek"),
    ("mastar", "altına imza atmak"),
    ("mastar", "altından kalkmak"),
    ("mastar", "altında kalmamak"),
    ("mastar", "altında ezilmek"),
    ("mastar", "altın yumurtlayan tavuğu kesmek"),
    ("mastar", "altın çağını yaşamak"),
    ("mastar", "altın tepside sunmak"),
    ("mastar", "beş paralık etmek"),
    ("mastar", "beş paralık olmak"),
    ("mastar", "beş parasız kalmak"),
    ("mastar", "beş aşağı beş yukarı anlaşmak"),
    ("mastar", "beş vakit dua etmek"),
    ("mastar", "dört ayak üstüne düşmek"),
    ("mastar", "dört gözle beklemek"),
    ("mastar", "dört elle sarılmak"),
    ("mastar", "dört köşe olmak"),
    ("mastar", "dört dönmek"),
    ("mastar", "dört duvar arasında kalmak"),
    ("mastar", "dört bir yana dağılmak"),
    ("mastar", "dört nala gitmek"),
    ("mastar", "dört kol çengi eğlenmek"),

    # --- Üç (3) merkezli ---
    ("tam", "üç aşağı beş yukarı aynı şey"),
    ("tam", "üç günlük dünya için değmez"),
    ("tam", "üç kuruşluk adama güvenilmez"),
    ("tam", "üç otuzluk işlerle uğraşma"),
    ("tam", "üç koyup bir alırsın"),
    ("tam", "üç günün beyliği beyliktir"),
    ("tam", "üç vakte kadar haber gelir"),
    ("tam", "üç paralık menfaat için dost satılmaz"),
    ("tam", "üç günlük heves değil bu iş"),
    ("tam", "üç kuruşa beş köfte olmaz"),
    ("isim", "üç aşağı beş yukarı"),
    ("isim", "üç günlük dünya"),
    ("isim", "üç kuruşluk adam"),
    ("isim", "üç kuruşluk"),
    ("isim", "üç beş kuruş"),
    ("isim", "üç aylar"),
    ("isim", "üç vakit"),
    ("isim", "üç nokta"),
    ("isim", "üçgen"),
    ("isim", "üç etek"),
    ("isim", "üç kağıtçı"),
    ("isim", "üçüncü şahıs"),
    ("isim", "üçüncü göz"),
    ("isim", "üç otuz"),
    ("isim", "üç kuruş"),
    ("isim", "üç beş laf"),
    ("isim", "üç beş eşya"),
    ("isim", "üçüncü dünya"),
    ("isim", "üç adım öte"),
    ("isim", "üç günlük ömür"),
    ("mastar", "üç aşağı beş yukarı kestirmek"),
    ("mastar", "üç kuruşun hesabını yapmak"),
    ("mastar", "üç buçuk atmak"),
    ("mastar", "üç maymunu oynamak"),
    ("mastar", "üç taş oynamak"),
    ("mastar", "üçüncü kez sormak"),
    ("mastar", "üç otuz paraya satmak"),
    ("mastar", "üç kağıt çevirmek"),

    # --- İki (2) merkezli ---
    ("tam", "iki cambaz bir ipte oynamaz"),
    ("tam", "bir ipte iki cambaz oynamaz"),
    ("tam", "iki karpuz bir koltuğa sığmaz"),
    ("tam", "bir koltuğa iki karpuz sığmaz"),
    ("tam", "iki baş bir kazanda kaynamaz"),
    ("tam", "iki kaptan bir gemiyi batırır"),
    ("tam", "iki gönül bir olunca samanlık seyran olur"),
    ("tam", "iki testi çarpışınca biri kırılır"),
    ("tam", "iki dinle bir söyle"),
    ("tam", "iki el bir baş içindir"),
    ("tam", "bir koyundan iki post çıkmaz"),
    ("tam", "bir çöplükte iki horoz ötmez"),
    ("tam", "bir elin nesi var iki elin sesi var"),
    ("tam", "bir evde iki kız biri çuvaldız biri biz"),
    ("tam", "bir hatır için iki hatır çiğnenmez"),
    ("tam", "iki cihan bir araya gelse vazgeçmem"),
    ("tam", "iki yakası bir araya gelmiyor"),
    ("tam", "iki gözüm önüme aksın ki doğru"),
    ("tam", "iki eli kanda olsa gelir"),
    ("tam", "iki arada bir derede kaldık"),
    ("tam", "iki dirhem bir çekirdek giyinmiş"),
    ("tam", "iki gözü iki çeşme ağlıyor"),
    ("tam", "iki paralık itibarım kalmadı"),
    ("tam", "iki yüzlülük insana hiç yakışmıyor"),
    ("tam", "iki ayağımızı bir pabuca soktular"),
    ("tam", "iki dirhem bir çekirdek hazırlanmış"),
    ("tam", "bir taşla iki kuş vurduk sonunda"),
    ("isim", "iki dirhem bir çekirdek"),
    ("isim", "iki arada bir derede"),
    ("isim", "iki büklüm"),
    ("isim", "iki gözüm"),
    ("isim", "iki gözümün çiçeği"),
    ("isim", "iki cihan saadeti"),
    ("isim", "iki elim yakanda"),
    ("isim", "iki cami arasında kalmış beynamaz"),
    ("isim", "iki ucu keskin bıçak"),
    ("isim", "iki çift laf"),
    ("isim", "iki satır yazı"),
    ("isim", "iki ateş arası"),
    ("isim", "iki gözü iki çeşme"),
    ("isim", "iki kulaç"),
    ("isim", "iki lokma"),
    ("isim", "iki yakası bir arada"),
    ("isim", "iki sözün başı"),
    ("isim", "iki yüzlü adam"),
    ("isim", "ikide bir"),
    ("isim", "ikinci el"),
    ("isim", "ikinci bahar"),
    ("isim", "ikinci doğa"),
    ("isim", "ikinci vatan"),
    ("isim", "iki cihan"),
    ("isim", "iki paralık"),
    ("isim", "iki seksen"),
    ("mastar", "iki ayağını bir pabuca sokmak"),
    ("mastar", "iki yakası bir araya gelmemek"),
    ("mastar", "iki arada bir derede kalmak"),
    ("mastar", "iki lafın belini kırmak"),
    ("mastar", "iki lafı bir araya getirememek"),
    ("mastar", "iki büklüm olmak"),
    ("mastar", "iki paralık etmek"),
    ("mastar", "iki paralık olmak"),
    ("mastar", "iki yüzlü olmak"),
    ("mastar", "iki ateş arasında kalmak"),
    ("mastar", "iki çift laf etmek"),
    ("mastar", "iki eli böğründe kalmak"),
    ("mastar", "iki eli kanda olsa gelmek"),
    ("mastar", "iki seksen uzanmak"),
    ("mastar", "iki ileri bir geri gitmek"),
    ("mastar", "iki gözü iki çeşme ağlamak"),
    ("mastar", "iki cihan bir araya gelse dönmemek"),
    ("mastar", "ikili oynamak"),
    ("mastar", "ikide bir sormak"),
    ("mastar", "bir taşla iki kuş vurmak"),
    ("mastar", "bir dediğini iki etmemek"),
    ("mastar", "bir sözünü iki etmemek"),

    # --- Bir (1) merkezli deyim ve atasözleri ---
    ("tam", "bir çiçekle bahar olmaz"),
    ("tam", "bir bulutla kış olmaz"),
    ("tam", "bir baş soğan bir kazanı kokutur"),
    ("tam", "bir sürçen atın başı kesilmez"),
    ("tam", "bir söyle on dinle"),
    ("tam", "bir kapı kapanır bir kapı açılır"),
    ("tam", "bir günün beyliği beyliktir"),
    ("tam", "bir kereden bir şey olmaz deme"),
    ("tam", "bir kaşık aşım kaygısız başım"),
    ("tam", "birlikten kuvvet doğar"),
    ("tam", "birlikte rahmet ayrılıkta azap vardır"),
    ("tam", "bir yaşıma daha girdim"),
    ("tam", "bir varmış bir yokmuş"),
    ("tam", "bir ayağı çukurda"),
    ("tam", "bir eli yağda bir eli balda"),
    ("tam", "bir deri bir kemik kalmış"),
    ("tam", "bir lokma bir hırka yaşar gider"),
    ("tam", "bir dikili ağacı bile yok"),
    ("tam", "bir baltaya sap olamadı"),
    ("tam", "bir çuval inciri berbat etti"),
    ("tam", "bir sinekten yağ çıkarır"),
    ("tam", "bir kuruşun hesabını yapar"),
    ("tam", "bir parmak bal çaldı ağzımıza"),
    ("tam", "bir kalemde sildi her şeyi"),
    ("tam", "bir kaşık suda boğar adamı"),
    ("tam", "bir bardak suda fırtına koparma"),
    ("tam", "bir pire için yorgan yakma"),
    ("tam", "bir kulağından girip öbüründen çıkıyor"),
    ("tam", "bir arpa boyu yol gidemedik"),
    ("tam", "bir tatlı söz yılanı deliğinden çıkarır"),
    ("tam", "bir avuç toprak için kavga ettiler"),
    ("tam", "bir gömlek üstün olduğu belli"),
    ("tam", "bir tek sözü yeterdi bize"),
    ("isim", "bir içim su"),
    ("isim", "bir lokma bir hırka"),
    ("isim", "bir göz oda"),
    ("isim", "bir çırpıda"),
    ("isim", "bir solukta"),
    ("isim", "bir hamlede"),
    ("isim", "bir anda"),
    ("isim", "bir çatı altında"),
    ("isim", "bir uçtan bir uca"),
    ("isim", "bir baştan bir başa"),
    ("isim", "bir köroğlu bir ayvaz"),
    ("isim", "bir tatlı söz"),
    ("isim", "bir hoş seda"),
    ("isim", "bir avuç insan"),
    ("isim", "bir ömür boyu"),
    ("isim", "bir arpa boyu yol"),
    ("isim", "bir damla su"),
    ("isim", "bir deri bir kemik"),
    ("isim", "bir gömlek üstün"),
    ("isim", "bir çift söz"),
    ("isim", "bir tahtası eksik"),
    ("isim", "bire bir"),
    ("isim", "birebir görüşme"),
    ("isim", "birdenbire"),
    ("isim", "birbirine kenetlenmiş"),
    ("mastar", "bir baltaya sap olmak"),
    ("mastar", "bir bardak suda fırtına koparmak"),
    ("mastar", "bir çuval inciri berbat etmek"),
    ("mastar", "bir çırpıda bitirmek"),
    ("mastar", "bir deri bir kemik kalmak"),
    ("mastar", "bir dikili ağacı olmamak"),
    ("mastar", "bir el atmak"),
    ("mastar", "bir eli yağda bir eli balda olmak"),
    ("mastar", "bir eliyle verdiğini öbür eliyle almak"),
    ("mastar", "bir kalemde silmek"),
    ("mastar", "bir kaşık suda boğmak"),
    ("mastar", "bir kılına zarar gelmemek"),
    ("mastar", "bir kulağından girip öbüründen çıkmak"),
    ("mastar", "bir pire için yorgan yakmak"),
    ("mastar", "bir solukta okumak"),
    ("mastar", "bir tahtası eksik olmak"),
    ("mastar", "bir ucundan tutmak"),
    ("mastar", "bir yastıkta kocamak"),
    ("mastar", "bir yolunu bulmak"),
    ("mastar", "bir parmak bal çalmak"),
    ("mastar", "bir araya gelmek"),
    ("mastar", "bir çekidüzen vermek"),
    ("mastar", "bir kılını kıpırdatmamak"),
    ("mastar", "bir hayra vesile olmak"),
    ("mastar", "bir ayağı çukurda olmak"),
    ("mastar", "bir ayağı üzengide olmak"),
    ("mastar", "bir ayağı mezarda olmak"),
    ("mastar", "bir ağızdan söylemek"),
    ("mastar", "bir kolu kanadı kırılmak"),
    ("mastar", "bir kararda durmamak"),
    ("mastar", "bir kalıba sığmamak"),
    ("mastar", "bir hoş seda bırakmak"),
    ("mastar", "bir iki demeden kabul etmek"),
    ("mastar", "bir bir saymak"),
    ("mastar", "bir sinekten yağ çıkarmak"),
    ("mastar", "bir damla suya muhtaç olmak"),
    ("mastar", "bir lokma ekmeğe muhtaç olmak"),
    ("mastar", "bir çift söz söylemek"),
    ("mastar", "bir ayağı içeride bir ayağı dışarıda olmak"),
    ("mastar", "birbirinden aşağı kalmamak"),
    ("mastar", "birbirinin yüzüne bakamamak"),
    ("mastar", "birbirinin kuyusunu kazmak"),
    ("mastar", "birbirine omuz vermek"),
    ("mastar", "birbirine kol kanat germek"),
    ("mastar", "birbirinin dilinden anlamak"),
    ("mastar", "birbirinin yarasına merhem olmak"),
    ("mastar", "birbirinin ekmeğine yağ sürmek"),
    ("mastar", "birbirinin ipliğini pazara çıkarmak"),
    ("mastar", "birbirine arka çıkmak"),
    ("mastar", "birbirine gönül vermek"),
    ("mastar", "birbirini gözden çıkarmak"),
    ("mastar", "birbirini çekememek"),
    ("mastar", "birbirine laf atmak"),
    ("mastar", "birbirini aratmamak"),
    ("mastar", "birbirinin ağzının içine bakmak"),

    # --- Sıfır (0) / Yarım / Çeyrek ---
    ("tam", "sıfıra sıfır elde var sıfır"),
    ("tam", "yarım elma gönül alma"),
    ("tam", "yarım hekim candan yarım hoca dinden eder"),
    ("isim", "sıfır kilometre"),
    ("isim", "sıfır araba"),
    ("isim", "sıfır hata"),
    ("isim", "sıfır tolerans"),
    ("isim", "sıfır nokta"),
    ("isim", "yarım yamalak"),
    ("isim", "yarım akıllı"),
    ("isim", "yarım ağızla"),
    ("isim", "yarım kulak"),
    ("isim", "yarım porsiyon"),
    ("isim", "çeyrek asır"),
    ("isim", "çeyrek altın"),
    ("isim", "çeyrek yüzyıl"),
    ("mastar", "sıfırı tüketmek"),
    ("mastar", "sıfırdan başlamak"),
    ("mastar", "sıfıra inmek"),
    ("mastar", "yarım ağızla konuşmak"),
    ("mastar", "yarım kulak dinlemek"),
    ("mastar", "yarım bırakmak"),
    ("mastar", "yarım yamalak yapmak"),

    # --- Halk takvimi, mevsim, gelenek, hava ve kültür sözleri (sayı köklü) ---
    ("takvim", "erbain kırk gün sürer derler"),
    ("takvim", "hamsin elli gün sürer derler"),
    ("takvim", "üç cemre sırayla havaya suya toprağa düşer"),
    ("takvim", "birinci cemre havaya düşer"),
    ("takvim", "ikinci cemre suya düşer"),
    ("takvim", "üçüncü cemre toprağa düşer"),
    ("takvim", "kırk ikindi yağmurları ikindin bastırır"),
    ("takvim", "kocakarı soğukları yedi gün kadar sürer"),
    ("takvim", "ağustosun yarısı yaz yarısı kış olur"),
    ("takvim", "mart ayı dert ayı, üç gün açar üç gün kapar"),
    ("takvim", "zemheri soğuğu kırk gün hüküm sürer"),
    ("takvim", "kırk gün yağmur yağsa toprak doymaz"),
    ("takvim", "dokuz günlük soğuk havalar bastırdı"),
    ("takvim", "üç ayların gelişi mahallede hissedildi"),
    ("takvim", "hıdırellezde kırk kapıya dilek bırakılır"),
    ("takvim", "kışın kırk günü geçmeden bahar gelmez"),
    ("takvim", "kırkından önce ekilen buğday gür olur"),
    ("takvim", "üç gün fırtına üç gün güneş olur bu mevsimde"),
    ("takvim", "yedi gece ayaz yaparsa meyve tutmaz"),
    ("takvim", "kırkıncı günde bebeğin kırkı uçurulur"),
    ("takvim", "yazın yarısı sıcak yarısı esintili geçer"),
    ("takvim", "bir gün yağar iki gün açar nisan havası"),
    ("takvim", "dört mevsim bir arada yaşanır bu yaylada"),
    ("takvim", "beş gün lodos beş gün poyraz eser kıyıda"),
    ("takvim", "kırk gün ayaz olsa yine bahar gelir"),
    ("takvim", "üç gün kar yağarsa dere coşar"),
    ("takvim", "iki gün sıcak gelse ağaçlar uyanır"),
    ("takvim", "kırk yıllık kar yağdı bu kış"),
    ("takvim", "altı ay kış altı ay yaz demişler bu memlekete"),
    ("takvim", "kırk gün süren kuraklık sonunda bitti"),
    ("takvim", "üç gün kırlangıç fırtınası eser derler"),
    ("takvim", "bir günlük yağmur kuraklığa çare olmaz"),
    ("takvim", "yedi gün çiğ düşerse hasat bereketli olur"),
    ("takvim", "yılda iki kez gündüz gece eşitlenir"),
    ("takvim", "kırk yıllık güneş görmemiş soğuk gibi"),
]


def _g1_soz_listesi_hazirla(
    haric_md5: set[str],
    haric_4gram: set[str],
    haric_ata3: set[str],
) -> tuple[list[dict], dict[str, int]]:
    """Benzersiz, temiz ve sızıntısız G1 atasözü/deyim/halk takvimi listesi üretir."""
    temiz: list[dict] = []
    gorulen: set[str] = set()
    istat = Counter()
    for tur, metin in G1_HAM_SOZLER:
        m = metin.strip()
        k = lower_tr(m)
        if k in gorulen:
            istat["elendi_yinelenen"] += 1
            continue
        gorulen.add(k)
        # Sızıntı koruması: ham atasözü metnini md5, 4-gram ve atasözü 3-gram ile tara
        if ozet(m) in haric_md5:
            istat["elendi_md5"] += 1
            continue
        if ngram_hashleri(m, 4) & haric_4gram:
            istat["elendi_4gram"] += 1
            continue
        if ngram_hashleri(m, 3) & haric_ata3:
            istat["elendi_atasozu_3gram"] += 1
            continue
        idx = len(temiz)
        temiz.append({"id": f"v4g-g1-{idx:04d}", "tur": tur, "metin": m})
    return temiz, dict(istat)


def _mastar_bicimleri(mastar: str) -> dict[str, str]:
    """Mastarlı Türkçe deyimin dilbilgisel açıdan doğru ekli biçimlerini döndürür."""
    kalin = mastar.endswith("mak")
    kok = mastar[:-3]
    return {
        "yalın": mastar,
        "ma": kok + ("ma" if kalin else "me"),
        "maya": kok + ("maya" if kalin else "meye"),
        "makla": mastar + ("la" if kalin else "le"),
        "maktan": mastar + ("tan" if kalin else "ten"),
    }


def _g1_cumle_uret(kayit: dict, rng: random.Random) -> str:
    tur = kayit["tur"]
    s = kayit["metin"]
    ozne = rng.choice(OZNELER)
    zaman = rng.choice(ZAMAN_ZARF)
    giris = rng.choice(SOYLEM_GIRIS)
    soru = rng.choice(SORU_KUYRUK)
    baglac = rng.choice(KONUSMA_BAGLAC)
    sehir = rng.choice(SEHIRLER)

    if tur == "mastar":
        b = _mastar_bicimleri(s)
        y, ma, maya, makla, maktan = b["yalın"], b["ma"], b["maya"], b["makla"], b["maktan"]
        tasiyicilar = [
            # Yalın mastar (-mak/-mek)
            f"{y}",
            f"{bas_harf(y)} kolay değil.",
            f"{ozne} bu iş için {y} zorunda kaldı.",
            f"{baglac}, {y} herkesin harcı değil.",
            f"{zaman} {y} bana çok ağır geldi.",
            f"Bence {y} yerine açıkça konuşmak daha iyi.",
            f"Sırf bu yüzden {y} kimseye yakışmadı.",
            f"Bazen {y} bile çözüm getirmiyor.",
            f"{sehir}'{ek_parcasi(sehir, 'bulunma')} yaşarken {y} ne demekmiş anladım.",
            f"\"{bas_harf(y)}\" {soru}?",
            f"İnan ki {y} beni de çok yordu.",
            f"Herkes {y} peşinde değil, çözüm arıyor.",
            f"Bu kadar uğraştıktan sonra {y} doğru olur mu?",
            f"{ozne} {zaman} {y} istemediğini söyledi.",
            f"Dedikleri gibi {y} işin en zor yanı.",
            f"Gereksiz yere {y} zaman kaybettiriyor.",
            f"O şartlarda {y} hiç mantıklı değildi.",
            f"Sonunda {y} yerine vazgeçmeyi seçtik.",
            f"Bu deyimi bilirsin: {y}.",
            f"Asıl zor olan {y} değil, sabırla beklemek.",
            f"{ozne} da artık {y} istemiyor.",
            f"Kısa sürede {y} mümkün görünmüyor.",
            f"Bir süre daha {y} gerekebilir.",
            f"Toplantıda \"{y}\" deyimi birkaç kez geçti.",
            f"Metinde geçen \"{y}\" deyimini açıkladık.",
            f"Sözlükte \"{y}\" maddesine baktım.",
            f"Şimdi kalkıp {y} neye yarar?",
            f"Bu durumda {y} kadar anlamsız bir şey yok.",
            f"Yıllar sonra {y} bana anlamsız geldi.",
            f"Aslında {y} hiç kolay bir iş değil.",
            f"Ona göre {y} tek çıkar yolmuş.",
            f"Öğretmenimiz \"{y}\" deyimini cümlede kullandırdı.",
            # -maya / -meye (yönelme)
            f"{ozne} {zaman} {maya} çalıştı.",
            f"Sakın boşuna {maya} kalkma.",
            f"Kimse {maya} niyetli görünmüyor.",
            f"Artık {maya} gerek kalmadı.",
            # -makla / -mekle (vasıta)
            f"Bu mesele {makla} çözülmez.",
            f"Sürekli {makla} bir yere varamazsın.",
            f"İnsan {makla} haklı çıkmaz.",
            # -maktan / -mekten (ayrılma)
            f"Artık {maktan} gerçekten bıktım.",
            f"{ozne} yıllardır {maktan} yoruldu.",
            f"Doğrusu {maktan} vazgeçmek en iyisi.",
            # -ma / -me (isim-fiil)
            f"Hâlâ {ma} derdindeysen işin zor.",
            f"Boşuna {ma}, kararı çoktan vermişler.",
        ]
        return rng.choice(tasiyicilar)

    if tur == "isim":
        tasiyicilar = [
            f"{s}",
            f"{ozne} {zaman} tam {s} gibiydi.",
            f"{giris}: \"{bas_harf(s)}.\"",
            f"\"{bas_harf(s)}\" {soru}?",
            f"{baglac}, bu tam {s} meselesi.",
            f"Ortada {s} denilecek bir durum vardı.",
            f"Bize göre bu {s} gibi bir tablo.",
            f"{ozne} \"{s}\" sözünü çok sık kullanır.",
            f"{zaman} karşılaştığımız tablo tam {s} oldu.",
            f"Bu işin sonu {s} hâline gelecek.",
            f"Eskiler buna {s} derlerdi.",
            f"Herkesin dilinde aynı laf var: {s}.",
            f"{sehir}'{ek_parcasi(sehir, 'bulunma_ki')} dostlarımız da {s} der buna.",
            f"Hani derler ya, {s}, aynen öyle.",
            f"Konuyu özetleyen tek ifade: {s}.",
            f"Çevremizde {s} diyebileceğimiz çok örnek var.",
            f"Bütün konuşma \"{s}\" etrafında döndü.",
            f"Yazının başlığı \"{bas_harf(s)}\" olmuş.",
            f"Annem bu durumu {s} diye nitelendirdi.",
            f"Bu kadar çaba sonunda {s} kaldı elimizde.",
            f"Ben bu hâle {s} demekten başka bir şey bulamıyorum.",
            f"Gerçekten {s} denilecek bir hikâyeydi.",
            f"Söz arasında {s} ifadesi dikkatimi çekti.",
            f"İki taraf da {s} konusunda aynı fikirde.",
            f"Önümüzdeki tablo \"{s}\" sözünü akla getiriyor.",
            f"Kısa yoldan anlatmak gerekirse {s}.",
            f"Düşündükçe {s} sözü daha anlamlı geliyor.",
            f"O sahneyi görünce aklıma {s} geldi.",
            f"Böyle durumlarda {s} demekten kendini alamıyorsun.",
            f"Haberde \"{s}\" başlığını görünce şaşırdım.",
            f"Bu deyim hâlâ yaşıyor: {s}.",
            f"Eğer yanılmıyorsam buna {s} denir.",
            f"Yaşadığımız olay {s} sözünü hatırlattı.",
            f"Eski romanda \"{s}\" geçiyordu.",
            f"Mahalleli bunu hep {s} diye anar.",
            f"Biraz düşün, {s} neyi anlatıyor?",
            f"Bizim evde {s} lafı hiç eksik olmaz.",
            f"Bunca yıldan sonra tam {s} oldu.",
            f"Kısaca {s} diyebiliriz.",
            f"Sanki {s} sözünü bugünler için söylemişler.",
            f"Sözlüğe bakınca \"{s}\" maddesini gördüm.",
            f"Okuduğum yazıda \"{s}\" ifadesi vardı.",
        ]
        return rng.choice(tasiyicilar)

    # tur in {"tam", "takvim"}
    tasiyicilar = [
        f"{s}",
        f"{giris}: \"{bas_harf(s)}.\"",
        f"\"{bas_harf(s)}\" {soru}?",
        f"{ozne} {zaman} \"{s}\" dedi.",
        f"{baglac}, {s}.",
        f"Atalarımız boşuna dememiş: {s}.",
        f"Eskiler çok doğru söylemiş: {s}.",
        f"{sehir}'{ek_parcasi(sehir, 'bulunma')} hâlâ sık söylenir: {s}.",
        f"Benim en sevdiğim sözlerden biri: {s}.",
        f"Her duyduğumda hak veriyorum, {s}.",
        f"Doğru söze ne denir, {s}.",
        f"Olan biteni görünce dedim ki {s}.",
        f"Dedem hep hatırlatırdı: {s}.",
        f"Köyde büyükler hep \"{s}\" diye konuşurdu.",
        f"Kitabın ilk sayfasında şu yazıyordu: {s}.",
        f"Bu meselede akla ilk gelen söz: {s}.",
        f"Ailemizde sıkça tekrarlanır: {s}.",
        f"İyi düşünürsen, {s}.",
        f"Zamanla anlıyorsun ki {s}.",
        f"Yaş aldıkça daha çok hak verdim: {s}.",
        f"Bak gördün mü, {s}.",
        f"Ben de aynı fikirdeyim, {s}.",
        f"Herkes bilsin ki {s}.",
        f"Toplantıda {ozne} kalkıp \"{s}\" dedi.",
        f"Sohbetin sonunda {ozne} şunu ekledi: {s}.",
        f"Mektubu şu sözle bitirmiş: {s}.",
        f"Duvara asılı tabloda \"{bas_harf(s)}\" yazıyordu.",
        f"Çocuklara hep öğütleriz: {s}.",
        f"Yıllar geçse de değişmiyor: {s}.",
        f"Defterime not düşmüştüm: {s}.",
        f"Kahvede oturan yaşlı amca \"{s}\" diye güldü.",
        f"Öğretmen tahtaya \"{bas_harf(s)}\" yazdı.",
        f"Bu sözü duyunca gülümsedim: {s}.",
        f"Günün özeti bu bence: {s}.",
        f"Başka söze gerek yok, {s}.",
        f"Ne derler bilirsin, {s}.",
        f"Sınavda \"{s}\" sözünün anlamı soruldu.",
        f"Röportajda tam olarak şunu söyledi: {s}.",
        f"Böyle günlerde akla düşer: {s}.",
        f"Kendi tecrübemle söyleyeyim, {s}.",
        f"İşte buna derler: {s}.",
        f"Usta başını salladı ve \"{s}\" dedi.",
    ]
    return rng.choice(tasiyicilar)


# ---------------------------------------------------------------------------
# G2: Karşıt gerçek sayısal cümleler (~5.500 train, pozitif)
# ---------------------------------------------------------------------------

URUN_KG = ("un", "şeker", "pirinç", "mercimek", "elma", "patates", "domates", "soğan", "çimento", "yem", "zeytin", "fındık")
URUN_G = ("un", "tereyağı", "tuz", "kahve", "baharat", "kıyma", "peynir", "bal", "badem", "toz şeker", "maya", "kakao")
URUN_L = ("su", "süt", "zeytinyağı", "mazot", "benzin", "boya", "meyve suyu", "ayran", "sıvı sabun", "sirke")
URUN_ML = ("süt", "su", "şurup", "yağ", "krem", "sos", "limon suyu", "ilaç", "sirke", "esans")
ETKINLIK = (
    "konser", "seminer", "fuar", "toplantı", "panel", "çalıştay", "koşu", "sergi",
    "kongre", "tören", "eğitim", "konferans", "açılış", "gösteri", "turnuva",
)
YIL_NESNE = ("bina", "köprü", "arşiv", "kayıt", "deney", "çalışma", "veri", "tesis", "fabrika", "ölçüm")
SAYILAN_NESNE = (
    "kişi", "öğrenci", "çalışan", "katılımcı", "yolcu", "hasta", "ziyaretçi", "başvuru",
    "dosya", "koli", "kutu", "sayfa", "örnek", "kayıt", "ölçüm", "ağaç", "kitap", "sipariş",
    "üye", "sporcu", "gönüllü", "müşteri", "anket", "mesaj", "belge", "oda", "daire",
)
YUZDE_OLCU = (
    "büyüme", "artış", "düşüş", "indirim", "zam", "doluluk", "başarı", "katılım",
    "verimlilik", "tasarruf", "nem", "pil", "şarj", "kapasite", "indirim oranı", "faiz oranı",
)
OLCU_EK_KOKU = {
    "kg": ("kilogram", "kg"),
    "g": ("gram", "g"),
    "km": ("kilometre", "km"),
    "m": ("metre", "m"),
    "cm": ("santimetre", "cm"),
    "L": ("litre", "L"),
    "mL": ("mililitre", "mL"),
    "m²": ("metrekare", "m²"),
}


def _birim_ekli(birim: str, ek: str) -> tuple[str, str]:
    kok, kis = OLCU_EK_KOKU[birim]
    parca = ek_parcasi(kok, ek)
    return f"{kis}'{parca}", f"{kok}{parca}"


def _g2_sablonlari_olustur() -> list[tuple[str, str, callable]]:
    """(sablon_id, kategori, uretici(rng) -> (girdi_ham, hedef_ham)) listesi döndürür."""
    lst: list[tuple[str, str, callable]] = []

    def ekle(kat: str, fn: callable) -> None:
        lst.append((f"v4g-g2-{len(lst):04d}", kat, fn))

    # --- Ölçü: kg ---
    def u_kg_1(r):
        n = r.choice((1, 2, 5, 10, 12, 15, 20, 25, 30, 32, 40, 50, 60, 70, 75, 80, 90, 100, 150, 200, 400, 500, 1000))
        u = r.choice(URUN_KG)
        b_soz = r.choice(("kilogram", "kilo"))
        return f"{S.sayi_oku(n)} {b_soz} {u} sipariş ettik", f"{S.yaz_sayi(n)} kg {u} sipariş ettik"
    ekle("olcu", u_kg_1)

    def u_kg_2(r):
        n = r.choice((1, 10, 15, 20, 32, 40, 50, 70, 72, 80, 90, 100, 150, 400, 500, 1500))
        return f"Kargo paketinin toplam ağırlığı {S.sayi_oku(n)} kilogram olarak tartıldı.", f"Kargo paketinin toplam ağırlığı {S.yaz_sayi(n)} kg olarak tartıldı."
    ekle("olcu", u_kg_2)

    def u_kg_3(r):
        n = r.choice((1, 10, 12, 15, 20, 30, 40, 50, 70, 75, 100, 150, 250, 500))
        u = r.choice(URUN_KG)
        b_soz = r.choice(("kilogram", "kilo"))
        return f"Depodan {S.sayi_oku(n)} {b_soz} {u} teslim alındı", f"Depodan {S.yaz_sayi(n)} kg {u} teslim alındı"
    ekle("olcu", u_kg_3)

    def u_kg_4(r):
        n = r.choice((1, 10, 15, 20, 30, 40, 50, 70, 80, 90, 100))
        ek = r.choice(("ayrilma", "belirtme", "yonelme"))
        yaz_b, soz_b = _birim_ekli("kg", ek)
        fiil = {"ayrilma": "fazla geldi", "belirtme": "buldu", "yonelme": "yaklaştı"}[ek]
        return f"Çuvaldaki yük {S.sayi_oku(n)} {soz_b} {fiil}.", f"Çuvaldaki yük {S.yaz_sayi(n)} {yaz_b} {fiil}."
    ekle("olcu", u_kg_4)

    def u_kg_5(r):
        n = r.choice((1, 10, 15, 20, 32, 40, 50, 70, 75, 90, 100, 150, 400, 500, 1000))
        u = r.choice(URUN_KG)
        return f"Markette {S.sayi_oku(n)} kilo {u} kalmış mı?", f"Markette {S.yaz_sayi(n)} kg {u} kalmış mı?"
    ekle("olcu", u_kg_5)

    def u_kg_6(r):
        n = r.choice((10, 15, 20, 30, 40, 50, 70, 75, 80, 90, 100, 150, 200, 400, 500))
        return f"Kamyonetin kasasında {S.sayi_oku(n)} kilo kömür var.", f"Kamyonetin kasasında {S.yaz_sayi(n)} kg kömür var."
    ekle("olcu", u_kg_6)

    def u_kg_7(r):
        n = r.choice((10, 15, 20, 30, 40, 50, 70, 80, 90, 100, 150, 400, 500, 1000))
        return f"Çiftlikte {S.sayi_oku(n)} kilogram bal üretildi.", f"Çiftlikte {S.yaz_sayi(n)} kg bal üretildi."
    ekle("olcu", u_kg_7)

    # --- Ölçü: g ve mg ---
    def u_g_1(r):
        n = r.choice((40, 50, 70, 75, 90, 100, 120, 150, 200, 250, 300, 400, 450, 500, 750, 800, 1000))
        u = r.choice(URUN_G)
        return f"Tarif için {S.sayi_oku(n)} gram {u} ekle", f"Tarif için {S.yaz_sayi(n)} g {u} ekle"
    ekle("olcu", u_g_1)

    def u_g_2(r):
        n = r.choice((40, 50, 72, 100, 150, 200, 250, 400, 500, 600, 750, 900))
        u = r.choice(URUN_G)
        return f"Mutfak terazisinde tam {S.sayi_oku(n)} gram {u} ölçtüm.", f"Mutfak terazisinde tam {S.yaz_sayi(n)} g {u} ölçtüm."
    ekle("olcu", u_g_2)

    def u_g_3(r):
        n = r.choice((30, 40, 50, 70, 100, 150, 200, 400, 500))
        return f"Ambalajın üzerinde net {S.sayi_oku(n)} gram yazıyor.", f"Ambalajın üzerinde net {S.yaz_sayi(n)} g yazıyor."
    ekle("olcu", u_g_3)

    def u_g_4(r):
        n = r.choice((40, 50, 70, 72, 80, 90, 100, 150, 200, 400, 500))
        ozne = r.choice(OZNELER)
        u = r.choice(URUN_G)
        return f"{ozne} kaseye {S.sayi_oku(n)} gram {u} ekledi.", f"{ozne} kaseye {S.yaz_sayi(n)} g {u} ekledi."
    ekle("olcu", u_g_4)

    def u_g_5(r):
        n = r.choice((15, 20, 30, 40, 50, 70, 80, 90, 100, 150, 200, 400, 500))
        return f"Numune ağırlığı {S.sayi_oku(n)} gram olarak raporlandı.", f"Numune ağırlığı {S.yaz_sayi(n)} g olarak raporlandı."
    ekle("olcu", u_g_5)

    def u_mg_1(r):
        n = r.choice((10, 15, 20, 40, 50, 70, 75, 80, 90, 100, 150, 200, 400, 500, 1000))
        return f"Reçetede günde {S.sayi_oku(n)} miligram doz yazıldı", f"Reçetede günde {S.yaz_sayi(n)} mg doz yazıldı"
    ekle("olcu", u_mg_1)

    def u_mg_2(r):
        n = r.choice((12, 20, 40, 50, 75, 100, 150, 250, 400, 500))
        return f"Kan tahlilinde değer {S.sayi_oku(n)} miligram çıktı.", f"Kan tahlilinde değer {S.yaz_sayi(n)} mg çıktı."
    ekle("olcu", u_mg_2)

    # --- Ölçü: km, m, cm, mm ---
    def u_km_1(r):
        n = r.choice((10, 12, 15, 20, 30, 32, 40, 45, 50, 60, 70, 72, 80, 90, 100, 150, 200, 400, 500, 1000))
        return f"Bugün toplam {S.sayi_oku(n)} kilometre yol gittik", f"Bugün toplam {S.yaz_sayi(n)} km yol gittik"
    ekle("olcu", u_km_1)

    def u_km_2(r):
        n = r.choice((15, 20, 32, 40, 50, 70, 72, 80, 90, 100, 120, 150, 300, 400, 500, 1200))
        sehir = r.choice(SEHIRLER)
        return f"{sehir} merkezine {S.sayi_oku(n)} kilometre kaldı.", f"{sehir} merkezine {S.yaz_sayi(n)} km kaldı."
    ekle("olcu", u_km_2)

    def u_km_3(r):
        n = r.choice((10, 15, 20, 30, 32, 40, 50, 60, 70, 80, 90, 100, 150, 200))
        return f"İki saatte {S.sayi_oku(n)} kilometre mesafe katettik", f"İki saatte {S.yaz_sayi(n)} km mesafe katettik"
    ekle("olcu", u_km_3)

    def u_km_4(r):
        n = r.choice((12, 20, 30, 32, 40, 50, 70, 80, 90, 100, 150, 400, 500))
        return f"Pistte {S.sayi_oku(n)} kilometreden uzun rota çizildi.", f"Pistte {S.yaz_sayi(n)} km'den uzun rota çizildi."
    ekle("olcu", u_km_4)

    def u_km_5(r):
        n = r.choice((40, 50, 70, 80, 90, 100, 150, 400, 500, 1500))
        ozne = r.choice(OZNELER)
        return f"{ozne} bu hafta {S.sayi_oku(n)} kilometre araba sürdü.", f"{ozne} bu hafta {S.yaz_sayi(n)} km araba sürdü."
    ekle("olcu", u_km_5)

    def u_km_6(r):
        n = r.choice((10, 12, 15, 20, 30, 32, 40, 50, 70, 80, 90, 100))
        ozne = r.choice(OZNELER)
        return f"{ozne} {S.sayi_oku(n)} kilometre koştuktan sonra mola verdi.", f"{ozne} {S.yaz_sayi(n)} km koştuktan sonra mola verdi."
    ekle("olcu", u_km_6)

    def u_km_7(r):
        n = r.choice((10, 15, 20, 30, 40, 50, 60, 70, 80, 90, 100))
        return f"Yeni modelin hızı saatte {S.sayi_oku(n)} kilometreye ulaştı.", f"Yeni modelin hızı saatte {S.yaz_sayi(n)} km'ye ulaştı."
    ekle("olcu", u_km_7)

    def u_m_1(r):
        n = r.choice((1, 10, 15, 20, 30, 32, 40, 50, 70, 80, 90, 100, 150, 200, 400, 500, 1000, 1500))
        return f"Koşu parkuru {S.sayi_oku(n)} metre uzunluğunda ölçüldü", f"Koşu parkuru {S.yaz_sayi(n)} m uzunluğunda ölçüldü"
    ekle("olcu", u_m_1)

    def u_m_2(r):
        n = r.choice((1, 10, 15, 20, 32, 40, 50, 70, 100, 150, 200, 400, 500, 800))
        return f"Bahçe duvarı için {S.sayi_oku(n)} metre tel alındı.", f"Bahçe duvarı için {S.yaz_sayi(n)} m tel alındı."
    ekle("olcu", u_m_2)

    def u_m_3(r):
        n = r.choice((10, 15, 20, 30, 40, 50, 70, 90, 100, 150, 200, 400, 500))
        return f"Derinlik sensörü {S.sayi_oku(n)} metrede sinyal verdi.", f"Derinlik sensörü {S.yaz_sayi(n)} m'de sinyal verdi."
    ekle("olcu", u_m_3)

    def u_m_4(r):
        n = r.choice((15, 20, 30, 40, 50, 70, 80, 90, 100, 150, 400, 500, 1000, 1500))
        return f"Kargo şubesine {S.sayi_oku(n)} metre mesafedeyiz.", f"Kargo şubesine {S.yaz_sayi(n)} m mesafedeyiz."
    ekle("olcu", u_m_4)

    def u_m_5(r):
        n = r.choice((10, 15, 20, 30, 40, 50, 70, 80, 90, 100, 150, 400, 500))
        return f"Yolda {S.sayi_oku(n)} metre ileride sağa dön.", f"Yolda {S.yaz_sayi(n)} m ileride sağa dön."
    ekle("olcu", u_m_5)

    def u_cm_1(r):
        n = r.choice((10, 12, 15, 20, 30, 32, 40, 45, 50, 60, 70, 72, 80, 90, 100, 120, 150, 200))
        b_soz = r.choice(("santimetre", "santim"))
        return f"Masanın genişliği {S.sayi_oku(n)} {b_soz} çıktı", f"Masanın genişliği {S.yaz_sayi(n)} cm çıktı"
    ekle("olcu", u_cm_1)

    def u_cm_2(r):
        n = r.choice((15, 20, 30, 40, 50, 60, 70, 80, 90, 100, 150, 180))
        return f"Kumaştan {S.sayi_oku(n)} santimetre kesip pakete koydu.", f"Kumaştan {S.yaz_sayi(n)} cm kesip pakete koydu."
    ekle("olcu", u_cm_2)

    def u_mm_1(r):
        n = r.choice((10, 12, 15, 20, 30, 32, 40, 50, 70, 80, 90, 100, 150))
        return f"Meteoroloji {S.sayi_oku(n)} milimetre yağış beklediğini duyurdu", f"Meteoroloji {S.yaz_sayi(n)} mm yağış beklediğini duyurdu"
    ekle("olcu", u_mm_1)

    # --- Ölçü: L, mL, m², °C, derece ---
    def u_l_1(r):
        n = r.choice((1, 10, 15, 20, 30, 32, 40, 50, 60, 70, 80, 90, 100, 120, 150, 200, 400, 500, 1000))
        u = r.choice(URUN_L)
        return f"Depoya {S.sayi_oku(n)} litre {u} dolduruldu", f"Depoya {S.yaz_sayi(n)} L {u} dolduruldu"
    ekle("olcu", u_l_1)

    def u_l_2(r):
        n = r.choice((1, 10, 15, 20, 30, 40, 50, 70, 80, 90, 100, 150))
        return f"Tank kapasitesi {S.sayi_oku(n)} litre olarak belirlendi.", f"Tank kapasitesi {S.yaz_sayi(n)} L olarak belirlendi."
    ekle("olcu", u_l_2)

    def u_l_3(r):
        n = r.choice((40, 50, 70, 80, 90, 100, 150, 200, 400, 500))
        u = r.choice(URUN_L)
        return f"Fabrikada saatte {S.sayi_oku(n)} litre {u} işleniyor.", f"Fabrikada saatte {S.yaz_sayi(n)} L {u} işleniyor."
    ekle("olcu", u_l_3)

    def u_l_4(r):
        n = r.choice((10, 15, 20, 30, 40, 50, 70, 80, 90, 100, 150, 400, 500))
        return f"Araçta {S.sayi_oku(n)} litre yakıt kaldığını gördüm.", f"Araçta {S.yaz_sayi(n)} L yakıt kaldığını gördüm."
    ekle("olcu", u_l_4)

    def u_ml_1(r):
        n = r.choice((15, 20, 30, 40, 50, 75, 100, 150, 200, 250, 300, 400, 500, 750, 1000))
        u = r.choice(URUN_ML)
        return f"Kaba {S.sayi_oku(n)} mililitre {u} döküldü", f"Kaba {S.yaz_sayi(n)} mL {u} döküldü"
    ekle("olcu", u_ml_1)

    def u_ml_2(r):
        n = r.choice((12, 15, 20, 30, 40, 50, 70, 80, 90, 100, 150))
        return f"Tencereye {S.sayi_oku(n)} mililitre zeytinyağı gezdirdim.", f"Tencereye {S.yaz_sayi(n)} mL zeytinyağı gezdirdim."
    ekle("olcu", u_ml_2)

    def u_m2_1(r):
        n = r.choice((40, 50, 60, 70, 72, 80, 90, 100, 120, 140, 150, 175, 200, 250, 400, 500, 1000))
        return f"Kiralık daire {S.sayi_oku(n)} metrekare büyüklüğünde", f"Kiralık daire {S.yaz_sayi(n)} m² büyüklüğünde"
    ekle("olcu", u_m2_1)

    def u_m2_2(r):
        n = r.choice((50, 70, 80, 90, 100, 120, 150, 200, 400, 500, 1200))
        return f"Yeni ofis alanı {S.sayi_oku(n)} metrekare olarak ölçüldü.", f"Yeni ofis alanı {S.yaz_sayi(n)} m² olarak ölçüldü."
    ekle("olcu", u_m2_2)

    def u_c_1(r):
        n = r.choice((10, 12, 15, 20, 25, 30, 32, 35, 40, 42, 45, 50, 60, 70, 80, 90, 100))
        return f"Laboratuvarda sıcaklık {S.sayi_oku(n)} derece santigrat kaydedildi", f"Laboratuvarda sıcaklık {S.yaz_sayi(n)} °C kaydedildi"
    ekle("olcu", u_c_1)

    # --- Şehir bulunma eki doğrulaması için yardımcı ---
    def u_derece_1(r):
        n = r.choice((10, 12, 15, 20, 25, 30, 32, 35, 40, 42, 45))
        sehir = r.choice(SEHIRLER)
        sehir_ek = sehir + "'" + ek_parcasi(sehir, "bulunma")
        return f"Yarın {sehir_ek} hava {S.sayi_oku(n)} derece olacak", f"Yarın {sehir_ek} hava {S.yaz_sayi(n)} derece olacak"
    ekle("olcu", u_derece_1)

    def u_karsit_1(r):
        n = r.choice((40, 50, 60, 70, 72, 80, 90, 100, 150, 400, 500, 1000, 1500))
        u, soz_u, fiil = r.choice((
            ("g", "gram", "tarttı"),
            ("kg", "kilo", "taşıdı"),
            ("km", "kilometre", "yol gitti"),
            ("m", "metre", "mesafe ölçtü"),
            ("L", "litre", "sıvı doldurdu"),
        ))
        return f"İki ekip toplam {S.sayi_oku(n)} {soz_u} {fiil}.", f"İki ekip toplam {S.yaz_sayi(n)} {u} {fiil}."
    ekle("olcu", u_karsit_1)

    # --- Para (TL, kuruş, ekli TL, yabancı para) ---
    def u_para_1(r):
        n = r.choice((1, 10, 12, 15, 20, 30, 32, 40, 50, 60, 70, 75, 80, 90, 100, 150, 200, 400, 450, 500, 1000, 1250, 1500, 2000))
        yaz, soz = para_tl(n)
        return f"Bu alışveriş için toplam {soz} ödedim", f"Bu alışveriş için toplam {yaz} ödedim"
    ekle("para", u_para_1)

    def u_para_2(r):
        n = r.choice((15, 20, 30, 40, 50, 70, 80, 90, 100, 150, 200, 400, 500, 1000, 1500, 2500))
        ek = r.choice(("yonelme", "ayrilma", "belirtme"))
        yaz, soz = para_tl(n, ek=ek)
        fiil = {"yonelme": "satışa çıktı", "ayrilma": "başlıyor", "belirtme": "aşmadı"}[ek]
        return f"Ürünün fiyatı {soz} {fiil}.", f"Ürünün fiyatı {yaz} {fiil}."
    ekle("para", u_para_2)

    def u_para_2b(r):
        n = r.choice((10, 15, 20, 30, 40, 50, 70, 80, 90, 100, 150, 200, 400, 500, 1000, 1500))
        yaz, soz = para_tl(n, ek="lik")
        nes = r.choice(("fiş", "fatura", "makbuz", "alışveriş", "sipariş", "indirim"))
        return f"Kasada {soz} {nes} düzenlendi.", f"Kasada {yaz} {nes} düzenlendi."
    ekle("para", u_para_2b)

    def u_para_3(r):
        n = r.choice((10, 15, 20, 32, 40, 50, 70, 75, 80, 90, 100, 150, 400, 500, 1000, 1250, 1500))
        kr = r.choice((25, 50, 75, 90))
        yaz, soz = para_tl(n, kurus=kr)
        return f"Kasiyer fişte {soz} gösterdi.", f"Kasiyer fişte {yaz} gösterdi."
    ekle("para", u_para_3)

    def u_para_4(r):
        n = r.choice((10, 15, 20, 30, 40, 50, 70, 80, 90, 100, 150, 400, 500, 1000, 1500))
        yaz, soz = para_tl(n, turk_lirasi=True)
        return f"Sözleşmede bedel {soz} olarak yazıldı.", f"Sözleşmede bedel {yaz} olarak yazıldı."
    ekle("para", u_para_4)

    def u_para_5(r):
        n = r.choice((10, 15, 20, 30, 40, 50, 70, 80, 90, 100, 150, 200, 400, 500, 1000))
        pb = r.choice(("dolar", "avro", "sterlin", "euro"))
        return f"Bankadan {S.sayi_oku(n)} {pb} bozdurdum", f"Bankadan {S.yaz_sayi(n)} {pb} bozdurdum"
    ekle("para", u_para_5)

    def u_para_6(r):
        n = r.choice((10, 15, 20, 25, 30, 40, 50, 70, 75, 80, 90, 95))
        return f"Kasada {S.sayi_oku(n)} kuruş eksik çıktı.", f"Kasada {S.yaz_sayi(n)} kuruş eksik çıktı."
    ekle("para", u_para_6)

    def u_para_7(r):
        n = r.choice((40, 50, 70, 80, 90, 100, 150, 200, 400, 500, 1000, 1500, 2000))
        ozne = r.choice(OZNELER)
        yaz, soz = para_tl(n, ek="yonelme")
        return f"{ozne} bileti {soz} aldı mı?", f"{ozne} bileti {yaz} aldı mı?"
    ekle("para", u_para_7)

    def u_para_8(r):
        n = r.choice((10, 15, 20, 30, 40, 50, 70, 80, 90, 100, 150, 400, 500, 1000))
        yaz, soz = para_tl(n)
        return f"Bir aylık abonelik ücreti {soz} oldu.", f"Bir aylık abonelik ücreti {yaz} oldu."
    ekle("para", u_para_8)

    def u_para_9(r):
        n = r.choice((40, 50, 70, 80, 90, 100, 150, 250, 400, 500, 1000))
        yaz, soz = para_tl(n)
        sehir = r.choice(SEHIRLER)
        return f"{sehir} otobüs bileti {soz} civarında.", f"{sehir} otobüs bileti {yaz} civarında."
    ekle("para", u_para_9)

    def u_para_10(r):
        n = r.choice((10, 15, 20, 30, 40, 50, 70, 80, 90, 100, 150, 400, 500))
        yaz, soz = para_tl(n, ek="ayrilma")
        return f"Kira yardımı {soz} yukarı çekildi.", f"Kira yardımı {yaz} yukarı çekildi."
    ekle("para", u_para_10)

    def u_para_11(r):
        n = r.choice((10, 15, 20, 30, 40, 50, 70, 80, 90, 100, 150, 400, 500, 1000, 1500))
        yaz, soz = para_tl(n, ek="belirtme")
        return f"Aylık fatura {soz} geçmedi.", f"Aylık fatura {yaz} geçmedi."
    ekle("para", u_para_11)

    def u_para_12(r):
        n = r.choice((10, 15, 20, 30, 40, 50, 70, 80, 90, 100, 150, 400, 500, 1200, 1500))
        yaz, soz = para_tl(n)
        return f"Yıllık bakım ücreti {soz} olarak belirlendi.", f"Yıllık bakım ücreti {yaz} olarak belirlendi."
    ekle("para", u_para_12)

    # --- Kardinal (yaş, süre, kişi, adet, sayfa, yıl) ---
    def u_yas_1(r):
        n = r.choice((10, 12, 15, 20, 25, 30, 32, 40, 45, 50, 55, 60, 65, 70, 72, 75, 80, 85, 90, 95, 100))
        ozne = r.choice(OZNELER)
        return f"{ozne} {S.sayi_oku(n)} yaşında emekli oldu", f"{ozne} {S.yaz_sayi(n)} yaşında emekli oldu"
    ekle("kardinal", u_yas_1)

    def u_yas_2(r):
        n = r.choice((12, 18, 20, 30, 32, 40, 50, 60, 70, 72, 80, 90, 95))
        return f"Hastamız {S.sayi_oku(n)} yaşında kontrole geldi.", f"Hastamız {S.yaz_sayi(n)} yaşında kontrole geldi."
    ekle("kardinal", u_yas_2)

    def u_sure_1(r):
        n = r.choice((10, 12, 15, 20, 30, 32, 40, 45, 50, 60, 70, 72, 80, 90, 100, 120, 150))
        sa = r.choice(("gün", "dakika", "hafta", "ay", "yıl"))
        return f"Ekip {S.sayi_oku(n)} {sa} boyunca veri topladı", f"Ekip {S.yaz_sayi(n)} {sa} boyunca veri topladı"
    ekle("kardinal", u_sure_1)

    def u_sure_2(r):
        n = r.choice((10, 15, 20, 30, 40, 50, 60, 70, 80, 90, 100, 120, 150, 400, 500, 1000))
        return f"Arşivde son {S.sayi_oku(n)} gün incelendi.", f"Arşivde son {S.yaz_sayi(n)} gün incelendi."
    ekle("kardinal", u_sure_2)

    def u_sure_3(r):
        n = r.choice((10, 15, 20, 30, 40, 50, 60, 70, 80, 90, 100))
        nesne = r.choice(YIL_NESNE)
        return f"Bu {nesne} {S.sayi_oku(n)} yıl önce kuruldu.", f"Bu {nesne} {S.yaz_sayi(n)} yıl önce kuruldu."
    ekle("kardinal", u_sure_3)

    def u_sure_4(r):
        n = r.choice((15, 20, 30, 40, 45, 50, 60, 70, 80, 90, 100, 120))
        return f"Maç tam {S.sayi_oku(n)} dakika sürdü.", f"Maç tam {S.yaz_sayi(n)} dakika sürdü."
    ekle("kardinal", u_sure_4)

    def u_kisi_1(r):
        n = r.choice((10, 12, 15, 20, 30, 32, 40, 50, 60, 70, 72, 80, 90, 100, 150, 200, 400, 500, 1000, 1200, 1500, 2000, 3000))
        etk = r.choice(ETKINLIK)
        return f"Dünkü {etk} programına {S.sayi_oku(n)} kişi katıldı", f"Dünkü {etk} programına {S.yaz_sayi(n)} kişi katıldı"
    ekle("kardinal", u_kisi_1)

    def u_adet_1(r):
        n = r.choice((10, 12, 15, 20, 30, 32, 40, 50, 60, 70, 72, 80, 90, 100, 150, 200, 400, 500, 1000, 1250, 1500))
        nes = r.choice(SAYILAN_NESNE)
        return f"Sistemde toplam {S.sayi_oku(n)} {nes} kayıtlı görünüyor", f"Sistemde toplam {S.yaz_sayi(n)} {nes} kayıtlı görünüyor"
    ekle("kardinal", u_adet_1)

    def u_adet_2(r):
        n = r.choice((15, 20, 30, 32, 40, 50, 70, 72, 80, 90, 100, 150, 400, 500, 1000, 1500))
        nes = r.choice(("sayfa", "koli", "kutu", "dosya", "ağaç", "kitap", "sipariş", "belge"))
        return f"Bugün {S.sayi_oku(n)} {nes} teslim edildi.", f"Bugün {S.yaz_sayi(n)} {nes} teslim edildi."
    ekle("kardinal", u_adet_2)

    def u_adet_3(r):
        n = r.choice((10, 12, 15, 20, 30, 32, 40, 50, 70, 72, 80, 90, 100, 150, 400, 500, 1000, 1500))
        return f"Raporda {S.sayi_oku(n)} yeni bulgu listelendi", f"Raporda {S.yaz_sayi(n)} yeni bulgu listelendi"
    ekle("kardinal", u_adet_3)

    def u_adet_4(r):
        n = r.choice((20, 30, 40, 50, 70, 80, 90, 100, 150, 200, 400, 500, 1000, 1500))
        return f"Belediye parka {S.sayi_oku(n)} fidan dikti.", f"Belediye parka {S.yaz_sayi(n)} fidan dikti."
    ekle("kardinal", u_adet_4)

    def u_adet_5(r):
        # NOT: `yüzü` (100'ü) bağlamsız eş yazımlı olduğundan çıkarıldı.
        n = r.choice((15, 20, 30, 32, 40, 50, 70, 80, 90, 150, 400, 500, 1000, 1500))
        ek = r.choice(("belirtme", "yonelme", "ayrilma"))
        yaz, soz = sayi_ekli(n, ek)
        devam = {"belirtme": "geçti", "yonelme": "yaklaştı", "ayrilma": "fazla"}[ek]
        return f"Katılımcı sayısı {soz} {devam}.", f"Katılımcı sayısı {yaz} {devam}."
    ekle("kardinal", u_adet_5)

    def u_iyelik_1(r):
        n = r.choice((20, 30, 40, 50, 60, 70, 80, 90))
        hal = r.choice(("nde", "nden", "ni"))
        yaz, soz = iyelik_hal(n, hal)
        devam = {"nde": "daha da yoğunlaştı", "nden": "sonra hızlandı", "ni": "doldurdu"}[hal]
        return f"Süreç {soz} {devam}.", f"Süreç {yaz} {devam}."
    ekle("kardinal", u_iyelik_1)

    def u_puan_1(r):
        n = r.choice((10, 15, 20, 30, 32, 40, 50, 60, 70, 72, 80, 85, 90, 95, 100))
        ozne = r.choice(OZNELER)
        return f"{ozne} sınavdan {S.sayi_oku(n)} puan aldı", f"{ozne} sınavdan {S.yaz_sayi(n)} puan aldı"
    ekle("kardinal", u_puan_1)

    def u_bin_1(r):
        n = r.choice((1000, 1200, 1500, 2000, 2500, 3000, 4000, 5000, 7500, 10000, 15000))
        return f"Fuar alanını günde {S.sayi_oku(n)} kişi ziyaret etti.", f"Fuar alanını günde {S.yaz_sayi(n)} kişi ziyaret etti."
    ekle("kardinal", u_bin_1)

    def u_bin_2(r):
        n = r.choice((1000, 1250, 1500, 2000, 2500, 3000))
        return f"Yeni güncelleme {S.sayi_oku(n)} cihazda test edildi", f"Yeni güncelleme {S.yaz_sayi(n)} cihazda test edildi"
    ekle("kardinal", u_bin_2)

    def u_sefer_1(r):
        n = r.choice((10, 15, 20, 30, 32, 40, 50, 70, 72, 80, 90, 100, 150, 400, 500, 1000, 1500))
        sehir = r.choice(SEHIRLER)
        return f"{sehir} hattında günde {S.sayi_oku(n)} sefer yapılıyor.", f"{sehir} hattında günde {S.yaz_sayi(n)} sefer yapılıyor."
    ekle("kardinal", u_sefer_1)

    def u_ileti_1(r):
        n = r.choice((10, 12, 15, 20, 30, 32, 40, 50, 60, 70, 72, 80, 90, 100, 150, 400, 500, 1000, 1500))
        return f"Gelen kutusunda {S.sayi_oku(n)} okunmamış ileti birikti.", f"Gelen kutusunda {S.yaz_sayi(n)} okunmamış ileti birikti."
    ekle("kardinal", u_ileti_1)

    def u_kitap_1(r):
        n = r.choice((10, 15, 20, 30, 40, 50, 70, 80, 90, 100, 150, 400, 500, 1000))
        ozne = r.choice(OZNELER)
        return f"{ozne} bu ay {S.sayi_oku(n)} sayfa kitap okudu.", f"{ozne} bu ay {S.yaz_sayi(n)} sayfa kitap okudu."
    ekle("kardinal", u_kitap_1)

    def u_karsit_2(r):
        n = r.choice((15, 20, 32, 40, 50, 70, 72, 80, 90, 100, 150, 400, 500, 1200, 1500))
        return f"Üç ayrı gruptan {S.sayi_oku(n)} başvuru toplandı.", f"Üç ayrı gruptan {S.yaz_sayi(n)} başvuru toplandı."
    ekle("kardinal", u_karsit_2)

    # --- Yüzde (%) ---
    def u_yuzde_1(r):
        n = r.choice((10, 12, 15, 20, 25, 30, 32, 40, 45, 50, 60, 70, 72, 75, 80, 85, 90, 95, 100))
        o = r.choice(YUZDE_OLCU)
        return f"Raporlara göre yüzde {S.sayi_oku(n)} {o} kaydedildi", f"Raporlara göre %{S.yaz_sayi(n)} {o} kaydedildi"
    ekle("yuzde", u_yuzde_1)

    def u_yuzde_2(r):
        n = r.choice((10, 15, 20, 30, 40, 50, 60, 70, 80, 90, 100))
        return f"Cihazın bataryası yüzde {S.sayi_oku(n)} doldu.", f"Cihazın bataryası %{S.yaz_sayi(n)} doldu."
    ekle("yuzde", u_yuzde_2)

    def u_yuzde_3(r):
        n = r.choice((12, 15, 20, 30, 32, 40, 50, 70, 75, 80, 90, 100))
        return f"Bu kampanyada yüzde {S.sayi_oku(n)} indirim var mı?", f"Bu kampanyada %{S.yaz_sayi(n)} indirim var mı?"
    ekle("yuzde", u_yuzde_3)

    def u_yuzde_4(r):
        n = r.choice((10, 15, 20, 30, 40, 50, 70, 80, 90))
        return f"Enflasyon tahmini yüzde {S.sayi_oku(n)} buçuk açıklandı.", f"Enflasyon tahmini %{S.yaz_sayi(n)},5 açıklandı."
    ekle("yuzde", u_yuzde_4)

    def u_yuzde_5(r):
        n = r.choice((20, 30, 40, 50, 60, 70, 80, 90))
        hal = r.choice(("ni", "nden", ""))
        yaz_e, soz_e = iyelik_hal(n, hal)
        devam = {"ni": "tamamladık", "nden": "fazlası onaylandı", "": "hazır"}[hal]
        return f"Bütçenin yüzde {soz_e} {devam}.", f"Bütçenin %{yaz_e} {devam}."
    ekle("yuzde", u_yuzde_5)

    def u_yuzde_6(r):
        n = r.choice((15, 20, 30, 40, 50, 70, 80, 90, 100))
        sehir = r.choice(SEHIRLER)
        return f"{sehir} barajında doluluk yüzde {S.sayi_oku(n)} ölçüldü.", f"{sehir} barajında doluluk %{S.yaz_sayi(n)} ölçüldü."
    ekle("yuzde", u_yuzde_6)

    def u_yuzde_7(r):
        n = r.choice((10, 15, 20, 30, 40, 50, 70, 80, 90, 100))
        return f"Uygulama yüzde {S.sayi_oku(n)} oranında hızlandı.", f"Uygulama %{S.yaz_sayi(n)} oranında hızlandı."
    ekle("yuzde", u_yuzde_7)

    # --- Saat (en az 7 şablon: train/val/test garantili) ---
    def u_saat_1(r):
        h = r.choice((1, 10, 12, 14, 15, 16, 17, 18, 20))
        m = r.choice((10, 15, 20, 30, 40, 45, 50))
        soz_m = S.sayi_oku(m)
        ek_p = ek_parcasi(soz_m.split()[-1], "bulunma")
        return f"Toplantı saat {S.sayi_oku(h)} {soz_m}{ek_p} başlayacak", f"Toplantı saat {h}.{m:02d}'{ek_p} başlayacak"
    ekle("saat", u_saat_1)

    def u_saat_2(r):
        h = r.choice((1, 10, 12, 15, 18, 20))
        ek_p = ek_parcasi(S.sayi_oku(h).split()[-1], "bulunma")
        return f"Servis saat {S.sayi_oku(h)}{ek_p} kapıda olur.", f"Servis saat {h}'{ek_p} kapıda olur."
    ekle("saat", u_saat_2)

    def u_saat_3(r):
        h = r.choice((1, 10, 12, 14, 16, 18, 20))
        return f"Tren saat {S.sayi_oku(h)} otuzda hareket edecek.", f"Tren saat {h}.30'da hareket edecek."
    ekle("saat", u_saat_3)

    def u_saat_4(r):
        h = r.choice((1, 10, 12, 15, 17, 20))
        return f"Randevuyu saat {S.sayi_oku(h)} buçuğa aldık.", f"Randevuyu saat {h}.30'a aldık."
    ekle("saat", u_saat_4)

    def u_saat_5(r):
        h = r.choice((1, 10, 12, 14, 15, 18, 20))
        ek_p = ek_parcasi(S.sayi_oku(h).split()[-1], "yonelme")
        return f"Gönderim saat {S.sayi_oku(h)}{ek_p} kadar yetişir.", f"Gönderim saat {h}'{ek_p} kadar yetişir."
    ekle("saat", u_saat_5)

    def u_saat_6(r):
        h = r.choice((1, 10, 12, 14, 15, 18, 20))
        m = r.choice((10, 15, 20, 40, 45))
        return f"Uçak saat {S.sayi_oku(h)} {S.sayi_oku(m)} gibi inecek.", f"Uçak saat {h}.{m:02d} gibi inecek."
    ekle("saat", u_saat_6)

    def u_saat_7(r):
        h = r.choice((1, 10, 12, 15, 16, 18, 20))
        ek_p = ek_parcasi(S.sayi_oku(h).split()[-1], "ayrilma")
        return f"Dükkan saat {S.sayi_oku(h)}{ek_p} sonra kapalı.", f"Dükkan saat {h}'{ek_p} sonra kapalı."
    ekle("saat", u_saat_7)

    # --- Tarih (en az 7 şablon: train/val/test garantili) ---
    def u_tarih_1(r):
        gun = r.choice((10, 12, 14, 15, 18, 20, 23, 25, 28))
        _, _, ay_eb, ay_ek = r.choice(AY_TARIH_EKLER)
        return f"Başvurular {S.sayi_oku(gun)} {ay_ek} sona eriyor.", f"Başvurular {gun} {ay_eb} sona eriyor."
    ekle("tarih", u_tarih_1)

    def u_tarih_2(r):
        gun = r.choice((10, 12, 15, 19, 20, 23, 25, 27, 29))
        ay_b, ay_k, _, _ = r.choice(AY_TARIH_EKLER)
        yil = r.choice((1995, 2005, 2018, 2023, 2024, 2025, 2026))
        return f"Açılış töreni {S.sayi_oku(gun)} {ay_k} {S.sayi_oku(yil)} tarihinde yapıldı.", f"Açılış töreni {gun} {ay_b} {yil} tarihinde yapıldı."
    ekle("tarih", u_tarih_2)

    def u_tarih_3(r):
        gun = r.choice((10, 12, 14, 15, 20, 22, 24, 28))
        _, _, ay_eb, ay_ek = r.choice(AY_TARIH_EKLER)
        sehir = r.choice(SEHIRLER)
        return f"{sehir} fuarı {S.sayi_oku(gun)} {ay_ek} başlıyor.", f"{sehir} fuarı {gun} {ay_eb} başlıyor."
    ekle("tarih", u_tarih_3)

    def u_tarih_4(r):
        gun = r.choice((10, 12, 15, 18, 20, 24, 27))
        _, _, ay_eb, ay_ek = r.choice(AY_TARIH_EKLER)
        return f"Sözleşme {S.sayi_oku(gun)} {ay_ek} yürürlüğe girecek.", f"Sözleşme {gun} {ay_eb} yürürlüğe girecek."
    ekle("tarih", u_tarih_4)

    def u_tarih_5(r):
        gun = r.choice((10, 14, 15, 19, 20, 23, 28))
        ay_b, ay_k, _, _ = r.choice(AY_TARIH_EKLER)
        return f"Konser için {S.sayi_oku(gun)} {ay_k} günü yer ayırdık.", f"Konser için {gun} {ay_b} günü yer ayırdık."
    ekle("tarih", u_tarih_5)

    def u_tarih_6(r):
        gun = r.choice((10, 12, 14, 15, 20, 25, 28))
        _, _, ay_eb, ay_ek = r.choice(AY_TARIH_EKLER)
        return f"Son ödeme tarihi {S.sayi_oku(gun)} {ay_ek} doluyor.", f"Son ödeme tarihi {gun} {ay_eb} doluyor."
    ekle("tarih", u_tarih_6)

    def u_tarih_7(r):
        gun = r.choice((10, 12, 15, 18, 20, 22, 26))
        ay_b, ay_k, _, _ = r.choice(AY_TARIH_EKLER)
        yil = r.choice((2020, 2022, 2024, 2025, 2026))
        return f"Belge {S.sayi_oku(gun)} {ay_k} {S.sayi_oku(yil)} günü imzalandı.", f"Belge {gun} {ay_b} {yil} günü imzalandı."
    ekle("tarih", u_tarih_7)

    # --- Büyük sayılar (en az 7 şablon: train/val/test garantili) ---
    def u_buyuk_1(r):
        n = r.choice((10, 15, 20, 30, 32, 40, 50, 70, 80, 90, 100, 150, 400, 500))
        olcek = r.choice(("milyon", "milyar"))
        return f"Proje için {S.sayi_oku(n)} {olcek} lira kaynak ayrıldı.", f"Proje için {S.yaz_sayi(n)} {olcek} TL kaynak ayrıldı."
    ekle("buyuk", u_buyuk_1)

    def u_buyuk_2(r):
        n = r.choice((12, 15, 20, 30, 40, 50, 70, 80, 90, 100, 150))
        return f"Yeni filmi {S.sayi_oku(n)} milyon kişi izledi.", f"Yeni filmi {S.yaz_sayi(n)} milyon kişi izledi."
    ekle("buyuk", u_buyuk_2)

    def u_buyuk_3(r):
        n = r.choice((1, 2, 10, 15, 20, 30, 40, 50, 70))
        olcek = r.choice(("milyon", "milyar"))
        return f"Ek bütçe {S.sayi_oku(n)} buçuk {olcek} lira oldu.", f"Ek bütçe {S.yaz_sayi(n)},5 {olcek} TL oldu."
    ekle("buyuk", u_buyuk_3)

    def u_buyuk_4(r):
        n = r.choice((10, 15, 20, 30, 40, 50, 70, 80, 90, 100, 150))
        return f"Şirket yıllık {S.sayi_oku(n)} milyon lira ciro açıkladı.", f"Şirket yıllık {S.yaz_sayi(n)} milyon TL ciro açıkladı."
    ekle("buyuk", u_buyuk_4)

    def u_buyuk_5(r):
        n = r.choice((1, 2, 3, 10, 15, 20, 30, 40, 50))
        return f"Toplam ihracat {S.sayi_oku(n)} milyar doları geçti.", f"Toplam ihracat {S.yaz_sayi(n)} milyar doları geçti."
    ekle("buyuk", u_buyuk_5)

    def u_buyuk_6(r):
        n = r.choice((10, 20, 30, 40, 50, 70, 80, 100, 150, 400, 500))
        return f"Platformun kullanıcı sayısı {S.sayi_oku(n)} milyona ulaştı.", f"Platformun kullanıcı sayısı {S.yaz_sayi(n)} milyona ulaştı."
    ekle("buyuk", u_buyuk_6)

    def u_buyuk_7(r):
        n = r.choice((2, 10, 15, 20, 30, 40, 50, 70, 80, 100))
        return f"Araştırma bütçesi {S.sayi_oku(n)} milyon avro olarak onaylandı.", f"Araştırma bütçesi {S.yaz_sayi(n)} milyon avro olarak onaylandı."
    ekle("buyuk", u_buyuk_7)

    # --- Ondalık (en az 7 şablon: train/val/test garantili) ---
    def u_bucuk_olcu(r):
        n = r.choice((1, 10, 12, 15, 20, 30, 40, 50, 70, 100))
        yaz_b, soz_b = r.choice((("kg", "kilogram"), ("L", "litre"), ("km", "kilometre"), ("m", "metre")))
        return f"Test için {S.sayi_oku(n)} buçuk {soz_b} ayrıldı", f"Test için {S.yaz_sayi(n)},5 {yaz_b} ayrıldı"
    ekle("ondalik", u_bucuk_olcu)

    def u_virgul_olcu(r):
        n = r.choice((10, 15, 20, 30, 32, 40, 50, 70, 72, 80, 90, 100))
        on = r.choice((2, 4, 5, 6, 8))
        return f"Ölçüm sonucu {S.sayi_oku(n)} virgül {S.sayi_oku(on)} kilometre geldi.", f"Ölçüm sonucu {S.yaz_sayi(n)},{on} km geldi."
    ekle("ondalik", u_virgul_olcu)

    def u_ondalik_1(r):
        n = r.choice((10, 12, 15, 20, 30, 32, 40, 50, 70, 72, 80, 90, 100))
        on = r.choice((1, 2, 3, 4, 5, 6, 7, 8, 9))
        return f"Değerlendirme notu {S.sayi_oku(n)} virgül {S.sayi_oku(on)} olarak hesaplandı.", f"Değerlendirme notu {S.yaz_sayi(n)},{on} olarak hesaplandı."
    ekle("ondalik", u_ondalik_1)

    def u_ondalik_2(r):
        n = r.choice((1, 2, 10, 15, 20, 30, 40))
        return f"Teslimat {S.sayi_oku(n)} buçuk ay içinde yapılacak.", f"Teslimat {S.yaz_sayi(n)},5 ay içinde yapılacak."
    ekle("ondalik", u_ondalik_2)

    def u_ondalik_3(r):
        n = r.choice((1, 10, 15, 20, 30, 40, 50, 70))
        on = r.choice((2, 5, 6, 8))
        return f"Yakıt tüketimi {S.sayi_oku(n)} virgül {S.sayi_oku(on)} litre çıktı.", f"Yakıt tüketimi {S.yaz_sayi(n)},{on} L çıktı."
    ekle("ondalik", u_ondalik_3)

    def u_ondalik_4(r):
        n = r.choice((1, 10, 15, 20, 30, 40, 50))
        return f"Kurulum yaklaşık {S.sayi_oku(n)} buçuk saat sürdü.", f"Kurulum yaklaşık {S.yaz_sayi(n)},5 saat sürdü."
    ekle("ondalik", u_ondalik_4)

    def u_ondalik_5(r):
        n = r.choice((10, 15, 20, 30, 40, 50, 70, 80, 90))
        on = r.choice((1, 3, 5, 7, 9))
        return f"Sınav ortalaması {S.sayi_oku(n)} virgül {S.sayi_oku(on)} puan oldu.", f"Sınav ortalaması {S.yaz_sayi(n)},{on} puan oldu."
    ekle("ondalik", u_ondalik_5)

    # --- Sıra + ad (en az 7 şablon: train/val/test garantili) ---
    def u_sira_1(r):
        n = r.choice((1, 2, 3, 10, 12, 15, 20, 30, 40, 50, 70))
        ad = r.choice(("kat", "madde", "sınıf", "sıra", "durak", "daire", "bölüm"))
        return f"Kayıt masası {S.sira_oku(n)} {ad} girişinde bulunuyor.", f"Kayıt masası {n}. {ad} girişinde bulunuyor."
    ekle("sira", u_sira_1)

    def u_sira_2(r):
        n = r.choice((1, 2, 10, 12, 15, 20, 30, 40, 50, 70))
        ad = r.choice(("madde", "kat", "durak", "bölüm", "şube"))
        return f"Gündemdeki {S.sira_oku(n)} {ad} onaylandı.", f"Gündemdeki {n}. {ad} onaylandı."
    ekle("sira", u_sira_2)

    def u_sira_3(r):
        n = r.choice((1, 2, 3, 10, 12, 15, 20, 30, 40, 50))
        return f"Asansör {S.sira_oku(n)} kat düğmesinde durdu.", f"Asansör {n}. kat düğmesinde durdu."
    ekle("sira", u_sira_3)

    def u_sira_4(r):
        n = r.choice((1, 2, 10, 15, 20, 30, 40, 50, 70))
        return f"Yönetmeliğin {S.sira_oku(n)} maddesi değişti.", f"Yönetmeliğin {n}. maddesi değişti."
    ekle("sira", u_sira_4)

    def u_sira_5(r):
        n = r.choice((1, 2, 3, 10, 12, 15, 20, 30, 40))
        return f"Otobüs {S.sira_oku(n)} durakta inecekleri bekliyor.", f"Otobüs {n}. durakta inecekleri bekliyor."
    ekle("sira", u_sira_5)

    def u_sira_6(r):
        n = r.choice((1, 2, 3, 10, 12, 15, 20, 30, 40, 50))
        return f"Ödül töreni {S.sira_oku(n)} bölümde tamamlandı.", f"Ödül töreni {n}. bölümde tamamlandı."
    ekle("sira", u_sira_6)

    def u_sira_7(r):
        n = r.choice((1, 2, 10, 15, 20, 30, 40, 50))
        return f"Başvuru sahibi {S.sira_oku(n)} sırada çağrıldı.", f"Başvuru sahibi {n}. sırada çağrıldı."
    ekle("sira", u_sira_7)

    return lst


# ---------------------------------------------------------------------------
# G3: Zor fiil `yedi`, emir/istek `bin`, ad `altı`, ad/fiil `yüz` negatifleri
# ---------------------------------------------------------------------------

YIYECEK_BELIRTME = (
    "elmayı", "armudu", "muzu", "çorbayı", "simidi", "ekmeği", "makarnayı",
    "pilavı", "mantıyı", "karpuzu", "köfteyi", "pideyi", "börekleri", "yemeğini",
    "kahvaltısını", "tatlıyı", "balığı", "tostu", "salatayı", "kurabiyeyi",
    "dondurmayı", "portakalı", "biberi", "zeytini", "peyniri", "poğaçayı",
    "keki", "pastayı", "menemeni", "lahmacunu", "kavunu", "çileği", "üzümü",
    "dolmayı", "sarmayı", "baklavayı", "gözlemeyi", "kavurmayı", "sucuğu", "yumurtayı",
    "yoğurdu", "fındığı", "bademi", "cevizi", "şeftaliyi", "kayısıyı", "kirazı",
    "muzları", "eriklerin hepsini", "tabaktaki her şeyi", "tenceredeki aşureyi",
)
YIYECEK_YALIN = (
    "elma", "çorba", "simit", "ekmek", "makarna", "pilav", "börek", "pide",
    "köfte", "balık", "tost", "salata", "tatlı", "karpuz", "peynir", "zeytin",
    "poğaça", "kek", "pasta", "lahmacun", "mantı", "sarma", "dondurma", "çilek",
    "baklava", "gözleme", "kebap", "kuru fasulye", "mercimek çorbası", "tarhana çorbası",
)
KEDI_YIYECEK = ("peynir", "balık", "et", "köfte", "börek", "tavuk", "ekmek")
MECAZI_YEDI = (
    "gol", "ceza", "fırça", "dayak", "rüzgar", "soğuğu", "hakkını", "kafasını",
    "ban", "kart", "fark", "azar", "tokat", "sopa", "şamar", "darbe", "kazık",
    "kırmızı kart", "sarı kart", "sıcak", "güneş", "toz", "duman", "yağmur",
    "ayaz", "mirasını", "parasını", "ömrünü", "başını", "kafayı", "ihtar",
    "haciz", "uyarı", "engel", "blok", "ret", "faul", "şok", "telif", "kötü yorum",
    "tekmeyi", "kurşun", "başının etini", "laf", "sitem", "tribi", "kafamı",
)
BIN_ARAC_YON = (
    "motora", "taksiye", "arabaya", "asansöre", "otobüse", "trene", "dolmuşa",
    "bisiklete", "ata", "gemiye", "uçağa", "metroya", "tramvaya", "kayığa",
    "tekneye", "kamyona", "minibüse", "teleferiğe", "feribota", "servise",
    "vapurun güvertesine", "arka koltuğa", "ön koltuğa", "yanımdaki motora",
    "ilk otobüse", "son trene", "boş taksiye", "hızlı trene", "gece otobüsüne",
)
BIN_SEHIR_ICI = (
    "otobüse", "dolmuşa", "tramvaya", "metroya", "taksiye", "minibüse",
    "servise", "boş taksiye", "ilk otobüse", "motora",
)
ALT_ESYA_MEKAN = (
    "masanın", "köprünün", "çatının", "kapının", "yatağın", "dolabın", "halının",
    "koltuğun", "ağacın", "balkonun", "pencerenin", "duvarın", "arabanın",
    "binanın", "merdivenin", "bahçenin", "kapağın", "tencerenin", "fırının",
    "ocağın", "sıranın", "rafın", "tentenin", "şemsiyenin", "tezgâhın",
    "sandalyenin", "divanın", "sehpanın", "çerçevenin", "yastığın",
)
ALT_VUCUT = (
    "gözünün", "ayağının", "burnunun", "çenesinin", "kolunun", "dilinin",
    "elinin", "kulağının", "ayaklarının", "tırnağının", "dudağının", "kaşının",
)
ALT_KEDI_ANAHTAR = (
    "masanın", "yatağın", "dolabın", "halının", "koltuğun", "arabanın",
    "kapının", "sıranın", "tezgâhın", "sandalyenin", "divanın", "sehpanın", "yastığın",
)
ALT_YUZEY_BOYA = (
    "masanın", "kapının", "dolabın", "balkonun", "pencerenin", "duvarın",
    "merdivenin", "sıranın", "rafın", "tezgâhın", "sandalyenin", "sehpanın",
    "çatının", "tavanın", "kapağın",
)
ALT_SUPUR = (
    "masanın", "yatağın", "dolabın", "halının", "koltuğun", "balkonun",
    "merdivenin", "bahçenin", "sıranın", "tezgâhın", "sandalyenin", "divanın", "sehpanın",
)
ALT_BARINAK = (
    "köprünün", "çatının", "ağacın", "balkonun", "tentenin", "şemsiyenin", "saçağın", "durağın",
)
ALT_SU_SIZMA = (
    "kapının", "pencerenin", "duvarın", "çatının", "balkonun", "tencerenin",
    "kapağın", "tezgâhın", "arabanın", "binanın", "tentenin",
)
ALT_TAM_AD = ALT_ESYA_MEKAN + ALT_VUCUT
YUZ_YER = (
    "havuzda", "denizde", "gölde", "koyda", "serin suda", "sığ suda",
    "açık denizde", "dere kenarında", "kıyıya kadar", "sırtüstü", "dalgalarda",
    "iskeleden suya", "sahilde", "sakin koyda", "temiz suda", "soğuk suda",
)
YUZ_SURAT_KISA = (
    "yüzü güldü", "yüzüne baktı", "yüzü kızardı", "yüzünü yıkadı", "yüzü soldu",
    "yüzü asıldı", "yüzü parladı", "yüzünü sildi", "yüzünü döndü", "yüzü düştü",
    "yüzün çok yorgun", "yüzünü buruşturdu", "yüzüme gülümsedi", "yüzünden belli",
    "yüzüne söyle", "yüzüme bak", "yüzüne karşı", "yüzünde leke var",
    "yüzüne su çarptı", "yüzümde tebessüm var", "yüzü neşe doldu", "yüzün gülsün",
    "yüzümü güldürdü", "yüzümüzü kara çıkarmadı", "yüzünü sakladı", "yüzüne dokundu",
    "yüzünde çizikler vardı", "yüzünü güneş yaktı", "yüzü terden parlıyordu",
    "yüzü bembeyaz oldu", "yüzünü ekşitme", "yüzüne bakamadım", "yüzünü yıka gel",
)


def _g3_sablonlari_olustur() -> list[callable]:
    fns: list[callable] = []

    # --- Somut yiyecek `yedi` ---
    fns.append(lambda r: f"{r.choice(YIYECEK_BELIRTME)} yedi")
    fns.append(lambda r: f"{r.choice(YIYECEK_BELIRTME)} yedi sonra uyudu")
    fns.append(lambda r: f"{r.choice(YIYECEK_BELIRTME)} yedi ve çıktı")
    fns.append(lambda r: f"{r.choice(YIYECEK_BELIRTME)} çabucak yedi")
    fns.append(lambda r: f"{r.choice(OZNELER)} {r.choice(YIYECEK_BELIRTME)} yedi")
    fns.append(lambda r: f"{r.choice(OZNELER)} {r.choice(YIYECEK_BELIRTME)} yedi sonra çay istedi.")
    fns.append(lambda r: f"{r.choice(OZNELER)} {r.choice(YEMEK_ZAMAN)} {r.choice(YIYECEK_BELIRTME)} yedi.")
    fns.append(lambda r: f"Çocuk {r.choice(YIYECEK_BELIRTME)} iştahla yedi.")
    fns.append(lambda r: f"Küçük kedi önündeki {r.choice(KEDI_YIYECEK)} parçasını yedi.")
    fns.append(lambda r: f"Mutfakta {r.choice(YIYECEK_BELIRTME)} sessizce yedi ve bulaşığı yıkadı.")
    fns.append(lambda r: f"Aceleyle {r.choice(YIYECEK_BELIRTME)} yedi, çantasını kapıp dışarı fırladı.")
    fns.append(lambda r: f"Akşam yemekte ne vardı, {r.choice(YIYECEK_BELIRTME)} yedi mi?")
    fns.append(lambda r: f"Bütün tabak bitti, {r.choice(YIYECEK_BELIRTME)} son lokmasına kadar yedi.")
    fns.append(lambda r: f"Sıcak {r.choice(YIYECEK_YALIN)} yedi diye midesi rahatladı.")
    fns.append(lambda r: f"Doymadı, üstüne bir de {r.choice(YIYECEK_YALIN)} yedi.")
    fns.append(lambda r: f"Kahvaltıda {r.choice(YIYECEK_YALIN)} yedi ve hemen yola koyuldu.")
    fns.append(lambda r: f"Öğle arasında {r.choice(YIYECEK_YALIN)} yedi.")
    fns.append(lambda r: f"Spordan dönünce {r.choice(YIYECEK_BELIRTME)} yedi.")
    fns.append(lambda r: f"Kardeşim az önce {r.choice(YIYECEK_BELIRTME)} yedi.")
    fns.append(lambda r: f"Buzdolabında kalan {r.choice(YIYECEK_BELIRTME)} kim yedi?")
    fns.append(lambda r: f"Masaya oturur oturmaz {r.choice(YIYECEK_BELIRTME)} yedi.")
    fns.append(lambda r: f"İlaçtan önce {r.choice(YIYECEK_YALIN)} yedi.")
    fns.append(lambda r: f"Misafirimiz ikram edilen {r.choice(YIYECEK_BELIRTME)} çok beğenip yedi.")
    fns.append(lambda r: f"Karnı çok acıkmıştı, {r.choice(YIYECEK_BELIRTME)} tek lokmada yedi.")
    fns.append(lambda r: f"Tezgâhtan aldığı {r.choice(YIYECEK_BELIRTME)} yürürken yedi.")
    fns.append(lambda r: f"Okuldan gelir gelmez {r.choice(YIYECEK_BELIRTME)} yedi.")
    fns.append(lambda r: f"Doktor hafif şeyler önerince {r.choice(YIYECEK_YALIN)} yedi.")
    fns.append(lambda r: f"Tabağındaki {r.choice(YIYECEK_BELIRTME)} zorla da olsa yedi.")

    # --- Mecazi `yedi` ---
    fns.append(lambda r: f"{r.choice(MECAZI_YEDI)} yedi")
    fns.append(lambda r: f"dün {r.choice(MECAZI_YEDI)} yedi")
    fns.append(lambda r: f"{r.choice(OZNELER)} {r.choice(MECAZI_YEDI)} yedi")
    fns.append(lambda r: f"Takım son dakikada {r.choice(('gol', 'fark', 'faul', 'sarı kart', 'kırmızı kart', 'şok'))} yedi.")
    fns.append(lambda r: f"Kaleci köşeden sert bir {r.choice(('gol', 'şut', 'darbe', 'fark'))} yedi.")
    fns.append(lambda r: f"Sürücü hatalı parktan {r.choice(('ceza', 'ihtar', 'uyarı', 'engel'))} yedi.")
    fns.append(lambda r: f"Oyuncu itiraz edince hakemden {r.choice(('kart', 'sarı kart', 'kırmızı kart', 'uyarı', 'ceza'))} yedi.")
    fns.append(lambda r: f"Stajyer geç kaldığı için müdürden {r.choice(('fırça', 'azar', 'uyarı', 'ihtar', 'sitem'))} yedi.")
    fns.append(lambda r: f"Hesabı kural ihlalinden dolayı {r.choice(('ban', 'engel', 'blok', 'telif', 'uyarı', 'ceza'))} yedi.")
    fns.append(lambda r: f"Bütün gün balkonda {r.choice(('rüzgar', 'soğuğu', 'güneş', 'ayaz', 'yağmur', 'toz'))} yedi.")
    fns.append(lambda r: f"Çocuk dışarıda {r.choice(('soğuğu', 'rüzgar', 'ayaz', 'yağmur', 'güneş'))} yedi ve hastalandı.")
    fns.append(lambda r: f"Onca emekten sonra {r.choice(('kazık', 'darbe', 'sitem', 'ret', 'kötü yorum'))} yedi.")
    fns.append(lambda r: f"Adam bütün {r.choice(('mirasını', 'parasını', 'ömrünü', 'hakkını'))} boş yere yedi.")
    fns.append(lambda r: f"O sesler hepimizin {r.choice(('kafasını', 'başının etini', 'ömrünü', 'başını'))} yedi.")
    fns.append(lambda r: f"{r.choice(OZNELER)} {r.choice(YEMEK_ZAMAN)} fena {r.choice(('fırça', 'ceza', 'gol', 'ban', 'azar', 'rüzgar', 'kazık', 'uyarı', 'telif', 'şok'))} yedi.")
    fns.append(lambda r: f"Boksör son rauntta ağır {r.choice(('darbe', 'tokat', 'dayak', 'sopa', 'şamar'))} yedi.")
    fns.append(lambda r: f"Şirket vergi denetiminden {r.choice(('ceza', 'ihtar', 'haciz', 'uyarı', 'ret'))} yedi.")
    fns.append(lambda r: f"Video müzik yüzünden hemen {r.choice(('telif', 'engel', 'uyarı', 'blok', 'ban'))} yedi.")
    fns.append(lambda r: f"Kısa yoldan yürürken çok {r.choice(('toz', 'duman', 'rüzgar', 'yağmur', 'soğuğu'))} yedi.")
    fns.append(lambda r: f"Yaptığı hata yüzünden sağlam {r.choice(('fırça', 'azar', 'ceza', 'uyarı', 'laf'))} yedi.")
    fns.append(lambda r: f"Genç adam sınav stresinden resmen {r.choice(('kafayı', 'ömrünü', 'başını', 'kafasını'))} yedi.")
    fns.append(lambda r: f"Misafir ekip maç boyunca büyük {r.choice(('fark', 'gol', 'şok', 'kart', 'faul'))} yedi.")
    fns.append(lambda r: f"{r.choice(OZNELER)} haksız yere {r.choice(('ceza', 'uyarı', 'fırça', 'azar', 'ban', 'ret', 'engel'))} yedi mi?")
    fns.append(lambda r: f"Biri yine onun {r.choice(('hakkını', 'parasını', 'mirasını', 'emeğini'))} yedi galiba.")
    fns.append(lambda r: f"Maçta kim {r.choice(('kırmızı kart', 'sarı kart', 'gol', 'ceza', 'faul'))} yedi?")
    fns.append(lambda r: f"Sokakta oynarken {r.choice(('yağmur', 'rüzgar', 'toz', 'soğuğu', 'güneş'))} yedi.")

    # --- Kısa ve orta `bin` emir / istek / çekim ---
    fns.append(lambda r: f"{r.choice(BIN_ARAC_YON)} bin")
    fns.append(lambda r: f"{r.choice(BIN_ARAC_YON)} bin hemen")
    fns.append(lambda r: f"{r.choice(BIN_ARAC_YON)} bin gel")
    fns.append(lambda r: f"{r.choice(BIN_ARAC_YON)} bin arkama")
    fns.append(lambda r: f"vapur kalkıyor bin")
    fns.append(lambda r: f"{r.choice(('otobüs', 'tren', 'vapur', 'metro', 'tramvay', 'dolmuş', 'feribot', 'asansör', 'servis'))} geliyor bin")
    fns.append(lambda r: f"Acele et, {r.choice(BIN_ARAC_YON)} bin!")
    fns.append(lambda r: f"Yağmur başladı, hemen {r.choice(BIN_ARAC_YON)} bin.")
    fns.append(lambda r: f"İstersen önden {r.choice(BIN_ARAC_YON)} bin, ben arkadan gelirim.")
    fns.append(lambda r: f"Geç kalma, duraktan {r.choice(BIN_ARAC_YON)} bin ve beni ara.")
    fns.append(lambda r: f"Çocuklara sırayla \"{r.choice(BIN_ARAC_YON)} bin\" dedim.")
    fns.append(lambda r: f"{r.choice(OZNELER)} bana \"{r.choice(BIN_ARAC_YON)} bin\" dedi.")
    fns.append(lambda r: f"Biletini okut, sonra {r.choice(('otobüse', 'metroya', 'tramvaya', 'trene', 'feribota', 'vapurun güvertesine'))} bin.")
    fns.append(lambda r: f"Çok yoruldum, {r.choice(BIN_SEHIR_ICI)} bin de eve gidelim.")
    fns.append(lambda r: f"Kapı açılınca vakit kaybetmeden {r.choice(BIN_SEHIR_ICI)} bin.")
    fns.append(lambda r: f"İlk duraktan {r.choice(('otobüse', 'dolmuşa', 'metroya', 'tramvaya', 'minibüse', 'servise'))} bin, sonunda in.")
    fns.append(lambda r: f"Kaskını takmadan {r.choice(('motora', 'bisiklete'))} bin sakın ha.")
    fns.append(lambda r: f"Merdiven çıkma, {r.choice(('asansöre', 'teleferiğe'))} bin.")
    fns.append(lambda r: f"{r.choice(OZNELER)} {r.choice(ULASIM_ZAMAN)} {r.choice(BIN_ARAC_YON)} bindi.")
    fns.append(lambda r: f"{r.choice(OZNELER)} birazdan {r.choice(BIN_ARAC_YON)} binecek.")
    fns.append(lambda r: f"Tam o sırada {r.choice(OZNELER)} {r.choice(BIN_ARAC_YON)} biniyordu.")
    fns.append(lambda r: f"Lütfen emniyet kemerini takıp {r.choice(('taksiye', 'arabaya', 'otobüse', 'minibüse', 'servise', 'arka koltuğa', 'ön koltuğa'))} binin.")
    fns.append(lambda r: f"Haydi vakit kaybetmeden {r.choice(BIN_ARAC_YON)} binelim.")
    fns.append(lambda r: f"{r.choice(BIN_SEHIR_ICI)} binip bana konum at.")
    fns.append(lambda r: f"Şimdi {r.choice(BIN_SEHIR_ICI)} bin, yolda konuşuruz.")
    fns.append(lambda r: f"Rüzgar sert, {r.choice(('otobüse', 'dolmuşa', 'tramvaya', 'metroya', 'taksiye', 'minibüse', 'arabaya', 'servise'))} bin üşüme.")
    fns.append(lambda r: f"Bu sıcakta yürüme, {r.choice(BIN_SEHIR_ICI)} bin.")
    fns.append(lambda r: f"Trafik açıldı, hemen {r.choice(('otobüse', 'dolmuşa', 'taksiye', 'arabaya', 'minibüse', 'servise', 'motora'))} bin.")

    # --- Kısa ve orta `altı` (alt + iyelik / konum) ---
    fns.append(lambda r: f"{r.choice(ALT_TAM_AD)} altı")
    fns.append(lambda r: f"{r.choice(ALT_ESYA_MEKAN)} altı temiz mi")
    fns.append(lambda r: f"{r.choice(ALT_SUPUR)} altı çok tozlanmış.")
    fns.append(lambda r: f"{r.choice(ALT_ESYA_MEKAN)} altı nemli kalmış.")
    fns.append(lambda r: f"{r.choice(ALT_ESYA_MEKAN)} altı ıslanmış.")
    fns.append(lambda r: f"{r.choice(ALT_KEDI_ANAHTAR)} altı boş mu?")
    fns.append(lambda r: f"{r.choice(ALT_SU_SIZMA)} altından su sızıyor.")
    fns.append(lambda r: f"{r.choice(ALT_KEDI_ANAHTAR)} altından kedi çıktı.")
    fns.append(lambda r: f"{r.choice(ALT_KEDI_ANAHTAR)} altından anahtar buldum.")
    fns.append(lambda r: f"{r.choice(ALT_KEDI_ANAHTAR)} altında saklanıyordu.")
    fns.append(lambda r: f"{r.choice(ALT_KEDI_ANAHTAR)} altına koymuş olmalıyım.")
    fns.append(lambda r: f"Kayıp kalemi {r.choice(ALT_KEDI_ANAHTAR)} altında bulduk.")
    fns.append(lambda r: f"Gözlüğüm {r.choice(ALT_KEDI_ANAHTAR)} altına kaymış.")
    fns.append(lambda r: f"{r.choice(OZNELER)} {r.choice(ALT_SUPUR)} altını süpürdü.")
    fns.append(lambda r: f"Kutu {r.choice(('masanın', 'dolabın', 'pencerenin', 'tezgâhın', 'duvarın', 'sıranın', 'rafın'))} altındaki rafta duruyor.")
    fns.append(lambda r: f"Çizikler {r.choice(ALT_YUZEY_BOYA)} altında kalmış.")
    fns.append(lambda r: f"Yağmurdan {r.choice(ALT_BARINAK)} altına sığındık.")
    fns.append(lambda r: f"Uykusuzluktan {r.choice(('çocuğun', 'herkesin', 'görevlinin', 'sürücünün', 'hastanın', 'yolcunun'))} gözünün altı morarmış.")
    fns.append(lambda r: f"Kedi sessizce {r.choice(ALT_KEDI_ANAHTAR)} altından geçti.")
    fns.append(lambda r: f"Boyacı {r.choice(ALT_YUZEY_BOYA)} altını da boyadı.")

    # --- Kısa ve orta `yüz` (surat / yüzmek fiili) ---
    fns.append(lambda r: f"{r.choice(YUZ_SURAT_KISA)}")
    fns.append(lambda r: f"{r.choice(YUZ_YER)} yüz")
    fns.append(lambda r: f"{r.choice(YUZ_YER)} yüz biraz")
    fns.append(lambda r: f"Sabahları {r.choice(YUZ_YER)} yüz iyi gelir.")
    fns.append(lambda r: f"Hava sıcak, çık da {r.choice(YUZ_YER)} yüz.")
    fns.append(lambda r: f"Yorulmadan {r.choice(YUZ_YER)} yüz sonra dinlen.")
    fns.append(lambda r: f"{r.choice(OZNELER)} {r.choice(YUZ_YER)} yüzmeye gitti.")
    fns.append(lambda r: f"{r.choice(OZNELER)} {r.choice(('bugün', 'dün', 'tatilde', 'sabahleyin', 'yazın'))} {r.choice(YUZ_YER)} yüzdü.")
    fns.append(lambda r: f"{r.choice(OZNELER)} {r.choice(('yüzünü yıkadı', 'yüzünü sildi', 'yüzüne su çarptı', 'yüzünü döndü', 'yüzünü astı'))}.")
    fns.append(lambda r: f"Haberi alınca {r.choice(('çocuğun', 'herkesin', 'misafirin', 'hastanın', 'ekibin', 'yolcuların'))} {r.choice(('yüzü güldü', 'yüzü kızardı', 'yüzü asıldı', 'yüzü soldu', 'yüzü parladı'))}.")
    fns.append(lambda r: f"Bana dönüp {r.choice(('yüzüme baktı', 'yüzüme gülümsedi', 'yüzünü döndü', 'yüzünü astı', 'yüzüne bakmadı'))}.")
    fns.append(lambda r: f"Çocuk soğukta oynayınca {r.choice(('yüzü kızardı', 'yüzü soldu', 'yüzü buz kesti'))}.")
    fns.append(lambda r: f"Sabah kalkınca önce soğuk suyla {r.choice(('yüzünü yıka', 'yüzünü sil', 'yüzüne su çarp'))}.")
    fns.append(lambda r: f"Tatilde her gün {r.choice(YUZ_YER)} yüzüyor.")
    fns.append(lambda r: f"Bütün yorgunluğu {r.choice(('yüzünden belli', 'yüzünden okunuyor'))}.")
    fns.append(lambda r: f"Aynaya baktı, {r.choice(('yüzü güldü', 'yüzünü sildi', 'yüzü bembeyaz olmuştu'))}.")
    fns.append(lambda r: f"Doktor her hafta {r.choice(YUZ_YER)} yüzmesini önerdi.")
    fns.append(lambda r: f"Suyun tadını çıkar, biraz da {r.choice(YUZ_YER)} yüz.")
    fns.append(lambda r: f"Kısa sürede {r.choice(('yüzme öğrendi', 'yüzü güldü', 'yüzünü topladı'))}.")
    fns.append(lambda r: f"Gerçekleri hepimizin {r.choice(('yüzüne söyle', 'yüzüne karşı söyle', 'yüzüne vurma'))}.")

    return fns


# ---------------------------------------------------------------------------
# Biçimleme (%55 düz küçük harf ASR / %45 büyük harf + noktalı)
# TDK kısaltmaları (TL, L, mL, °C...) ve sıra sayısı noktası (70. kat) korunur!
# ---------------------------------------------------------------------------

def _hedef_duzlestir(metin: str) -> str:
    """Hedefi küçük harf noktalamasız ASR biçimine indirger ama TDK kısaltmalarını ve sıra noktasını korur."""
    # Önce sıra noktalarını geçici işaretle (örn. `70. kat` -> `70§SRA§ kat`)
    s = re.sub(r"(?<=\d)\.(?=\s+[A-Za-zÇĞİÖŞÜçğıöşü])", "§SRA§", metin)
    # TDK büyük harf içeren kısaltmalarını koru (kelime sınırında veya ek kesmesinden önce)
    korunan: dict[str, str] = {}
    for i, k in enumerate(_TDK_KISALTMALAR):
        if k == "°C":
            desen = re.compile(r"°C")
        else:
            desen = re.compile(rf"(?<![A-Za-zÇĞİÖŞÜçğıöşü]){re.escape(k)}(?![A-Za-zÇĞİÖŞÜçğıöşü])")
        tok = f"§TDK{i}§"
        if desen.search(s):
            korunan[tok] = k
            s = desen.sub(tok, s)
    # Ay adlarını da (belirli tarih: `14 Ocak'ta`, `15 Mayıs 2026`) koru!
    ay_tok_say = 0
    for ay_b, _, _, _ in AY_TARIH_EKLER:
        desen_ay = re.compile(rf"(?<=\d\s){re.escape(ay_b)}(?='|\s|$|[.,!?])")
        if desen_ay.search(s):
            tok = f"§AY{ay_tok_say}§"
            ay_tok_say += 1
            korunan[tok] = ay_b
            s = desen_ay.sub(tok, s)
    s = duzlestir_bicim(s)
    # `duzlestir_bicim` lower_tr uyguladığı için yer tutucular da küçülür!
    for tok, deger in korunan.items():
        s = s.replace(lower_tr(tok), deger)
    s = s.replace(lower_tr("§SRA§"), ".")
    return re.sub(r"\s+", " ", s).strip()


def _bicimle(girdi: str, hedef: str, rng: random.Random, negatif: bool) -> tuple[str, str]:
    g = re.sub(r"\s+", " ", girdi).strip()
    h = re.sub(r"\s+", " ", hedef).strip()
    if rng.random() < 0.55:
        g = duzlestir_bicim(g)
        h = g if negatif else _hedef_duzlestir(h)
    else:
        g = bas_harf(g)
        if g and g[-1] not in ".!?\"":
            g += "."
        if negatif:
            h = g
        else:
            h = bas_harf(h)
            if h and h[-1] not in ".!?\"":
                h += "."
    return g, h


# ---------------------------------------------------------------------------
# Ana üretim hattı
# ---------------------------------------------------------------------------

def _havuz_bol(ogeler: list, rng: random.Random, test_orani: float = 0.17, val_orani: float = 0.10) -> dict[str, list]:
    kopya = list(ogeler)
    rng.shuffle(kopya)
    n = len(kopya)
    n_test = max(2, int(round(n * test_orani)))
    n_val = max(1, int(round(n * val_orani)))
    if n_test + n_val >= n:
        n_test = max(1, n // 5)
        n_val = max(1, n // 8)
    return {
        "test": kopya[:n_test],
        "validation": kopya[n_test : n_test + n_val],
        "train": kopya[n_test + n_val :],
    }


def _g2_kategorili_bol(sablonlar: list[tuple[str, str, callable]], rng: random.Random) -> dict[str, list]:
    """Her G2 kategorisinden train/val/test'e ayrık şablon dağıtır (hiçbir kategori boş kalmaz)."""
    gruplar: dict[str, list] = defaultdict(list)
    for item in sablonlar:
        gruplar[item[1]].append(item)
    sonuc: dict[str, list] = {b: [] for b in BOLUMLER}
    for kat in sorted(gruplar):
        bol = _havuz_bol(gruplar[kat], rng, test_orani=0.17, val_orani=0.11)
        for b in BOLUMLER:
            sonuc[b].extend(bol[b])
    for b in BOLUMLER:
        rng.shuffle(sonuc[b])
    return sonuc


def _doldur_g1(
    hedef_sayi: int,
    havuz: list[dict],
    rng: random.Random,
    haric_md5: set[str],
    haric_4gram: set[str],
    haric_ata3: set[str],
    seen_girdi: set[str],
    ret_sayac: Counter,
) -> list[dict]:
    satirlar: list[dict] = []
    if not havuz or hedef_sayi <= 0:
        return satirlar
    deneme = 0
    max_deneme = hedef_sayi * 40
    idx = 0
    sira = list(havuz)
    rng.shuffle(sira)
    while len(satirlar) < hedef_sayi and deneme < max_deneme:
        deneme += 1
        kayit = sira[idx % len(sira)]
        idx += 1
        if idx % len(sira) == 0:
            rng.shuffle(sira)
        cumle = _g1_cumle_uret(kayit, rng)
        g, h = _bicimle(cumle, cumle, rng, negatif=True)
        if g in seen_girdi:
            ret_sayac["g1_tekrar"] += 1
            continue
        ok, neden = satir_gecerli_mi(g, h, haric_md5, haric_4gram, haric_ata3, koru_zorunlu=True)
        if not ok:
            ret_sayac[f"g1_{neden}"] += 1
            continue
        seen_girdi.add(g)
        satirlar.append({
            "girdi": g,
            "hedef": h,
            "kategori": "negatif_kalip",
            "sablon": kayit["id"],
        })
    return satirlar


def _doldur_g2(
    hedef_sayi: int,
    havuz: list[tuple[str, str, callable]],
    rng: random.Random,
    haric_md5: set[str],
    haric_4gram: set[str],
    haric_ata3: set[str],
    seen_girdi: set[str],
    seen_hedef_pos: set[str],
    ret_sayac: Counter,
) -> list[dict]:
    satirlar: list[dict] = []
    if not havuz or hedef_sayi <= 0:
        return satirlar
    deneme = 0
    max_deneme = hedef_sayi * 60
    idx = 0
    sira = list(havuz)
    rng.shuffle(sira)
    while len(satirlar) < hedef_sayi and deneme < max_deneme:
        deneme += 1
        sid, kat, fn = sira[idx % len(sira)]
        idx += 1
        if idx % len(sira) == 0:
            rng.shuffle(sira)
        g_ham, h_ham = fn(rng)
        g, h = _bicimle(g_ham, h_ham, rng, negatif=False)
        if g == h:
            ret_sayac["g2_negatif_dustu"] += 1
            continue
        if g in seen_girdi or h in seen_hedef_pos:
            ret_sayac["g2_tekrar"] += 1
            continue
        ok, neden = satir_gecerli_mi(g, h, haric_md5, haric_4gram, haric_ata3, koru_zorunlu=True)
        if not ok:
            ret_sayac[f"g2_{neden}"] += 1
            continue
        seen_girdi.add(g)
        seen_hedef_pos.add(h)
        satirlar.append({
            "girdi": g,
            "hedef": h,
            "kategori": kat,
            "sablon": sid,
        })
    return satirlar


def _doldur_g3(
    hedef_sayi: int,
    havuz: list[tuple[str, callable]],
    rng: random.Random,
    haric_md5: set[str],
    haric_4gram: set[str],
    haric_ata3: set[str],
    seen_girdi: set[str],
    ret_sayac: Counter,
) -> list[dict]:
    satirlar: list[dict] = []
    if not havuz or hedef_sayi <= 0:
        return satirlar
    deneme = 0
    max_deneme = hedef_sayi * 60
    idx = 0
    sira = list(havuz)
    rng.shuffle(sira)
    while len(satirlar) < hedef_sayi and deneme < max_deneme:
        deneme += 1
        sid, fn = sira[idx % len(sira)]
        idx += 1
        if idx % len(sira) == 0:
            rng.shuffle(sira)
        cumle = fn(rng)
        g, h = _bicimle(cumle, cumle, rng, negatif=True)
        if g in seen_girdi:
            ret_sayac["g3_tekrar"] += 1
            continue
        ok, neden = satir_gecerli_mi(g, h, haric_md5, haric_4gram, haric_ata3, koru_zorunlu=True)
        if not ok:
            ret_sayac[f"g3_{neden}"] += 1
            continue
        seen_girdi.add(g)
        satirlar.append({
            "girdi": g,
            "hedef": h,
            "kategori": "negatif_es",
            "sablon": sid,
        })
    return satirlar


def uret(
    seed: int = 4402,
    n_train: int = 22000,
    n_val: int = 800,
    n_test: int = 800,
    haric_md5: set[str] | None = None,
    haric_4gram: set[str] | None = None,
    haric_ata3: set[str] | None = None,
) -> tuple[dict[str, list[dict]], dict]:
    if haric_md5 is None:
        haric_md5 = haric_md5_yukle()
    if haric_4gram is None:
        haric_4gram = haric_4gram_yukle()
    if haric_ata3 is None:
        haric_ata3 = haric_atasozu_3gram_yukle()

    rng = random.Random(seed)
    ret_sayac = Counter()

    # 1. Alt olgu havuzlarını hazırla
    g1_sozler, g1_eleme = _g1_soz_listesi_hazirla(haric_md5, haric_4gram, haric_ata3)
    g2_sablonlar = _g2_sablonlari_olustur()
    g3_ham_fns = _g3_sablonlari_olustur()
    g3_sablonlar = [(f"v4g-g3-{i:04d}", fn) for i, fn in enumerate(g3_ham_fns)]

    # 2. Şablonları ayrık böl (test >= %16, validation >= %9; G2 kategori dengeli)
    g1_havuz = _havuz_bol(g1_sozler, rng, test_orani=0.17, val_orani=0.10)
    g2_havuz = _g2_kategorili_bol(g2_sablonlar, rng)
    g3_havuz = _havuz_bol(g3_sablonlar, rng, test_orani=0.17, val_orani=0.10)

    # 3. Bölüm kotaları (~%54,5 G1 / ~%25,0 G2 / ~%20,5 G3)
    def kotalar(toplam: int) -> tuple[int, int, int]:
        g1 = int(round(toplam * (12000 / 22000)))
        g2 = int(round(toplam * (5500 / 22000)))
        g3 = toplam - g1 - g2
        return g1, g2, g3

    seen_girdi: set[str] = set()
    seen_hedef_pos: set[str] = set()
    bolumler: dict[str, list[dict]] = {}
    alt_dagilim: dict[str, dict[str, int]] = {}

    for bolum, toplam in (("test", n_test), ("validation", n_val), ("train", n_train)):
        k1, k2, k3 = kotalar(toplam)
        r1 = _doldur_g1(k1, g1_havuz[bolum], rng, haric_md5, haric_4gram, haric_ata3, seen_girdi, ret_sayac)
        r2 = _doldur_g2(k2, g2_havuz[bolum], rng, haric_md5, haric_4gram, haric_ata3, seen_girdi, seen_hedef_pos, ret_sayac)
        r3 = _doldur_g3(k3, g3_havuz[bolum], rng, haric_md5, haric_4gram, haric_ata3, seen_girdi, ret_sayac)
        satirlar = r1 + r2 + r3
        rng.shuffle(satirlar)
        bolumler[bolum] = satirlar
        alt_dagilim[bolum] = {"G1": len(r1), "G2": len(r2), "G3": len(r3)}

    rapor = kaynak_raporu(
        "g",
        bolumler,
        haric_md5=haric_md5,
        haric_4gram=haric_4gram,
        haric_atasozu_3gram=haric_ata3,
        min_sablon=250,
        max_sablon_payi=0.015,
        max_ilk_sozcuk_payi=0.06,
    )
    rapor["seed"] = seed
    rapor["alt_dagilim"] = alt_dagilim
    rapor["g1_benzersiz_soz"] = {
        "toplam_temiz": len(g1_sozler),
        "train": len(g1_havuz["train"]),
        "validation": len(g1_havuz["validation"]),
        "test": len(g1_havuz["test"]),
        "eleme": g1_eleme,
    }
    rapor["sablon_ayrim"] = {
        "G1": {b: len(g1_havuz[b]) for b in BOLUMLER},
        "G2": {b: len(g2_havuz[b]) for b in BOLUMLER},
        "G3": {b: len(g3_havuz[b]) for b in BOLUMLER},
    }
    rapor["elenen_satirlar"] = dict(sorted(ret_sayac.items()))
    return bolumler, rapor


def main() -> None:
    ap = argparse.ArgumentParser(description="Megazeka-Sayı v4 Kaynak G üretici")
    ap.add_argument("--seed", type=int, default=4402)
    ap.add_argument("--out", type=Path, default=KOK / "data" / "v4")
    ap.add_argument("--train", type=int, default=22000)
    ap.add_argument("--validation", type=int, default=800)
    ap.add_argument("--test", type=int, default=800)
    args = ap.parse_args()

    bolumler, rapor = uret(
        seed=args.seed,
        n_train=args.train,
        n_val=args.validation,
        n_test=args.test,
    )
    args.out.mkdir(parents=True, exist_ok=True)
    for b in BOLUMLER:
        yaz_jsonl(args.out / f"g-{b}.jsonl", bolumler[b])
    rapor_yolu = args.out / "g-rapor.json"
    rapor_yolu.write_text(json.dumps(rapor, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"Kaynak G üretildi -> {args.out}")
    for b in BOLUMLER:
        print(f"  {b}: {len(bolumler[b])} satır · alt={rapor['alt_dagilim'][b]}")
    print(f"  G1 temiz atasözü/deyim: {rapor['g1_benzersiz_soz']['toplam_temiz']} · eleme={rapor['g1_benzersiz_soz']['eleme']}")
    print(f"  hepsi_gecti: {rapor['hepsi_gecti']}")
    if not rapor["hepsi_gecti"]:
        for k, v in rapor["esikler"].items():
            if not v["gecti"]:
                print(f"  [BAŞARISIZ] {k}: {v}")
        sys.exit(1)


if __name__ == "__main__":
    main()
