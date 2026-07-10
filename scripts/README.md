# Parse ve Doğrulama Araçları

## parse_sas.py

`Sas.pdf` (TÜSKA SAS Hastane Seti v4.0/2025) → `data/standartlar/sas-hastane-v4.json`

```
pip install pymupdf
python3 scripts/parse_sas.py
```

Çıktı: 8 boyut, 31 bölüm, 87 standart, 395 ölçüt; her ölçüte "Standart
Gereklilikleri" uygulama rehberi bağlı.

Kitapta standartlar iki kez basılıdır (özet liste + kılavuzlu detay bölümleri);
betik ikisini de parse edip birleştirir ve kod kümelerini çapraz doğrular.
Bilinen dizgi hataları (İOB sayfasında bozuk okuma sırası, HGH bölümünde yanlış
boyut başlığı, `ADY. 1.7` / `KAH.1.` / `(ODH` yazımları) betik içinde belgelidir
ve tolere edilir.

## Doğrulama ilkeleri

Parse çıktısı **körlemesine kabul edilmez**. Her çalıştırmada:

1. **Sayım kontrolü** — çıkan boyut/bölüm/standart/ölçüt sayıları kitapçığın
   içindekiler tablosuyla karşılaştırılır.
2. **Kod bütünlüğü** — standart kodları kesintisiz sıralı mı (KKU01, KKU02, ...)?
   Atlanan kod, parse hatasının en güvenilir işaretidir.
3. **Rastgele örneklem** — 10-15 standart PDF ile göz kontrolünden geçirilir.

Parse betikleri, kaynak PDF depoya eklendikten ve gerçek sayfa düzeni
incelendikten sonra yazılır — düzeni görmeden yazılan parser çöptür.
