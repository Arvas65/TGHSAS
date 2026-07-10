#!/usr/bin/env python3
"""SAS Hastane Seti PDF'ini yapılandırılmış JSON'a çevirir.

Kaynak: Sas.pdf (TÜSKA SAS Hastane Seti v4.0/2025, 418 sayfa)
Çıktı:  data/standartlar/sas-hastane-v4.json  (şema: data/standartlar/schema.json)

Kitapta standartlar İKİ kez yer alır:
  A) Özet liste (yaklaşık kitap s.15-70): yalnız standart/ölçüt tabloları
  B) Detay bölümleri (s.71+): tablolar + Genel Bilgi + Amaç + Standart
     Gereklilikleri (ölçüt bazında uygulama rehberi)

Strateji:
  - Bölüm → boyut eşlemesi A'dan alınır (B'de HGH bölümünün boyut başlığı
    hatalı basılmıştır: "BOYUT 1" yazar, doğrusu BOYUT 3'tür).
  - İskelet ve tablo metinleri A'dan, kılavuz katmanları (Genel Bilgi, Amaç,
    Standart Gereklilikleri) B'den alınır; eksik kodlar karşılıklı tamamlanır.
  - Kod satırları bulundukları sayfaya değil, kod öneklerine göre bölümlere
    bağlanır: bazı sayfalarda (örn. İOB açılışı) PDF metin katmanı yanlış
    okuma sırası verir, satır komşuluğuna güvenilemez.

Bilinen dizgi hataları ve toleranslar:
  - "KAH.1."   → kod sonunda fazladan nokta
  - "ADY. 1.7" → kod içinde boşluk (özet listede bu satır "1.7." olarak
    öneksiz basılmıştır; ADY.1.7 detaydan tamamlanır)
  - "(ODH"     → bölüm adında kapanış parantezi metin katmanına çıkmamış

Kullanım: python3 scripts/parse_sas.py [Sas.pdf]
"""
import json
import re
import sys
import unicodedata
from pathlib import Path

import fitz  # pymupdf

UPPER_TR = "A-ZÇĞİÖŞÜ"
RE_STD_CODE = re.compile(rf"^([{UPPER_TR}]{{2,6}})\.\s?(\d{{1,2}})\.?\s*$")
RE_CRIT_CODE = re.compile(
    rf"^([{UPPER_TR}]{{2,6}})\.\s?(\d{{1,2}})\.\s?(\d{{1,2}})\.?\s*$"
)
RE_BOYUT = re.compile(r"^BOYUT\s+(\d+)\s*$")
RE_BOLUM = re.compile(r"^Bölüm\s+(\d+)\s*$")
# kapanış parantezi bazı sayfalarda metin katmanına çıkmıyor → ")?"
RE_BOLUM_AD = re.compile(rf"^(.+?)\s*\(([{UPPER_TR}]{{2,6}})\)?\s*$")
RE_PAGE_HEADER = re.compile(r"^(Bölüm \d+:|Boyut \d+:)")
RE_PAGE_NO = re.compile(r"^\d{1,3}$")
RE_STD_ROW = re.compile(r"^Standart\s+\d+\s*$")
DROP_LINES = {"Standartlar", "Kılavuz",
              "Sağlıkta Akreditasyon Standartları Hastane Seti"}
TABLE_HEADERS = {"Kod", "Değerlendirme Ölçütü"}


def norm(s: str) -> str:
    s = unicodedata.normalize("NFC", s)
    s = s.replace("­", "")  # soft hyphen
    s = re.sub(r"[ \t\xa0]+", " ", s)
    return s.strip()


def page_lines(page) -> list[str]:
    """Sayfa satırları; sayfa numarası, tekrar eden üstbilgi ve
    kenar sekmeleri atılır."""
    lines = [norm(l) for l in page.get_text().splitlines()]
    out = []
    for i, l in enumerate(lines):
        if not l:
            continue
        if i < 4 and RE_PAGE_NO.match(l):
            continue
        if RE_PAGE_HEADER.match(l) or l in DROP_LINES:
            continue
        out.append(l)
    return out


def read_opener(lines: list[str], i: int):
    """i konumunda bölüm açılışı ('BOYUT n' / ad / 'Bölüm m' / ad '(KOD)')
    arar. Dönüş: ('bolum', boyut_no, boyut_ad, bolum_no, ad, kod, sonraki_i)
    veya ('divider', boyut_no, sonraki_i) veya None."""
    m = RE_BOYUT.match(lines[i])
    if not m:
        return None
    boyut_no = int(m.group(1))
    j = i + 1
    boyut_ad_parts = []
    while j < len(lines) and j <= i + 4 and not RE_BOLUM.match(lines[j]):
        boyut_ad_parts.append(lines[j])
        j += 1
    if j >= len(lines) or not RE_BOLUM.match(lines[j]):
        return ("divider", boyut_no, j)  # bölümsüz BOYUT: ayraç sayfası
    bolum_no = int(RE_BOLUM.match(lines[j]).group(1))
    j += 1
    # bölüm adı 1-3 satıra bölünebilir; '(' içeren satıra dek biriktir
    ad_parts = []
    while j < len(lines) and len(ad_parts) < 3:
        ad_parts.append(lines[j])
        j += 1
        cand = " ".join(ad_parts)
        if "(" in cand:
            m2 = RE_BOLUM_AD.match(cand)
            if m2:
                return ("bolum", boyut_no, " ".join(boyut_ad_parts),
                        bolum_no, m2.group(1), m2.group(2), j)
            break
    return None


def collect_lines(doc, start: int, end: int) -> list[str]:
    lines = []
    for i in range(start, end):
        lines.extend(page_lines(doc[i]))
    return lines


def parse_section(lines):
    """Satır akışını {bölüm_kodu: bölüm} yapısına çevirir.

    Kod satırları öneklerine göre bölümlere bağlanır; 'Genel Bilgi' ve
    'Amaç' gibi başlıksız metinler en son görülen bölüm açılışına yazılır.
    """
    bolumler: dict[str, dict] = {}
    std_index: dict[str, dict] = {}
    crit_index: dict[str, dict] = {}

    def get_std(kod: str, bolum_kodu: str):
        """Standart nesnesini bul; yoksa (sayfa sırası bozuk olabilir)
        yer tutucu olarak oluştur."""
        if kod not in std_index:
            std = {"kod": kod, "metin": "", "olcutler": [], "rehberlik": ""}
            std_index[kod] = std
            if bolum_kodu in bolumler:
                bolumler[bolum_kodu]["standartlar"].append(std)
        return std_index[kod]

    bolum = None          # kılavuz metinleri için aktif bölüm
    mode = None           # std_text | crit_text | genel | amac | gereklilik
    text_target = None    # std_text/crit_text modunda metin eklenecek nesne
    gerek_target = None   # gereklilik modunda rehberlik eklenecek nesne

    i, n = 0, len(lines)
    while i < n:
        l = lines[i]

        opener = read_opener(lines, i)
        if opener:
            if opener[0] == "divider":
                i = opener[2]
            else:
                _, boyut_no, boyut_ad, bolum_no, ad, kod, j = opener
                if kod not in bolumler:
                    bolumler[kod] = {
                        "no": bolum_no, "ad": ad, "kod": kod,
                        "boyut_no": boyut_no, "boyut_ad": boyut_ad,
                        "genel_bilgi": "", "amac": "", "standartlar": [],
                    }
                    # yer tutucu olarak önceden oluşmuş standartları bağla
                    for skod, s in std_index.items():
                        if skod.split(".")[0] == kod and \
                                s not in bolumler[kod]["standartlar"]:
                            bolumler[kod]["standartlar"].append(s)
                bolum = bolumler[kod]
                i = j
            mode = None
            continue

        if l in TABLE_HEADERS:
            # 'Kod' / 'Değerlendirme Ölçütü' yalnız tablolarda geçer:
            # önceki bölümün gereklilik modundan da güvenle çıkılır
            mode = None
            i += 1
            continue
        if RE_STD_ROW.match(l):
            # 'Standart N' hem tabloda hem gereklilik bölümünde geçer;
            # gereklilik modunu bozmadan yalnız metin modlarını kapat
            if mode in ("std_text", "crit_text"):
                mode = None
            i += 1
            continue

        if l == "Genel Bilgi":
            mode = "genel"
            i += 1
            continue
        if l == "Amaç" and mode in ("genel", None):
            mode = "amac"
            i += 1
            continue
        if l == "Standart Gereklilikleri":
            mode = "gereklilik"
            gerek_target = None
            i += 1
            continue

        m = RE_CRIT_CODE.match(l)
        if m:
            prefix = m.group(1)
            kod = f"{prefix}.{int(m.group(2))}.{int(m.group(3))}"
            std_kod = f"{prefix}.{int(m.group(2))}"
            if mode == "gereklilik":
                gerek_target = crit_index.get(kod)
            else:
                std = get_std(std_kod, prefix)
                if kod not in crit_index:
                    crit = {"kod": kod, "metin": "", "rehberlik": ""}
                    crit_index[kod] = crit
                    std["olcutler"].append(crit)
                text_target = crit_index[kod]
                mode = "crit_text"
            i += 1
            continue

        m = RE_STD_CODE.match(l)
        if m:
            prefix = m.group(1)
            kod = f"{prefix}.{int(m.group(2))}"
            if mode == "gereklilik":
                gerek_target = std_index.get(kod)
            else:
                text_target = get_std(kod, prefix)
                mode = "std_text"
            i += 1
            continue

        # --- düz metin satırları ---
        if mode in ("std_text", "crit_text") and text_target is not None:
            text_target["metin"] = (text_target["metin"] + " " + l).strip()
        elif mode == "genel" and bolum is not None:
            bolum["genel_bilgi"] = (bolum["genel_bilgi"] + " " + l).strip()
        elif mode == "amac" and bolum is not None:
            bolum["amac"] = (bolum["amac"] + " " + l).strip()
        elif mode == "gereklilik" and gerek_target is not None:
            gerek_target["rehberlik"] = \
                (gerek_target["rehberlik"] + "\n" + l).strip()
        i += 1

    return bolumler


def find_sections(doc):
    """(özet_başlangıç, detay_başlangıç, bitiş) PDF indeksleri."""
    compact_start = detail_start = end = None
    last_opener = None
    for i in range(len(doc)):
        lines = page_lines(doc[i])
        if any(RE_BOYUT.match(l) for l in lines):
            if compact_start is None:
                compact_start = i
            last_opener = i
        if compact_start is not None and detail_start is None \
                and "Genel Bilgi" in lines:
            detail_start = last_opener
        if detail_start is not None and lines and lines[0] == "Tanımlar":
            end = i
            break
    if not all(x is not None for x in (compact_start, detail_start)):
        raise SystemExit("bölüm sınırları bulunamadı")
    return compact_start, detail_start, end or len(doc)


def merge(compact: dict, detail: dict) -> dict:
    """Özet (iskelet + tablo metinleri) ile detayı (kılavuz katmanları)
    birleştirir; her iki tarafta da eksik kodlar karşılıklı tamamlanır."""
    data = {
        "set": "TÜSKA SAS Hastane Seti",
        "surum": "v4.0/2025",
        "kaynak": "Sas.pdf",
        "boyutlar": [],
    }
    boyut_map = {}
    for kod, cb in compact.items():
        db = detail.get(kod, cb)
        no, ad = cb["boyut_no"], cb["boyut_ad"]
        if no not in boyut_map:
            boyut_map[no] = {"no": no, "ad": ad, "bolumler": []}
            data["boyutlar"].append(boyut_map[no])

        # standart birleşimi: kod → (özet, detay)
        c_stds = {s["kod"]: s for s in cb["standartlar"]}
        d_stds = {s["kod"]: s for s in db["standartlar"]}
        stds = []
        for skod in sorted(set(c_stds) | set(d_stds),
                           key=lambda k: int(k.split(".")[1])):
            cs, ds = c_stds.get(skod), d_stds.get(skod)
            c_crits = {c["kod"]: c for c in (cs or {}).get("olcutler", [])}
            d_crits = {c["kod"]: c for c in (ds or {}).get("olcutler", [])}
            crits = []
            for ckod in sorted(set(c_crits) | set(d_crits),
                               key=lambda k: int(k.split(".")[2])):
                cc, dc = c_crits.get(ckod), d_crits.get(ckod)
                crits.append({
                    "kod": ckod,
                    "metin": (cc or dc)["metin"] or (dc or cc)["metin"],
                    "rehberlik": (dc or cc or {}).get("rehberlik", ""),
                })
            stds.append({
                "kod": skod,
                "metin": (cs or ds)["metin"] or (ds or cs)["metin"],
                "rehberlik": (ds or cs or {}).get("rehberlik", ""),
                "olcutler": crits,
            })

        boyut_map[no]["bolumler"].append({
            "no": cb["no"],
            "kod": kod,
            "ad": cb["ad"] if "(" not in cb["ad"] else db["ad"],
            "genel_bilgi": db["genel_bilgi"],
            "amac": db["amac"],
            "standartlar": stds,
        })
    return data


def all_codes(bolumler):
    codes = set()
    for b in bolumler.values():
        for s in b["standartlar"]:
            codes.add(s["kod"])
            codes.update(c["kod"] for c in s["olcutler"])
    return codes


def validate(data, compact, detail):
    issues = []
    ca, da = all_codes(compact), all_codes(detail)
    for kod in sorted(ca - da):
        issues.append(f"bilgi: özet listede var, detayda yok: {kod}")
    for kod in sorted(da - ca):
        issues.append(f"bilgi: detayda var, özet listede yok: {kod}")

    n_bolum = n_std = n_crit = n_rehber = 0
    for b in data["boyutlar"]:
        for bl in b["bolumler"]:
            n_bolum += 1
            exp = 1
            for s in bl["standartlar"]:
                n_std += 1
                num = int(s["kod"].split(".")[1])
                if num != exp:
                    issues.append(f"{bl['kod']}: {bl['kod']}.{exp} atlandı")
                exp = num + 1
                cexp = 1
                for c in s["olcutler"]:
                    n_crit += 1
                    if c["rehberlik"]:
                        n_rehber += 1
                    cnum = int(c["kod"].split(".")[2])
                    if cnum != cexp:
                        issues.append(f"{s['kod']}.{cexp} atlandı")
                    cexp = cnum + 1
                    if not c["metin"]:
                        issues.append(f"{c['kod']}: ölçüt metni boş")
                if not s["metin"]:
                    issues.append(f"{s['kod']}: standart metni boş")
                if not s["olcutler"]:
                    issues.append(f"{s['kod']}: hiç ölçüt yok")
            if not bl["genel_bilgi"]:
                issues.append(f"{bl['kod']}: Genel Bilgi boş")
            if not bl["amac"]:
                issues.append(f"{bl['kod']}: Amaç boş")
    print(
        f"boyut: {len(data['boyutlar'])}, bölüm: {n_bolum}, standart: {n_std},"
        f" ölçüt: {n_crit}, rehberlikli ölçüt: {n_rehber}"
    )
    return issues


def main():
    pdf = Path(sys.argv[1] if len(sys.argv) > 1 else "Sas.pdf")
    doc = fitz.open(pdf)
    compact_start, detail_start, end = find_sections(doc)
    print(f"özet liste: pdf idx {compact_start}-{detail_start - 1}, "
          f"detay: {detail_start}-{end - 1}")

    compact = parse_section(collect_lines(doc, compact_start, detail_start))
    detail = parse_section(collect_lines(doc, detail_start, end))
    data = merge(compact, detail)

    issues = validate(data, compact, detail)
    out = Path("data/standartlar/sas-hastane-v4.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")
    print(f"yazıldı: {out}")
    if issues:
        print(f"\n{len(issues)} not/sorun:")
        for s in issues[:40]:
            print(" -", s)


if __name__ == "__main__":
    main()
