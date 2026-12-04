"""
Does authority/individuals.tsv identify people the same way the gaiad.ged build does? The test to pass before anything
is rebuilt on the authority file.

For every INDI of a built gaiad.ged: the authority UUID the build wrote on it (found by legacy number or verse UID)
against the row each of its ids (FamilySearch, Geni, Wikidata; never an old-Wikibase Q) points to in individuals.tsv, where
that id is on one row only, redirects followed. A disagreement means the two resolve that person differently.

    python authority/check_resolution.py <built gaiad.ged>
Prints the counts and writes each disagreement to authority/resolution-check.tsv. Stdlib only.
"""
import collections
import csv
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
rows = list(csv.DictReader(open(HERE / "individuals.tsv", encoding="utf-8"), delimiter="\t"))
by_uuid = {r["uuid"]: r for r in rows}


def final(u):
    seen = set()
    while u in by_uuid and by_uuid[u]["redirect"] not in ("-", "") and u not in seen:
        seen.add(u)
        u = by_uuid[u]["redirect"]
    return u


ids = collections.defaultdict(set)
for r in rows:
    # the ids that identify: FamilySearch, Geni, Wikidata (stored wd:Qn). The old Wikibase's Qs (old_wikibase) are
    # never joined on; in: numbers of the new wiki are checked once that column is filled.
    for c in ("wiki_order_life", "familysearch", "geni", "wikidata"):
        for x in filter(None, r.get(c, "").split("|")):
            ids[x[3:] if x.startswith("wd:") else x].add(final(r["uuid"]))

recs, cur = [], None
for line in open(sys.argv[1], encoding="utf-8"):
    line = line.rstrip("\n")
    if line.startswith("0 "):
        cur = [line] if line.endswith(" INDI") else None
        if cur is not None:
            recs.append(cur)
    elif cur is not None:
        cur.append(line)

report, bad = collections.Counter(), []
for r in recs:
    mine = [r[i - 1][7:].strip() for i, l in enumerate(r) if l == "2 TYPE order.life authority UUID"]
    if not mine:
        report["no authority UUID"] += 1
        continue
    u = final(mine[0])
    keys = [a[7:].strip() for a in r if a.startswith("1 EXID ")]
    agree = disagree = 0
    for k in keys:
        s = ids.get(k)
        if not s or len(s) > 1:
            continue
        if u in s:
            agree += 1
        else:
            disagree += 1
            # a Wikidata EXID is stored wd:Qn (every stored Q carries its namespace; Emma, 2026-11-29)
            kk = "wd:" + k if k[:1] == "Q" and k[1:].isdigit() else k
            bad.append((r[0], next((l[7:] for l in r if l.startswith("1 NAME ")), ""), kk, u, next(iter(s))))
    report["records whose ids all agree" if agree and not disagree else
           "records with an id pointing elsewhere" if disagree else "records with no id to check"] += 1
with open(HERE / "resolution-check.tsv", "w", encoding="utf-8", newline="\n") as fh:
    fh.write("record\tname\tid\tuuid_on_record\tuuid_the_id_points_to\n")
    for b in bad:
        fh.write("\t".join(b) + "\n")
print(f"{len(recs)} records")
for k, v in sorted(report.items()):
    print(f"  {k}: {v}")
print(f"  disagreeing ids: {len(bad)} (authority/resolution-check.tsv)")
