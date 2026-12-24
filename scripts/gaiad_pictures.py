"""The pictures beside the verse, from Gaiad/pictures.tsv (Gaiad/PICTURES.md). Used by build.py and scripts/build_book.py."""
import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = ROOT / "static" / "gaiad-pictures"


def plain(text):
    return " ".join(re.sub(r"\{\{[cpx]\|(?:[^}|]*\|)?([^}|]+)\}\}", r"\1", re.sub(r"[ \t]*\{\{fn\|[^{}]*\}\}", "", text)).split())


def load_pictures(path=ROOT / "Gaiad" / "pictures.tsv"):
    """{chapter: [row, ...]} in the order of the file."""
    out = {}
    if path.exists():
        with open(path, encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
                r = {k: (v or "").strip() for k, v in r.items()}
                out.setdefault(int(r["chapter"]), []).append(r)
    return out


def place(rows, stanzas):
    """{index of the stanza: [row, ...]}. A row whose words or file are gone is left out, and said so."""
    out, texts = {}, [plain(s) for s in stanzas]
    for r in rows:
        i = next((i for i, t in enumerate(texts) if plain(r["verse"]) in t), None) if r["verse"] else None
        if i is None or not (FILES / r["file"]).exists():
            print(f"  [WARN] Gaiad picture left out: chapter {r['chapter']}, {r['file']}: {'no such file' if i is not None else 'the verse is gone'}")
            continue
        out.setdefault(i, []).append(r)
    return out
