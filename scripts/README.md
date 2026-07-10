# Parse ve Doğrulama Araçları

## Boru hattı (pipeline)

```
data/kaynak/*.pdf
   │  1. metin çıkarımı (pdfplumber / pymupdf — PDF metin katmanına göre seçilir)
   ▼
ara ham metin
   │  2. yapısal ayrıştırma (boyut/bölüm/standart/ölçüt kodlarına göre)
   ▼
data/standartlar/*.json  (şema: data/standartlar/schema.json)
   │  3. doğrulama
   ▼
doğrulama raporu
```

## Doğrulama ilkeleri

Parse çıktısı **körlemesine kabul edilmez**. Her çalıştırmada:

1. **Sayım kontrolü** — çıkan boyut/bölüm/standart/ölçüt sayıları kitapçığın
   içindekiler tablosuyla karşılaştırılır.
2. **Kod bütünlüğü** — standart kodları kesintisiz sıralı mı (KKU01, KKU02, ...)?
   Atlanan kod, parse hatasının en güvenilir işaretidir.
3. **Rastgele örneklem** — 10-15 standart PDF ile göz kontrolünden geçirilir.

Parse betikleri, kaynak PDF depoya eklendikten ve gerçek sayfa düzeni
incelendikten sonra yazılır — düzeni görmeden yazılan parser çöptür.
