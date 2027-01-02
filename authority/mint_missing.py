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

An input table is a TSV with any of the columns `wikidata`, `familysearch`, `geni` (also accepted: `qid`
for wikidata, `fs_id` for familysearch, `geni_id` for geni). A row matching an existing person on ANY of
those three ids is left alone: a second UUID for someone who already has one would break the promise that
a UUID is one per individual and never reissued. Rows are appended, never rewritten, and
`build_individuals.py` carries them forward as "rows new since the legacy freeze, kept".

Stdlib only.
"""
import csv
import sys
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
INDIVIDUALS = HERE / "individuals.tsv"
JOIN = ("wikidata", "familysearch", "geni")
ALIASES = {"qid": "wikidata", "fs_id": "familysearch", "geni_id": "geni", "geni_ids": "geni",
           "familysearch_id": "familysearch", "wikidata_qid": "wikidata"}


def read_columns() -> list[str]:
    with INDIVIDUALS.open(encoding="utf-8") as fh:
        return next(csv.reader(fh, delimiter="\t"))


def index() -> dict[str, dict[str, str]]:
    """`{column: {id: uuid}}` over every id the file already holds."""
    out: dict[str, dict[str, str]] = {c: {} for c in JOIN}
    with INDIVIDUALS.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            for c in JOIN:
                for one in (row.get(c) or "").split("|"):
                    one = one.strip()
                    if one:
                        out[c].setdefault(one, row["uuid"])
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


def main() -> int:
    args = [a for a in sys.argv[1:] if a != "--write"]
    write = "--write" in sys.argv[1:]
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
