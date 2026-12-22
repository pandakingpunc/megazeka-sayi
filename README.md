# Megazeka-Sayı · Türkçe sayı normalleştirici (v4.0)

Ses tanıma (ASR) sistemlerinin **yazıyla verdiği sayıları** TDK yazım kurallarına uygun **rakam biçimine**
çeviren bir model. Sayı dışındaki metni olduğu gibi bırakmayı amaçlar. **`google/byt5-base` + LoRA (`r=64`)**
ağırlıkları ve **`llama.cpp` uyumlu bayt-birebir GGUF** paketleri indirildikten sonra tamamen çevrimdışı çalışır.
Kardeş projesi [Megazeka](https://github.com/pandakingpunc/megazeka) (Türkçe yazım düzeltici) ile aynı altyapıyı
kullanır.

| Ses sisteminden çıkan metin | Megazeka-Sayı v4.0 |
|---|---|
| toplam bin iki yüz elli lira elli kuruş | toplam 1.250,50 TL |
| yüzde on iki buçuk indirim | %12,5 indirim |
| merkez bankası politika faizini yüzde kırk iki virgül beşe çekti | merkez bankası politika faizini %42,5'e çekti |
| saat sekiz saat sekiz buçukta orada olurum | saat 8 saat 8.30'da orada olurum |
| kahvaltıyı yediyi çeyrek geçe yaptık sonra çıktık | kahvaltıyı 7'yi çeyrek geçe yaptık sonra çıktık |
| sıfır iki yüz on iki üç yüz kırk beş altmış yedi seksen dokuz | 0212 345 67 89 |
| sekiz kasım iki bin yirmi altıda doğdu | 8 Kasım 2026'da doğdu |
| akşam yemeğini **yedi** | akşam yemeğini **yedi** (değişmez) |
| masanın **altında** / **ona** söyledim / **dört dörtlük** | değişmez |

Asıl zorluk bağlamdır. "yedi" hem sayı hem fiil, "altı" hem sayı hem "alt", "ona" hem 10'a hem zamir,
"bin" hem 1.000 hem "binmek". Bağlama bakmadan her sayı sözcüğünü çeviren bir kural sistemi bu
cümleleri bozar ("yemeğini 7").

## Sonuçlar (v4.0)

"Girdiyi kopyala" hiçbir şeyi değiştirmeyen başlangıç değeridir. "Kural tabanlı" bağlama bakmadan her sayı
sözcüğü dizisini rakama çevirir. Yanlış dönüşüm (`yd`), değişmemesi gereken cümlelerin (girdi = hedef) ne
kadarının değiştirildiğidir. Bütün model sonuçları aynı koruma filtresiyle (`koru()`) ölçüldü.

### Yeni bağımsız kör kümeler (v4.0 verisi yazılırken ajanlara kapalı)

- **`challenge4.jsonl` (160 cümle):** Finans/ekonomi, teknoloji/donanım, haber/sağlık/spor, Whisper ASR
  konuşma tekrar/düzeltmeleri, kelime-içi sayı alt-dizgisi tuzakları (`kahvaltı`, `güçte`, `kabin`), bulaşma
  tuzakları, virgüllü sıralı tutarlar, yinelenen uzun kodlar, çok cümleli dikte pasajları ve görülmemiş
  atasözleri/deyimler. Tam eşleşme gerekir. [challenge4.jsonl](evaluation/challenge4.jsonl).
- **`gercek4.jsonl` (169 cümle):** Daha önce hiçbir eğitim/test/ölçüm kümesinde geçmemiş Common Voice Türkçe
  (CC0) cümleleri, model çıktısına bakılmadan elle etiketlendi. Esnek = hedef ya da kabul edilen öteki yazım.
  [gercek4.jsonl](evaluation/gercek4.jsonl).

| Küme | Tür | v3.0 | **v4.0 (`v4-best`)** | Yanlış dönüşüm v3.0 → v4.0 |
|---|---|---:|---:|---:|
| **`challenge4` (160)** | **Yeni kör modern/ASR/tuzak** | %83,12 (133/160) | **%96,25 (154/160)** | **%19,1 → %4,3** (4,4× azaldı) |
| **`gercek4` (169)** | **Yeni kör Common Voice** | %95,27 (161/169) | **%96,45 (163/169)** | **%3,9 → %2,6** |

### Önceki gerçek metin ve elle yazılmış kümeler

| Küme | v2.5 | v3.0 | **v4.0 (`v4-best`)** | v4.0 yanlış dönüşüm (negatif n) |
|---|---:|---:|---:|---:|
| Gerçek küme 1 (279, geliştirme) | %95,7 (267) | %96,1 (268) | **%97,49 (272)** | %1,2 (163) |
| Gerçek küme 2 (150, geliştirme) | %93,3 (140) | %96,7 (145) | **%97,33 (146)** | %4,2 (96) · pozitif 54/54 |
| Gerçek küme 3 (198, v3.0 seçimi) | %92,4 (183) | %95,5 (189) | **%96,97 (192)** | %4,2 (120) · pozitif 77/78 |
| **Toplam Gerçek 1–4 (796 cümle)** | — | **%95,85 (763)** | **%97,11 (773)** | +10 net kazanç |
| Elle zorluk kümesi 1 (100, şişkin) | %98,0 | %97,0 | **%100,0 (100)** | %0,0 (28) |
| Gizli zorluk kümesi 2 (50) | %98,0 | %98,0 | **%100,0 (50)** | %0,0 (21) |
| Gizli zorluk kümesi 3 (83) | %92,8 | %97,6 | **%100,0 (83)** | %0,0 (27) |

### Üreteç test kümeleri (ayrık şablonlar, tam eşleşme)

| Küme | Kural tabanlı | v2.5 | v3.0 | **v4.0 (`v4-best`)** | v4.0 yanlış dönüşüm |
|---|---:|---:|---:|---:|---:|
| v1.0 test kümesi (2.000) | %59,2 | %99,1 | %99,3 | **%99,65** | %0,12 |
| Dondurulmuş v1 testi (2.000) | %53,2 | %99,7 | %99,8 | **%99,85** | %0,00 |
| v2.0 yeni kaynaklar testi (1.400) | %42,3 | %97,7 | %98,9 | **%99,93** (1.399/1.400) | %0,00 |
| v2.5 gerçek/kalıp testi (5.494) | %35,5 | %97,6 | %98,9 | **%99,47** | %0,04 (v3.0: %0,84) |
| **v4.0 yeni ayrık test (3.800)** | — | — | — | **%99,16** | %1,44 (CER %0,10) |

Ayrıntılı ölçüm raporları: [v4.0 özet raporu](reports/v4/ozet-v4.md),
[v4.0 Colab ölçüm JSON](reports/v4/v4_colab_summary.json),
[v3.0 kör taban](reports/v4/v3_blind_baseline.json),
[v4.0 veri denetim raporu](reports/v4-veri-denetimi.md).

### v4.0'da ne değişti

- **Kapasite ve eğitim:** `google/byt5-base` (BF16) + **LoRA `r=64`, `alpha=128`, `all-linear`** (`43,06M`
  eğitilebilir parametre, adaptör `172,3 MB`). Colab Pro NVIDIA L4 üzerinde `242.293` çiftle `2,5` epoch
  (`18.930` adım, `162,7 dk`, `eff_batch=32`, bucketed batching, cosine LR) eğitildi. En iyi doğrulama kaybı
  **`0,00134`** (`@18.000`, seçilen `v4-best`).
- **Dört yeni veri kaynağı (`F`, `G`, `H`, `I`; `docs/SPEC-v4-veri.md`):**
  - **F (`v4_hatalar`, 28.000):** Aralık sınırları ve karşıtları (`dört dörtlük`, `dört bir yan`, `on para`),
    bulaşma direnci (`yedi çocuk ... 5-10 adım`, `700 g yedi`), kelime-içi sayı alt-dizgisi tuzakları
    (`kahvaltı`, `güçte`, `kabin`, `dert`), eksik pozitifler (`1 kg`, `1,5 ay`, `1.000'i`, `107-101`, `1-1`),
    virgüllü kaba tutarlar (`80, 100.000 TL'si`), yinelenen uzun kodlar ve 4 haneli ekli yarı-normalleşmiş sayılar.
  - **G (`v4_atasozu_deyim`, 22.000):** 691 benzersiz gerçek Türkçe atasözü, deyim ve halk takvimi (8 ölçüm
    kümesine karşı 3-gram/4-gram/MD5 sızıntısız) + %25 karşıt gerçek sayısal + %20 zor fiil (`yedi`, kısa `bin` emri).
  - **H (`v4_modern_asr`, 32.000):** Finans/ekonomi, teknoloji/donanım, haber/sağlık/spor/resmî, Whisper ASR
    konuşma tekrarı/düzeltmesi/dolguları (`saat sekiz saat sekiz buçukta` → `saat 8 saat 8.30'da`) ve 2–3 cümleli
    dikte pasajları.
  - **I (`v4_gercek_cv`, 18.000):** Daha önce kullanılmamış Common Voice TR CC0 cümleleri + doğru morfolojili
    (`saatte`, `saatlik`, `16 Aralık'ta`) uzun çok-varlıklı pasajlar (%15 idempotent).
- **Veri temizliği ve sıfır sızıntı garantisi:** Eski v3e tabanındaki 19+2 bozuk morfoloji satırı
  (`saatta`/`ocaka`/`aralıkı`) ve yeni kör kümelerle çakışan 10 satır temizlendi. 107.600 yeni satırın tamamı
  `koru(girdi, hedef) == (hedef, [])` denetiminden 0 hatayla geçti; 8 ölçüm kümesine karşı MD5/4-gram/atasözü-3-gram
  sızıntısı sıfır.
- **Bayt-birebir GGUF desteği (`scripts/export_gguf.py`):** `F16` (`1.163,5 MB`), `Q8_0` (`618,3 MB`) ve `Q4_K_M`
  (`384,5 MB`) paketlerinin tamamı `llama-completion` ile 20 dengeli kör `challenge4` cümlesinde **20/20** tam eşleşti.

v3.0'da bilinen hataların çoğu düzeldi: `elmayı yedi sonra uyudu`, `bu iş dört dörtlük oldu`,
`bir kilo un iki litre süt al`, `otobüse binip altıncı durakta indim`, `derbi bir bir berabere bitti`,
`Kahvaltıyı altıyı çeyrek geçe yaptık`, `Araç iki volt güçte`, `yedi yüz gram yedi`, `bir buçuk ay`,
`seksen, yüz bin lirası` ve `saat sekiz saat sekiz buçukta` artık doğru çıkıyor.

### Bilinen hatalar

- **Emir `bin` + hemen ardından sıra sayısı:** `asansöre bin dördüncü kata çık` → `asansöre 1.004. kata çık`,
  `vapur kalkıyor hemen bin beşinci iskeleden inersin` → ham `1.500. iskeleden` (koruma geri alıyor).
- **Görülmemiş atasözleri ve halk takvimi:** Eğitimde hiç geçmeyen bazı atasözleri/halk takvimi sözleri hâlâ
  dönüşebiliyor (`Çiftçinin karnını yarmışlar, kırk tane gelecek yıl çıkmış` → `40 tane`,
  `Şubatın sonundan, martın onundan kork` → `martın 10'undan`, `üç kuruşluk menfaat` → `3 kuruşluk`).
- **3+ kez ardışık tekrarlanan çok uzun kodlar:** `sıfır sıfır sıfır yedi yedi yedi sekiz sekiz sekiz` gibi
  dizilerde ham model bir rakamı fazla/eksik sayabiliyor (`0007777888`); koruma filtresi bunu yakalayıp
  girdiye döndürüyor.
- **Yaş tahmini `-lık` ve birkaç seyrek kalıp:** `komşu ellilik bir beyefendiydi` → `50'lik`;
  `Vaka Miladi yedinci asırda` ve `Saat sabahın üçü` dönüşmüyor.
- **Gerçek ASR tanıma hataları:** Veri sentetik + gerçek cümle + konuşma tekrarı/düzeltme içerir ama gerçek
  ASR yanlış-duyma hatalarıyla (bozuk sözcükler) ayrı test edilmedi.

## Yazım kuralları

Ayrıntılı yazım kuralları şartnamede ve eklerinde yer alır: [Temel şartname](docs/SPEC.md),
[v2.0 ekleri](docs/SPEC-v2.md), [v3.0 kararları](docs/SPEC-v3-kararlar.md), [v4.0 veri şartnamesi](docs/SPEC-v4-veri.md).

- Binlik ayırıcı nokta, ondalık ayırıcı virgüldür (`1.250`, `3,14`). Yıl, telefon ve kodlar noktasızdır (`2026`, `0842`).
- Lira `TL` olarak yazılır (`1.250,50 TL`). Dolar ve avro gibi yabancı paralar sözcük kalır (`100 dolar`).
- Yüzde `%12,5`, saat `14.30`, tarih `8 Kasım 2026` biçiminde yazılır. Belirli tarihte ay adı büyük harfle başlar.
- Birimler TDK kısaltmasıyla yazılır (`kg`, `g`, `mg`, `km`, `m`, `cm`, `mm`, `L`, `mL`, `m²`, `m³`, `km²`, `GB`, `MB`, `TB`, `kW`, `W`, `V`, `kWh`, `Hz`, `MHz`, `kHz`, `°C`).
- Sıra sayısı ardından ad gelirse rakamla yazılır (`3. kat`, `21. yüzyıl`); yüklem veya unvan olarak sözcük kalır (`birinci oldu`, `ikinci kaptan`).
- Ekler kesmeyle ayrılır ve rakamın/kısaltmanın kanonik okunuşuna uyar (`4'e`, `2'ye`, `TL'ye`, `kg'dan`, `14.30'da`, `1990'larda`).
- Bağlamsız tek sözcüklük 0–9 sayıları sözcük kalır (`iki kişi geldi`). 10 ve üstü ile birim, para, saat, tarih gibi bağlamlardaki sayılar rakam olur (`12 kişi`, `1 kg`, `2 kg`, `1,5 ay`). Belirsiz tanımlık `bir` sözcük kalır.
- Kesirler, üleştirmeler ve deyimler sözcük kalır (`üçte bir`, `yarım kilo`, `dört dörtlük`, `kırk yılda bir`, `ikinci el`).

## Kurulum ve kullanım

### 1. Python / PyTorch (`koru()` koruma filtresiyle)

Python 3.11–3.13. PyTorch'u kendi donanımınıza göre kurun (https://pytorch.org), sonra:

```bash
pip install -r requirements.txt
PYTHONPATH=src python -m megazeka_sayi.cikarim --checkpoint pandakingpunc/megazeka-sayi-byt5-tr-itn "yüzde on iki buçuk indirim"
```

Doğrudan `transformers` + `peft` ile (koruma filtresiz):

```python
from transformers import AutoTokenizer, AutoModelForSeq2SeqLM
from peft import PeftModel

tok = AutoTokenizer.from_pretrained("google/byt5-base")
base = AutoModelForSeq2SeqLM.from_pretrained("google/byt5-base")
model = PeftModel.from_pretrained(base, "pandakingpunc/megazeka-sayi-byt5-tr-itn").eval()

x = tok(["toplam bin iki yüz elli lira elli kuruş"], return_tensors="pt")
y = model.generate(**x, max_new_tokens=200, do_sample=False)
print(tok.batch_decode(y, skip_special_tokens=True))  # ['toplam 1.250,50 TL']
```

Önceki sürümlere dönmek için `revision="v3.0"`, `"v2.5"`, `"v2.0"` veya `"v1.0"` verebilirsiniz.

### 2. `llama.cpp` GGUF (PyTorch'suz, CPU/GPU)

GGUF dosyaları: [pandakingpunc/megazeka-sayi-byt5-tr-itn-GGUF](https://huggingface.co/pandakingpunc/megazeka-sayi-byt5-tr-itn-GGUF)
(`F16` 1.163,5 MB · `Q8_0` 618,3 MB · `Q4_K_M` 384,5 MB; 20/20 bayt-birebir doğrulandı).

```bash
llama-completion \
  -m megazeka-sayi-v4-q8_0.gguf \
  -p "merkez bankası politika faizini yüzde kırk iki virgül beşe çekti" \
  --temp 0 -n 220 -ngl 99 --no-display-prompt --simple-io
# merkez bankası politika faizini %42,5'e çekti
```

### Veriyi yeniden üretmek ve test etmek

```bash
PYTHONPATH=src python training/v4_hatalar.py --seed 4401 --out data/v4 --train 28000 --validation 1000 --test 1000
PYTHONPATH=src python training/v4_atasozu_deyim.py --seed 4402 --out data/v4 --train 22000 --validation 800 --test 800
PYTHONPATH=src python training/v4_modern_asr.py --seed 4403 --out data/v4 --train 32000 --validation 1200 --test 1200
PYTHONPATH=src python training/v4_gercek_cv.py --seed 4404 --out data/v4 --train 18000 --validation 800 --test 800
PYTHONPATH=src python training/v4_birlestir.py --seed 4400
PYTHONPATH=src python -m pytest -q   # 680 test
```

Colab Pro L4 eğitim ve otomatik ölçüm defteri: [colab/megazeka_sayi_v4_l4.ipynb](colab/megazeka_sayi_v4_l4.ipynb).

## Bağlantılar

- [Hugging Face LoRA modeli](https://huggingface.co/pandakingpunc/megazeka-sayi-byt5-tr-itn)
- [Hugging Face GGUF paketleri](https://huggingface.co/pandakingpunc/megazeka-sayi-byt5-tr-itn-GGUF)
- [Hugging Face veri kümesi](https://huggingface.co/datasets/pandakingpunc/megazeka-sayi-tr-itn-pairs)
- [Megazeka ailesi tanıtım sitesi](https://pandakingpunc.github.io/megazeka-site/)
- [Kardeş proje Megazeka](https://github.com/pandakingpunc/megazeka)

## English summary

Megazeka-Sayı v4.0 is a Turkish inverse text normalization (ITN) model (`google/byt5-base` + LoRA `r=64`,
242,293 training pairs, plus byte-exact `llama.cpp` GGUF builds in F16/Q8_0/Q4_K_M). On the new blind
160-sentence modern/ASR/trap benchmark (`challenge4`), accuracy jumps from **83.12% (v3.0)** to **96.25% (v4.0)**
while false conversions drop 4.4× (19.1% → 4.3%). Across all 796 hand-labelled Common Voice sentences (`gercek1..4`),
v4.0 reaches **97.11% (773/796)**, scores **100% (233/233)** on `challenge1..3`, and **99.16%–99.93%** on
disjoint synthetic test splits.

## Lisans

- **Kaynak kod:** [MIT](LICENSE)
- **v4.0 model ağırlıkları (LoRA), GGUF paketleri ve v4.0 veri seti:** **CC BY-NC-SA 4.0** (ticari olmayan kullanım,
  atıf ve aynı lisansla paylaşım; önceki `v1.0`–`v3.0` sürümleri yayınlandıkları eski lisansla kalır).
- **Taban model:** `google/byt5-base` (Apache-2.0).
- **Doğal negatif kaynak:** Mozilla Common Voice Türkçe metinleri (CC0-1.0).

Yazar: **Mustafa Karatüm** ([ORCID 0009-0006-7053-2872](https://orcid.org/0009-0006-7053-2872)).
