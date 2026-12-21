# Megazeka-Sayı · v4 Veri Şartnamesi (2026-12-21)

`docs/SPEC.md`, `docs/SPEC-v2.md` ve `docs/SPEC-v3-kararlar.md` geçerlidir. Bu belge Megazeka-Sayı v4
(yarın Colab Pro L4 üzerinde `google/byt5-base` + LoRA `r=64` ile eğitilecek) için üretilecek dört yeni
veri kaynağını (`F`, `G`, `H`, `I`), ortak kalite sözleşmesini ve temizlik/birleştirme kurallarını tanımlar.

## 0. Neden v4? (v3.0 teşhis özeti)

v3.0 (`142.439` eğitim satırı, LoRA `r=32`, 9.000 adım) gerçek metinde `602/627` (%96,0) yaptı ama şu
ölçülen eksikler kaldı:
1. **Aşırı genelleşmiş aralık & kalıp bozulması:** `dört dörtlük → 4-4'lük`, `dört bir yanımda → 4-1 yanımda`,
   `on para kıymeti → 10 para`, `iki çeyrek → 2 çeyrek`, `dört nala → 4 nala`, `ikide bir → 2'de bir`,
   `birden → 1'den`.
2. **Bulaşma & fiil sızıntısı:** Aynı cümlede aralık/büyük sayı olunca bağlamsız küçük sayı da kayıyor
   (`yedi çocuk ... beş on adım → 7 çocuk ... 5-10 adım`); aynı cümlede sayı + fiil olunca fiil de dönüşüyor
   (`yedi yüz gram yedi → 700 g 7`, `elmayı yedi → 7`).
3. **Kelime içi sayı alt-dizgisi halüsinasyonu:** ByT5 bayt düzeyinde kelime içindeki sayı kökünü bölebiliyor:
   `Kahvaltıyı altıyı → Kahv6'yı`, `Araç iki volt güçte → Araç 2 V 3'te`, `Bin dert → 1.004`.
4. **Atasözü / deyim / halk takvimi ezber sınırı:** Gerçek 1–3'teki 26 hatanın 11'i görülmemiş atasözleri ve
   halk takvimi sözlerinden geliyor.
5. **Virgüllü sıralı sayılar & çift tutar birleşmesi:** `seksen, yüz bin lirası → 80,100.000 TL'si`,
   `yedi, sekiz yüz → yedi, 800`.
6. **Eksik kalan pozitifler ve uzun kodlar:** `bir kilo → bir kg`, `bir buçuk ay` dönüşmüyor, `bini de aşar`
   dönüşmüyor, `altıncı durakta` / `birinci kez` dönüşmüyor, 3 haneli/küçük skorlar (`107-101`, `1-1`),
   `6063'ün` noktasız kalıyor, yinelenen uzun kodlarda (`000668635`, `56666648862`) rakam sayma hatası ve
   çift uzun varlıklı cümlelerde (`telefon + posta kodu`) erken kesilme.
7. **Alan ve konuşma dili boşluğu:** Haber, finans, teknoloji, sağlık, spor, Whisper/ASR tekrar-düzeltme
   (`saat sekiz saat sekiz buçukta`) ve çok cümleli dikte pasajları v3.0'da yoktu ya da çok seyrekti.
8. **v3 tabanındaki küçük kirlilik:** Eski akışta 164 morfoloji hatası (`saatta`, `saatlık`, `ocaka`, `aralıkı`)
   ve 2 binlik noktasız 4 haneli aralık (`1000-1500`) tespit edildi; v4 birleştirmesinde temizlenecek.

## 1. Dört Yeni Kaynak (`data/v4/`)

| Kaynak | Betik | Çıktı öneki | Hedef satır (train / val / test) | Odak |
|---|---|---|---|---|
| **F** · v3 hata onarımı | `training/v4_hatalar.py` | `data/v4/f-` | ~28.000 / 1.000 / 1.000 | Aralık sınırları, bulaşma direnci, kelime içi tuzaklar, eksik pozitifler, virgüllü tutarlar, yinelenen uzun kodlar + çift varlık + 4 haneli ekli yarı-normalleşmiş |
| **G** · Atasözü, deyim & fiil | `training/v4_atasozu_deyim.py` | `data/v4/g-` | ~22.000 / 800 / 800 | 500+ gerçek Türkçe atasözü/deyim/halk takvimi/abartılı mecaz (sıfır sızıntı), %25 karşıt gerçek sayısal cümle, %20 zor fiil (`yedi`, kısa `bin` emri, `altı`, `yüz`) |
| **H** · Modern Türkçe & ASR | `training/v4_modern_asr.py` | `data/v4/h-` | ~32.000 / 1.200 / 1.200 | Finans/ekonomi, teknoloji/donanım, haber/sağlık/spor/resmî, Whisper ASR tekrar/düzeltme/dolgu akışı, 2–3 cümleli dikte pasajları |
| **I** · Gerçek CV & uzun karma | `training/v4_gercek_cv.py` | `data/v4/i-` | ~18.000 / 800 / 800 | Kullanılmamış Common Voice TR CC0 cümleleri (güvenli sayı-köklü + sayı-köksüz) + yüksek çeşitlilikli doğru morfolojili uzun/karma/ekli cümleler |

Toplam yeni eğitim verisi: **~100.000 satır**. Temizlenmiş v3e tabanı (~142.000) ile birleşince:
- `data/train.jsonl`: **~240.000 satır** (negatif payı %36–%42)
- `data/validation.jsonl`: **~9.500–10.000 satır**
- `data/test-v4.jsonl`: **~3.800 satır** (tamamen ayrık şablonlar / kullanılmamış cümleler)

## 2. Ortak Sözleşme ve Kırmızı Çizgiler (TÜM KAYNAKLAR İÇİN ZORUNLU)

1. **Körlük kuralı:** Veri üreten kodlar ve ajanlar `evaluation/*.jsonl` dosyalarını **ASLA OKUMAZ**.
   Sızıntı dışlaması yalnız `training/v4_ortak.py` üzerinden `data/v4/haric-md5.txt`,
   `data/v4/haric-4gram.txt` ve atasözleri için `data/v4/haric-atasozu-3gram.txt` (hashli) ile yapılır.
2. **Satır şeması:** `{"girdi": "...", "hedef": "...", "kategori": "...", "sablon": "v4<f|g|h|i>-..."}`
   - `max(len(girdi.encode("utf-8")), len(hedef.encode("utf-8"))) <= 180` bayt.
3. **Koruma uyumu (%100 zorunlu):** Yeni üretilen HER `(girdi, hedef)` satırı `koru(girdi, hedef) == (hedef, [])`
   denetiminden geçmek zorundadır!
   - Bu nedenle yalnız `src/megazeka_sayi/cikarim.py` içindeki `_BIRIMLER` (`kg, g, mg, km, m, cm, mm, L, mL, m², m³, km², GB, MB, TB, kW, W, V, kWh, Hz, MHz, kHz, °C, TL`) kısaltılır; öteki modern birimler (`inç, piksel, kalori, ton, hektar, dönüm, beygir, karat, miliamper, megabit, megavat, milisaniye, bar, amper`) sözcük olarak kalır (`5.000 miliamper`, `100 megabit`).
   - Bağlamsız zamir-çakışmalı `onu`/`ona`/`onda`/`ondan` pozitif üretilmez (yalnız saat/ay/yüzde/sayı bağlamında).
   - `yüzde seksen birlik` gibi `-lik` alan `bir` (yani `birlik`) üretilmez (koruma `_SAYI_DEGIL` listesinde).
   - Yumuşamış ay eki (`14 ocağın → 14 Ocak'ın`) yerine `14 Ocak'ta`, `15 Mayıs'ta`, `14 Ocak 2026'da` gibi
     TDK+koruma uyumlu biçimler kullanılır; `ocaka`/`aralıkı` ASLA üretilmez.
   - `saat` ince çekilir (`saatte`, `saatten`, `saate`, `saatlik`); `saatta`/`saatlık` ASLA üretilmez
     (`v4_ortak.cek_tr` kullan).
4. **Determinizm ve ayrık bölümler:**
   - Her betik `--seed`, `--out`, `--train`, `--validation`, `--test` argümanlarını kabul eder ve aynı tohumla
     birebir aynı çıktıyı üretir.
   - `test` bölümü `train` ve `validation`'da HİÇ kullanılmamış şablon kimlikleriyle (CV cümlelerinde hiç
     kullanılmamış cümlelerle) kurulur (şablonların en az %15'i teste, %8'i doğrulamaya ayrılır).
   - Üç bölüm arasında aynı `girdi` ve aynı `hedef` (pozitiflerde) yinelenmez; aynı `girdi`ye iki farklı
     `hedef` verilmez.
5. **Girdi biçimi çeşitliliği:**
   - Yaklaşık %55 küçük harf + noktalamasız (klasik ASR), %45 büyük harf + noktalı (Whisper / metin).
   - Soru eki (`mı/mi/mu/mü`) ayrı sözcüktür ve girdideki hâliyle aynen kalır.
   - Belirsiz telefon ayrışımı (`v2_sayisal.telefon_satiri_belirsiz`) ASLA üretilmez.
6. **Çeşitlilik eşikleri (her kaynağın `*-rapor.json` dosyasında doğrulanır):**
   - `koru_hatasi == 0`
   - `morfoloji_hatasi == 0` (`saatta`, `saatlık`, `ocaka`, `aralıkı`, `\d{4}-\d{4}` yok)
   - `haric_md5_cakisma == 0`, `haric_4gram_cakisma == 0`, atasözü kaynağında ayrıca `haric_atasozu_3gram_cakisma == 0`
   - Her kaynakta (I1 ham CV hariç) en az 180 ayrı şablon kimliği; hiçbir şablon train satırlarının %1,5'inden,
     hiçbir ilk sözcük %6'sından fazla olmamalı.
   - Mevcut dosyalara dokunulmaz: `src/megazeka_sayi/*.py`, `training/uret.py`, `training/v2_*.py`,
     `training/v3*.py`, `evaluation/*.jsonl`.

## 3. Birleştirme (`training/v4_birlestir.py`)

- İlk çalıştırmada mevcut `data/train.jsonl` → `data/train-v3e.jsonl` ve `data/validation.jsonl` →
  `data/validation-v3e.jsonl` olarak yedeklenir (varsa dokunulmaz).
- Eski v3e tabanından çıkarılanlar:
  - 164 bozuk morfoloji satırı (`saatta`, `saatlık`, `ocaka`, `aralıkı`)
  - 2 binlik noktasız 4 haneli aralık (`\b\d{4}-\d{4}\b` yıl aralığı hariç, ör. `1000-1500 TL`)
  - `data/v4/haric-md5.txt` içinde geçen herhangi bir satır (`gercek1..4`, `challenge1..4`)
  - `data/test-v4.jsonl` veya eski test kümeleriyle çakışan satırlar
  - Çelişkili `(girdi -> farklı hedef)` satırları (yeni v4 kaynakları arasında çelişki 0 olmalı; eskiyle çelişirse
    eski çıkarılır ve raporlanır).
- Çıktılar: `data/train.jsonl`, `data/validation.jsonl`, `data/test-v4.jsonl`, `data/metadata-v4.json`.
  `data/test.jsonl`, `test-v1.jsonl`, `test-v2.jsonl`, `test-v3.jsonl` donmuş kalır.
