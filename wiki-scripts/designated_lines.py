"""
Designated lines: each person's one line to Aster, which a stacked patronymic follows (Emma, 2026-11-27: "they go to
Aster via the designated line"; 2026-11-29: "It just grabs whatever line [...] in an algorithmic way [...] that gets
to Aster, and otherwise the designated line will [...] go through a certain line of people").

From a built gaiad.ged:
  default   each person's designated parent is the parent whose own line reaches Aster in the fewest generations
            (the father on a tie); followed up, that is one line to Aster for everyone who has one.
  named     a person given a line through named people (wikibase/analysis/designated_line_waypoints.tsv: person, then
            the people the line passes through, in order) goes through them: from each to the next by the shortest
            way, then by the default to Aster. Emma's: her mother, Abul Hamza, Wu Zetian, Empress Jingu, Jimmu
            (2026-11-27: "My designated lineage is maternal though my mother and through Abul Hamza through Wu Zetian
            through Empress Jingu through Jimmu and eventually through the primordial line to Aster").

Writes wikibase/analysis/designated_lines.tsv: person (authority UUID), name, designated parent (authority UUID), its
name, generations to Aster along the line, and how it was chosen. Keyed by authority UUID (durable).

    python wiki-scripts/designated_lines.py <built gaiad.ged>
Stdlib only.
"""
import collections
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "wikibase" / "analysis" / "designated_lines.tsv"
WAYPOINTS = ROOT / "wikibase" / "analysis" / "designated_line_waypoints.tsv"


def read(path):
    indi, fam, cur, kind = {}, {}, None, None
    for line in open(path, encoding="utf-8"):
        line = line.rstrip("\n")
        if line.startswith("0 "):
            p = line.split()
            cur, kind = (p[1], p[2]) if len(p) > 2 else (None, None)
            if kind == "INDI":
                indi[cur] = {"name": "", "famc": [], "uuid": "", "sex": ""}
            elif kind == "FAM":
                fam[cur] = {"HUSB": None, "WIFE": None, "CHIL": []}
            continue
        if kind == "INDI":
            r = indi[cur]
            if line.startswith("1 NAME ") and not r["name"]:
                r["name"] = line[7:].replace("/", "").strip()
                r["_in_first_name"] = True
            elif line.startswith("1 "):
                r["_in_first_name"] = False
            if line.startswith("2 GIVN ") and r.get("_in_first_name") and not r.get("givn"):
                r["givn"] = line[7:].strip()
            elif line.startswith("1 FAMC "):
                r["famc"].append(line[7:].strip())
            elif line.startswith("1 SEX "):
                r["sex"] = line[6:].strip()
            elif line.startswith("1 REFN "):
                r["_last_refn"] = line[7:].strip()
            elif line == "2 TYPE order.life authority UUID":
                r["uuid"] = r.get("_last_refn", "")
            elif line.startswith("1 REFN ") is False and line == "2 TYPE Gaiad legacy number":
                r["legacy"] = r.get("_last_refn", "")
        elif kind == "FAM":
            for t in ("HUSB", "WIFE"):
                if line.startswith(f"1 {t} "):
                    fam[cur][t] = line[7:].strip()
            if line.startswith("1 CHIL "):
                fam[cur]["CHIL"].append(line[7:].strip())
    return indi, fam


def main():
    indi, fam = read(sys.argv[1])
    parents = {x: [] for x in indi}   # [(father, mother)] per FAMC
    children = collections.defaultdict(list)
    for x, r in indi.items():
        for f in r["famc"]:
            if f in fam:
                h, w = fam[f]["HUSB"], fam[f]["WIFE"]
                parents[x].append((h, w))
                for p in (h, w):
                    if p:
                        children[p].append(x)

    def dist_from(src):
        """generations below src, for everyone descending from it."""
        d, q = {src: 0}, collections.deque([src])
        while q:
            a = q.popleft()
            for c in children.get(a, ()):
                if c not in d:
                    d[c] = d[a] + 1
                    q.append(c)
        return d

    aster = next(x for x, r in indi.items() if r.get("legacy") == "1")
    to_aster = dist_from(aster)

    def best_parent(x, dist):
        """the parent nearest the target (fewest generations), the father on a tie."""
        cands = []
        for h, w in parents.get(x, ()):
            for k, p in enumerate((h, w)):
                if p and p in dist:
                    cands.append((dist[p], k, p))
        return min(cands)[2] if cands else None

    # Where no line reaches Aster yet (the ancestry is not yet joined to the verse's primordial line: 2026-11-29, Emperor
    # Jimmu's line stops at Ugayafukiaezu and Tamayorihime), the parent with the longest line up, so the line follows
    # the deepest known ancestry until the join exists; the same code takes the line to Aster once it does.
    depth = {}

    def up(x):
        stack, order = [x], []
        while stack:
            a = stack.pop()
            if a in depth or a in order:
                continue
            order.append(a)
            stack += [p for h, w in parents.get(a, ()) for p in (h, w) if p and p not in depth]
        for a in reversed(order):
            depth[a] = 1 + max([depth.get(p, 0) for h, w in parents.get(a, ()) for p in (h, w) if p] or [-1])
        return depth[x]

    chosen = {}
    for x in indi:
        if x != aster:
            p = best_parent(x, to_aster)
            if p:
                chosen[x] = (p, "default: the parent with the shortest line to Aster")
            else:
                cands = [(-up(q), k, q) for h, w in parents.get(x, ()) for k, q in enumerate((h, w)) if q]
                if cands:
                    chosen[x] = (min(cands)[2], "default, no line to Aster yet: the parent with the longest line up")

    report = collections.Counter()
    if WAYPOINTS.exists():
        by_name = collections.defaultdict(list)
        for x, r in indi.items():
            by_name[r["name"]].append(x)
        for row in csv.DictReader(open(WAYPOINTS, encoding="utf-8"), delimiter="\t"):
            who = [p.strip() for p in row["line"].split(">")]
            ids = []
            for n in who:
                hit = [x for x, r in indi.items() if r.get("legacy") == n] if n.isdigit() else by_name.get(n, [])
                if len(hit) != 1:
                    print(f"waypoint {n!r}: {len(hit)} records; the named line for {who[0]} stops here")
                    ids = None
                    break
                ids.append(hit[0])
            if not ids:
                report["named lines not applied"] += 1
                continue
            start, rest = ids[0], ids[1:]
            x = start
            if row.get("first_step") == "mother":
                m = next((w for h, w in parents.get(x, ()) if w), None)
                if m:
                    chosen[x] = (m, f"named line ({row['line']}): the mother"); x = m
            for w in rest:
                dw = dist_from(w)
                if x not in dw:
                    print(f"named line {row['line']}: {indi[x]['name']} does not descend from {indi[w]['name']}")
                    report["named lines broken"] += 1
                    break
                while x != w:
                    p = best_parent(x, dw)
                    chosen[x] = (p, f"named line ({row['line']}): toward {indi[w]['name']}")
                    x = p
            report["named lines applied"] += 1

    def length(x):
        n, seen = 0, set()
        while x in chosen and x not in seen:
            seen.add(x); x = chosen[x][0]; n += 1
        return n if x == aster else ""

    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        w = csv.writer(fh, delimiter="\t", lineterminator="\n")
        w.writerow(["person_uuid", "name", "designated_parent_uuid", "parent_name", "generations_to_aster", "how"])
        for x, r in indi.items():
            if x in chosen:
                p, how = chosen[x]
                w.writerow([r["uuid"], r["name"], indi[p]["uuid"], indi[p]["name"], length(x), how])
                report["people with a designated line"] += 1
            elif x != aster:
                report["people with no line to Aster"] += 1
    # Stacked forms: the person's given name, then each step of the designated line as "son of" / "daughter of" the
    # next one up, the whole way (Emma, 2026-11-27: "they go to Aster via the designated line"; "that's why the stacked
    # form isn't a default form of their name"). Neutral wording, because a designated line runs through mothers as
    # well as fathers (the session's call, 2026-11-29; the Welsh and Arabic forms stay in export_gedcom7.py).
    def given(x):
        r = indi[x]
        g = r.get("givn") or r["name"].split(" ")[0] if r["name"] else ""
        return g if g and g.upper() not in ("NN", "N.N.") else "NN"

    # gzipped: the full forms are about 115 MB, over GitHub's 100 MB limit, and about 5.5 MB compressed
    import gzip
    stacked_out = ROOT / "wikibase" / "analysis" / "stacked_patronymics.tsv.gz"
    with gzip.open(stacked_out, "wt", encoding="utf-8", newline="\n", compresslevel=9) as fh:
        fh.write("person_uuid\tname\tgenerations\tstacked_form\n")
        for x, r in indi.items():
            if x not in chosen:
                continue
            parts, cur, seen = [given(x)], x, set()
            while cur in chosen and cur not in seen:
                seen.add(cur)
                word = "daughter of" if indi[cur]["sex"] == "F" else "son of"
                cur = chosen[cur][0]
                parts.append(f"{word} {given(cur)}")
            fh.write(f"{r['uuid']}\t{r['name']}\t{len(parts) - 1}\t{', '.join(parts)}\n")
    print(f"-> {stacked_out.relative_to(ROOT)}")
    print(f"-> {OUT.relative_to(ROOT)}")
    for k, v in sorted(report.items()):
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
