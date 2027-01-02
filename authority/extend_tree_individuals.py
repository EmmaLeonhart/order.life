"""
Give every authority person's tree records their UUID, in `tree-individuals.tsv.gz`.

That table maps a record key in the synoptic tree -- a Geni id, or a FamilySearch-derived record written
`FS<id without the dash>` -- to the UUID of the PERSON, so two records of one person share a UUID. It is
what lets the genealogy pipeline ask "does this person already exist" instead of "does this id already
exist", and it is why the pick of 2027-01-01 did not create a second item for one of Emma's own direct
ancestors, whose FamilySearch record carries no Wikidata id of its own.

**It has no generator in either repo.** 2,484,435 keys, written by something that is gone; its `source`
column still says `authority` or `minted`. So this script does not rebuild it -- rebuilding would reissue
UUIDs, and a UUID is permanent ("The UUIDs are extremely persistent", Emma, 2026-12-30). It only ADDS the
keys that `individuals.tsv` implies and the table does not hold, leaving every existing row byte for byte
as it was.

    python authority/extend_tree_individuals.py            what it would add
    python authority/extend_tree_individuals.py --write    add it

Stdlib only.
"""
import csv
import gzip
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TREE = HERE / "tree-individuals.tsv.gz"
PEOPLE = HERE / "individuals.tsv"


def record_keys(row: dict[str, str]) -> list[str]:
    """The tree's key for each record of this person. Geni ids are the xref digits; a FamilySearch id
    becomes `FS<id without the dash>`, which is how the FamilySearch-derived records are keyed."""
    out = []
    for one in (row.get("geni") or "").split("|"):
        one = one.strip()
        if one:
            out.append(one)
    for one in (row.get("familysearch") or "").split("|"):
        one = one.strip()
        if one:
            out.append("FS" + one.replace("-", ""))
    return out


def main() -> int:
    write = "--write" in sys.argv[1:]
    held: set[str] = set()
    with gzip.open(TREE, "rt", encoding="utf-8") as fh:
        next(fh, None)
        for line in fh:
            k = line.split("\t", 1)[0]
            if k:
                held.add(k)
    print(f"{len(held):,} record keys held")

    add: list[tuple[str, str, str]] = []
    seen: set[str] = set()
    with PEOPLE.open(encoding="utf-8") as fh:
        for row in csv.DictReader(fh, delimiter="\t"):
            for k in record_keys(row):
                if k not in held and k not in seen:
                    seen.add(k)
                    fs = k[2:] if k.startswith("FS") else ""
                    if fs:
                        # put the dash back where the table's own rows carry it: CCKT-DYN
                        fs = fs[:4] + "-" + fs[4:] if len(fs) > 4 else fs
                    add.append((k, fs, row["uuid"]))
    print(f"  to add: {len(add):,} keys")
    for k, fs, u in add[:3]:
        print(f"    {k}\t{fs}\t{u}\tauthority")
    if not write:
        print("\n  (dry run: pass --write to add them)")
        return 0

    # Streamed, so the 69 MB of existing rows are copied through rather than held in memory or rewritten
    # from a parsed form: every existing line keeps its exact bytes.
    tmp = TREE.with_suffix(".gz.new")
    with gzip.open(TREE, "rt", encoding="utf-8", newline="") as src, \
            gzip.open(tmp, "wt", encoding="utf-8", newline="") as dst:
        shutil.copyfileobj(src, dst)
        for k, fs, u in add:
            dst.write(f"{k}\t{fs}\t{u}\tauthority\n")
    tmp.replace(TREE)
    print(f"  written to {TREE.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
