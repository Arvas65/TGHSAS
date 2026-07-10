# TGHSAS — TÜSKA Sağlıkta Akreditasyon Standartları Destek Uygulaması

Sas (Sağlıkta Akreditasyon Standartları) için geliştirilen uygulama.

Türkiye Sağlık Hizmetleri Kalite ve Akreditasyon Enstitüsü (TÜSKA) tarafından
yayınlanan akreditasyon standartlarına dayalı; bilgi verme, prosedür hazırlama
ve uygunluk denetimi yapan bir destek uygulaması.

## Üç temel işlev

| İşlev | Ne yapar | Nasıl çalışır |
|---|---|---|
| **Soru-Cevap** | "Mobil uygulamam var, hangi standartlar beni ilgilendirir?" sorusuna standart koduyla, kaynaklı cevap verir | Yapılandırılmış standart verisi üzerinde metadata filtreli RAG (retrieval-augmented generation) |
| **Prosedür Üretimi** | Kullanıcının tarif ettiği hizmet/özelliklere uygun, standart ölçütlerini karşılayan prosedür taslağı çıkarır | Şablon motoru + ilgili standartların ölçütlerinin "uygulama" maddelerine eşlenmesi |
| **Uygunluk Denetimi** | Mevcut bir prosedürü/işleyişi standart ölçütlerine karşı tek tek değerlendirir, kapsama matrisi ve eksik raporu üretir | Ölçüt-ölçüt deterministik değerlendirme döngüsü (serbest sohbet değil) |

## Temel mimari ilke

> **Standartlar önce veri olarak yapılandırılır; dil modeli bu omurganın
> üzerinde çalışır ve asla kaynaksız konuşmaz.**

Standart kitapçığı PDF olarak modele verilmez. Bunun yerine
boyut → bölüm → standart → değerlendirme ölçütü hiyerarşisi bir kere
yapılandırılmış veriye (`data/standartlar/`) dökülür. Her cevap, üretilen her
prosedür maddesi ve her denetim bulgusu bir standart koduna bağlanır.

## Depo yapısı

```
data/
  kaynak/        Yayınlanan resmi standart PDF'i (ham kaynak)
  standartlar/   Parse edilmiş, yapılandırılmış standart verisi (JSON)
scripts/         PDF → JSON parse ve doğrulama araçları
```

## Yol haritası

1. [ ] Resmi standart PDF'inin `data/kaynak/` altına eklenmesi
2. [ ] PDF → yapılandırılmış JSON parse (şema: `data/standartlar/schema.json`)
3. [ ] Parse doğrulaması (standart sayısı, kod bütünlüğü, ölçüt eksiksizliği)
4. [ ] Embedding indeksi + metadata filtreli soru-cevap (CLI/web prototip)
5. [ ] Prosedür şablon motoru
6. [ ] Uygunluk denetim döngüsü ve rapor çıktısı
7. [ ] Mobil/web arayüz

## Model yaklaşımı

- **Embedding (arama):** Türkçe destekli açık modeller — `BAAI/bge-m3` veya
  `intfloat/multilingual-e5-large` (Hugging Face, lokal çalışabilir).
- **Üretim/muhakeme:** Prototip aşamasında API tabanlı güçlü bir model;
  mimari model-bağımsız olduğundan sonradan değiştirilebilir.

## Kaynak

Resmi standart yayını: https://files.tuseb.gov.tr/tuska/files/akreditasyon/2026-06-26-10-00-05.pdf
