"""
The central authority file for families: authority/families.tsv, beside individuals.tsv (Emma, 2026-11-27: "The family
IDs are also stable. So both of these count"; the place, 2026-11-28: "Yeah do both").

One row per emma-ancestry.ged FAM (@SF@), with a UUID derived from its @SF@ id, so every run gives the same one (the
standard UUID form, globally unique, no ordering). Columns: uuid, redirect ("-": none yet), emma_ancestry (the @SF@),
then the husband and the wife as their @S@ ids and their individual UUIDs from individuals.tsv (blank where the
individual has none), and the children's @S@ ids.

    python authority/build_families.py           writes authority/families.tsv and prints the report
Stdlib only.
"""
import collections
import csv
import re
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ANCESTRY = ROOT / "Gaiad" / "ancestry" / "emma-ancestry.ged"
INDIVIDUALS = Path(__file__).resolve().parent / "individuals.tsv"
OUT = Path(__file__).resolve().parent / "families.tsv"
NS = uuid.uuid5(uuid.NAMESPACE_URL, "https://order.life/authority/family/")
COLUMNS = ["uuid", "redirect", "emma_ancestry", "husband", "husband_uuid", "wife", "wife_uuid", "children"]

person = {}
for r in csv.DictReader(open(INDIVIDUALS, encoding="utf-8"), delimiter="\t"):
    for x in filter(None, r["emma_ancestry"].split("|")):
        person[x] = r["uuid"]

fams, cur = {}, None
for line in open(ANCESTRY, encoding="utf-8-sig", errors="replace"):
    line = line.rstrip("\n")
    m = re.match(r"0 @(SF\d+)@ FAM", line)
    if m:
        cur = "@" + m.group(1) + "@"
        fams[cur] = {"HUSB": "", "WIFE": "", "CHIL": []}
        continue
    if line.startswith("0 "):
        cur = None
        continue
    if cur:
        m = re.match(r"1 (HUSB|WIFE|CHIL) (@S\d+@)", line)
        if m:
            if m.group(1) == "CHIL":
                fams[cur]["CHIL"].append(m.group(2))
            else:
                fams[cur][m.group(1)] = m.group(2)

report = collections.Counter()
with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
    w = csv.writer(fh, delimiter="\t", lineterminator="\n")
    w.writerow(COLUMNS)
    for f in sorted(fams, key=lambda x: int(x[3:-1])):
        h, wf = fams[f]["HUSB"], fams[f]["WIFE"]
        for who in (h, wf):
            if who:
                report["spouses with an individual UUID" if who in person else "spouses with no individual UUID"] += 1
        w.writerow([str(uuid.uuid5(NS, "emma-ancestry " + f)), "-", f, h, person.get(h, ""), wf, person.get(wf, ""),
                    "|".join(fams[f]["CHIL"])])
print(f"{len(fams)} families -> {OUT.relative_to(ROOT)}")
for k, v in sorted(report.items()):
    print(f"  {k}: {v}")
