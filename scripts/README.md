# Araçlar

## sorgula.py — standart arama

```
python3 scripts/sorgula.py "bilgi güvenliği kişisel veri"
python3 scripts/sorgula.py --rehberlik -n 5 "yangın tatbikat"
```

Eşleşen ölçütleri standart koduyla listeler; `--rehberlik` uygulama
maddelerini de döker.

## prosedur.py — prosedür taslağı üretimi

```
python3 scripts/prosedur.py --kod BYS.2 --baslik "Bilgi Güvenliği Prosedürü" -o taslak.md
python3 scripts/prosedur.py "mobil uygulama hasta bilgilendirme" -n 3
```

Seçilen standartlardan, DY.1.1'in zorunlu doküman kimliği alanlarını taşıyan
ve "Uygulama" bölümü ölçüt rehberliklerinden örülen, her maddesi SAS koduna
izlenebilir bir Markdown taslak üretir. Sonunda SAS kapsama tablosu (Ek A)
bulunur. Taslak, kuruma özgü bilgiler doldurulmadan yürürlüğe konmaz.

## denetle.py — uygunluk denetimi

```
python3 scripts/denetle.py prosedurum.md --kod BYS.2 -o rapor.md
python3 scripts/denetle.py prosedurum.md --kod BYS --kod DY.1
python3 scripts/denetle.py prosedurum.md --kod BYS.2 --kuru   # modelsiz ön kontrol
```

Kapsamdaki her ölçütü tek tek "bu metinde karşılanıyor mu?" sorusuyla
değerlendirir; ✅/⚠️/❌ kapsama matrisi ve eksikler için öneri raporu üretir.
LLM modunda değerlendirmeyi `config.json`'daki model yapar; `--kuru` modu
yalnız kaba kelime örtüşmesine bakar ve ortak terminoloji kullanan
metinlerde iyimser sonuç verebilir — denetim yerine geçmez.

## llm.py — model-bağımsız LLM katmanı

Uygulama modele koddan değil `config.json`'dan bağlanır. Kurulum:

```
cp config.ornek.json config.json    # sonra bir sağlayıcı seç
```

| Sağlayıcı | Gereksinim |
|---|---|
| `ollama` | Yerelde `ollama serve` + indirilmiş bir model (örn. `ollama pull qwen2.5:7b`) |
| `huggingface` | `HF_TOKEN` ortam değişkeni |
| `anthropic` | `ANTHROPIC_API_KEY` ortam değişkeni |
| `openai` | `OPENAI_API_KEY` (veya `base_url` + `api_key_env` ile Groq/Together/vLLM gibi her OpenAI-uyumlu uç) |

Hızlı deneme: `python3 scripts/llm.py "merhaba"` — aktif yapılandırmayı
gösterir ve modele sorar. Dış bağımlılık yoktur (standart kütüphane).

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
