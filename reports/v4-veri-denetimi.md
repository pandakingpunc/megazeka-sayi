# Megazeka-Sayı v4 Veri Denetim Raporu (2026-12-21)

## Özet
- **Eğitim (`data/train.jsonl`):** `242.293` satır (negatif payı `%39.38`. en çok `178` bayt)
- **Doğrulama (`data/validation.jsonl`):** `10.054` satır (negatif payı `%45.70`)
- **Yeni Ayrık Test (`data/test-v4.jsonl`):** `3.800` satır (negatif payı `%42.03`)
- **Yeni kör ölçüm kümeleri:** `evaluation/gercek4.jsonl` (169 Common Voice cümlesi, 0 koruma reddi) ve `evaluation/challenge4.jsonl` (160 modern Türkçe/ASR/tuzak cümlesi, 0 koruma reddi).
- **Bağımsız denetim sonucu:** 4 yeni kaynak (107.600 satır) arasında çelişki `0`, 8 ölçüm kümesine karşı MD5/4-gram/atasözü-3gram sızıntısı `0`, `koru()` uyumsuzluğu `0`, bozuk morfoloji `0`, belirsiz telefon `0`, bölüm çakışması `0`.
- **Eski v3e tabanı temizliği:** 19+2 bozuk morfoloji satırı (`saatta`/`ocaka`/`aralıkı`) ve 10 yeni kör küme MD5 çakışması temizlendi.

## Kaynak Bazında Rastgele Örnekler (4 × 40 = 160 satır)

### Kaynak F (`v4_hatalar`, Neon High)

1. `[POZ | kardinal | v4f-f4-042]` `altı liralık dosya yedi liraya çıktı` → `6 TL'lik dosya 7 TL'ye çıktı`
2. `[POZ | karisik | v4f-f3-019]` `Yönetici limondan iki kilogram alıp on beş lira ödedi.` → `Yönetici limondan 2 kg alıp 15 TL ödedi.`
3. `[POZ | yari | v4f-f6-027]` `dün akşam sayı 9982'ye yaklaştı` → `dün akşam sayı 9.982'ye yaklaştı`
4. `[POZ | karisik | v4f-f2-037]` `perşembe ondan üç metre kablo aldım` → `perşembe ondan 3 m kablo aldım`
5. `[POZ | karisik | v4f-f3-026]` `hemşire saltanat dönemiyle ilgili yirmi beş belge inceledi` → `hemşire saltanat dönemiyle ilgili 25 belge inceledi`
6. `[POZ | yari | v4f-f6-028]` `Talep 32400'ü buldu.` → `Talep 32.400'ü buldu.`
7. `[POZ | yari | v4f-f6-028]` `satış 2529'u buldu` → `satış 2.529'u buldu`
8. `[POZ | ondalik | v4f-f4-022]` `Sonuca göre toplam bir buçuk milyon lira açıklandı.` → `Sonuca göre toplam 1,5 milyon TL açıklandı.`
9. `[NEG | negatif_yazili | v4f-f6-036]` `1990'larda o sahil daha yeşildi`
10. `[POZ | aralik | v4f-f1-011]` `Salonda on on beş kutu hazırlanmış.` → `Salonda 10-15 kutu hazırlanmış.`
11. `[NEG | negatif_kalip | v4f-f1-053]` `Mesai bitiminde mağazada yapılan plan bire bir oldu.`
12. `[POZ | skor | v4f-f4-061]` `sabah ev sahibi sahadan dört iki kazandı` → `sabah ev sahibi sahadan 4-2 kazandı`
13. `[POZ | skor | v4f-f4-057]` `hafta başında mücadele yüz iki doksan dokuz sona erdi` → `hafta başında mücadele 102-99 sona erdi`
14. `[POZ | para | v4f-f5-014]` `yakın zamanda indirimle servis ücreti dokuz bin üç yüz liradan tam sekiz yüz liraya indi` → `yakın zamanda indirimle servis ücreti 9.300 TL'den tam 800 TL'ye indi`
15. `[POZ | karisik | v4f-f2-049]` `Koordinatör ikişer metre kesip toplam yirmi metre kullandı.` → `Koordinatör ikişer metre kesip toplam 20 m kullandı.`
16. `[POZ | kod | v4f-f6-011]` `belgedeki kayıt numarası sekiz sekiz sekiz sekiz sekiz sekiz sekiz sekiz` → `belgedeki kayıt numarası 88888888`
17. `[NEG | negatif_yazili | v4f-f6-036]` `2000'lerde o meydan çok daha sakindi.`
18. `[POZ | aralik | v4f-f1-003]` `müdürümüz sekiz on lira harçlık verdi` → `müdürümüz 8-10 TL harçlık verdi`
19. `[POZ | karisik | v4f-f5-027]` `ofiste seçenekler elli, yüz, iki yüz lira şeklinde` → `ofiste seçenekler 50, 100, 200 TL şeklinde`
20. `[NEG | negatif_kalip | v4f-f4-053]` `Hafta başında gemideki birinci yardımcı vardiya devraldı.`
21. `[POZ | karisik | v4f-f3-010]` `görevli hediyeyi beş yüz liraya beğendi` → `görevli hediyeyi 500 TL'ye beğendi`
22. `[POZ | karisik | v4f-f3-016]` `biraz önce uzman kediye iki yüz gram mama aldı` → `biraz önce uzman kediye 200 g mama aldı`
23. `[POZ | karisik | v4f-f5-001]` `uzman birikiminde otuz, seksen bin lirası vardı dedi` → `uzman birikiminde 30, 80.000 TL'si vardı dedi`
24. `[POZ | karisik | v4f-f3-015]` `operatör hediye olarak yirmi bin liralık pantolon aldı` → `operatör hediye olarak 20.000 TL'lik pantolon aldı`
25. `[POZ | karisik | v4f-f2-041]` `Masanın altında dört kilo şeker var.` → `Masanın altında 4 kg şeker var.`
26. `[NEG | negatif_kalip | v4f-f1-053]` `Toplantıdan sonra terasta yapılan düzen bire bir oldu.`
27. `[POZ | karisik | v4f-f3-025]` `Yarın ikizler saat on yedi yirmide okuldan döndü.` → `Yarın ikizler saat 17.20'de okuldan döndü.`
28. `[POZ | ondalik | v4f-f4-028]` `sürücü yeni görev dört buçuk yıl sonra başlıyor dedi` → `sürücü yeni görev 4,5 yıl sonra başlıyor dedi`
29. `[POZ | aralik | v4f-f1-032]` `Laboratuvarda üç buçuk dört kilogramlık paket bulduk.` → `Laboratuvarda 3,5-4 kg'lık paket bulduk.`
30. `[NEG | negatif_dogal | v4f-f3-037]` `Çarşamba misafir kapının önündeki küçük kediye kuru mama verdi.`
31. `[POZ | karisik | v4f-f5-001]` `sürücü hesabında altmış, yetmiş bin lirası vardı dedi` → `sürücü hesabında 60, 70.000 TL'si vardı dedi`
32. `[POZ | telefon | v4f-f6-017]` `Sipariş kodu iki dokuz beş beş beş tel artı doksan beş yüz otuz sekiz sıfır elli bir seksen bir on.` → `Sipariş kodu 29555 tel +90 538 051 81 10.`
33. `[POZ | karisik | v4f-f2-014]` `testte dört madde için yirmi beş dakika süre verildi` → `testte dört madde için 25 dakika süre verildi`
34. `[POZ | telefon | v4f-f6-014]` `Numaram sıfır beş beş altı beş yüz sıfır üç iki altı posta kodu yedi dört iki beş altı.` → `Numaram 0556 500 03 26 posta kodu 74256.`
35. `[POZ | karisik | v4f-f3-014]` `Hesaba göre betonda on iki milimetre çatlak tespit edildi.` → `Hesaba göre betonda 12 mm çatlak tespit edildi.`
36. `[POZ | karisik | v4f-f2-028]` `yakın zamanda feribota binip on beş kilometre gittik` → `yakın zamanda feribota binip 15 km gittik`
37. `[POZ | telefon | v4f-f6-014]` `Numaram sıfır iki iki dört sıfır sıfır sekiz beş üç kırk altı posta kodu bir dört altı altı iki.` → `Numaram 0224 008 53 46 posta kodu 14662.`
38. `[POZ | olcu | v4f-f4-002]` `akşam bir gram karabiber gerekiyor` → `akşam 1 g karabiber gerekiyor`
39. `[POZ | karisik | v4f-f3-010]` `Avukat şablonu yüz elli liraya buldu.` → `Avukat şablonu 150 TL'ye buldu.`
40. `[NEG | negatif_dogal | v4f-f3-050]` `hafta başında misafir kuponu karton kutuya özenle yerleştirdi`

### Kaynak G (`v4_atasozu_deyim`, Helium High)

1. `[NEG | negatif_es | v4g-g3-0007]` `Çocuk kirazı iştahla yedi.`
2. `[POZ | yuzde | v4g-g2-0077]` `Bütçenin yüzde altmışından fazlası onaylandı.` → `Bütçenin %60'ından fazlası onaylandı.`
3. `[POZ | saat | v4g-g2-0086]` `Dükkan saat on altıdan sonra kapalı.` → `Dükkan saat 16'dan sonra kapalı.`
4. `[POZ | ondalik | v4g-g2-0105]` `yakıt tüketimi kırk virgül altı litre çıktı` → `yakıt tüketimi 40,6 L çıktı`
5. `[POZ | sira | v4g-g2-0109]` `gündemdeki ellinci şube onaylandı` → `gündemdeki 50. şube onaylandı`
6. `[NEG | negatif_kalip | v4g-g1-0146]` `düşündükçe bin bir türlü sözü daha anlamlı geliyor`
7. `[NEG | negatif_kalip | v4g-g1-0375]` `Çevremizde dört dörtlük diyebileceğimiz çok örnek var.`
8. `[NEG | negatif_kalip | v4g-g1-0201]` `Toplantıda Halam kalkıp "yüzlerce kez uyardık ama dinlemedi" dedi.`
9. `[POZ | para | v4g-g2-0043]` `kasiyer fişte doksan lira elli kuruş gösterdi` → `kasiyer fişte 90,50 TL gösterdi`
10. `[NEG | negatif_kalip | v4g-g1-0153]` `bize göre bu bin bir rica gibi bir tablo`
11. `[NEG | negatif_kalip | v4g-g1-0012]` `Bak gördün mü, kırk günlük yol gitmiş gibi yoruldum.`
12. `[NEG | negatif_kalip | v4g-g1-0635]` `Herkes bilsin ki sıfıra sıfır elde var sıfır.`
13. `[POZ | kardinal | v4g-g2-0055]` `ekip yirmi yıl boyunca veri topladı` → `ekip 20 yıl boyunca veri topladı`
14. `[NEG | negatif_kalip | v4g-g1-0413]` `şimdi kalkıp dört bir yana dağılmak neye yarar`
15. `[NEG | negatif_es | v4g-g3-0018]` `Kardeşim az önce üzümü yedi.`
16. `[NEG | negatif_kalip | v4g-g1-0081]` `Yazar kitabın önsözünde şu deyişe yer vermiş: "Yetmiş dereden su."`
17. `[NEG | negatif_kalip | v4g-g1-0680]` `bu meselede akla ilk gelen söz kırk gün ayaz olsa yine bahar gelir`
18. `[NEG | negatif_kalip | v4g-g1-0154]` `emre bugün tam bin dert gibiydi`
19. `[POZ | kardinal | v4g-g2-0065]` `Süreç yirmisinde daha da yoğunlaştı.` → `Süreç 20'sinde daha da yoğunlaştı.`
20. `[NEG | negatif_kalip | v4g-g1-0515]` `Ona göre iki ileri bir geri gitmek tek çıkar yolmuş.`
21. `[NEG | negatif_kalip | v4g-g1-0207]` `çevremizde yüz görümlüğü diyebileceğimiz çok örnek var`
22. `[NEG | negatif_kalip | v4g-g1-0517]` `Doğrusu iki cihan bir araya gelse dönmemekten vazgeçmek en iyisi.`
23. `[POZ | olcu | v4g-g2-0027]` `kumaştan yüz santimetre kesip pakete koydu` → `kumaştan 100 cm kesip pakete koydu`
24. `[NEG | negatif_kalip | v4g-g1-0609]` `şimdi kalkıp bir kararda durmamak neye yarar`
25. `[POZ | olcu | v4g-g2-0033]` `kaba bin mililitre esans döküldü` → `kaba 1.000 mL esans döküldü`
26. `[POZ | para | v4g-g2-0042]` `Kasada bin beş yüz liralık sipariş düzenlendi.` → `Kasada 1.500 TL'lik sipariş düzenlendi.`
27. `[POZ | olcu | v4g-g2-0016]` `İki saatte iki yüz kilometre mesafe katettik.` → `İki saatte 200 km mesafe katettik.`
28. `[NEG | negatif_es | v4g-g3-0021]` `ilaçtan önce peynir yedi`
29. `[POZ | olcu | v4g-g2-0021]` `koşu parkuru yetmiş metre uzunluğunda ölçüldü` → `koşu parkuru 70 m uzunluğunda ölçüldü`
30. `[NEG | negatif_es | v4g-g3-0092]` `Koltuğun altına koymuş olmalıyım.`
31. `[NEG | negatif_kalip | v4g-g1-0611]` `Samsun'da yaşarken bir hoş seda bırakmak ne demekmiş anladım.`
32. `[NEG | negatif_kalip | v4g-g1-0129]` `sohbetin sonunda onur şunu ekledi bin yıl düşünsem aklıma gelmezdi`
33. `[NEG | negatif_kalip | v4g-g1-0456]` `Gerçekten, iki kaptan bir gemiyi batırır.`
34. `[NEG | negatif_kalip | v4g-g1-0493]` `bu işin sonu ikide bir hâline gelecek`
35. `[NEG | negatif_kalip | v4g-g1-0193]` `doğru söze ne denir yüzüne tükürseler yağmur yağıyor sanır`
36. `[NEG | negatif_kalip | v4g-g1-0603]` `manav bu iş için bir hayra vesile olmak zorunda kaldı`
37. `[POZ | kardinal | v4g-g2-0061]` `bugün otuz iki ağaç teslim edildi` → `bugün 32 ağaç teslim edildi`
38. `[POZ | yuzde | v4g-g2-0078]` `Manisa barajında doluluk yüzde yirmi ölçüldü.` → `Manisa barajında doluluk %20 ölçüldü.`
39. `[NEG | negatif_kalip | v4g-g1-0567]` `Eskiler buna bir hoş seda derlerdi.`
40. `[NEG | negatif_kalip | v4g-g1-0075]` `Başka söze gerek yok, onlarca kez anlattık aynı şeyi.`

### Kaynak H (`v4_modern_asr`, Helium High)

1. `[POZ | para | v4h-h1-030]` `İşlem ücreti yetmiş üç kuruş.` → `İşlem ücreti 73 kuruş.`
2. `[POZ | kardinal | v4h-h1-069]` `bu mikrodalga fırın alımında on altı taksit geçerli mi` → `bu mikrodalga fırın alımında 16 taksit geçerli mi`
3. `[POZ | olcu | v4h-h3-013]` `Yeni koruma alanı Malatya'da dört yüz kırk yedi kilometrekare büyüklüğünde.` → `Yeni koruma alanı Malatya'da 447 km² büyüklüğünde.`
4. `[POZ | olcu | v4h-h2-024]` `Depoda şarj istasyonu kırk üç kilovat çıkış gücü veriyor.` → `Depoda şarj istasyonu 43 kW çıkış gücü veriyor.`
5. `[POZ | olcu | v4h-h3-044]` `otobüs yetmiş sekiz kilometre yol gittikten sonra mola verdi` → `otobüs 78 km yol gittikten sonra mola verdi`
6. `[POZ | buyuk | v4h-h1-062]` `projeye iki yüz seksen yedi virgül sekiz milyar avro ek kaynak aktarıldı` → `projeye 287,8 milyar avro ek kaynak aktarıldı`
7. `[POZ | yari | v4h-h2-049]` `Markette harici sürücü 5 terabayt kapasitede.` → `Markette harici sürücü 5 TB kapasitede.`
8. `[POZ | para | v4h-h1-038]` `döviz bürosunda sterlin otuz sekiz virgül yetmiş sekiz bozduruldu` → `döviz bürosunda sterlin 38,78 bozduruldu`
9. `[POZ | karisik | v4h-h5-025]` `bu konu akşam netleşecek görüşme saat dokuz kırk beşte` → `bu konu akşam netleşecek görüşme saat 9.45'te`
10. `[POZ | olcu | v4h-h3-021]` `yemekten sonra elli mililitre şurup içmesi gerekiyor` → `yemekten sonra 50 mL şurup içmesi gerekiyor`
11. `[POZ | karisik | v4h-h5-021]` `Ona akşam mesaj attım. Ders saat on bir on beşte.` → `Ona akşam mesaj attım. Ders saat 11.15'te.`
12. `[NEG | negatif_kalip | v4h-h2-061]` `bu akıllı telefon adaptöründe sekiz çıkış var`
13. `[NEG | negatif_es | v4h-h5-057]` `Deniz akşam elmayı yedi. Hava bugün oldukça açıktı.`
14. `[POZ | olcu | v4h-h3-017]` `soğuk hava deposu adana'da iki yüz elli üç metreküp olarak inşa edildi` → `soğuk hava deposu adana'da 253 m³ olarak inşa edildi`
15. `[POZ | para | v4h-h1-078]` `hesabımda şu an yirmi dokuz bin dokuz yüz seksen üç lira kaldı` → `hesabımda şu an 29.983 TL kaldı`
16. `[POZ | olcu | v4h-h2-022]` `Kayıt cihazı kutu içinden dört yüz elli vat hızlı şarj adaptörü çıktı.` → `Kayıt cihazı kutu içinden 450 W hızlı şarj adaptörü çıktı.`
17. `[POZ | olcu | v4h-h3-012]` `tarım raporu bursa'da iki yüz yedi kilometrekare bölgeyi kapsıyor` → `tarım raporu bursa'da 207 km² bölgeyi kapsıyor`
18. `[POZ | olcu | v4h-h3-015]` `Merkezde depo hacmi beş yüz otuz bir metreküp olarak hesaplandı.` → `Merkezde depo hacmi 531 m³ olarak hesaplandı.`
19. `[NEG | negatif_yazili | v4h-h3-082]` `Burak sabah 250 mg ilaç aldı.`
20. `[POZ | eksi | v4h-h3-002]` `İzmir'de pazartesi termometreler eksi on sekiz derece gösterdi.` → `İzmir'de pazartesi termometreler -18 derece gösterdi.`
21. `[POZ | olcu | v4h-h3-008]` `Denizli'de dört yüz on sekiz dönüm arazi sulamaya açıldı.` → `Denizli'de 418 dönüm arazi sulamaya açıldı.`
22. `[POZ | karisik | v4h-h5-024]` `Ona geçen gün mesaj attım. Bu hafta yüzde kırk altı indirim var.` → `Ona geçen gün mesaj attım. Bu hafta %46 indirim var.`
23. `[POZ | olcu | v4h-h2-016]` `Ağ cihazı ses kartı on altı kilohertz örnekleme hızıyla çalışıyor.` → `Ağ cihazı ses kartı 16 kHz örnekleme hızıyla çalışıyor.`
24. `[NEG | negatif_kalip | v4h-h2-063]` `ahmet masaya iki kablo daha bıraktı`
25. `[NEG | negatif_yazili | v4h-h2-069]` `ağ cihazı monitörü 90 Hz modunda çalışıyor`
26. `[POZ | saat | v4h-h4-016]` `Şey saat yirmide yani saat yirmi kırk beşte bahçede olurum.` → `Şey saat 20'de yani saat 20.45'te bahçede olurum.`
27. `[POZ | olcu | v4h-h2-021]` `Serviste anakart belleği yüz sekiz megahertz hızına çıkarıldı.` → `Serviste anakart belleği 108 MHz hızına çıkarıldı.`
28. `[POZ | saat | v4h-h4-017]` `pardon saat on birde değil saat on bir buçukta şubede buluşalım` → `pardon saat 11'de değil saat 11.30'da şubede buluşalım`
29. `[POZ | karisik | v4h-h5-019]` `sitede yüzde otuz beş indirim var ortalama kırk dört dakika sürer` → `sitede %35 indirim var ortalama 44 dakika sürer`
30. `[NEG | negatif_yazili | v4h-h1-023]` `Kahve makinesi faturası 139.228,50 TL olarak belirlendi.`
31. `[POZ | olcu | v4h-h3-016]` `Yeni havuz Sakarya'da yedi yüz kırk yedi metreküp su kapasitesine sahip.` → `Yeni havuz Sakarya'da 747 m³ su kapasitesine sahip.`
32. `[NEG | negatif_es | v4h-h4-056]` `Bak akşamüstü Zeynep ile yemeği birlikte yedik işte.`
33. `[POZ | yuzde | v4h-h1-006]` `Beklentiler yüzde on beş virgül dokuza yükseldi.` → `Beklentiler %15,9'a yükseldi.`
34. `[POZ | olcu | v4h-h4-035]` `Iı iki yüz gram değil üç yüz gram kıyma tartıver.` → `Iı 200 g değil 300 g kıyma tartıver.`
35. `[NEG | negatif_dogal | v4h-h1-082]` `kamera fatura kesim tarihi çarşamba günü değişti`
36. `[NEG | negatif_yazili | v4h-h1-085]` `akıllı saat faturasında 14.521,25 TL toplam tutar yazıyor`
37. `[POZ | saat | v4h-h4-010]` `Hadi sınav saat on beş kırk beşte başlıyor falan.` → `Hadi sınav saat 15.45'te başlıyor falan.`
38. `[NEG | negatif_yazili | v4h-h4-066]` `bak sunum saat 9.05'te başlayacak falan`
39. `[NEG | negatif_kalip | v4h-h2-062]` `serviste eski kasada beş fan yuvası kaldı`
40. `[POZ | olcu | v4h-h4-052]` `Şey mesafe yüz otuz metre pardon yüz kırk bir metre olarak ölçülmüş.` → `Şey mesafe 130 m pardon 141 m olarak ölçülmüş.`

### Kaynak I (`v4_gercek_cv`, Neon High)

1. `[NEG | negatif_dogal | v4i-cvd-db2a309e]` `Görenler bizi kardeş sanıyorlardı.`
2. `[NEG | negatif_dogal | v4i-cvk-8cb0bb04]` `yukarıdan doğru ağlayan bir çocuk sesi duyuldu`
3. `[NEG | negatif_dogal | v4i-cvd-b3631e3b]` `ne yapıyorsun be adam`
4. `[NEG | negatif_yazili | v4i-karma-016]` `Fırtına sırasında rüzgârın hızı saatte 120 km üzerine çıktı.`
5. `[NEG | negatif_dogal | v4i-cvd-885abeaa]` `Yaklaştırdığım ateşler yalnız fitili kızartıyor ve oradan hoş olmayan kokular çıkarıyordu.`
6. `[NEG | negatif_dogal | v4i-cvk-1b32c59c]` `zaten bütün duruşu ve hali tam bir tabiilik gösteriyordu`
7. `[NEG | negatif_dogal | v4i-cvk-c4dfefd7]` `köye kadar yolumuz bir`
8. `[POZ | kardinal | v4i-karma-086]` `Veri tabanındaki on beş milyon altı bin beş kaydın tamamı gece yedeklendi.` → `Veri tabanındaki 15.006.005 kaydın tamamı gece yedeklendi.`
9. `[NEG | negatif_dogal | v4i-cvd-852d2c45]` `nasılsınız bakalım diye sordu`
10. `[NEG | negatif_dogal | v4i-cvd-1f10e84b]` `Al öyleyse senin olsun.`
11. `[NEG | negatif_dogal | v4i-cvd-7e789df7]` `esirgenen göze çöp batar`
12. `[NEG | negatif_dogal | v4i-cvk-d5d1a5c0]` `bir müddet daha sustular`
13. `[NEG | negatif_dogal | v4i-cvd-63ace915]` `nerden bulmuşlar senin gibi sersemi`
14. `[NEG | negatif_dogal | v4i-cvk-7cea0410]` `Karşımdakinin yüzünde de müthiş bir şaşkınlık, hatta bir utanma vardı.`
15. `[POZ | kardinal | v4i-karma-076]` `ankete katılan kullanıcı sayısı on beş milyon ikiye yaklaştı` → `ankete katılan kullanıcı sayısı 15.000.002'ye yaklaştı`
16. `[POZ | karisik | v4i-karma-170]` `laboratuvarda dokuz uzman üç yüz otuz mililitrelik numuneyi on sekiz buçuk derece santigratta bekletip ölçtü` → `laboratuvarda dokuz uzman 330 mL'lik numuneyi 18,5 °C'de bekletip ölçtü`
17. `[NEG | negatif_dogal | v4i-cvk-6f53d61d]` `Biraz su iç.`
18. `[NEG | negatif_dogal | v4i-cvd-3f2f582d]` `Böyle gerek danaya, buzağının hakkını yemeye.`
19. `[NEG | negatif_dogal | v4i-cvk-92beb53e]` `acele bir senet yazdı ibrahime parmak bastırdı`
20. `[NEG | negatif_dogal | v4i-cvd-ded7185f]` `Bu süslü martine bütün canıyla sarıldı.`
21. `[POZ | karisik | v4i-karma-158]` `merkez saat altıda açılıyor bilgi hattı sıfır beş yüz elli iki yedi dokuz iki sıfır yedi on bir ücret dört bin sekiz yüz elli lira` → `merkez saat 6'da açılıyor bilgi hattı 0552 792 07 11 ücret 4.850 TL`
22. `[NEG | negatif_dogal | v4i-cvd-84593e4c]` `bedrinin şimdi gelivermesi arzusuna vardığını fark edince telaş etti`
23. `[NEG | negatif_dogal | v4i-cvd-4d7c0e06]` `Beni kollarının, aynı kollarının arasına aldı…`
24. `[NEG | negatif_dogal | v4i-cvk-5cec8baf]` `Aramızda anlaşılmaz, boğucu bir havanın dolaştığını hissedeceğiz.`
25. `[NEG | negatif_dogal | v4i-cvk-ad87e68b]` `ayaklarını yerde sürüyerek birkaç adım götürdüler`
26. `[NEG | negatif_dogal | v4i-cvd-1507aaa2]` `Diğer köpek de olduğu yerde doğrulmuş, başını çobana çevirmişti.`
27. `[NEG | negatif_dogal | v4i-cvd-7643941d]` `Size ne verebileceğimi şimdiden bildireyim ki, sonra sizinle oynadığımı iddia etmeyesiniz.`
28. `[NEG | negatif_dogal | v4i-cvk-38df20b4]` `arada benim dükkana bir uğrardı`
29. `[POZ | bilesik | v4i-karma-191]` `Hastanedeki birinci kat polikliniği saat on iki on beşte açılıyor, muayene süresi iki saat elli dakika.` → `Hastanedeki 1. kat polikliniği saat 12.15'te açılıyor, muayene süresi 2 saat 50 dakika.`
30. `[NEG | negatif_dogal | v4i-cvd-265f14ac]` `şaka edecek oldum daima soğuk ve hareketsiz kaldı`
31. `[NEG | negatif_dogal | v4i-cvd-2e472d07]` `salon dolmuştu iğne atacak yer yoktu`
32. `[NEG | negatif_dogal | v4i-cvk-b33a606f]` `Fakat niçin bunları bu kadar ince düşündüğüm halde bir türlü kendimi hadiselere uyduramıyordum?`
33. `[NEG | negatif_dogal | v4i-cvk-7c9c82c8]` `bana biraz para ver`
34. `[POZ | tarih | v4i-karma-036]` `müze on ekim iki bin yirmi dörtten itibaren pazartesi günleri dışında her gün açık` → `müze 10 Ekim 2024'ten itibaren pazartesi günleri dışında her gün açık`
35. `[NEG | negatif_dogal | v4i-cvk-d7bbb85c]` `evvela alttakileri açtım biri bomboştu ötekinde birtakım kâğıtlar ve tercüme müsveddeleri vardı`
36. `[POZ | bilesik | v4i-karma-148]` `deneme sürüşü iki saat otuz dakika sürdü araç dört yüz elli kilometre gitti ve motor on sekiz buçuk derece santigratta çalıştı` → `deneme sürüşü 2 saat 30 dakika sürdü araç 450 km gitti ve motor 18,5 °C'de çalıştı`
37. `[POZ | para | v4i-karma-085]` `bağış kampanyasında toplanan miktar yetmiş beş milyon iki bin yirmi lira buldu` → `bağış kampanyasında toplanan miktar 75.002.020 TL buldu`
38. `[NEG | negatif_yazili | v4i-karma-091]` `Fuar boyunca 405.082'den fazla misafir stantları gezdi.`
39. `[NEG | negatif_dogal | v4i-cvk-43d007eb]` `benim farkına varamadığım bir rüzgara yorarak tekrar yakmak istedim`
40. `[NEG | negatif_dogal | v4i-cvd-9c69e09a]` `yine merak ettim ne oldu`
