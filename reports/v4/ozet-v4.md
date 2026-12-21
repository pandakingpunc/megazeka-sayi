# Megazeka-Sayı v4 — Eğitim ve Ölçüm Özeti (2026-12-21)

- **Mimari:** `google/byt5-base` (BF16) + LoRA `r=64`, `alpha=128`, `all-linear` (`43.057.152` eğitilebilir parametre, `%6,89`; adaptör `172,28 MB` safetensors).
- **Eğitim (Colab Pro NVIDIA L4 24 GB):** `242.293` eğitim / `10.054` doğrulama satırı, bucketed batching, `eff_batch=32`, cosine LR (`4e-4 → 4e-5`, warmup `567`), `2,5` epoch = **`18.930` adım**, toplam **`162,7 dk`** (`~1,94 adım/sn`).
- **En iyi doğrulama kaybı:** **`0,00134`** (`@18.000. adım`, `v4-best`); son adım `@18.930` (`v4-latest`) `0,00145`.
- **Seçilen aday:** **`v4-best`** (`models/checkpoints/v4-best`; Drive yedeği: `G:\Drive'ım\megazeka-sayi-v4\checkpoints\best`). L4 çalışma zamanı ölçüm bitiminde kesilip silindi.

## v3.0 vs v4.0 Karşılaştırması (Hepsi `koru()` Korumalı)

| Küme | Tür | v3.0 | **v4-best (@18k)** | v4-latest (@18.9k) | Fark (v3.0 → v4-best) |
|---|---|---:|---:|---:|---:|
| **`challenge4` (160)** | **Yeni kör modern/ASR/tuzak** | %83,12 (133/160, yd %19,1) | **%96,25 (154/160, yd %4,3)** | %96,25 (154/160, yd %4,3) | **+21 (+13,13 p), yd 4,4× azaldı** |
| **`gercek4` (169)** | **Yeni kör Common Voice** | %95,27 (161/169, yd %3,9) | **%96,45 (163/169, yd %2,6)** | %96,45 (163/169, yd %3,3) | **+2 (+1,18 p)** |
| `gercek` (279) | Gerçek CV 1 (geliştirme) | %96,1 (268/279, yd %3,7) | **%97,49 (272/279, yd %1,2)** | %96,77 (270/279, yd %1,8) | **+4** |
| `gercek2` (150) | Gerçek CV 2 (geliştirme) | %96,7 (145/150, yd %2,1) | **%97,33 (146/150, poz 54/54)** | %98,00 (147/150, poz 54/54) | **+1** |
| `gercek3` (198) | Gerçek CV 3 (geliştirme) | %95,5 (189/198, yd %5,0) | **%96,97 (192/198, yd %4,2)** | %96,97 (192/198, yd %5,0) | **+3** |
| **Toplam Gerçek 1–4 (796)** | **Tüm Common Voice** | **%95,85 (763/796)** | **%97,11 (773/796)** | %97,00 (772/796) | **+10 net (+1,26 p)** |
| `challenge` (100) | Elle zorluk 1 | %97,0 (97/100) | **%100,00 (100/100)** | %100,00 (100/100) | **+3 (sıfır hata)** |
| `challenge2` (50) | Gizli zorluk 2 | %98,0 (49/50) | **%100,00 (50/50)** | %100,00 (50/50) | **+1 (sıfır hata)** |
| `challenge3` (83) | Gizli zorluk 3 | %97,6 (81/83) | **%100,00 (83/83)** | %100,00 (83/83) | **+2 (sıfır hata)** |
| `test` (2.000) | v1.0 sentetik test | %99,3 (yd %0,4) | **%99,65 (yd %0,12)** | — | **+0,35 p** |
| `test-v1` (2.000) | Dondurulmuş v1 test | %99,8 (yd %0,0) | **%99,85 (yd %0,00)** | — | **+0,05 p** |
| `test-v2` (1.400) | v2.0 yeni kaynaklar | %98,9 (yd %0,8) | **%99,93 (1.399/1.400, yd %0,00)** | — | **+1,03 p** |
| `test-v3` (5.494) | v2.5 gerçek/kalıp test | %98,9 (yd %0,84) | **%99,47 (yd %0,04)** | — | **+0,57 p, yd 21× azaldı** |
| **`test-v4` (3.800)** | **Yeni v4 ayrık test** | — | **%99,16 (yd %1,44, CER %0,10)** | — | **Yeni taban** |

## Yeni Kör Kümelerde Kalan Hatalar (`v4-best`)

### `challenge4` (6 / 160 hata)
1. `adaptör on iki volt üç amper değil yirmi dört volt çıkışlı` → `... 3 amper ...` (hedef: `üç amper`; `amper` birim bağlamı olduğundan modelin rakam yazması tartışılabilir).
2. `vapur kalkıyor hemen bin beşinci iskeleden inersin` → ham `1.500. iskeleden`, koruma girdiye döndürdü (`bin` emri hemen ardından gelen sıra sayısıyla birleşti).
3. `asansöre bin dördüncü kata çık` → `asansöre 1.004. kata çık` (aynı `bin` + sıra sayısı birleşmesi!).
4. `kargo kodu sıfır sıfır sıfır yedi yedi yedi sekiz sekiz sekiz` → ham `0007777888` (4 tane 7 yazdı, koruma yakalayıp girdiye döndürdü).
5. `üç kuruşluk menfaat için dostunu sattı` → `3 kuruşluk menfaat...` (deyimdeki küçük para kalıbı).
6. `komşu ellilik bir beyefendiydi` → `komşu 50'lik bir beyefendiydi` (yaş tahmini `-lık`).

### `gercek4` (6 / 169 hata)
1. `Çiftçinin karnını yarmışlar, kırk tane gelecek yıl çıkmış.` → `40 tane` (görülmemiş atasözü).
2. `Binin yarısı beş yüz o da ben de yok.` → `Binin yarısı 500...` (görülmemiş atasözü).
3. `Beş kuruşluk fener o kadar yanar.` → `5 kuruşluk...` (görülmemiş atasözü).
4. `Şubatın sonundan, martın onundan kork.` → `martın 10'undan` (görülmemiş halk takvimi).
5. `Vaka Miladi yedinci asırda...` → `yedinci` dönüşmedi (`asır` sıra+ad kalıbı).
6. `Saat sabahın üçü.` → `üçü` dönüşmedi (`Saat + sabahın + sayı`).
