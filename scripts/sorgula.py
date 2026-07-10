#!/usr/bin/env python3
"""SAS standartlarında anahtar kelime araması — ilk prototip.

Yapılandırılmış veri (data/standartlar/sas-hastane-v4.json) üzerinde
Türkçe'ye duyarlı basit skorlamayla arama yapar; eşleşen ölçütleri
standart koduyla listeler. Embedding/LLM katmanı gelene kadar hem işe
yarar bir araç hem de veri omurgasının tatbikatıdır.

Kullanım:
  python3 scripts/sorgula.py "mobil uygulama hasta bilgilendirme"
  python3 scripts/sorgula.py -n 15 "yangın tatbikat"
"""
import argparse
import json
import re
from pathlib import Path

VERI = Path(__file__).parent.parent / "data/standartlar/sas-hastane-v4.json"

TR_MAP = str.maketrans("IİÇĞÖŞÜ", "ıiçğöşü")


def tr_lower(s: str) -> str:
    return s.translate(TR_MAP).lower()


def tokenize(s: str) -> list[str]:
    return re.findall(r"[a-zçğıiöşü]{3,}", tr_lower(s))


def token_match(q: str, w: str) -> bool:
    """Gövde eşleşmesi: biri diğerinin öneki (Türkçe ekleri kabaca yutar)."""
    if len(q) >= 5 or len(w) >= 5:
        return w.startswith(q[:5]) or q.startswith(w[:5])
    return q == w


def score(q_tokens: list[str], text: str, weight: float) -> float:
    words = tokenize(text)
    hits = sum(1 for q in q_tokens if any(token_match(q, w) for w in words))
    return weight * hits / max(len(q_tokens), 1)


def load_records():
    data = json.loads(VERI.read_text("utf-8"))
    for b in data["boyutlar"]:
        for bl in b["bolumler"]:
            for s in bl["standartlar"]:
                for c in s["olcutler"]:
                    yield {
                        "kod": c["kod"],
                        "olcut": c["metin"],
                        "rehberlik": c["rehberlik"],
                        "standart": s["metin"],
                        "bolum": bl["ad"],
                        "boyut": b["ad"],
                    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("sorgu", help="aranacak ifade")
    ap.add_argument("-n", type=int, default=10, help="sonuç sayısı")
    ap.add_argument("--rehberlik", action="store_true",
                    help="eşleşenlerin uygulama rehberini de yazdır")
    args = ap.parse_args()

    q = tokenize(args.sorgu)
    if not q:
        raise SystemExit("sorgu en az bir anlamlı kelime içermeli")

    sonuclar = []
    for r in load_records():
        puan = (
            score(q, r["olcut"], 3.0)
            + score(q, r["standart"], 2.0)
            + score(q, r["bolum"], 1.5)
            + score(q, r["rehberlik"], 1.0)
        )
        if puan > 0:
            sonuclar.append((puan, r))
    sonuclar.sort(key=lambda x: -x[0])

    if not sonuclar:
        print("eşleşme yok")
        return
    for puan, r in sonuclar[: args.n]:
        print(f"[{r['kod']}] ({puan:.2f})  {r['boyut']} → {r['bolum']}")
        print(f"  Standart: {r['standart']}")
        print(f"  Ölçüt   : {r['olcut']}")
        if args.rehberlik and r["rehberlik"]:
            for line in r["rehberlik"].splitlines():
                print(f"    {line}")
        print()


if __name__ == "__main__":
    main()
