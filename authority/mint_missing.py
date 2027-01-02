"""
Give a UUID to people who have none: the authority system's rule, applied to a list.

Emma, 2026-12-30 (`inochi-no-michikyo/wiki/glossary.md`, *the authority control system*): "if we use a
Wikidata item, we assign it a UUID. If we use a family search item, we assign it a UUID. If we use a gen
ID, we assign it a UUID ... everything must be assigned a UUID. Our UUIDs are the primary key, and
everything is keyed off of it." And: "They should be assigned relatively liberally." So a person who turns
up without one is GIVEN one, rather than being worked on by a Geni, FamilySearch or Wikidata number --
which is what `build_individuals.py`'s own comment means by "Everyone gets a UUID".

This is the step that was missing. `build_individuals.py` mints for the people its own sources name (the
legacy tables, the ancestry GEDCOM, the wiki's items) and for nobody else, so a roster built anywhere else
-- the genealogy pipeline's entry points, a Find a Grave sweep -- had no way in, and every such roster has
been keyed on whatever external id it happened to carry.

    python authority/mint_missing.py <table.tsv> [more.tsv ...]        what it would add
    python authority/mint_missing.py <table.tsv> --write               append the rows
    python authority/mint_missing.py <table.tsv> --fill [--write]      fill an id a matched row lacks

An input table is a TSV with any of the columns `wikidata`, `familysearch`, `geni` (also accepted: `qid`
for wikidata, `fs_id` for familysearch, `geni_id` for geni). A row matching an existing person on ANY of
those three ids is left alone: a second UUID for someone who already has one would break the promise that
a UUID is one per individual and never reissued. Rows are appended, never rewritten, and
`build_individuals.py` carries them forward as "rows new since the legacy freeze, kept".

Stdlib only.
"""
import csv
import gzip
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
INDIVIDUALS = HERE / "individuals.tsv"
#: The other half of the same system: 2,488,182 record keys, each mapped to the UUID of the person.
TREE = HERE / "tree-individuals.tsv.gz"
JOIN = ("wikidata", "familysearch", "geni")
ALIASES = {"qid": "wikidata", "fs_id": "familysearch", "geni_id": "geni", "geni_ids": "geni",
           "familysearch_id": "familysearch", "wikidata_qid": "wikidata"}


def read_columns() -> list[str]:
    with INDIVIDUALS.open(encoding="utf-8") as fh:
        return next(csv.reader(fh, delimiter="\t"))


def index() -> dict[str, dict[str, str]]:
    """`{column: {id: uuid}}` over every id ALREADY KNOWN -- in `individuals.tsv` and in the tree table.

    ⛔ Both halves, always. On 2027-01-01 this read `individuals.tsv` alone and minted 1,980 UUIDs; 1,095
    of those people already had one in `tree-individuals.tsv.gz`, put there by the generator that no longer
    exists, so they briefly had two. A UUID is one per individual and permanent, so a second one is a
    defect, and it had to be repaired with `redirect_duplicate_uuids.py`. The tree table is keyed by record
    -- a Geni id, or `FS<id without the dash>` -- so a FamilySearch id is looked up in both forms.
    """
    out: dict[str, dict[str, str]] = {c: {} for c in JOIN}
    with INDIVIDUALS.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            for c in JOIN:
                for one in (row.get(c) or "").split("|"):
                    one = one.strip()
                    if one:
                        out[c].setdefault(one, row["uuid"])
    if TREE.exists():
        with gzip.open(TREE, "rt", encoding="utf-8") as fh:
            next(fh, None)
            for line in fh:
                p = line.rstrip("\n").split("\t")
                if len(p) >= 3 and p[0] and p[2]:
                    if p[0].startswith("FS"):
                        out["familysearch"].setdefault(p[1] or p[0][2:], p[2])
                    else:
                        out["geni"].setdefault(p[0], p[2])
    return out


def wanted(paths: list[Path]) -> list[dict[str, str]]:
    rows = []
    for p in paths:
        with p.open(encoding="utf-8") as fh:
            for row in csv.DictReader(fh, delimiter="\t"):
                got = {}
                for k, v in row.items():
                    c = ALIASES.get((k or "").strip(), (k or "").strip())
                    if c in JOIN and (v or "").strip():
                        got[c] = (v or "").strip()
                if got:
                    got["_source"] = p.name
                    rows.append(got)
    return rows


def fill(paths: list[Path], write: bool) -> int:
    """Add an id a row is missing, to the row that already holds the person.

    A UUID names a PERSON, and a person's row should carry every id their records are keyed by, or the
    UUID reaches only some of those records. The 1,980 rows minted on 2027-01-01 carried a Wikidata and a
    FamilySearch id, so `tree-individuals.tsv.gz` could map only the FamilySearch-side record to them and
    the genealogy pick kept falling back to external ids for the Geni-side one.

    An id already present is never changed: this only fills an empty column, and only on a row found by
    one of the person's other ids.
    """
    columns = read_columns()
    idx = index()
    rows: list[dict[str, str]] = []
    with INDIVIDUALS.open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh, delimiter="\t"))
    by_uuid = {r["uuid"]: r for r in rows}
    filled, clashed = 0, 0
    for r in wanted(paths):
        hit = next((idx[c][r[c]] for c in JOIN if r.get(c) and r[c] in idx[c]), None)
        if not hit or hit not in by_uuid:
            continue
        row = by_uuid[hit]
        for c in JOIN:
            v = r.get(c)
            if not v:
                continue
            if not (row.get(c) or "").strip():
                row[c] = v
                idx[c][v] = hit
                filled += 1
            elif v not in [x.strip() for x in (row[c] or "").split("|")]:
                clashed += 1   # the row already names a different id in that column: left alone
    print(f"  ids filled in: {filled:,}")
    print(f"  left alone because the row already names another id there: {clashed:,}")
    if not write:
        print("\n  (dry run: pass --write to save them)")
        return 0
    with INDIVIDUALS.open("w", encoding="utf-8", newline="\n") as fh:
        w = csv.writer(fh, delimiter="\t", lineterminator="\n")
        w.writerow(columns)
        for r in rows:
            w.writerow([r.get(c, "") or "" for c in columns])
    print(f"  rewritten: {INDIVIDUALS.name} ({len(rows):,} rows)")
    return 0


def main() -> int:
    args = [a for a in sys.argv[1:] if a not in ("--write", "--fill")]
    write = "--write" in sys.argv[1:]
    if "--fill" in sys.argv[1:]:
        return fill([Path(a) for a in args], write)
    if not args:
        print(__doc__.strip().splitlines()[0])
        return 2
    columns = read_columns()
    idx = index()
    rows = wanted([Path(a) for a in args])
    print(f"{len(rows):,} rows read; the file holds "
          + ", ".join(f"{len(idx[c]):,} {c}" for c in JOIN))

    seen: dict[tuple, str] = {}
    new: list[list[str]] = []
    matched = 0
    for r in rows:
        hit = next((idx[c][r[c]] for c in JOIN if r.get(c) and r[c] in idx[c]), None)
        if hit:
            matched += 1
            continue
        key = tuple(r.get(c, "") for c in JOIN)
        if key in seen:           # the same person twice in the input
            continue
        u = str(uuid.uuid4())
        seen[key] = u
        # A new person's row carries the UUID, the no-redirect sentinel and the ids they came with.
        # Every other column stays empty: nothing here knows their legacy number or wiki item, and a
        # guess in this file would be a guess in the primary key of everything.
        rec = {"uuid": u, "redirect": "-"}
        for c in JOIN:
            if r.get(c):
                rec[c] = r[c]
        new.append([rec.get(c, "") for c in columns])
        for c in JOIN:
            if r.get(c):
                idx[c][r[c]] = u
    print(f"  already have a UUID: {matched:,}")
    print(f"  to mint:             {len(new):,}")
    if not write:
        print("\n  (dry run: pass --write to append them)")
        for row in new[:3]:
            print("   ", "\t".join(x for x in row if x))
        return 0
    with INDIVIDUALS.open("a", encoding="utf-8", newline="\n") as fh:
        w = csv.writer(fh, delimiter="\t", lineterminator="\n")
        for row in new:
            w.writerow(row)
    print(f"  appended to {INDIVIDUALS.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
