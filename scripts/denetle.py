#!/usr/bin/env python3
"""Prosedür/işleyiş metnini SAS ölçütlerine karşı denetler.

Serbest sohbet değil, deterministik döngü: kapsamdaki her ölçüt tek tek
"bu metinde karşılanıyor mu?" sorusuyla değerlendirilir ve sonuç bir
kapsama matrisi + eksik raporu olarak yazılır.

  ✅ karsilaniyor   — ölçütün gerekleri metinde açıkça var
  ⚠️ kismen         — kısmen var ya da belirsiz
  ❌ karsilanmiyor  — metinde karşılığı yok

İki mod:
  - LLM modu (varsayılan): config.json'daki model her standardın
    ölçütlerini gerekçe ve kanıtla değerlendirir (bkz. scripts/llm.py).
  - --kuru: model gerektirmeyen kaba anahtar kelime ön kontrolü.
    Yalnız hızlı fikir verir; denetim yerine geçmez.

Kullanım:
  python3 scripts/denetle.py prosedur.md --kod BYS.2
  python3 scripts/denetle.py prosedur.md --kod BYS --kod DY.1 -o rapor.md
  python3 scripts/denetle.py prosedur.md --kod BYS.2 --kuru
"""
import argparse
import json
from datetime import date
from pathlib import Path

from prosedur import find_by_codes, load
from sorgula import tokenize, token_match

DURUM_SIMGE = {"karsilaniyor": "✅", "kismen": "⚠️", "karsilanmiyor": "❌"}

SISTEM = """Sen TÜSKA Sağlıkta Akreditasyon Standartları (SAS) konusunda uzman
bir denetçisin. Sana bir kurumun prosedür/işleyiş metni ile SAS değerlendirme
ölçütleri verilecek. Her ölçüt için metni değerlendir:

- "karsilaniyor": ölçütün gerekleri metinde açıkça ve yeterince yer alıyor
- "kismen": kısmen yer alıyor veya çok genel/belirsiz ifade edilmiş
- "karsilanmiyor": metinde karşılığı yok

Katı ol: bir gereklilik metinde açıkça yazmıyorsa var sayma. Kanıt olarak
metinden kısa alıntı ver. Eksikler için somut, uygulanabilir öneri yaz."""


def llm_degerlendir(std, prosedur_metni):
    """Bir standardın tüm ölçütlerini tek LLM çağrısında değerlendir."""
    from llm import json_sor

    olcut_blok = "\n".join(
        f"- {c['kod']}: {c['metin']}\n  Uygulama rehberi:\n"
        + "\n".join(f"    {satir}" for satir in c["rehberlik"].splitlines()[:25])
        for c in std["olcutler"]
    )
    soru = f"""DEĞERLENDİRİLECEK STANDART: {std['kod']} — {std['metin']}

ÖLÇÜTLER:
{olcut_blok}

KURUMUN PROSEDÜR METNİ:
---
{prosedur_metni}
---

Her ölçüt için şu şemada bir JSON döndür:
{{"sonuclar": [{{"kod": "...", "durum": "karsilaniyor|kismen|karsilanmiyor",
"kanit": "metinden kısa alıntı veya boş", "eksik": "eksikse somut öneri, yoksa boş"}}]}}"""

    yanit = json_sor(SISTEM, soru, max_tokens=4096)
    sonuc = {s["kod"]: s for s in yanit.get("sonuclar", [])}
    # modelin atladığı ölçüt olursa belirsiz say
    for c in std["olcutler"]:
        if c["kod"] not in sonuc:
            sonuc[c["kod"]] = {
                "kod": c["kod"], "durum": "kismen",
                "kanit": "", "eksik": "model bu ölçütü değerlendirmedi",
            }
    return sonuc


# SAS metinlerinde her ölçütte geçen kalıp kelimeler — kuru modda ayırt
# edicilikleri sıfırdır, örtüşme hesabından çıkarılır (5 harflik gövde)
KALIP_GOVDELER = {
    "ilişk", "yönel", "süreç", "kural", "tanım", "düzen", "yapıl",
    "sağla", "edilm", "belir", "gerek", "asgar", "olmal", "bulun",
    "kapsa", "uygun", "işley", "oluşt", "alınm", "veril",
}


def kuru_degerlendir(std, prosedur_metni):
    """Model gerektirmeyen kaba ön kontrol: kelime örtüşmesine bakar."""
    metin_kelimeler = set(tokenize(prosedur_metni))
    sonuc = {}
    for c in std["olcutler"]:
        hedef = [t for t in tokenize(c["metin"])
                 if t[:5] not in KALIP_GOVDELER]
        if len(hedef) < 2:
            sonuc[c["kod"]] = {
                "kod": c["kod"], "durum": "kismen",
                "kanit": "ölçüt metni ayırt edici kelime içermiyor",
                "eksik": "kaba kontrol yetersiz — LLM modunda değerlendirin",
            }
            continue
        isabet = sum(
            1 for q in hedef
            if any(token_match(q, w) for w in metin_kelimeler)
        )
        oran = isabet / max(len(hedef), 1)
        durum = ("karsilaniyor" if oran >= 0.85
                 else "kismen" if oran >= 0.5 else "karsilanmiyor")
        sonuc[c["kod"]] = {
            "kod": c["kod"], "durum": durum,
            "kanit": f"kelime örtüşmesi %{oran * 100:.0f}",
            "eksik": "" if durum == "karsilaniyor"
            else "kaba kontrol — LLM modunda doğrulayın",
        }
    return sonuc


def rapor(dosya, secim, tum_sonuclar, mod_adi):
    L = []
    L.append("# SAS Uygunluk Denetim Raporu")
    L.append("")
    L.append(f"- **Denetlenen doküman:** `{dosya}`")
    L.append(f"- **Kapsam:** {', '.join(s['kod'] for _, _, s in secim)}")
    L.append(f"- **Tarih:** {date.today().isoformat()}")
    L.append(f"- **Değerlendirme:** {mod_adi}")
    L.append("")

    sayac = {"karsilaniyor": 0, "kismen": 0, "karsilanmiyor": 0}
    L.append("## Kapsama Matrisi")
    L.append("")
    L.append("| Ölçüt | Durum | Konu |")
    L.append("|---|:---:|---|")
    for _, _, std in secim:
        sonuclar = tum_sonuclar[std["kod"]]
        for c in std["olcutler"]:
            r = sonuclar[c["kod"]]
            sayac[r["durum"]] += 1
            L.append(
                f"| {c['kod']} | {DURUM_SIMGE[r['durum']]} | {c['metin'][:80]} |"
            )
    L.append("")
    toplam = sum(sayac.values())
    L.append(
        f"**Özet:** {toplam} ölçüt — "
        f"✅ {sayac['karsilaniyor']} karşılanıyor, "
        f"⚠️ {sayac['kismen']} kısmen, "
        f"❌ {sayac['karsilanmiyor']} karşılanmıyor."
    )
    L.append("")

    bulgular = []
    for _, _, std in secim:
        for c in std["olcutler"]:
            r = tum_sonuclar[std["kod"]][c["kod"]]
            if r["durum"] != "karsilaniyor":
                bulgular.append((c, r))
    if bulgular:
        L.append("## Bulgular ve Öneriler")
        L.append("")
        for c, r in bulgular:
            L.append(f"### {DURUM_SIMGE[r['durum']]} {c['kod']}")
            L.append("")
            L.append(f"**Ölçüt:** {c['metin']}")
            if r.get("kanit"):
                L.append(f"**Gözlem:** {r['kanit']}")
            if r.get("eksik"):
                L.append(f"**Öneri:** {r['eksik']}")
            L.append("")
    else:
        L.append("Tüm ölçütler karşılanıyor görünmektedir. 🎉")
        L.append("")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("dosya", help="denetlenecek prosedür metni (.md/.txt)")
    ap.add_argument("--kod", action="append", required=True,
                    help="standart (BYS.2) veya bölüm (BYS) kodu; tekrarlanabilir")
    ap.add_argument("--kuru", action="store_true",
                    help="model kullanmadan kaba anahtar kelime kontrolü")
    ap.add_argument("-o", "--cikti", help="rapor dosyası (.md)")
    args = ap.parse_args()

    prosedur_metni = Path(args.dosya).read_text("utf-8")
    data = load()
    secim = find_by_codes(data, args.kod)

    if args.kuru:
        mod_adi = "KURU MOD — kaba anahtar kelime ön kontrolü (denetim değildir)"
    else:
        from llm import bilgi
        mod_adi = f"LLM: {bilgi()}"

    tum_sonuclar = {}
    for _, _, std in secim:
        print(f"değerlendiriliyor: {std['kod']} ({len(std['olcutler'])} ölçüt)...")
        tum_sonuclar[std["kod"]] = (
            kuru_degerlendir(std, prosedur_metni) if args.kuru
            else llm_degerlendir(std, prosedur_metni)
        )

    md = rapor(args.dosya, secim, tum_sonuclar, mod_adi)
    if args.cikti:
        Path(args.cikti).write_text(md, "utf-8")
        print(f"rapor yazıldı: {args.cikti}")
    else:
        print()
        print(md)


if __name__ == "__main__":
    main()
