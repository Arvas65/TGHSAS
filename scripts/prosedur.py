#!/usr/bin/env python3
"""SAS ölçütlerinden prosedür taslağı üretir.

Konu ifadesi (veya doğrudan standart/bölüm kodları) verildiğinde ilgili
standartları bulur ve DY.1.1'in zorunlu kıldığı doküman kimliğiyle,
"Uygulama" bölümü ölçütlerin uygulama rehberi maddelerinden örülmüş,
her maddesi SAS koduna izlenebilir bir prosedür taslağı (Markdown) yazar.

Taslak bir başlangıç noktasıdır: kuruma özgü işleyiş, sorumlular ve
tanımlar doldurulmadan yürürlüğe konmaz.

Kullanım:
  python3 scripts/prosedur.py "mobil uygulama dijital sağlık" -o taslak.md
  python3 scripts/prosedur.py --kod BYS.2 --kod HB.4
  python3 scripts/prosedur.py --kod BYS          # bölümün tamamı
"""
import argparse
import json
import re
from datetime import date
from pathlib import Path

from sorgula import VERI, tokenize, score


def load():
    return json.loads(Path(VERI).read_text("utf-8"))


def iter_standards(data):
    for b in data["boyutlar"]:
        for bl in b["bolumler"]:
            for s in bl["standartlar"]:
                yield b, bl, s


def find_by_codes(data, kodlar):
    """Kod listesi: 'BYS' (bölümün tümü) veya 'BYS.2' (tek standart)."""
    secim = []
    for kod in kodlar:
        # Türkçe büyük harf: 'iob' → 'İOB' (upper() 'i'yi 'I' yapar, düzelt)
        kod = kod.strip().replace("i", "İ").upper()
        hit = False
        for b, bl, s in iter_standards(data):
            if s["kod"] == kod or bl["kod"] == kod:
                secim.append((b, bl, s))
                hit = True
        if not hit:
            raise SystemExit(f"kod bulunamadı: {kod}")
    return secim


def find_by_query(data, sorgu, n):
    q = tokenize(sorgu)
    puanli = []
    for b, bl, s in iter_standards(data):
        p = score(q, s["metin"], 2.0) + score(q, bl["ad"], 1.5)
        for c in s["olcutler"]:
            p += score(q, c["metin"], 1.0) + score(q, c["rehberlik"], 0.4)
        if p > 0:
            puanli.append((p, b, bl, s))
    puanli.sort(key=lambda x: -x[0])
    return [(b, bl, s) for _, b, bl, s in puanli[:n]]


def rehberlik_maddeleri(c):
    """Rehberlik metnini madde listesine çevir: (seviye, metin) çiftleri.
    İlk satır ölçüt metninin tekrarıysa atlanır."""
    maddeler = []
    current = None  # (seviye, parça listesi)
    for line in c["rehberlik"].splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith("»"):
            if current:
                maddeler.append((current[0], " ".join(current[1])))
            current = (0, [line.lstrip("» ").strip()])
        elif line.startswith("•"):
            if current:
                maddeler.append((current[0], " ".join(current[1])))
            current = (1, [line.lstrip("• ").strip()])
        elif current:
            current[1].append(line)
        # başlıksız ilk satır(lar): ölçüt metninin tekrarı → atla
    if current:
        maddeler.append((current[0], " ".join(current[1])))
    return maddeler


def bkz_referanslari(secim):
    refs = set()
    for _, _, s in secim:
        metinler = [s["rehberlik"]] + [c["rehberlik"] for c in s["olcutler"]]
        for t in metinler:
            refs.update(re.findall(r"[Bb]kz\.\s*([^)\n]+)", t))
    return sorted(r.strip().rstrip(".") for r in refs if len(r.strip()) > 3)


def uret(secim, baslik):
    bugun = date.today().strftime("%d.%m.%Y")
    kodlar = ", ".join(s["kod"] for _, _, s in secim)
    L = []
    L.append(f"# {baslik}")
    L.append("")
    L.append("<!-- Doküman kimliği: SAS DY.1.1 asgari içerik gereğidir -->")
    L.append("| | |")
    L.append("|---|---|")
    L.append(f"| **Doküman Adı** | {baslik} |")
    L.append("| **Doküman Kodu** | `PR.___` |")
    L.append(f"| **Yayın Tarihi** | {bugun} _(taslak)_ |")
    L.append("| **Revizyon No / Tarihi** | 00 / — |")
    L.append("| **Sayfa** | _/_ |")
    L.append("| **Hazırlayan** | ___ |")
    L.append("| **Kontrol Eden** | ___ |")
    L.append("| **Onaylayan** | ___ |")
    L.append("")
    L.append("## 1. Amaç")
    L.append("")
    L.append("> _İlgili SAS bölümlerinin amaçlarından uyarlayın:_")
    L.append(">")
    gorulen = set()
    for _, bl, _ in secim:
        if bl["kod"] in gorulen:
            continue
        gorulen.add(bl["kod"])
        maddeler = [p.strip() for p in bl["amac"].split("»") if p.strip()]
        # ilk parça "Bu bölümün amacı:" girişidir, madde değildir
        for m in maddeler[1:4]:
            L.append(f"> - {m}")
    L.append("")
    L.append("## 2. Kapsam")
    L.append("")
    L.append("> _Bu prosedürün uygulandığı birimleri/süreçleri yazın._")
    L.append("")
    L.append("## 3. Dayanak")
    L.append("")
    L.append(f"TÜSKA SAS Hastane Seti v4.0/2025 — {kodlar}")
    L.append("")
    L.append("## 4. Tanımlar ve Kısaltmalar")
    L.append("")
    L.append("> _Prosedürde geçen terimleri tanımlayın._")
    L.append("")
    L.append("## 5. Sorumlular")
    L.append("")
    L.append("> _Aşağıdaki uygulama maddelerinde 'sorumlular belirlenmelidir' "
             "denilen her nokta için unvan/birim yazın._")
    L.append("")
    L.append("## 6. Uygulama")
    L.append("")
    say = 0
    for _, bl, s in secim:
        say += 1
        L.append(f"### 6.{say}. {s['metin']}  \n**[SAS {s['kod']}]**")
        L.append("")
        for c in s["olcutler"]:
            L.append(f"#### {c['metin']}  \n**[SAS {c['kod']}]**")
            L.append("")
            maddeler = rehberlik_maddeleri(c)
            if not maddeler:
                L.append("- > _Bu ölçütün kurumunuzdaki işleyişini yazın._")
            for seviye, m in maddeler:
                L.append(f"{'  ' * seviye}- {m}")
            L.append("")
    L.append("## 7. İlgili Dokümanlar")
    L.append("")
    refs = bkz_referanslari(secim)
    if refs:
        L.append("_Rehberlikte atıf yapılan alanlar (ilgili prosedür/talimatları "
                 "burada listeleyin):_")
        for r in refs[:15]:
            L.append(f"- {r}")
    else:
        L.append("> _İlgili form, talimat ve prosedürleri listeleyin._")
    L.append("")
    L.append("## 8. Revizyon Geçmişi")
    L.append("")
    L.append("| Rev. No | Tarih | Açıklama |")
    L.append("|---|---|---|")
    L.append(f"| 00 | {bugun} | İlk yayın (taslak) |")
    L.append("")
    L.append("## Ek A — SAS Kapsama Tablosu")
    L.append("")
    L.append("| Ölçüt | Konu | Prosedür Bölümü |")
    L.append("|---|---|---|")
    say = 0
    for _, bl, s in secim:
        say += 1
        for c in s["olcutler"]:
            L.append(f"| {c['kod']} | {c['metin'][:70]} | 6.{say} |")
    L.append("")
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("sorgu", nargs="?", help="konu ifadesi")
    ap.add_argument("--kod", action="append", default=[],
                    help="standart (BYS.2) veya bölüm (BYS) kodu; tekrarlanabilir")
    ap.add_argument("-n", type=int, default=3,
                    help="sorguyla seçilecek standart sayısı")
    ap.add_argument("--baslik", help="doküman başlığı")
    ap.add_argument("-o", "--cikti", help="çıktı dosyası (.md)")
    args = ap.parse_args()

    data = load()
    if args.kod:
        secim = find_by_codes(data, args.kod)
    elif args.sorgu:
        secim = find_by_query(data, args.sorgu, args.n)
    else:
        raise SystemExit("konu ifadesi veya --kod verin")
    if not secim:
        raise SystemExit("eşleşen standart yok")

    print("Seçilen standartlar:")
    for _, bl, s in secim:
        print(f"  [{s['kod']}] {bl['ad']}: {s['metin'][:70]}")

    baslik = args.baslik or (
        f"{secim[0][1]['ad']} Prosedürü" if len(secim) == 1
        else (args.sorgu or "Prosedür").title() + " Prosedürü"
    )
    md = uret(secim, baslik)
    if args.cikti:
        Path(args.cikti).write_text(md, "utf-8")
        print(f"yazıldı: {args.cikti}")
    else:
        print()
        print(md)


if __name__ == "__main__":
    main()
