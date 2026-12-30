"""
The central authority file for individuals: authority/individuals.tsv, the universal entity resolution of the
genealogy. Every individual gets a durable UUID (the standard, globally unique form, with no ordering); a UUID can
redirect to another. The first column is the UUID (the primary key), the second the UUID it redirects to or the
sentinel "-", and the rest are the other keys, in the order wiki.order.life, FamilySearch, Geni, Wikidata, then any
other id it joins on.

What joins what (nothing is matched by name, position or date; only an id the two records both carry):
  wikibase/analysis/gaiad_legacy_numbers.tsv   one row per legacy number = one individual. Its refn holds the
                                               wiki.order.life Q, its exid the FamilySearch, Geni and Wikidata ids;
                                               for the verse people the legacy number is the tag number
                                               ({{c|4493|Dolly}}) and uid their version-5 UID.
  wikibase/analysis/gaiad_legacy_merges.tsv    "<n> into <m>": n's UUID redirects to m's.
  Gaiad/ancestry/emma-ancestry.ged             each @S@ INDI joins the row that shares one of its ids (REFN Q, EXID
                                               FamilySearch/Geni/Wikidata), only when exactly one row does.

The UUIDs are uuid4, made once and kept in the file: a run reads the existing file first, keeps every UUID it holds
(matched by legacy number) and only adds rows. The values are refreshed from the sources each run.

    python authority/build_individuals.py           writes authority/individuals.tsv and prints the report
Stdlib only.
"""
import collections
import csv
import re
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEGACY = ROOT / "wikibase" / "analysis" / "gaiad_legacy_numbers.tsv"
MERGES = ROOT / "wikibase" / "analysis" / "gaiad_legacy_merges.tsv"
ANCESTRY = ROOT / "Gaiad" / "ancestry" / "emma-ancestry.ged"
OUT = Path(__file__).resolve().parent / "individuals.tsv"
# The new wiki's items (all real individuals): wiki-order-life-items.tsv, written by that repo's
# scripts/wiki_items_authority.py from the forensic reconstruction of how each item was made, gives each in:Q its row:
# a legacy number (= verse tag), a verse UID (a tag newer than the legacy freeze), or a row of its own (untagged items are real people,
# the unnamed generations, never placeholders).
ITEMS = Path(__file__).resolve().parent / "wiki-order-life-items.tsv"
SENTINEL = "-"
# ⛔ NAMESPACED QIDs AND NO OLD WIKIBASE AS IDENTITY (2026-11-29): wd:Q1 = Wikidata, in:Q1 = the new wiki.order.life,
# old:Q1 = the old Wikibase; the old Wikibase's QIDs are never authoritative, never joined on, never carried as identity. Until 2026-11-30 the wiki_order_life
# column held the legacy GEDCOMs' "REFN Qn TYPE order.life", i.e. OLD Wikibase numbers, and @S@ people were joined on
# them. Now: wiki_order_life holds in: numbers of the new wiki only (filled from its own creation records); the old
# numbers sit in old_wikibase as old:Qn and join nothing; wikidata holds wd:Qn.
COLUMNS = ["uuid", "redirect", "wiki_order_life", "familysearch", "geni", "wikidata", "findagrave",
           "gaiad_legacy_number", "gaiad_verse_uid", "emma_ancestry", "old_wikibase", "other"]
JOIN_COLUMNS = ("familysearch", "geni", "wikidata")   # what an @S@ may be joined on; never wiki_order_life or old_wikibase
# findagrave (added 2026-12-30): the Find a Grave memorial id, another external authority beside wikidata. It is NOT a
# JOIN_COLUMN and must not become one: Find a Grave is user-generated, so it is an id we record on an individual we
# have already resolved, never evidence that two records are the same individual. No source table fills it; it is
# written by hand or by the Find a Grave sweep and CARRIED FORWARD here, the way the UUIDs are.
CARRY_COLUMNS = ("findagrave",)

FS_RE = re.compile(r"[0-9A-Z]{4}-[0-9A-Z]{3,4}")
GENI_RE = re.compile(r"6\d{15,18}")
Q_RE = re.compile(r"Q\d+")


def kind(x):
    if FS_RE.fullmatch(x): return "familysearch"
    if GENI_RE.fullmatch(x): return "geni"
    if Q_RE.fullmatch(x): return "wikidata"
    return "other"


def value(col, x):
    """The stored form: Wikidata Qs as wd:Qn (a bare Q is how the three Q spaces were commingled)."""
    return "wd:" + x if col == "wikidata" and not x.startswith("wd:") else x


def join(vals):
    return "|".join(sorted(set(v for v in vals if v)))


# ---- the legacy table: one individual per legacy number ----
rows = {}
for r in csv.DictReader(open(LEGACY, encoding="utf-8"), delimiter="\t"):
    n = r["legacy_number"]
    rec = {c: set() for c in COLUMNS[2:]}
    rec["gaiad_legacy_number"].add(n)
    if r["uid"]: rec["gaiad_verse_uid"].add(r["uid"])
    for x in filter(None, (r["refn"] or "").split("|")):
        if Q_RE.fullmatch(x): rec["old_wikibase"].add("old:" + x)
    for x in filter(None, (r["exid"] or "").split("|")):
        rec[kind(x)].add(value(kind(x), x))
    rows[n] = rec

# ---- the existing file: UUIDs, the @S@ joins already made, rows added since the legacy freeze ----
# An @S@ already on a row stays on it (emma-ancestry.ged is a stable file and its @S@ ids
# are stable identifiers). 5,807 of those joins had been made only through an old-Wikibase Q; they are kept
# as made, by the @S@ id, and no new join is ever made through an old Q.
old, carried, s_row = {}, [], {}
kept_vals = {}   # legacy number -> the CARRY_COLUMNS values the existing file holds, which no source table can refill
if OUT.exists():
    for r in csv.DictReader(open(OUT, encoding="utf-8"), delimiter="\t"):
        if not r["gaiad_legacy_number"]:
            carried.append(r)   # someone new since the legacy freeze, or an @S@ of its own: kept
        for n in r["gaiad_legacy_number"].split("|"):
            if n:
                old[n] = r["uuid"]
                kept_vals[n] = {c: (r.get(c) or "") for c in CARRY_COLUMNS}
                for s in filter(None, r.get("emma_ancestry", "").split("|")):
                    s_row[s] = n
carried_s = {s for r in carried for s in filter(None, r.get("emma_ancestry", "").split("|"))}

# ---- emma-ancestry.ged: a new @S@ joined on a FamilySearch, Geni or Wikidata id it shares with exactly one row ----
index = collections.defaultdict(set)
for n, rec in rows.items():
    for col in JOIN_COLUMNS:
        for v in rec[col]:
            index[(col, v)].add(n)
TYPE = {"familysearch.org": "familysearch", "geni.com": "geni", "wikidata.org": "wikidata"}
indi, cur, pending = {}, None, None
for line in open(ANCESTRY, encoding="utf-8-sig", errors="replace"):
    line = line.rstrip("\n")
    m = re.match(r"0 @(S\d+)@ INDI", line)
    if m:
        cur = m.group(1); indi[cur] = set(); continue
    if line.startswith("0 "):
        cur = None; continue
    if not cur: continue
    if line.startswith("1 REFN ") and Q_RE.fullmatch(line[7:].strip()):
        indi[cur].add(("old_wikibase", "old:" + line[7:].strip()))   # kept on the row, never joined on
    elif line.startswith("1 EXID "):
        pending = line[7:].strip()
    elif line.startswith("2 TYPE ") and pending:
        col = next((c for k, c in TYPE.items() if k in line), None)
        if col: indi[cur].add((col, value(col, pending)))
        pending = None
report = collections.Counter()
left_out = []   # (case, key, ids, legacy numbers): written to authority/left-out.tsv, never merged here
# rows merged in gaiad_legacy_merges.tsv are one person: a clash between a row and the row it merges into is not one
# the merges table names people by legacy number or, since 2026-12-02, by their row's own UUID: read either as the number
_own_n = {u: n for n, u in old.items()}
def num(x):
    x = (x or "").strip()
    return x if x.isdigit() else _own_n.get(x, x)
_merges = [dict(r, legacy_number=num(r["legacy_number"]), target=num(r["target"]))
           for r in csv.DictReader(open(MERGES, encoding="utf-8"), delimiter="\t")]
_into = {r["legacy_number"]: r["target"] for r in _merges if r["action"] == "into"}
def fin(n):
    seen = set()
    while n in _into and n not in seen:
        seen.add(n); n = _into[n]
    return n
index = {k: {fin(n) for n in ns} for k, ns in index.items()}
own = {}   # @S@ -> its keys, for the people who get a row of their own
for s, keys in indi.items():
    S = "@" + s + "@"
    if S in s_row and s_row[S] in rows:
        n = fin(s_row[S])
        rows[n]["emma_ancestry"].add(S); report["@S@ kept on its row (by its @S@ id)"] += 1
        for c, v in keys:
            # the @S@'s own ids go with it onto its row (2026-12-02: 323 people had their Geni id only on a second row)
            if c in ("old_wikibase",) + JOIN_COLUMNS: rows[n][c].add(v)
        continue
    if S in carried_s:
        report["@S@ with a row of its own (kept)"] += 1
        continue
    hits = set().union(*(index.get(k, set()) for k in keys if k[0] in JOIN_COLUMNS)) if keys else set()
    if len(hits) == 1:
        n = next(iter(hits))
        rows[n]["emma_ancestry"].add(S); report["@S@ joined on a FamilySearch, Geni or Wikidata id"] += 1
        for c, v in keys:
            if c == "old_wikibase": rows[n]["old_wikibase"].add(v)
        continue
    # Everyone gets a UUID: an @S@ no id joins to exactly one row
    # gets a row of its own, keyed by its @S@ id; one that matches several rows is also listed for her.
    own[S] = keys
    if hits:
        report["@S@ on more than one row: own row, listed"] += 1
        left_out.append(("@S@ shares ids with more than one row", S, sorted(v for _c, v in keys), sorted(hits, key=int)))
    else:
        report["@S@ sharing no id with any row: own row"] += 1

# ---- ids that sit on more than one row: listed, never merged here ----
for (col, v), ns in index.items():
    if len(ns) > 1:
        report[f"{col} id on more than one row"] += 1
        left_out.append((f"{col} id on more than one row", v, [v], sorted(ns, key=int)))
with open(OUT.parent / "left-out.tsv", "w", encoding="utf-8", newline="\n") as fh:
    fh.write("case\tkey\tids\tlegacy_numbers\n")
    for case, k, ids, ns in sorted(left_out):
        fh.write(f"{case}\t{k}\t{'|'.join(ids)}\t{'|'.join(ns)}\n")

# ---- the new wiki's items: in:Q on the row each was made from (wiki-order-life-items.tsv) ----
in_by_verse, own_rows, in_by_uuid = collections.defaultdict(set), {}, collections.defaultdict(set)
if ITEMS.exists():
    for r in csv.DictReader(open(ITEMS, encoding="utf-8"), delimiter="\t"):
        v = r["q"] if r["q"].startswith("in:") else "in:" + r["q"]   # written in:Qn since 2026-12-04
        if r["key_kind"] == "legacy":
            if r["key"] in rows:
                rows[r["key"]]["wiki_order_life"].add(v); report["in:Q on its legacy row"] += 1
            else:
                report["in:Q whose legacy row is missing (NOT placed)"] += 1
        elif r["key_kind"] == "verse_uid":
            in_by_verse[r["key"]].add(v)
        elif r["key_kind"] == "own_row":
            own_rows[v] = r["label"]
        elif r["key_kind"] == "uuid":   # an item made for a person by authority UUID (the one import, 2026-12-03)
            in_by_uuid[r["key"]].add(v)

# ---- UUIDs: kept from the existing file, new ones made once ----
uid = {n: old.get(n) or str(uuid.uuid4()) for n in rows}
report["new UUIDs"] = sum(1 for n in rows if n not in old)

# ---- CARRY_COLUMNS: kept from the existing file the same way, since no source table can refill them ----
for n in rows:
    for c in CARRY_COLUMNS:
        v = kept_vals.get(n, {}).get(c, "")
        if v:
            rows[n][c].update(filter(None, v.split("|")))
report["findagrave ids carried forward"] = sum(1 for n in rows if rows[n].get("findagrave"))

redirect = {}
for r in _merges:
    if r["action"] == "into" and r["legacy_number"] in uid and r["target"] in uid:
        redirect[r["legacy_number"]] = uid[r["target"]]
report["redirects"] = len(redirect)

with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
    w = csv.writer(fh, delimiter="\t", lineterminator="\n")
    w.writerow(COLUMNS)
    placed = set()
    for n in sorted(rows, key=int):
        rec = rows[n]
        if uid[n] in in_by_uuid:
            rec["wiki_order_life"] |= in_by_uuid[uid[n]]; report["in:Q on its UUID's row"] += len(in_by_uuid[uid[n]])
        w.writerow([uid[n], redirect.get(n, SENTINEL)] + [join(rec[c]) for c in COLUMNS[2:]])
    for r in carried:
        # an older file's carried row: its wiki_order_life (if any) was an old-Wikibase Q, and wikidata unprefixed
        if r.get("wiki_order_life") and "old_wikibase" not in r:
            r["old_wikibase"] = "|".join("old:" + q for q in r["wiki_order_life"].split("|") if q)
            r["wiki_order_life"] = ""
        r["wikidata"] = "|".join(value("wikidata", q) for q in (r.get("wikidata") or "").split("|") if q)
        # in: numbers come only from wiki-order-life-items.tsv: a verse-UID row's, and an untagged item's own row
        mine = {v for v in (r.get("wiki_order_life") or "").split("|") if v in own_rows}
        for u in filter(None, (r.get("gaiad_verse_uid") or "").split("|")):
            mine |= in_by_verse.get(u, set())
        report["in:Q on its verse-UID row"] += len(mine - set(own_rows))
        if r.get("uuid") in in_by_uuid:
            mine |= in_by_uuid[r["uuid"]]; report["in:Q on its UUID's row"] += len(in_by_uuid[r["uuid"]])
        placed |= mine
        r["wiki_order_life"] = join(mine)
        w.writerow([r.get(c, "") or "" for c in COLUMNS])
    for v in sorted(set(own_rows) - placed, key=lambda v: int(v[4:])):
        w.writerow([str(uuid.uuid4()), SENTINEL, v] + [""] * (len(COLUMNS) - 3))
        report["own rows of untagged wiki items, new this run"] += 1
    report["own rows of untagged wiki items"] = len(own_rows)
    for S, keys in sorted(own.items(), key=lambda kv: int(kv[0][2:-1])):
        cols = collections.defaultdict(set)
        for c, v in keys:
            cols[c].add(v)
        w.writerow([str(uuid.uuid4()), SENTINEL, ""] + [join(cols[c]) for c in ("familysearch", "geni", "wikidata")]
                   + ["", "", "", S, join(cols["old_wikibase"]), ""])
        #            ^ findagrave: this row is written positionally, so a column added to COLUMNS needs a slot here too.
report["rows new since the legacy freeze, kept"] = len(carried)
report["@S@ rows of their own, new this run"] = len(own)
print(f"{len(rows)} individuals -> {OUT.relative_to(ROOT)}")
for k, v in sorted(report.items()): print(f"  {k}: {v}")
