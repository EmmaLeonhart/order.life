"""
Write wikibase/analysis/wikidata_primary_names.tsv: for every person in Emma's ancestry with a Wikidata id, the
item's English label (or mul) and the label of its family name (P734). build_gaiad_ged.py makes that label the
primary NAME, with the P734 surname marked: Wikidata's label is generally the better name, and its family-name
item gives the surname.

The labels and P734 come from the caches synoptic/wikidata_names.py writes from the Wikidata store
(wikidata-fresh/out/wikidata/labels.tsv, p734.tsv; research/wikidata-family-name-labels.tsv). Run here; the site
build reads the TSV.

    python wiki-scripts/make_wikidata_primary_names.py
"""
import csv
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PARENT = ROOT.parent
ANCESTRY = ROOT / "Gaiad" / "ancestry" / "emma-ancestry.ged"
LABELS = PARENT / "wikidata-fresh" / "out" / "wikidata" / "labels.tsv"
P734 = PARENT / "wikidata-fresh" / "out" / "wikidata" / "p734.tsv"
SURNAMES = PARENT / "research" / "wikidata-family-name-labels.tsv"
OUT = ROOT / "wikibase" / "analysis" / "wikidata_primary_names.tsv"
LIVE = PARENT / "research" / "wikidata-p734-live.tsv"
csv.field_size_limit(10 ** 8)


def main():
    want = set()
    for line in ANCESTRY.read_text(encoding="utf-8-sig").splitlines():
        m = re.search(r"wikidata\.org/(?:wiki|entity)/(Q\d+)", line)
        if m:
            want.add(m.group(1))
    labels = {}
    with open(LABELS, encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            if r["qid"] in want:
                labels[r["qid"]] = (r.get("en") or r.get("mul") or "").strip()
    fam = {}
    with open(P734, encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            if r["qid"] in want:
                fam.setdefault(r["qid"], r["p734"])
    sur = {}
    with open(SURNAMES, encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh, delimiter="\t"):
            sur[r["qid"]] = r["label"]
    # P734 fetched live from Wikidata where the cache has none (scripts/fetch_p734_live.py in the superproject);
    # the cache wins where it has one.
    live = {}
    if LIVE.exists():
        with open(LIVE, encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh, delimiter="\t"):
                if r["family_name"]:
                    live[r["qid"]] = (r["family_name"], r["family_name_qid"])
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        # family_name_qid: the family-name item itself, wd:-prefixed (every stored Q carries its namespace); the GEDCOM
        # writes it bare as SURN's level-3 _QID (Emma, 2026-11-30: "Everything here is intentional").
        f.write("qid\tlabel\tfamily_name\tfamily_name_qid\n")
        for q in sorted(want):
            lb = labels.get(q, "")
            if lb:
                fq = fam.get(q, "")
                name = sur.get(fq, "")
                if not name and q in live:
                    name, fq = live[q]
                f.write(f"wd:{q}\t{lb}\t{name}\t{('wd:' + fq) if name and fq else ''}\n")
    print(f"{len(want)} Wikidata ids in the ancestry, {sum(1 for q in want if labels.get(q))} with a label -> {OUT}")


if __name__ == "__main__":
    sys.exit(main())
