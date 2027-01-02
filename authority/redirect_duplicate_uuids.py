"""
Repair: point a duplicate UUID at the one the tree already used.

A UUID is one per individual and permanent. On 2027-01-01 `mint_missing.py` gave 1,980 genealogy entry
points a UUID after matching them against `individuals.tsv` alone -- and `tree-individuals.tsv.gz`, which
is the other half of the same system, already held a UUID for 1,095 of them, minted by the generator that
no longer exists. So those people briefly had two.

The file's own mechanism for that is the `redirect` column: "a UUID can redirect to another"
(`build_individuals.py`), and `gaiad_legacy_merges.tsv` uses it as "n's UUID redirects to m's". The older
UUID wins, because 2,488,182 tree rows are keyed on it and nothing is keyed on tonight's.

    python authority/redirect_duplicate_uuids.py            what it would redirect
    python authority/redirect_duplicate_uuids.py --write    write the redirects

A row whose records point at MORE THAN ONE tree UUID is left alone and listed: that is the tree holding
several UUIDs for one person, which is a merge decision and not a repair to guess at.

Stdlib only.
"""
import csv
import gzip
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TREE = HERE / "tree-individuals.tsv.gz"
PEOPLE = HERE / "individuals.tsv"
AMBIGUOUS = HERE / "uuid-clash-ambiguous.tsv"
JOIN = ("familysearch", "geni")


def keys_of(row: dict[str, str]) -> list[str]:
    out = []
    for one in (row.get("geni") or "").split("|"):
        if one.strip():
            out.append(one.strip())
    for one in (row.get("familysearch") or "").split("|"):
        if one.strip():
            out.append("FS" + one.strip().replace("-", ""))
    return out


def main() -> int:
    write = "--write" in sys.argv[1:]
    # Optional: a TSV with a `uuid` column, to repair only those rows. Used so that the 2027-01-01
    # repair touched the UUIDs minted that night and nothing else -- a row of hers that shares a key
    # with a differently-keyed tree row is a pre-existing inconsistency, reported rather than rewritten.
    limit: set[str] | None = None
    for a in sys.argv[1:]:
        if not a.startswith("--"):
            with Path(a).open(encoding="utf-8") as fh:
                limit = {(r.get("uuid") or "").strip() for r in csv.DictReader(fh, delimiter="\t")}
                limit.discard("")
            print(f"  limited to the {len(limit):,} UUIDs named in {Path(a).name}")
    with PEOPLE.open(encoding="utf-8") as fh:
        columns = next(csv.reader(fh, delimiter="\t"))
    with PEOPLE.open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh, delimiter="\t"))
    owner = {}
    for r in rows:
        for k in keys_of(r):
            owner.setdefault(k, set()).add(r["uuid"])

    tree_uuid: dict[str, set[str]] = {}
    with gzip.open(TREE, "rt", encoding="utf-8") as fh:
        next(fh, None)
        for line in fh:
            p = line.rstrip("\n").split("\t")
            if len(p) >= 3 and p[0] in owner:
                for u in owner[p[0]]:
                    if p[2] != u:
                        tree_uuid.setdefault(u, set()).add(p[2])

    if limit is not None:
        outside = {u for u in tree_uuid if u not in limit}
        tree_uuid = {u: v for u, v in tree_uuid.items() if u in limit}
        print(f"  clashing rows outside that list, reported and NOT changed: {len(outside):,}")
    clear = {u: next(iter(v)) for u, v in tree_uuid.items() if len(v) == 1}
    ambiguous = {u: sorted(v) for u, v in tree_uuid.items() if len(v) > 1}
    print(f"{len(rows):,} authority rows")
    print(f"  duplicate of a tree UUID, one candidate: {len(clear):,}")
    print(f"  pointing at more than one tree UUID:     {len(ambiguous):,} (left alone, listed)")
    already = sum(1 for r in rows if r["uuid"] in clear and (r.get("redirect") or "-") != "-")
    if already:
        print(f"  of the first group, already redirected: {already:,}")
    if not write:
        print("\n  (dry run: pass --write to save)")
        return 0
    changed = 0
    for r in rows:
        tgt = clear.get(r["uuid"])
        if tgt and (r.get("redirect") or "-") == "-":
            r["redirect"] = tgt
            changed += 1
    with PEOPLE.open("w", encoding="utf-8", newline="\n") as fh:
        w = csv.writer(fh, delimiter="\t", lineterminator="\n")
        w.writerow(columns)
        for r in rows:
            w.writerow([r.get(c, "") or "" for c in columns])
    with AMBIGUOUS.open("w", encoding="utf-8", newline="\n") as fh:
        w = csv.writer(fh, delimiter="\t", lineterminator="\n")
        w.writerow(["uuid", "tree_uuids"])
        for u, v in sorted(ambiguous.items()):
            w.writerow([u, "|".join(v)])
    print(f"  redirects written: {changed:,}; {AMBIGUOUS.name}: {len(ambiguous):,} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
