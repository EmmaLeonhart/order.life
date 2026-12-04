"""
Build /gaiad.ged: one GEDCOM, strictly from the text, then Emma's ancestry. Emma's specification, 2026-10-15.

  I1 Aster, I2 Emma Leonhart, I3 Andromeda   the first three, ceremonial order
  then every other individual                one per distinct {{c|...}} tag name, in order of first appearance
                                             in the Gaiad (chapter 1 onward, line by line). "Strictly text only":
                                             false positives are fine and there are no links among them; splits
                                             and merges come later, by UUIDs put into the tags.
  then Emma's ancestry                       the synoptic tree (every GEDCOM in the repo joined on exact ids)
                                             trimmed to her ancestors and every family any of them is in
                                             (Gaiad/ancestry/emma-ancestry.ged, from synoptic/trim_to_ancestors.py
                                             in the inochi-no-michikyo repo), appended with its families. Her own
                                             record resolves as I2, and order.life's Aster (REFN Q1) and Andromeda
                                             (REFN Q3) as I1 and I3, so her line joins through to them (her
                                             ancestry up to Andromeda and Aster).
                                             F1 is Aster and Andromeda as husband and wife, with their children.
  feature lines (2026-10-17)                 text individuals: a source citation for every stanza the name is in,
                                             the first-named note in en/zh/ja/ko, and the order.life person's
                                             features where the entity resolution gives the name one id; ancestry:
                                             features for every order.life id, more ancestors joined on an exact
                                             Wikidata or Geni id, name-only readings and names from the record's own
                                             NAME, other-calendar notes for every exact date, and a Links note
                                             naming its Wikidata, FamilySearch and Geni ids.

    python wiki-scripts/build_gaiad_ged.py [out.ged]

Stdlib only.
"""
import re
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EPIC = ROOT / "Gaiad" / "epic"
ANCESTRY = ROOT / "Gaiad" / "ancestry" / "emma-ancestry.ged"
TAG = re.compile(r"\{\{c\|(?:([^}|]*)\|)?([^}|]+)\}\}")   # {{c|<tag id>|Name}}
# The ID indicates who they are: a text person is its tag ID, not its name: the same name under two
# IDs is two people (the star Rhodes 19 and the red algae king 90839), one ID under two names is one person.
LEGACY = ROOT / "wikibase" / "analysis" / "gaiad_legacy_numbers.tsv"
TITLE = re.compile(r"^#\s+(?:Chapter\s+\d+:\s*)?(.*)")
NS = uuid.uuid5(uuid.NAMESPACE_URL, "https://order.life/gaiad/individual/")
# Aster's surname is Alpha and Andromeda's is Omega (the UIDs stay on the bare names).
# The numbering starts from Aster: Aster, Emma, Andromeda, then down their descendants to the trio of Bios, Viros and
# Dedos, and only then the other entities (order.life Q1-Q9: Aster, Emma, Andromeda, Benzette, Hesper, Quinamette, Bios,
# Viros, Dedos). I1 Aster, I2 Emma, I3 Andromeda, I4 Triangulum, I5 Magellan, I6 Juno, I7 Brunhilde, I8 Ruby,
# I9 Cristela, I10 Celestella, I11 Gigastella, I12 Rhodes, I13 Marigold, I14 Benzet; Aster and Andromeda's children
# are numbered oldest first (birth order is coded in the IDs); Emma is not their child but the present-day
# cosmological force tying them together.
FIRST = [("Aster", "Aster"), ("Emma Leonhart", "Emma /Leonhart/ 命玥"), ("Andromeda", "Andromeda"),
         ("Triangulum", "Triangulum"), ("Magellan", "Magellan"), ("Juno", "Juno"), ("Brunhilda", "Brunhilda"),
         ("Ruby", "Ruby"), ("Chrystella", "Chrystella"), ("Celestella", "Celestella"), ("Gigastella", "Gigastella"),
         ("Rhodes", "Rhodes"), ("Marigold", "Marigold"),
         ("Benzette", "Benzette"), ("Hesper", "Hesper"), ("Quinamette", "Quinamette"),
         ("Bios", "Bios"), ("Viros", "Viros"), ("Dedos", "Dedos")]
# Her families for the early figures (2026-11-15; research/gaiad-early-figures.md in inochi-no-michikyo): the children
# of Aster and Andromeda (F1), Rhodes son of Ruby, Marigold daughter of Chrystella, Rhodes and Marigold a couple; and
# "Magellan is just the name of the single Magellan Cloud person": Magellanic is merged into Magellan.
F1_CHILDREN = ["Triangulum", "Magellan", "Juno", "Brunhilda", "Ruby", "Chrystella", "Celestella", "Gigastella"]
EARLY_PARENT = [("Ruby", "WIFE", "Rhodes"), ("Chrystella", "WIFE", "Marigold")]
EARLY_COUPLE = ("Rhodes", "Marigold")
MERGE_INTO = {"Magellanic": "Magellan"}


RELATIONS = ROOT / "Gaiad" / "genealogy" / "gaiad-relations.tsv"


SPLITS = ROOT / "Gaiad" / "genealogy" / "tag-splits.tsv"
VERDICTS = ROOT / "Gaiad" / "genealogy" / "tag-person-verdicts.tsv"
KEEP_ANYWAY = {"472"}   # God: kept as an edge case


def split_and_prune(w, key_xref, n_last):
    """Records that are not people are left out, and shared tags are broken up into one record per person
    (God is kept as an edge case).
    Gaiad/genealogy/tag-person-verdicts.tsv (hand verdicts: word, group, title, lineage are left out) and
    tag-splits.tsv (per tag: the chapters each person is meant in; "drop" = a plain word there). Left-out records
    leave their number empty; a split-off person gets a new number after the last one, its own chapters' citations,
    and a note of where it is first named. A split tag's first record keeps its number but loses the names and links
    the entity resolution gave the whole tag, which mixed its people. Returns the lines, person(tag, chapter) -> xref
    for the verse's links, and counts."""
    if not VERDICTS.exists():
        return w, None, {}
    firsts = {k for k, x in key_xref.items() if x in ("@I1@", "@I2@", "@I3@")}
    prune = set()
    for l in VERDICTS.read_text(encoding="utf-8").replace("\r", "").split("\n"):
        f = l.split("\t")
        if len(f) >= 3 and not l.startswith("#") and f[0] != "tag" and f[2] in ("word", "group", "title", "lineage"):
            prune.add(f[0])
    prune -= KEEP_ANYWAY | firsts
    splits = {}
    if SPLITS.exists():
        for l in SPLITS.read_text(encoding="utf-8").replace("\r", "").split("\n"):
            f = l.split("\t")
            if len(f) >= 4 and not l.startswith("#") and f[0] != "tag":
                chs = frozenset(int(c) for c in f[2].split(",") if c.strip().isdigit())
                splits.setdefault(f[0], []).append((chs, f[3].strip()))
    recs, cur = [], None
    for l in w:
        if l.startswith("0 "):
            cur = [l]
            recs.append(cur)
        elif cur is not None:
            cur.append(l)
    at = {r[0].split()[1]: r for r in recs if len(r[0].split()) > 2 and r[0].split()[2] == "INDI"}
    gone = {key_xref[k] for k in prune if key_xref.get(k) in at}
    nxt = iter(range(n_last + 1, 10 ** 9))
    target = {}   # tag -> {chapter: xref or None}
    new_recs, n_split, n_drop = [], 0, 0
    page = re.compile(r"2 PAGE Gaiad (\d+)\.")

    def blocks(r):
        out = []
        for l in r[1:]:
            if l.startswith("1 ") or not out:
                out.append([l])
            else:
                out[-1].append(l)
        return out
    for k, rows in splits.items():
        R = key_xref.get(k)
        if R not in at or k in prune:
            continue
        rec = at[R]
        sex = next((l for l in rec if l.startswith("1 SEX ")), None)   # the same name: a split-off person keeps it
        live = [(chs, nm) for chs, nm in rows if nm != "drop"]
        first_name = live[0][1] if live else None
        tmap, mine = {}, []
        for chs, nm in rows:
            if nm == "drop":
                x = None
            elif nm == "Emma Leonhart":
                x = "@I2@"
            elif (chs, nm) == live[0]:
                x = R
            else:
                x = f"@I{next(nxt)}@"
                n_split += 1
                nr = [f"0 {x} INDI", f"1 NAME {nm}", f"1 REFN {x[2:-1]}", "2 TYPE Gaiad individual number",
                      f"1 UID {uuid.uuid5(NS, k + '#' + nm)}"] + ([sex] if sex else [])
                new_recs.append(nr)
                mine.append(nr)
            for c in chs:
                tmap[c] = x
        target[k] = tmap
        moved, keep = {}, []
        for b in blocks(rec):
            m = page.match(b[1]) if b[0].startswith("1 SOUR @S1@") and len(b) > 1 else None
            if m and int(m.group(1)) in tmap and tmap[int(m.group(1))] != R:
                dest = tmap[int(m.group(1))]
                if dest is None:
                    n_drop += 1
                else:
                    moved.setdefault(dest, []).extend(b)
                continue
            keep.append(b)
        out, named = [rec[0]], False
        for b in keep:
            t = b[0].split()[1] if len(b[0].split()) > 1 else ""
            if t == "NAME":
                if named:
                    continue
                named = True
                # Where the record kept is the tag's own name (its first person, the one the resolution names), it keeps
                # the surname the resolution gave: Terra /Terrabacteria/ (ch 17; "Terra's land" is the Earth), Yuri
                # /Euryarchaeota/ (ch 16; Yuri Dolgorukiy is split off under his own name). Otherwise the name is the
                # split's own, without the tag's surname.
                own = re.sub(r"\s*/[^/]*/\s*", " ", b[0][7:]).strip()
                one = bool(first_name) and " ".join(own.split()) == " ".join(first_name.split())
                if not one:
                    b = [f"1 NAME {first_name or b[0][7:]}"] + [l for l in b[1:] if not l.startswith(("2 GIVN", "2 SURN"))]
            elif t in ("EXID", "FACT", "OBJE", "NOTE"):
                continue
            out.extend(b)
        chs_kept = sorted({int(m.group(1)) for l in out for m in [page.match(l)] if m})
        if chs_kept:
            out.append(f"1 NOTE First named in the Gaiad, chapter {chs_kept[0]} (https://order.life/gaiad/"
                       f"{chs_kept[0]:03d}/); a tag shared with other people, broken up (Gaiad/genealogy/tag-splits.tsv).")
        rec[:] = out
        for nr in mine:
            x = nr[0].split()[1]
            if x in moved:
                cs = sorted({int(m.group(1)) for l in moved[x] for m in [page.match(l)] if m})
                nr.append(f"1 NOTE First named in the Gaiad, chapter {cs[0]} (https://order.life/gaiad/{cs[0]:03d}/); "
                          f"split from the tag {k} (Gaiad/genealogy/tag-splits.tsv).")
                nr.extend(moved.pop(x))
        if "@I2@" in moved and "@I2@" in at:
            at["@I2@"].extend(moved.pop("@I2@"))
    out = [r for r in recs if not (len(r[0].split()) > 1 and r[0].split()[1] in gone)]
    for r in out:
        if r[0].endswith(" FAM"):
            r[:] = [l for l in r if not (re.match(r"1 (HUSB|WIFE|CHIL) ", l) and l.split()[-1] in gone)]
    empty = {r[0].split()[1] for r in out
             if r[0].endswith(" FAM") and not any(re.match(r"1 (HUSB|WIFE|CHIL) ", l) for l in r)}
    lines = []
    for r in out:
        if len(r[0].split()) > 1 and r[0].split()[1] in empty:
            continue
        for l in r:
            if re.match(r"1 FAM[CS] ", l) and l.split()[-1] in empty:
                continue
            lines.append(l)
    fi = next((i for i, l in enumerate(lines) if re.match(r"0 @F\d+@ FAM", l)), len(lines))
    lines[fi:fi] = [l for r in new_recs for l in r]

    def person(k, ch):
        if k in prune:
            return None
        if k in target and ch is not None and int(ch) in target[k]:
            return target[k][int(ch)]
        return key_xref.get(k)
    return lines, person, {"records left out (not people)": len(gone), "people split off shared tags": n_split,
                           "citations dropped (a plain word there)": n_drop, "families left empty and dropped": len(empty)}


def scripture_relations(w, key_xref, person=None):
    """Every relationship the Gaiad's verse states (Gaiad/genealogy/gaiad-relations.tsv, read chapter by chapter;
    gaiad.ged has every relationship actually stated in the scripture built in). parent rows become families (a child's stated parents, two at most, together;
    a third goes to a family of its own), partner rows a family of the two; the looser kinds (sibling, descendant, line
    = stated only by order in a recited lineage, kin, made) become ASSO links with their words, not parentage. Every
    family and link cites the chapter, line and words, and says it is scripture-stated."""
    if not RELATIONS.exists():
        return w, {}
    rows = []
    for l in RELATIONS.read_text(encoding="utf-8").replace("\r", "").split("\n"):
        f = l.split("\t")
        if l.startswith("#") or len(f) < 6 or f[0] == "chapter":
            continue
        ch, line, a, rel, b, words = f[:6]
        ka, kb = (a.split("|")[0] if "|" in a else None), (b.split("|")[0] if "|" in b else None)
        rows.append((int(ch), line, ka, rel, kb, words))
    starts = {r.split()[1]: i for i, r in enumerate(w) if r.startswith("0 @I") and r.endswith(" INDI")}
    sex = {}
    for x, i in starts.items():
        j = i + 1
        while j < len(w) and not w[j].startswith("0 "):
            if w[j].startswith("1 SEX "):
                sex[x] = w[j][6:].strip()
            j += 1
    # For the HUSB/WIFE slot only (no SEX is written): a parent with no SEX is placed by how that given name is sexed
    # across the whole file, when it is one sex in at least 90% of at least five records.
    names = {}
    for x, i in starts.items():
        j = i + 1
        while j < len(w) and not w[j].startswith("0 "):
            if w[j].startswith("1 NAME "):
                names.setdefault(x, w[j][7:].replace("/", " ").split()[0] if w[j][7:].replace("/", " ").split() else "")
            j += 1
    tally = {}
    for x, nm in names.items():
        if sex.get(x) in ("M", "F") and nm:
            tally.setdefault(nm, {"M": 0, "F": 0})[sex[x]] += 1
    by_name = {nm: ("F" if t["F"] > t["M"] else "M") for nm, t in tally.items()
               if t["F"] + t["M"] >= 5 and max(t["F"], t["M"]) >= 0.9 * (t["F"] + t["M"])}
    first_given = lambda x: names.get(x, "")

    def X(k, ch=None):
        if not k:
            return None
        x = person(k, ch) if person else key_xref.get(k)
        return x if x in starts else None
    skipped = 0
    parents, partner_rows, asso = {}, {}, []
    for r in rows:
        ch, line, ka, rel, kb, words = r
        xa, xb = X(ka, ch), X(kb, ch)
        if not xa or not xb or xa == xb:
            skipped += 1
            continue
        if rel == "parent":
            parents.setdefault(xb, {}).setdefault(xa, []).append(r)
        elif rel == "partner":
            partner_rows.setdefault(frozenset((xa, xb)), []).append(r)
        else:
            asso.append((xa, xb, r))
    fams = {}   # frozenset(parents) -> {"kids": [], "rows": []}
    for kid, ps in parents.items():
        plist = list(ps)
        groups = []
        while plist:
            p = plist.pop(0)
            mate = next((q for q in plist if frozenset((p, q)) in partner_rows), None)
            if mate is None and len(plist) == 1 and not groups:
                mate = plist[0]   # two stated parents of one child form one family
            if mate:
                plist.remove(mate)
                groups.append((p, mate))
            else:
                groups.append((p,))
        for g in groups:
            fam = fams.setdefault(frozenset(g), {"kids": [], "rows": []})
            if kid not in fam["kids"]:
                fam["kids"].append(kid)
            for p in g:
                fam["rows"] += ps[p]
    for pair, rs in partner_rows.items():
        fams.setdefault(pair, {"kids": [], "rows": []})["rows"] += rs
    nums = [int(m.group(1)) for r in w for m in [re.match(r"0 @F(\d+)@ FAM", r)] if m]
    nxt = iter(range(max(nums, default=0) + 1, 10 ** 9))
    add_to = {}   # INDI xref -> lines to append
    out_fams = []
    def cite(r):
        ch, line, ka, rel, kb, words = r
        t = words.replace("\n", " ")
        return ["1 SOUR @S1@", f"2 PAGE Gaiad {ch}, line {line}", "2 DATA", f"3 TEXT {'@' + t if t.startswith('@') else t}"]
    for ps, fam in fams.items():
        f = f"@F{next(nxt)}@"
        ps = sorted(ps, key=lambda x: int(x[2:-1]))
        roles = ["WIFE" if (sex.get(p) or by_name.get(first_given(p))) == "F" else "HUSB" for p in ps]
        if len(ps) == 2 and roles[0] == roles[1]:
            roles = ["HUSB", "WIFE"]   # partner slots; sex is on the person (GEDCOM 7)
        lines = [f"0 {f} FAM"] + [f"1 {ro} {p}" for ro, p in zip(roles, ps)] + [f"1 CHIL {k}" for k in fam["kids"]]
        lines.append("1 NOTE Stated in the scripture: the Gaiad's verse (Gaiad/genealogy/gaiad-relations.tsv).")
        seen = set()
        for r in fam["rows"]:
            if (r[0], r[1]) not in seen:
                seen.add((r[0], r[1]))
                lines += cite(r)
        out_fams.append(lines)
        for p in ps:
            add_to.setdefault(p, []).append(f"1 FAMS {f}")
        for k in fam["kids"]:
            add_to.setdefault(k, []).append(f"1 FAMC {f}")
    for xa, xb, r in asso:
        ch, line, ka, rel, kb, words = r
        add_to.setdefault(xa, []).extend([f"1 ASSO {xb}", "2 ROLE OTHER", f"3 PHRASE {rel} (stated in the scripture, Gaiad {ch}, line {line})"]
                                         + [l.replace("1 SOUR", "2 SOUR", 1).replace("2 PAGE", "3 PAGE", 1)
                                             .replace("2 DATA", "3 DATA", 1).replace("3 TEXT", "4 TEXT", 1) for l in cite(r)])
    out = []
    i = 0
    while i < len(w):
        out.append(w[i])
        if w[i].startswith("0 @I") and w[i].endswith(" INDI"):
            x = w[i].split()[1]
            j = i + 1
            while j < len(w) and not w[j].startswith("0 "):
                out.append(w[j]); j += 1
            out.extend(add_to.get(x, []))
            i = j
            continue
        i += 1
    for lines in out_fams:
        out.extend(lines)
    return out, {"scripture families": len(out_fams), "scripture ASSO links": len(asso),
                 "scripture rows skipped (no record for a tag, or a tag merged away)": skipped}


def walk_order_families(w):
    """Every family renumbered by the walk and written as one block where the families stand (on 2026-11-20 the
    scripture families, appended after the source records, were mislinked by MyHeritage into her own family's
    households; a test file with all families walk-ordered in one block imported with 0 wrong of 133,982 links).
    For each person in I-number order: their spouse families, then their parents' family and each generation above,
    father's side first; each family gets the next F-number when first reached. People keep their numbers."""
    recs, cur = [], []
    for l in w:
        if l.startswith("0 ") and cur:
            recs.append(cur); cur = []
        cur.append(l)
    if cur:
        recs.append(cur)
    fams, indi = {}, {}
    for r in recs:
        m = re.match(r"0 (@[^@]+@) (\w+)", r[0])
        if m and m.group(2) == "FAM":
            fams[m.group(1)] = r
        elif m and m.group(2) == "INDI":
            indi[m.group(1)] = r
    husb, wife = {}, {}
    for f, r in fams.items():
        for l in r:
            if l.startswith("1 HUSB "): husb.setdefault(f, l.split()[-1])
            if l.startswith("1 WIFE "): wife.setdefault(f, l.split()[-1])
    fams_of = {p: [l.split()[-1] for l in r if l.startswith("1 FAMS ")] for p, r in indi.items()}
    famc = {p: [l.split()[-1] for l in r if l.startswith("1 FAMC ")] for p, r in indi.items()}
    new, climbed = {}, set()

    def number_family(f):
        if f in fams and f not in new:
            new[f] = f"@F{len(new) + 1}@"

    def walk(p):
        for f in fams_of.get(p, ()):
            number_family(f)
        frontier = list(famc.get(p, ()))
        while frontier:
            nxt = []
            for f in frontier:
                number_family(f)
                if f in climbed:
                    continue
                climbed.add(f)
                for parent in (husb.get(f), wife.get(f)):
                    if parent:
                        nxt.extend(famc.get(parent, ()))
            frontier = nxt
    for p in sorted(indi, key=lambda x: int(re.sub(r"\D", "", x) or 0)):
        walk(p)
    for f in fams:
        number_family(f)
    ptr = re.compile(r"@F\d+@")
    remap = lambda l: ptr.sub(lambda m: new.get(m.group(0), m.group(0)), l)
    block = sorted(fams.values(), key=lambda r: int(new[r[0].split()[1]][2:-1]))
    out, placed = [], False
    for r in recs:
        if re.match(r"0 @[^@]+@ FAM", r[0]):
            if not placed:
                for fr in block:
                    out.extend(remap(l) for l in fr)
                placed = True
            continue
        out.extend(remap(l) for l in r)
    return out


def early_families(w):
    """Her early-figure families and the Magellanic merge, applied to the finished record lines."""
    recs, cur = [], None
    for l in w:
        if l.startswith("0 "):
            cur = [l]
            recs.append(cur)
        elif cur is not None:
            cur.append(l)
        else:
            recs.append([l])
    def first_name(r):
        return next((l[7:].strip() for l in r if l.startswith("1 NAME ")), "")
    indi = {}
    for r in recs:
        if r[0].startswith("0 @I") and r[0].endswith(" INDI"):
            nm = first_name(r).split(" /")[0]
            indi.setdefault(nm, r)
    xref = lambda r: r[0].split()[1]
    # Magellanic into Magellan: its citations and names move over; pointers to it go to Magellan
    remap = {}
    for src, dst in MERGE_INTO.items():
        if src in indi and dst in indi:
            a, b = indi[src], indi[dst]
            b.extend(l for l in a[1:] if not l.startswith(("1 REFN", "2 TYPE Gaiad", "1 UID", "1 SEX", "1 FAMC", "1 FAMS")))
            remap[xref(a)] = xref(b)
            recs.remove(a)
    nums = [int(re.match(r"0 @F(\d+)@", r[0]).group(1)) for r in recs if re.match(r"0 @F\d+@ FAM", r[0])]
    nxt = iter(range(max(nums, default=0) + 1, 10 ** 9))
    fam1 = next((r for r in recs if r[0] == "0 @F1@ FAM"), None)
    new_fams = []
    if fam1 is not None:
        have = {l[7:].strip() for l in fam1 if l.startswith("1 CHIL ")}
        for nm in F1_CHILDREN:
            if nm in indi and xref(indi[nm]) not in have:
                fam1.append(f"1 CHIL {xref(indi[nm])}")
                indi[nm].append("1 FAMC @F1@")
    for parent, role, child in EARLY_PARENT:
        if parent in indi and child in indi:
            f = f"@F{next(nxt)}@"
            new_fams.append([f"0 {f} FAM", f"1 {role} {xref(indi[parent])}", f"1 CHIL {xref(indi[child])}"])
            indi[parent].append(f"1 FAMS {f}")
            indi[child].append(f"1 FAMC {f}")
    h, s = EARLY_COUPLE
    if h in indi and s in indi:
        f = f"@F{next(nxt)}@"
        new_fams.append([f"0 {f} FAM", f"1 HUSB {xref(indi[h])}", f"1 WIFE {xref(indi[s])}"])
        indi[h].append(f"1 FAMS {f}")
        indi[s].append(f"1 FAMS {f}")
    if fam1 is not None:
        fam1[:] = fam_children_in_order(fam1)
    # The wiki's items Q1-Q19 were renumbered to match I1-I19 (Q4-Q9 stripped and refilled, then
    # Q10-Q19, on 2026-11-15): the first nineteen link to the wiki item of their own number; a dump number in that slot is replaced.
    for r in recs:
        m = re.match(r"0 @I(\d+)@ INDI$", r[0])
        if not m or int(m.group(1)) > len(FIRST):
            continue
        keep, i = [r[0]], 1
        while i < len(r):
            if r[i].startswith("1 EXID ") and i + 1 < len(r) and r[i + 1].strip() == f"2 TYPE {ORDERLIFE_ITEM}":
                i += 2
                continue
            keep.append(r[i])
            i += 1
        r[:] = keep + [f"1 EXID Q{m.group(1)}", f"2 TYPE {ORDERLIFE_ITEM}"]
    # new families after the last FAM record
    last = max((i for i, r in enumerate(recs) if re.match(r"0 @F\d+@ FAM", r[0])), default=len(recs) - 1)
    recs[last + 1:last + 1] = new_fams
    out = [l for r in recs for l in r]
    if remap:
        pat = re.compile("|".join(re.escape(k) for k in remap))
        out = [pat.sub(lambda m: remap[m.group(0)], l) for l in out]
    return out
# Their surnames go in SURN only, not in the NAME line (NAME Aster / GIVN Aster / SURN Alpha).
FIRST_SURN = {"Aster": "Alpha", "Andromeda": "Omega"}
EMMA_NAMES = ["Emma 李命玥"]  # beside her primary name, Emma /Leonhart/ 命玥
# The primary name in other languages and scripts, as TRANs under the primary NAME (planning/name-schema.md, "Primary
# names"). Emma Leonhart's Korean primary name is 이명월, with the old one kept as an alias. 이명월 is the Korean reading of 李命玥, which stays as her AKA.
# Aster in Japanese is 宇元親神 and Andromeda 宇末親神; no reading of either is recorded, so the surnames are
# "Alpha" and "Omega" in katakana.
PRIMARY_TRAN = {"Emma Leonhart": [("이명월", "ko")],
                "Aster": [("阿斯特尔", "zh"), ("宇元親神 /アルファ/", "ja"), ("아스터", "ko")],
                "Andromeda": [("安德洛墨達", "zh"), ("宇末親神 /オメガ/", "ja"), ("안드로메다", "ko")]}
FIRST_SEX = {"Aster": "M", "Emma Leonhart": "F", "Andromeda": "F"}  # Aster's sex is M.
EMMA_FS = "PFR5-LDS"
ORDERLIFE_FIRST = {"Q1": "@I1@", "Q3": "@I3@"}  # order.life ids of Aster and Andromeda
# Ancestry records joined onto a text person of the same name, like Aster and Andromeda: their family links, ids and
# citations are grafted onto the text record. The two Jesus records are joined: Jesus is an exception because of the
# Gaiad's large narrative on him.
JOIN_TO_TEXT = {"Q138545": "Jesus"}
# Father links the tree carries that are not held (2026-11-08): Jesus's fathers are Joseph, Pantera and
# Yahweh; "God the Father" goes. (order.life id of the child, NAME of the father to drop.)
DROP_FATHER = {("Q138545", "God the Father")}


def text_uids():
    """Tag ID -> the UID its row in the legacy table holds (each is the UID of that ID's own tag name)."""
    if not LEGACY.exists():
        return {}
    rows = [r.split("\t") for r in LEGACY.read_text(encoding="utf-8").split("\n")[1:] if r]
    # the rows the build registered for a person by name (split-offs and the like: refn is not their own number), whose
    # UID is the UID of that name; a tag row (refn = its number) is keyed by its tag, never by name (2026-11-28)
    NAME_ROW_UIDS.update(r[3] for r in rows if len(r) > 4 and r[1] == "text" and r[3] and r[4] != r[0])
    return {r[0]: r[3] for r in rows if len(r) > 3 and r[1] == "text" and r[3]}


NAME_ROW_UIDS = set()


def appearances():
    """(tag id, name, chapter, stanza) for each distinct tag ID, in order of first appearance; a tag with no ID is
    keyed by its name."""
    seen, out = set(), []
    for n in range(1, 365):
        f = EPIC / f"chapter_{n:03d}.md"
        if not f.exists():
            continue
        raw = f.read_text(encoding="utf-8").replace("\r", "")
        m = TITLE.match(raw)
        body = raw[m.end():].lstrip("\n") if m else raw
        for si, st in enumerate((s for s in re.split(r"\n\s*\n", body) if s.strip()), 1):
            for t in TAG.finditer(st):
                name = t.group(2).strip()
                key = (t.group(1) or "").strip() or name
                if name and key not in seen:
                    seen.add(key)
                    out.append((key, name, n, si))
    return out


FN = re.compile(r"[ \t]*\{\{fn\|[^{}]*\}\}")
MARKUP = re.compile(r"\{\{[a-z]\|(?:[^}|]*\|)?([^}|]+)\}\}")


def citations():
    """tag id -> [(chapter, stanza, line)], every stanza each tag ID occurs in, the line given without markup."""
    out = {}
    for n in range(1, 365):
        f = EPIC / f"chapter_{n:03d}.md"
        if not f.exists():
            continue
        raw = f.read_text(encoding="utf-8").replace("\r", "")
        m = TITLE.match(raw)
        body = raw[m.end():].lstrip("\n") if m else raw
        for si, st in enumerate((s for s in re.split(r"\n\s*\n", body) if s.strip()), 1):
            rows = st.split("\n")
            for t in TAG.finditer(st):
                name = t.group(2).strip()
                key = (t.group(1) or "").strip() or name
                got = out.setdefault(key, [])
                if name and not (got and got[-1][:2] == (n, si)):
                    seg = " ".join(rows[st[:t.start()].count("\n"):st[:t.end()].count("\n") + 1])
                    got.append((n, si, " ".join(MARKUP.sub(r"\1", FN.sub("", seg)).split())))
    return out


def in_puranic_block(qid):
    """order.life's Q160xxx block, which is not to be used (2026-08-18; order.life CLAUDE.md)."""
    return qid[1:].isdigit() and int(qid[1:]) // 1000 == 160


def resolved_names():
    """Tag name -> order.life qid, where Gaiad/genealogy/_resolution.tsv resolves every occurrence of it to one qid."""
    import csv
    path = ROOT / "Gaiad" / "genealogy" / "_resolution.tsv"
    by = {}
    if path.exists():
        with open(path, encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh, delimiter="\t"):
                if r["qid"]:   # old:Qn, the old Wikibase's number: used here only to find the recorded features
                    by.setdefault(" ".join(r["name"].split()), set()).add((r["qid"].removeprefix("old:"), r["method"]))
    out = {}
    for name, hits in by.items():
        qids = {q for q, _ in hits}
        if len(qids) == 1 and not in_puranic_block(next(iter(qids))):
            out[name] = (next(iter(qids)), sorted({m for _, m in hits}))
    return out


OLD_P5 = ROOT / "wikibase" / "analysis" / "old_wikibase_gedcom_full_names.tsv"
_OLD_P5 = None


def _old_p5():
    """{old:Qn: [P5 text, ...]} from the extracted table, read once."""
    global _OLD_P5
    if _OLD_P5 is None:
        _OLD_P5 = {}
        if OLD_P5.exists():
            for row in OLD_P5.read_text(encoding="utf-8").splitlines()[1:]:
                q, t = (row.split("\t") + [""])[:2]
                _OLD_P5.setdefault(q, []).append(t)
    return _OLD_P5
_CLADE = re.compile(r"^(.*?)\s*/([^/]+)/\s*$")
_SURNAME_OK = re.compile(r"^[A-Z][A-Za-z\- ]*$")


def clade_surname(name, qid):
    """The surname the verse person carries in order.life ("Gedcom Full Name", P5), e.g. Hesper /Hesperides/.

    The verse people had surnames from their clades in order.life, and surnames come from each
    person's own sources, never guessed. Taken only where P5's given part is this same name and the surname is a plain
    Latin-script name: no parentheses (Callisto /(Mortal)/), no titles or descriptions ("of", "the"), no other script.
    """
    # 2026-12-04 (rework item, the old Wikibase on its way out of order.life): read from the extracted table
    # wikibase/analysis/old_wikibase_gedcom_full_names.tsv, every old item's P5 that marks a surname, instead of the
    # 165,117 item files; the same texts, so the build does not change.
    for t in _old_p5().get(f"old:{qid}", []):
        m = _CLADE.match(t)
        if not m:
            continue
        given, sur = " ".join(m.group(1).split()), " ".join(m.group(2).split())
        words = sur.lower().split()
        regnal = re.search(r"[IVXL]+$", given)   # Cleopatra VII /Thea Philopator/: an epithet, not a surname
        if given == " ".join(name.split()) and not regnal and _SURNAME_OK.match(sur) and "of" not in words and "the" not in words:
            return sur
    return None


GED_MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]


NEG_YEAR = re.compile(r"(?<![^ ])-(\d+)\b")


def bce_years(line):
    """A DATE line with each negative year ("ABT -500", "3 JUN -44") written as GEDCOM 7's "500 BCE".

    The ancestry file carries BC years as "-N" (exact_date reads them so). GEDCOM 7 has no negative years, and
    webtrees drops the sign: on 2026-10-25 its round trip turned 1,627 such dates into AD ones. A "1500-1510" range
    keeps its hyphen, since only a minus at the start of a word is a sign.
    """
    if not re.match(r"\d+ DATE ", line):
        return line
    return NEG_YEAR.sub(lambda m: f"{m.group(1)} BCE", line)


def exact_date(d):
    """(astronomical year, month, day) for an exact GEDCOM or ISO date ("20 OCT 1963", "1996-02-26"); else None."""
    d = d.strip()
    m = re.fullmatch(r"(\d{1,2}) ([A-Z]{3}) (\d{1,4})( BCE| B\.?C\.?)?", d)
    if m and m.group(2) in GED_MONTHS:
        y = int(m.group(3))
        return (1 - y if m.group(4) else y), GED_MONTHS.index(m.group(2)) + 1, int(m.group(1))
    m = re.fullmatch(r"(-?)(\d{3,4})-(\d\d)-(\d\d)", d)
    if m:
        y = int(m.group(2))
        return (1 - y if m.group(1) else y), int(m.group(3)), int(m.group(4))
    return None


def calendar_notes(lines):
    """Birth and death "in other calendars" notes for a record's exact BIRT and DEAT dates."""
    from calendars import calendar_note
    out = []
    for a, b in zip(lines, lines[1:]):
        for tag, what in (("1 BIRT", "Birth"), ("1 DEAT", "Death")):
            if a.startswith(tag) and b.startswith("2 DATE ") and not any(o.startswith(f"1 NOTE {what} ") for o in out):
                ymd = exact_date(b[7:])
                if ymd and ymd[0] != 0 and 1 <= ymd[1] <= 12 and 1 <= ymd[2] <= 31:
                    try:
                        out.append(f"1 NOTE {what} in other calendars: {calendar_note(*ymd)}")
                    except (ValueError, IndexError):
                        pass
    return out


WIKIDATA_EXT = Path(__file__).resolve().parent.parent / "wikibase" / "analysis" / "wikidata_external_ids.tsv"
_WDEXT = {}


def wikidata_external_ids():
    """{qid: [(property, value)]}: the external ids on each Wikidata item (make_wikidata_external_ids.py)."""
    if not _WDEXT and WIKIDATA_EXT.exists():
        for row in WIKIDATA_EXT.read_text(encoding="utf-8").splitlines()[1:]:
            q, pid, val = row.split("\t")
            q = q.removeprefix("wd:")  # wd:Qn in the file (every stored Q carries its namespace, 2026-12-04)
            _WDEXT.setdefault(q, []).append((pid, val))
    return _WDEXT


# Where an order.life item resolves now (her words named https://order.life/wiki/Item:Q1; the items live on the wiki).
ORDERLIFE_ITEM = "https://wiki.order.life/wiki/Item:"
EXID_LINKS = {ORDERLIFE_ITEM: ("order.life", ORDERLIFE_ITEM),
              "http://www.wikidata.org/entity/": ("Wikidata", "https://www.wikidata.org/wiki/"),
              "https://www.familysearch.org/tree/person/details/": ("FamilySearch",
                                                                    "https://www.familysearch.org/tree/person/details/"),
              "https://www.geni.com/profile/index/": ("Geni", "https://www.geni.com/profile/index/")}


ENGLISH_NAMES = Path(__file__).resolve().parent / "data" / "english_names.tsv"
CJK = re.compile(r"[぀-ヿ㐀-鿿가-힯]")
# Scripts genealogy/scripts/romanize_scripts.py reads into Latin (Cyrillic, Greek, Armenian, Hebrew, Arabic,
# Devanagari, Georgian, Ethiopic, Gothic, Kharosthi, Nabataean): a first NAME in one of them also gets an English
# primary with the original as TRAN.
OTHER_SCRIPT = re.compile(r"[Ͱ-ϿЀ-ӿ԰-֏֐-׿؀-ۿऀ-ॿ"
                          r"Ⴀ-ჿἀ-῿ሀ-፿"
                          "\U00010330-\U0001034f\U00010a00-\U00010a5f\U00010880-\U000108af]")
WIKIDATA_CJK = Path(__file__).resolve().parent.parent / "wikibase" / "analysis" / "wikidata_cjk_labels.tsv"
_WDCJK = {}


def wikidata_cjk():
    """{qid: {lang: label}}: Wikidata's ja/zh/ko labels for people whose names are in other scripts."""
    if not _WDCJK and WIKIDATA_CJK.exists():
        for row in WIKIDATA_CJK.read_text(encoding="utf-8").splitlines()[1:]:
            q, ja, zh, ko = (row.split("	") + ["", "", ""])[:4]
            q = q.removeprefix("wd:")  # wd:Qn in the file (every stored Q carries its namespace, 2026-12-04)
            _WDCJK[q] = {k: v for k, v in (("ja", ja), ("zh", zh), ("ko", ko)) if v}
    return _WDCJK


def english_names():
    """{("name", original) or ("wikidata", qid): (english, lang)} from make_english_names.py's table."""
    out = {}
    if ENGLISH_NAMES.exists():
        for row in ENGLISH_NAMES.read_text(encoding="utf-8").splitlines():
            if row.startswith("#") or not row.strip():
                continue
            kind, key, en, lang = row.split("\t")[:4]
            out[(kind, key)] = (en, lang)
    return out


WIKIDATA_NAMES = Path(__file__).resolve().parent.parent / "wikibase" / "analysis" / "wikidata_primary_names.tsv"
PLACEHOLDER = re.compile(r"^(nn|n\.n\.|unknown|unnamed|\?+|q\d+)(\s|$)", re.I)


def wikidata_names():
    """{qid: (label, family name, family-name item)} from make_wikidata_primary_names.py (the item bare, wd: taken off)."""
    out = {}
    if WIKIDATA_NAMES.exists():
        for row in WIKIDATA_NAMES.read_text(encoding="utf-8").splitlines()[1:]:
            q, label, fam, fq = (row.split("\t") + ["", "", ""])[:4]
            q = q.removeprefix("wd:")  # wd:Qn in the file (every stored Q carries its namespace, 2026-12-04)
            out[q] = (label, fam, fq.removeprefix("wd:"))
    return out


def wikidata_first(lines, table):
    """The primary NAME is the person's Wikidata label (Wikidata generally gives the better name),
    with the surname marked from Wikidata's family name (P734), else from the longest surname the tree's own names
    mark that the label contains. The tree's former primary stays, as an AKA."""
    qid = next((m.group(1) for l in lines for m in [re.search(r"wikidata\.org/(?:wiki|entity)/(Q\d+)", l)] if m), None)
    hit = table.get(qid) if qid else None
    if not hit or not hit[0] or PLACEHOLDER.match(hit[0]):
        return lines, False
    label, fam, fam_q = hit
    i = next((k for k, l in enumerate(lines) if l.startswith("1 NAME ")), None)
    if i is None:
        return lines, False
    # The tree's own marked surname wins where the label does not carry it: a woman's maiden name over the married
    # name a Wikidata label often has (the maiden name takes priority over Wikidata's
    # married name); Elly Olivia /Andersson/ stays, not "Elly Olivia Frisk".
    own = re.search(r"/([^/]+)/", lines[i][7:])
    if own and not re.search(r"(?<!\w)" + re.escape(own.group(1).strip()) + r"(?!\w)", label, re.I):
        return lines, False
    surnames = [l[7:].strip() for l in lines if l.startswith("2 SURN ")]
    sur = None
    sur_q = ""
    for cand in ([fam] if fam else []) + sorted(surnames, key=len, reverse=True):
        m = re.search(r"(?<!\w)" + re.escape(cand) + r"(?!\w)", label, re.I) if cand else None
        if m:
            sur = m
            sur_q = fam_q if cand == fam else ""
            break
    new_text = label if not sur else f"{label[:sur.start()]}/{sur.group(0)}/{label[sur.end():]}"
    new_text = " ".join(new_text.split())
    old = lines[i][7:].strip()
    if " ".join(old.replace("/", " ").split()) == " ".join(new_text.replace("/", " ").split()) and "/" in old \
            and not sur_q:
        return lines, False   # the tree already has this name, with its surname marked (and no family-name item to add)
    j = i + 1
    while j < len(lines) and not lines[j].startswith(("0 ", "1 ")):
        j += 1
    old_block = [l for l in lines[i:j] if not l.startswith(("2 TRAN ", "3 LANG ", "3 SURN ", "3 GIVN "))]
    trans = []
    k = i + 1
    while k < j:   # the translations stay under the primary
        if lines[k].startswith("2 TRAN "):
            trans.append(lines[k])
            k += 1
            while k < j and lines[k].startswith("3 "):
                trans.append(lines[k])
                k += 1
            continue
        k += 1
    usual = ["2 NOTE Usual name"] if "2 NOTE Usual name" in old_block else []
    # Emma, 2026-11-30 ("Everything here is intentional"): the Wikidata display name is NAME with no slashes; the parts are
    # GIVN and SURN, each with its Wikidata item as a level-3 _QID, bare. Only the family-name item is known (P734); no
    # given-name item is fetched, so GIVN carries none rather than a guess.
    if sur:
        givn = " ".join((label[:sur.start()] + " " + label[sur.end():]).split())
        parts = ([f"2 GIVN {givn}"] if givn else []) + [f"2 SURN {sur.group(0)}"] + ([f"3 _QID {sur_q}"] if sur_q else [])
        new = [f"1 NAME {' '.join(label.split())}"] + parts + trans + usual
    else:
        new = [f"1 NAME {new_text}"] + trans + usual
    aka = ["1 NAME " + old_block[0][7:], "2 TYPE AKA"] + [l for l in old_block[1:] if not l.startswith("2 TYPE") and l not in usual]
    out = lines[:i] + new + aka + lines[j:]
    # A later NAME that is now the same as the primary is a repeat, not another name.
    key = " ".join(new_text.replace("/", " ").split()).casefold()
    res, k = [], 0
    while k < len(out):
        if k > i and out[k].startswith("1 NAME ") and " ".join(out[k][7:].replace("/", " ").split()).casefold() == key:
            k += 1
            while k < len(out) and not out[k].startswith(("0 ", "1 ")):
                k += 1
            continue
        res.append(out[k])
        k += 1
    return res, True


FAMILY_TREE_SURNAMES = Path(__file__).resolve().parent.parent / "wikibase" / "analysis" / "family_tree_surnames.tsv"
_FT_KINDS = {"fs": "https://www.familysearch.org/tree/person/details/", "geni": "https://www.geni.com/profile/index/"}


def family_tree_surnames():
    """{(EXID type, id): (mode, value)} from inochi's scripts/family_tree_surnames.py: the surname her own trees mark,
    for a primary name that has none. "mark": the NAME text with the surname marked (same words); "surn": the NAME
    line is left as it is and the surname is a SURN under it, as Aster's SURN Alpha."""
    out = {}
    if FAMILY_TREE_SURNAMES.exists():
        for row in FAMILY_TREE_SURNAMES.read_text(encoding="utf-8").splitlines()[1:]:
            kind, key, mode, value = (row.split("\t") + ["", "", "", ""])[:4]
            if kind in _FT_KINDS and mode in ("mark", "surn") and value:
                out[(_FT_KINDS[kind], key)] = (mode, value)
    return out


def family_tree_surname(lines, table):
    """Apply the family-tree surname to a primary NAME with no surname marked; returns (lines, applied)."""
    i = next((k for k, l in enumerate(lines) if l.startswith("1 NAME ")), None)
    if i is None or "/" in lines[i]:
        return lines, False
    ids = [(b[7:].strip(), a[7:].strip()) for a, b in zip(lines, lines[1:]) if a.startswith("1 EXID ")]
    hit = next((table[k] for k in ids if k in table), None)
    if not hit:
        return lines, False
    mode, value = hit
    j = i + 1
    while j < len(lines) and not lines[j].startswith(("0 ", "1 ")):
        j += 1
    if any(l.startswith("2 SURN ") for l in lines[i:j]):
        return lines, False
    if mode == "mark":
        if " ".join(value.replace("/", " ").split()) != " ".join(lines[i][7:].split()):
            return lines, False
        sur = re.search(r"/([^/]+)/", value).group(1)
        return lines[:i] + [f"1 NAME {value}", f"2 SURN {sur}"] + lines[i + 1:], True
    return lines[:i + 1] + [f"2 SURN {value}"] + lines[i + 1:], True


# Primary names settled with Emma, by the record's Wikidata EXID (ancestry records only; a verse person keeps its tag).
# Q29201, the Yellow Emperor (approved 2026-10-30): /Jī/ Xuānyuán, TRAN /姬/ 轩辕; Gongsun Xuanyuan (Shiji: 姓公孙，
# 名曰轩辕) as an AKA.
FIXED_NAMES = {"Q29201": ("/Jī/ Xuānyuán", ("/姬/ 轩辕", "zh"), ["/Gōngsūn/ Xuānyuán"])}


def fixed_primary_name(lines):
    """The primary NAME from FIXED_NAMES where the record's Wikidata EXID is listed; the former primary stays as an AKA,
    its zh form replaced by the fixed one, its other translations kept under the new primary."""
    wd = [a[7:].strip() for a, b in zip(lines, lines[1:])
          if a.startswith("1 EXID ") and b.strip() == "2 TYPE http://www.wikidata.org/entity/"]
    fx = next((FIXED_NAMES[q] for q in wd if q in FIXED_NAMES), None)
    i = next((k for k, l in enumerate(lines) if l.startswith("1 NAME ")), None)
    if not fx or i is None or lines[i][7:].strip() == fx[0]:
        return lines
    j = i + 1
    while j < len(lines) and not lines[j].startswith(("0 ", "1 ")):
        j += 1
    primary, (zh_text, zh_lang), akas = fx[0], fx[1], fx[2]
    trans, k = [], i + 1
    while k < j:   # translations other than zh stay under the primary
        if lines[k].startswith("2 TRAN "):
            blk = [lines[k]]
            k += 1
            while k < j and lines[k].startswith("3 "):
                blk.append(lines[k])
                k += 1
            if blk[0][7:].strip() == lines[i][7:].strip():   # the former primary is an AKA now, not a TRAN
                continue
            if "3 LANG zh" not in blk and not CJK.search(blk[0]) or "3 LANG ja" in blk or "3 LANG ko" in blk:
                trans += blk
            continue
        k += 1
    sur = re.search(r"/([^/]+)/", primary).group(1)
    zsur = re.search(r"/([^/]+)/", zh_text).group(1)
    new = [f"1 NAME {primary}", f"2 GIVN {primary.split('/')[-1].strip()}", f"2 SURN {sur}",
           f"2 TRAN {zh_text}", f"3 LANG {zh_lang}", f"3 GIVN {zh_text.split('/')[-1].strip()}", f"3 SURN {zsur}"] + trans
    old = ["1 NAME " + lines[i][7:].strip(), "2 TYPE AKA"]
    extra = [l for a in akas for l in (f"1 NAME {a}", "2 TYPE AKA")]
    return lines[:i] + new + old + extra + lines[j:]


def english_first(lines, table):
    """gaiad.ged is an English file: the first NAME is the English primary name, and a name in Chinese, Japanese or
    Korean script goes under it as a TRAN with its LANG (the CJK forms are lesser)."""
    i = next((k for k, l in enumerate(lines) if l.startswith("1 NAME ")), None)
    if i is None or not (CJK.search(lines[i]) or OTHER_SCRIPT.search(lines[i])):
        return lines, False
    orig = lines[i][7:].strip()
    qid = next((m.group(1) for l in lines for m in [re.search(r"wikidata\.org/(?:wiki|entity)/(Q\d+)", l)] if m), None)
    hit = (table.get(("wikidata", qid)) if qid else None) or table.get(("name", orig))
    if not hit:
        return lines, False
    en, lang = hit
    j = i + 1
    while j < len(lines) and not lines[j].startswith(("0 ", "1 ")):
        j += 1
    sub = [l for l in lines[i + 1:j] if not l.startswith(("2 SURN ", "2 GIVN "))]
    sur = re.search(r"/([^/]*)/", en)
    new = [f"1 NAME {en}"] + ([f"2 SURN {sur.group(1).strip()}"] if sur and sur.group(1).strip() else [])
    new += sub + [f"2 TRAN {orig}", f"3 LANG {lang}"]
    return lines[:i] + new + lines[j:], True


EMMA_NAME_BLOCK = [
    # The primary name with its Chinese, Japanese and Korean translations; the Japanese is the
    # katakana of her Wikidata item (Q140568870). The long name is her ceremonial neo-kun'yomi name, English in the
    # original and the Japanese a translation, with the kanji as its TRAN.
    "1 NAME Emma /Leonhart/ 命玥", "2 GIVN Emma", "2 SURN Leonhart",
    "2 TRAN /李/ 命玥", "3 LANG zh", "3 SURN 李", "3 GIVN 命玥",   # surname marked
    "2 TRAN エマ・/レオンハート/", "3 LANG ja", "3 GIVN エマ", "3 SURN レオンハート",
    "2 TRAN /이/ 명월", "3 LANG ko", "3 SURN 이", "3 GIVN 명월", "2 NOTE Usual name",
    "1 NAME /Lǐ/ Mìngyuè", "2 TYPE OTHER", "3 PHRASE Chinese name", "2 TRAN /李/ 命玥", "3 LANG zh",
    "2 NOTE Chinese name",
    "1 NAME Emma Himiko Helensdotter von Bureus Leonhart no Mikotodama", "2 TYPE OTHER",
    "3 PHRASE ceremonial neo-kun'yomi name", "2 TRAN 閻魔日巫女平連娘武李獅心命玥", "3 LANG ja",
]
CJK_LABELS = Path(__file__).resolve().parent.parent / "wikibase" / "analysis" / "name_cjk_labels.tsv"
_CJK = {}


def cjk_labels():
    """{primary name: {lang: form}} from make_cjk_name_labels.py (the genealogy repo's label_in)."""
    if not _CJK and CJK_LABELS.exists():
        for row in CJK_LABELS.read_text(encoding="utf-8").splitlines()[1:]:
            name, ja, zh, ko = row.split("	")
            _CJK[name] = {"ja": ja, "zh": zh, "ko": ko}
    return _CJK


NEVER_SPELLED = Path(__file__).resolve().parent.parent / "wikibase" / "analysis" / "cjk_never_spelled_words.txt"
_NEVER = set()


def spells_out(name):
    """Whether a name holds a word the genealogy repo never spells out in CJK (make_cjk_name_labels.py's list)."""
    if not _NEVER and NEVER_SPELLED.exists():
        _NEVER.update(l.strip() for l in NEVER_SPELLED.read_text(encoding="utf-8").splitlines()
                      if l.strip() and not l.startswith("#"))
    for w in re.split(r"[\s/,()]+", name):
        w = w.strip(".:;\"'")
        if w and w != "I" and w.casefold() in _NEVER:   # "I" is the numeral one, not Norwegian "i"
            return True
    return False


UNKNOWN_MARKERS = Path(__file__).resolve().parent.parent / "wikibase" / "analysis" / "unknown_name_markers.txt"
_UNKNOWN = set()


def unnamed(name):
    """Whether a name holds one of the genealogy repo's unknown-name markers (NN, "No Name", "Без име"): such a person
    has no Chinese, Japanese or Korean form, not ノ・ナメ (make_cjk_name_labels.py writes the list)."""
    if not _UNKNOWN and UNKNOWN_MARKERS.exists():
        _UNKNOWN.update(l.strip() for l in UNKNOWN_MARKERS.read_text(encoding="utf-8").splitlines()
                        if l.strip() and not l.startswith("#"))
    text = " " + " ".join(name.replace("/", " ").casefold().split()) + " "
    return any(f" {m} " in text for m in _UNKNOWN) or any(w.strip(".,") in _UNKNOWN for w in text.split())


NAME_LANG = re.compile(r"^3 PHRASE (zh|ja|ko) (name|reading \()")


def mark_tran_surnames(primary):
    """Mark the surname inside each TRAN of a primary NAME and give it its pieces (the surnames are marked in
    the other languages too). The surname's own reading, from the same composer, is found at
    the end of the translation: ニルス・オルソン・オストレ・ボレ with Østre Bore read オストレ・ボレ becomes
    ニルス・オルソン・/オストレ・ボレ/, with 3 GIVN and 3 SURN."""
    sur = re.search(r"/([^/]+)/", primary[0][7:])
    if not sur:
        return primary
    reads = cjk_labels().get(" ".join(sur.group(1).split()))
    if not reads:
        return primary
    out, k = [], 0
    while k < len(primary):
        l = primary[k]
        if l.startswith("2 TRAN ") and k + 1 < len(primary) and primary[k + 1].startswith("3 LANG "):
            text, lang = l[7:].strip(), primary[k + 1][7:].strip()[:2]
            sub_end = k + 2
            while sub_end < len(primary) and primary[sub_end].startswith("3 "):
                sub_end += 1
            has_pieces = any(x.startswith(("3 SURN ", "3 GIVN ")) for x in primary[k + 2:sub_end])
            r = reads.get(lang)
            if r and "/" not in text and not has_pieces and text.endswith(r) and len(text) > len(r):
                given = text[: -len(r)]
                sep = given[-1] if given[-1] in "・· " else ""
                given = given.rstrip("・· ")
                if given:
                    out += [f"2 TRAN {given}{sep}/{r}/", primary[k + 1], f"3 GIVN {given}", f"3 SURN {r}"]
                    out += primary[k + 2:sub_end]
                    k = sub_end
                    continue
            # The surname's reading once inside the translation, a whole word, with a title or place after it
            # (콘라드 키르부륵 쿤트 for Conrad /Kyrburg/ Count), or the whole translation: marked where it stands.
            at = text.find(r) if r and "/" not in text and not has_pieces and text.count(r) == 1 else -1
            if at >= 0 and (at == 0 or text[at - 1] in "・· ") and (at + len(r) == len(text)
                                                                   or text[at + len(r)] in "・· "):
                given = text[:at].rstrip("・· ")
                out += [f"2 TRAN {text[:at]}/{r}/{text[at + len(r):]}", primary[k + 1]]
                out += ([f"3 GIVN {given}"] if given else []) + [f"3 SURN {r}"]
                out += primary[k + 2:sub_end]
                k = sub_end
                continue
            # A translation of another surname, word for word the same length (the married name a source translated,
            # エリー・オリビア・フリスク under Elly Olivia /Andersson/): its last word becomes the surname's reading,
            # since the maiden name is the name.
            words = re.split(r"[・· ]", text)
            name_words = primary[0][7:].replace("/", " ").split()
            if (r and "/" not in text and not has_pieces and r not in text and len(words) == len(name_words) > 1
                    and primary[0].rstrip().endswith("/")):
                sep = text[len(text) - len(words[-1]) - 1]
                given = text[: len(text) - len(words[-1]) - 1]
                out += [f"2 TRAN {given}{sep}/{r}/", primary[k + 1], f"3 GIVN {given}", f"3 SURN {r}"]
                out += primary[k + 2:sub_end]
                k = sub_end
                continue
        out.append(l)
        k += 1
    return out


def name_blocks_to_tran(body, emma=False):
    """gaiad.ged is an English file: one English primary NAME, with its given name, and the
    Chinese, Japanese and Korean forms under it as TRAN (one per language, a native name over a generated reading,
    with its name pieces). Other names (AKA, generated Chinese names, Horus and temple names, neo-kun'yomi) keep their
    own NAME lines."""
    blocks = []
    for l in body:
        if l.startswith("1 ") or not blocks:
            blocks.append([l])
        else:
            blocks[-1].append(l)
    if emma:
        rest = [b for b in blocks if not b[0].startswith("1 NAME ")]
        return EMMA_NAME_BLOCK + [l for b in rest for l in b]
    pi = next((k for k, b in enumerate(blocks) if b[0].startswith("1 NAME ")), None)
    if pi is None:
        return body
    primary = blocks[pi]
    text = primary[0][7:].strip()
    if not any(l.startswith("2 GIVN ") for l in primary):
        given = text.split("/")[0].strip()
        if given and "/" in text:
            primary.insert(1, f"2 GIVN {given}")
    for k in range(len(primary) - 1):   # a Han TRAN written with the Chinese name dot is Chinese, not "undetermined"
        if primary[k].startswith("2 TRAN ") and primary[k + 1] == "3 LANG und-Hani" and "·" in primary[k]:
            primary[k + 1] = "3 LANG zh"
    # A Han form of a name in Latin script is Chinese too: Japanese writes a foreign name in katakana and Korean in
    # Hangul, so 玛加丽塔 for Margareta, 阿佛列大帝 for Alfred the Great, can only be Chinese. The first one becomes the
    # zh TRAN where the record has no other Chinese form (one per language): not where the composer or Wikidata gives
    # one, since an und-Hani form is often a part of the name only (托尔斯特因 for Torstein /Heimnes/).
    qid0 = next((m.group(1) for l in body for m in [re.search(r"wikidata\.org/(?:wiki|entity)/(Q\d+)", l)] if m), None)
    other_zh = ((cjk_labels().get(" ".join(text.replace("/", " ").split())) or {}).get("zh")
                or (wikidata_cjk().get(qid0, {}) if qid0 else {}).get("zh"))
    if not CJK.search(text) and "3 LANG zh" not in primary and not other_zh:
        k = next((k for k in range(len(primary) - 1)
                  if primary[k].startswith("2 TRAN ") and primary[k + 1] == "3 LANG und-Hani"), None)
        if k is not None:
            primary[k + 1] = "3 LANG zh"
    have = {l[7:].strip()[:2] for l in primary if l.startswith("3 LANG ")}
    have_text = {l[7:].strip() for l in primary if l.startswith("2 TRAN ")}
    native, reading = {}, {}
    for k, b in enumerate(blocks):
        if k == pi or not b[0].startswith("1 NAME "):
            continue
        m = next((NAME_LANG.match(l) for l in b if NAME_LANG.match(l)), None)
        if m:
            (native if m.group(2) == "name" else reading).setdefault(m.group(1), k)
    drop = set()
    # "No Name", "Ukjent", "N.N." are markers, as NN is: no generated CJK form (ノ・ナメ, ウヒェント, ン・ン), not even
    # Wikidata's; a CJK name a source itself gives stays.
    marker = unnamed(text)
    composed = None if marker else cjk_labels().get(" ".join(text.replace("/", " ").split()))
    qid = next((m.group(1) for l in body for m in [re.search(r"wikidata\.org/(?:wiki|entity)/(Q\d+)", l)] if m), None)
    wd = wikidata_cjk().get(qid, {}) if qid and not marker else {}
    if marker:
        drop |= set(reading.values())
        reading = {}
    for lg in ("zh", "ja", "ko"):   # Wikidata's own label first, then our own readers
        if lg not in native and lg not in have and wd.get(lg):
            primary += [f"2 TRAN {wd[lg]}", f"3 LANG {lg}"]
            have.add(lg)
            if lg in reading:
                drop.add(reading[lg])
    for lg in ("zh", "ja", "ko"):
        if lg not in native and composed and lg not in have:
            # The genealogy repo's label composer (make_cjk_name_labels.py) beats a generated token reading.
            primary += [f"2 TRAN {composed[lg]}", f"3 LANG {lg}"]
            have.add(lg)
            if lg in reading:
                drop.add(reading[lg])
            continue
        k = native.get(lg, reading.get(lg))
        if k is None:
            continue
        if lg not in native and spells_out(text):
            # A word-by-word reading of a name holding a connective, title or territorial word spells that word out
            # ("av Sudreim, heiress of" -> アヴ・スドレイム・ヘイレッス); by the genealogy repo's rule it is dropped.
            drop.add(k)
            continue
        t = blocks[k][0][7:].strip()
        if lg not in have and t not in have_text:
            primary += [f"2 TRAN {t}", f"3 LANG {lg}"]
            sur = re.search(r"/([^/]*)/", t)
            if sur and sur.group(1).strip():
                g = t.split("/")[0].strip()
                primary += ([f"3 GIVN {g}"] if g else []) + [f"3 SURN {sur.group(1).strip()}"]
            have.add(lg)
            drop.add(k)
        elif t in have_text or k in reading.values():
            drop.add(k)
        for kk in (reading.get(lg),):   # a generated reading beside a native name is not kept
            if kk is not None and kk != k and lg in have:
                drop.add(kk)
    blocks[pi] = mark_tran_surnames(primary)
    if "2 NOTE Usual name" not in blocks[pi]:   # the usual name, labelled
        blocks[pi].append("2 NOTE Usual name")
    return [l for k, b in enumerate(blocks) if k not in drop for l in b]


def exids(lines):
    """[(type, value)] for a record's EXIDs."""
    return [(b[7:].strip(), a[7:].strip()) for a, b in zip(lines, lines[1:])
            if a.startswith("1 EXID ") and b.startswith("2 TYPE ")]


def with_links(lines):
    """The record's lines with one "Links:" note that also names its Wikidata, FamilySearch and Geni ids."""
    new = [f"{EXID_LINKS[t][0]} {EXID_LINKS[t][1]}{v}" for t, v in exids(lines) if t in EXID_LINKS]
    at = next((i for i, l in enumerate(lines) if l.startswith("1 NOTE Links: ")), None)
    have = lines[at][len("1 NOTE Links: "):].split("; ") if at is not None else []
    add = [l for l in new if l.split(" ", 1)[1] not in {h.split(" ", 1)[-1] for h in have} and l not in have]
    if not add:
        return lines
    note = "1 NOTE Links: " + "; ".join(have + list(dict.fromkeys(add)))
    return lines[:at] + [note] + lines[at + 1:] if at is not None else lines + [note]


def fam_children_in_order(lines):
    """A FAM record's lines with its CHIL lines (and anything under them) sorted by I-number, in the CHIL slots."""
    blocks, cur = [], None
    for l in lines:
        if l.startswith("1 "):
            cur = [l]
            blocks.append(cur)
        elif cur is not None:
            cur.append(l)
        else:
            blocks.append([l])
    num = lambda b: int(re.search(r"@I(\d+)@", b[0]).group(1)) if re.search(r"@I(\d+)@", b[0]) else 0
    kids = iter(sorted((b for b in blocks if b[0].startswith("1 CHIL ")), key=num))
    return [l for b in blocks for l in (next(kids) if b[0].startswith("1 CHIL ") else b)]


def current_identity(lines, persons):
    """An ancestry record with one order.life id takes that person's current Wikidata id and name from order.life.

    The ancestry file is cut from the synoptic tree, which joined an order.life export of 2026-09-30. Identities
    repaired in order.life after that (the 2026-10-11 import-collision repair, the four town records of 2026-10-20:
    Vicchio, Dompierre-sur-Mer, Scheibenberg and Benfeld, which were Simon I of Saarbrucken, Floris II of Holland,
    Eberhard I of Berg-Altena and Hermes) would otherwise stay wrong in the tree. The wrong id and its name are
    dropped, not kept as an AKA: they belong to someone (or something) else."""
    ol = [a[7:].strip() for a, b in zip(lines, lines[1:]) if a.startswith("1 REFN ") and b.strip() == "2 TYPE order.life"]
    if len(ol) != 1:
        return lines, False
    row = persons.get(ol[0]) or {}
    right = (row.get("wikidata_qid") or "").strip()
    wd = [a[7:].strip() for a, b in zip(lines, lines[1:])
          if a.startswith("1 EXID ") and b.strip() == "2 TYPE http://www.wikidata.org/entity/"]
    if not right or not wd or right in wd or len(wd) != 1:
        return lines, False
    wrong = wd[0]
    out = [l.replace(f"1 EXID {wrong}", f"1 EXID {right}") if l.strip() == f"1 EXID {wrong}" else
           l.replace(f"wikidata.org/wiki/{wrong}", f"wikidata.org/wiki/{right}") for l in lines]
    name = (row.get("gedcom") or row.get("label") or "").strip()
    i = next((k for k, l in enumerate(out) if l.startswith("1 NAME ")), None)
    if name and i is not None:
        j = i + 1
        while j < len(out) and not out[j].startswith(("0 ", "1 ")):
            j += 1
        out[i:j] = [f"1 NAME {name}"]
    return out, True


def ancestry_records():
    """The ancestry file's level-0 records, as (xref, tag, [lines]), HEAD/TRLR/SUBM dropped."""
    recs, cur = [], None
    for line in ANCESTRY.read_text(encoding="utf-8-sig").replace("\r", "").split("\n"):
        if not line:
            continue
        if line.startswith("0 "):
            if cur:
                recs.append(cur)
            parts = line.split(" ", 2)
            cur = (parts[1], parts[2].strip() if len(parts) > 2 else "", []) if parts[1].startswith("@") else None
            continue
        if cur:
            cur[2].append(line)
    if cur:
        recs.append(cur)
    return [r for r in recs if r[1] in ("INDI", "FAM", "SOUR")]  # SOUR: the trees the citations point to


def aster_andromeda_family(recs, imap):
    """One family for Aster and Andromeda, as husband and wife, first among the families (so it is F1).

    They are shown as husband and wife in the family F1, not as single parents of Benzet. The ancestry file has each of them as a single
    parent of Benzette and the two as a childless couple; every family whose only parents are Aster and/or Andromeda
    becomes that one family, with all their children. Returns the new records and {dropped family: kept family}.
    """
    src = {v: k for k, v in imap.items() if v in ("@I1@", "@I3@")}
    if len(src) < 2:
        return recs, {}
    pair = {src["@I1@"], src["@I3@"]}
    hits = []
    for x, tag, lines in recs:
        if tag == "FAM":
            parents = {l[7:].strip() for l in lines if l.startswith(("1 HUSB ", "1 WIFE "))}
            if parents and parents <= pair:
                hits.append(x)
    if not hits:
        return recs, {}
    keep = hits[0]
    body = [f"1 HUSB {src['@I1@']}", f"1 WIFE {src['@I3@']}"]
    seen = set(body)
    by_x = {x: lines for x, tag, lines in recs if tag == "FAM"}
    for x in hits:
        skip = False
        for l in by_x[x]:
            if l.startswith("1 "):   # a level-1 line and the lines under it go together
                skip = l.startswith(("1 HUSB ", "1 WIFE ")) or (l.startswith("1 CHIL ") and l in seen)
                seen.add(l)
            if not skip:
                body.append(l)
    out, placed = [], False
    for r in recs:
        if r[1] == "FAM" and not placed:
            out.append((keep, "FAM", body))
            placed = True
        if r[1] != "FAM" or r[0] not in hits:
            out.append(r)
    return out, {x: keep for x in hits[1:]}


def birth_year(lines):
    """The year of a record's first BIRT DATE, BC negative; None if it has none."""
    for a, b in zip(lines, lines[1:]):
        if a.startswith("1 BIRT") and b.startswith("2 DATE "):
            d = b[7:]
            m = re.match(r"(\d{3,4})-\d\d", d.strip())
            nums = [m.group(1)] if m else re.findall(r"\d{3,4}", d) or re.findall(r"\d+", d)
            if nums:
                y = int(nums[-1] if not m else nums[0])
                return -y if re.search(r"B\.?C", d) else y
            return None
    return None


def walk_numbering(recs, imap, n):
    """Number the ancestry people and the families by the FamilySearch-style walk (planning/gaiad-ged-numbering.md).

    A FamilySearch-style algorithm altogether: the FamilySearch walk replaces the spouse pass, and takes each person's
    line in turn. For each person in individual order, the ones the
    walk numbers included: their spouse families, then their parents' family, then each generation above it, father's
    side before mother's. In each family the father, the mother, then the children oldest first get the next I-number
    if they have none; each family the next F-number. People the walk never reaches follow, in the file's order.
    imap holds the joined records (I1, I2, I3) and is extended; n is the last number used (the Gaiad's text block).
    """
    fams = {x: lines for x, tag, lines in recs if tag == "FAM"}
    years = {x: birth_year(lines) for x, tag, lines in recs if tag == "INDI"}
    husb, wife, chil, famc, fams_of = {}, {}, {}, {}, {}
    for f, lines in fams.items():
        kids = []
        for l in lines:
            p = l[7:].strip()
            if l.startswith("1 HUSB "):
                husb.setdefault(f, p)
                fams_of.setdefault(p, []).append(f)
            elif l.startswith("1 WIFE "):
                wife.setdefault(f, p)
                fams_of.setdefault(p, []).append(f)
            elif l.startswith("1 CHIL "):
                kids.append(p)
                famc.setdefault(p, []).append(f)
        dated = iter(sorted((k for k in kids if years.get(k) is not None), key=lambda k: years[k]))
        chil[f] = [next(dated) if years.get(k) is not None else k for k in kids]   # undated ones keep their place
    by_num = {int(v[2:-1]): k for k, v in imap.items()}
    fmap, climbed = {}, set()

    def number_person(p):
        nonlocal n
        if p not in imap:
            n += 1
            imap[p] = f"@I{n}@"
            by_num[n] = p

    def number_family(f):
        if f not in fmap:
            fmap[f] = f"@F{len(fmap) + 1}@"
            for p in [husb.get(f), wife.get(f)] + chil[f]:
                if p:
                    number_person(p)

    def walk(p):
        for f in fams_of.get(p, ()):
            number_family(f)
        frontier = list(famc.get(p, ()))
        while frontier:   # one generation at a time, father's side first
            nxt = []
            for f in frontier:
                number_family(f)
                if f in climbed:
                    continue
                climbed.add(f)
                for parent in (husb.get(f), wife.get(f)):
                    nxt.extend(famc.get(parent, ()) if parent else ())
            frontier = nxt

    i = 0
    order = [x for x, tag, _ in recs if tag == "INDI"]
    rest = iter(order)
    while True:
        i += 1
        if i > n:
            p = next((x for x in rest if x not in imap), None)   # the next person the walk has not reached
            if p is None:
                break
            number_person(p)
        p = by_num.get(i)
        if p:
            walk(p)
    for f in fams:   # families with no member reached (none expected: every family has a member)
        if f not in fmap:
            fmap[f] = f"@F{len(fmap) + 1}@"
    return imap, fmap, n


OLD_TYPE = "old order.life Wikibase number, not an identity"


def mark_old_wikibase_ids(w):
    """Every `1 REFN Qn` / `2 TYPE order.life` in the output becomes `1 REFN old:Qn` / `2 TYPE <OLD_TYPE>`.

    Those numbers are the old Wikibase's (the legacy GEDCOM's REFNs and the joins made from them), not the new
    wiki.order.life's. Emma, 2026-11-29 (the inochi-no-michikyo rework item): old Qs are "literally nothing", never
    identity, and every stored Q carries its namespace. The build still uses them internally to find each person's
    features; only the published file is marked, at the last step."""
    out, n = [], 0
    for i, line in enumerate(w):
        if line.startswith("2 TYPE order.life") and line.strip() == "2 TYPE order.life" and out \
                and re.fullmatch(r"1 REFN Q\d+", out[-1].strip()):
            out[-1] = "1 REFN old:" + out[-1].strip()[7:]
            out.append(f"2 TYPE {OLD_TYPE}")
            n += 1
        else:
            out.append(line)
    return out, n


def build(out_path):
    w = []
    add = w.append
    stamp = datetime.now(timezone.utc)
    add("0 HEAD")
    add("1 GEDC")
    add("2 VERS 7.0")
    # The extension tags of the patronymics (patronymics()), declared as GEDCOM 7 asks.
    add("1 SCHMA")
    for t in ("_ROLE", "_PATR", "_MATR", "_FATH", "_MOTH"):
        add(f"2 TAG {t} https://order.life/gedcom/{t}")
    add("1 SOUR ORDERLIFE")
    add("2 NAME The Gaiad - order.life")
    add(f"1 DATE {stamp.day} {['JAN','FEB','MAR','APR','MAY','JUN','JUL','AUG','SEP','OCT','NOV','DEC'][stamp.month-1]} {stamp.year}")
    add("1 NOTE The individuals of the Gaiad in order of first appearance (I1 Aster, I2 Emma Leonhart, I3 Andromeda first),")
    add("2 CONT strictly from the text; then Emma Leonhart's ancestry from her family tree.")
    add("0 @S1@ SOUR")
    add("1 TITL The Gaiad")
    add("1 WWW https://order.life/gaiad/")

    apps = appearances()
    first_seen = {key: (ch, st) for key, name, ch, st in apps}
    key_of = {}
    for key, name, ch, st in apps:
        key_of.setdefault(name, key)
    uid_of = text_uids()
    n = 0
    text_num = {}
    # Every Gaiad figure has a SEX: the three first ones as set in FIRST_SEX, the others as order.life's genealogy has the person of that name (U where it does not say or the name
    # is not one person there).
    recs = ancestry_records() if ANCESTRY.exists() else []
    feats = None
    if recs:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import snapshot_features   # the replay of the old-Wikibase features, keyed by authority UUID (2026-12-04)
        feats = snapshot_features.make()
    sex_by_label = {}
    if feats:
        seen_labels = {}
        for q, r in feats.persons.items():
            lb = (r.get("label") or "").strip()
            if lb:
                seen_labels.setdefault(lb, set()).add(feats.sex_of.get(q, "U"))
        sex_by_label = {lb: next(iter(s)) for lb, s in seen_labels.items() if len(s) == 1}
    cited = citations()
    resolved = resolved_names() if feats else {}
    n_resolved_text = [0]

    key_xref = {}

    def indi(key, name, ged_name, where):
        nonlocal n
        n += 1
        key_xref.setdefault(key, f"@I{n}@")
        text_num.setdefault(" ".join(name.split()), f"@I{n}@")
        if feats and name not in FIRST_SEX and ged_name == name:
            hit0 = resolved.get(" ".join(name.split()))
            sur = clade_surname(name, hit0[0]) if hit0 else None
            if sur:
                ged_name = f"{name} /{sur}/"
        add(f"0 @I{n}@ INDI")
        add(f"1 NAME {' '.join(ged_name.split())}")   # a tag wrapped across a line break is one name (UID unchanged)
        if ged_name.count("/") == 2 and ged_name.split("/")[1].strip():
            add(f"2 SURN {ged_name.split('/')[1].strip()}")
        if name in FIRST_SURN:
            add(f"2 GIVN {name}")
            add(f"2 SURN {FIRST_SURN[name]}")
        for text, lg in PRIMARY_TRAN.get(name, ()):
            add(f"2 TRAN {text}")
            add(f"3 LANG {lg}")
        # no SEX line where the sex is not known, not SEX U (marked unknown, a merged record's sex
        # turns into conflicting data instead of inheriting the known sex)
        sex = FIRST_SEX.get(name) or sex_by_label.get(name)
        if sex:
            add(f"1 SEX {sex}")
        add(f"1 REFN {n}")
        add("2 TYPE Gaiad individual number")
        # a numbered tag the frozen legacy table does not hold takes its name's UID only where a person row of the table
        # is keyed by that name (Bastian, tag 4775, row 90850); otherwise a UID of its tag and name, as a split-off
        # person has: by name alone, the ch 16 Prometheus (tag 90923) took the Titan's UID (tag row 2001) (2026-11-28)
        by_name = str(uuid.uuid5(NS, name))
        add(f"1 UID {uid_of.get(key) or (by_name if not key.isdigit() or by_name in NAME_ROW_UIDS else uuid.uuid5(NS, key + '#' + name))}")
        if where:
            ch, st = where
            cites = cited.get(key) or [(ch, st, "")]
            k = len(cites)
            many = f"; named in {k} stanzas" if k > 1 else ""
            add(f"1 NOTE First named in the Gaiad, chapter {ch} (https://order.life/gaiad/{ch:03d}/#s{st}){many}.")
            for lg, text in (("zh", f"在《盖亚德》中：首次出现于第{ch}章（Gaiad {ch}.{st}）；共有{k}节提及。"),
                             ("ja", f"『ガイアド』では：第{ch}章（Gaiad {ch}.{st}）に初出、{k}連で言及。"),
                             ("ko", f"《가이아드》에서: 제{ch}장(Gaiad {ch}.{st})에 처음 등장, {k}개 연에서 언급.")):
                add(f"2 TRAN {text}")
                add(f"3 LANG {lg}")
            for c_ch, c_st, line in cites:   # a citation for every stanza the name is in
                add("1 SOUR @S1@")
                add(f"2 PAGE Gaiad {c_ch}.{c_st}")
                if line:
                    add("2 DATA")
                    add(f"3 TEXT {'@' + line if line.startswith('@') else line}")
                add(f"2 NOTE https://order.life/gaiad/{c_ch:03d}/#s{c_st}")
        # The person the project's entity resolution gives this name (every occurrence to one order.life id; never a
        # fuzzy match) lends the record its feature lines: names in other scripts, calendars, links, cladoplasts.
        hit = resolved.get(" ".join(name.split())) if feats and name not in FIRST_SEX else None
        if hit:
            q, methods = hit
            more = feats.lines(q)
            if more:
                add(f"1 NOTE Resolved to order.life {q} by the Gaiad's entity resolution ({', '.join(methods)}).")
                w.extend(more)
                n_resolved_text[0] += 1

    for name, ged in FIRST:
        indi(key_of.get(name, name), name, ged, first_seen.get(key_of.get(name, name)))
        if name == "Emma Leonhart":
            # Her own names: 閻魔日巫女平連娘武李獅心命玥 comes from her label; these two beside it.
            for other in EMMA_NAMES:
                add(f"1 NAME {other}")
                add("2 TYPE AKA")
    firsts = {key_of.get(f[0], f[0]) for f in FIRST}
    for key, name, ch, st in apps:
        if key not in firsts:
            indi(key, name, name, (ch, st))
    n_text = n

    # Emma's ancestry, renumbered after the text block; her record becomes I2, order.life's Aster and Andromeda I1, I3.

    def first_of(lines):
        if any(l.strip() in (f"1 EXID {EMMA_FS}", f"1 _FSFTID {EMMA_FS}") for l in lines):
            return "@I2@"
        for a, b in zip(lines, lines[1:]):
            if a.startswith("1 REFN ") and b.strip() == "2 TYPE order.life":
                hit = ORDERLIFE_FIRST.get(a[7:].strip())
                if hit:
                    return hit
                if a[7:].strip() in JOIN_TO_TEXT:
                    return text_num.get(JOIN_TO_TEXT[a[7:].strip()])
        return None

    imap = {}
    for x, tag, lines in recs:
        if tag == "INDI":
            hit = first_of(lines)
            if hit and hit not in imap.values():
                imap[x] = hit
    grafted = {"@I1@", "@I2@", "@I3@"} | {v for v in imap.values()}
    # drop the father links she does not hold (DROP_FATHER): the child leaves that family
    if DROP_FATHER:
        rq = {}
        nm = {}
        for x, tag, lines in recs:
            if tag == "INDI":
                for a, b in zip(lines, lines[1:]):
                    if a.startswith("1 REFN ") and b.strip() == "2 TYPE order.life":
                        rq[x] = a[7:].strip()
                nm[x] = next((" ".join(l[7:].replace("/", " ").split()) for l in lines if l.startswith("1 NAME ")), "")
        new = []
        for x, tag, lines in recs:
            if tag == "FAM":
                husb = next((l[7:].strip() for l in lines if l.startswith("1 HUSB ")), None)
                lines = [l for l in lines if not (l.startswith("1 CHIL ")
                         and (rq.get(l[7:].strip()), nm.get(husb, "")) in DROP_FATHER)]
            new.append((x, tag, lines))
        recs = new
    recs, merged_into = aster_andromeda_family(recs, imap)
    imap, fmap, n = walk_numbering(recs, imap, n)
    nf = len(fmap)
    for x, into in merged_into.items():
        fmap[x] = fmap[into]
    # Records are written in number order: the numbers are the order (planning/gaiad-ged-numbering.md).
    num = lambda r: int((imap.get(r[0]) or fmap.get(r[0]) or "@X0@")[2:-1])
    recs = (sorted((r for r in recs if r[1] == "INDI"), key=num) + sorted((r for r in recs if r[1] == "FAM"), key=num)
            + [r for r in recs if r[1] not in ("INDI", "FAM")])
    ptr = re.compile(r"@[^@\s]+@")
    # The synoptic tree carries links on the FAM records only; give each person their FAMC/FAMS back.
    back = {}
    for x, tag, lines in recs:
        if tag == "FAM":
            for l in lines:
                if l.startswith(("1 HUSB ", "1 WIFE ", "1 CHIL ")):
                    kind = "FAMC" if l.startswith("1 CHIL ") else "FAMS"
                    back.setdefault(l[7:].strip(), []).append(f"1 {kind} {x}")
    # The per-person features (gedcom_features.py: readings, neo-kun'yomi, Chinese, temple, Horus and Abrahamic names,
    # lineage names, other calendars, links, cladoplasts) for everyone who carries an order.life id.
    # More of her ancestors joined to order.life, on an exact Wikidata or Geni id only: where exactly one order.life
    # person has the id, no other record already carries that person, and exactly one record would take them.
    joins = {}
    if feats:
        def olid(lines):
            return next((a[7:].strip() for a, b in zip(lines, lines[1:])
                         if a.startswith("1 REFN ") and b.strip() == "2 TYPE order.life"), None)
        carried = {olid(lines) for _, tag, lines in recs if tag == "INDI"} - {None}
        by_wd, by_geni = {}, {}
        for q, r in feats.persons.items():
            for col, into in (("wikidata_qid", by_wd), ("geni_id", by_geni)):
                v = (r.get(col) or "").strip()
                if v:
                    into.setdefault(v, set()).add(q)
        wanted = {}
        for x, tag, lines in recs:
            if tag != "INDI" or olid(lines):
                continue
            ids = dict((t, v) for t, v in exids(lines))
            for t, index in (("http://www.wikidata.org/entity/", by_wd), ("https://www.geni.com/profile/index/", by_geni)):
                qs = index.get(ids.get(t, ""), set())
                if len(qs) == 1:
                    q = next(iter(qs))
                    if q not in carried and not in_puranic_block(q):
                        wanted.setdefault(q, []).append(x)
                    break
        joins = {xs[0]: q for q, xs in wanted.items() if len(xs) == 1}
    n_cal = n_fs = n_en = n_wd = n_ident = n_ft = 0
    ft_table = family_tree_surnames()
    en_table = english_names()
    wd_table = wikidata_names()
    links = {}
    for x, tag, lines in recs:
        if tag == "INDI":
            have = {l.strip() for l in lines}
            lines = lines + [l for l in back.get(x, ()) if l not in have]
            if not any(l.startswith("1 SEX ") for l in lines):
                lines.append("1 SEX U")   # every person has a SEX; U where no source gives one
            if imap[x] not in grafted:   # those have theirs already
                lines = lines + [f"1 REFN {imap[x][2:-1]}", "2 TYPE Gaiad individual number"]
            if x in joins:
                lines = lines + [f"1 REFN {joins[x]}", "2 TYPE order.life"]
            if feats:
                lines, done = current_identity(lines, feats.persons)
                n_ident += done
            if feats:
                qs = [a[7:].strip() for a, b in zip(lines, lines[1:])
                      if a.startswith("1 REFN ") and b.strip() == "2 TYPE order.life"]
                if qs:   # a record can carry more than one order.life id; each gives its lines
                    for q in qs:
                        lines = lines + feats.lines(q)
                else:
                    # Name-only features (readings, neo-kun'yomi, a generated Chinese name) from the record's own
                    # NAME, as the 10-15 build gave her synoptic ancestors; nothing that needs an order.life id.
                    nm = next((l[7:].strip() for l in lines if l.startswith("1 NAME ")), "")
                    if nm:
                        pid = f"ancestry:{x}"
                        feats.persons[pid] = {"qid": pid, "label": " ".join(nm.replace("/", " ").split()), "gedcom": nm}
                        more = feats.lines(pid)
                        del feats.persons[pid]
                        # No generated reading in a language the tree already transcribes the name into.
                        tran = {"zh" if b[7:].strip().startswith(("zh", "und-Hani")) else b[7:].strip()[:2]
                                for a, b in zip(lines, lines[1:]) if a.startswith("2 TRAN ") and b.startswith("3 LANG ")}
                        blocks = []
                        for l in more:
                            if l.startswith("1 ") or not blocks:
                                blocks.append([l])
                            else:
                                blocks[-1].append(l)
                        for b in blocks:
                            ph = next((l for l in b if l.startswith("3 PHRASE ")), "")
                            if b[0].startswith("1 NAME ") and " reading (" in ph and ph[9:11] in tran:
                                feats.counts["readings"] -= 1
                            else:
                                lines = lines + b
                # Every exact date gets its other calendars, not only those order.life holds.
                cal = [c for c in calendar_notes(lines) if not any(l.startswith(c.split(":")[0]) for l in lines)]
                n_cal += len(cal)
                lines = lines + cal
                before = any("familysearch" in l for l in lines if l.startswith("1 NOTE Links: "))
                lines = with_links(lines)
                n_fs += not before and any("familysearch" in l for l in lines if l.startswith("1 NOTE Links: "))
            if imap[x] not in grafted:   # after the features, which read the original NAME
                lines, done = wikidata_first(lines, wd_table)
                n_wd += done
                lines, done = english_first(lines, en_table)
                n_en += done
                lines = fixed_primary_name(lines)
                lines, done = family_tree_surname(lines, ft_table)
                n_ft += done
        fixed =[ptr.sub(lambda m: imap.get(m.group(0)) or fmap.get(m.group(0)) or m.group(0), l) for l in lines]
        if tag == "INDI":   # a link to a family merged into F1 would otherwise appear twice
            fixed = [l for i, l in enumerate(fixed) if not l.startswith(("1 FAMC ", "1 FAMS ")) or l not in fixed[:i]]
        if tag == "FAM":   # children in the order the walk numbered them, oldest first
            fixed = fam_children_in_order(fixed)
        # The order.life item as its own EXID (I1 Aster gets the EXID Q1; the wiki's items are external ids in the
        # GEDCOM), added before a graft, which keeps EXIDs and drops the REFN.
        if tag == "INDI":
            ol = [a[7:].strip() for a, b in zip(fixed, fixed[1:])
                  if a.startswith("1 REFN Q") and b.strip() == "2 TYPE order.life"]
            for q in dict.fromkeys(ol):
                if f"1 EXID {q}" not in fixed:
                    fixed = fixed + [f"1 EXID {q}", f"2 TYPE {ORDERLIFE_ITEM}"]
            # every external id on the person's Wikidata item, each its own EXID;
            # make_wikidata_external_ids.py writes the table
            wd = [a[7:].strip() for a, b in zip(fixed, fixed[1:])
                  if a.startswith("1 EXID Q") and b.strip() == "2 TYPE http://www.wikidata.org/entity/"]
            have = {(a[7:].strip(), b[7:].strip()) for a, b in zip(fixed, fixed[1:])
                    if a.startswith("1 EXID ") and b.startswith("2 TYPE ")}
            for q in dict.fromkeys(wd):
                for pid, val in wikidata_external_ids().get(q, ()):
                    t = f"http://www.wikidata.org/entity/{pid}"
                    if (val, t) not in have:
                        have.add((val, t))
                        fixed = fixed + [f"1 EXID {val}", f"2 TYPE {t}"]
        target = imap.get(x)
        if target in grafted:
            keep, prev = [], ""
            for l in fixed:   # family links, ids and citations, and the feature lines after the record's own
                if (l.startswith(("1 FAMC", "1 FAMS", "1 EXID", "1 SOUR @"))
                        or (l.startswith(("2 TYPE http", "2 PAGE ")) and prev.startswith(("1 EXID", "1 SOUR @")))
                        or keep and not l.startswith(("1 REFN", "2 TYPE order.life", "1 SEX"))):
                    keep.append(l)
                prev = l
            primary = {t for name, ged in FIRST if f"@I{FIRST.index((name, ged)) + 1}@" == target
                       for t, _ in PRIMARY_TRAN.get(name, ())}
            langs = {lg for name, ged in FIRST if f"@I{FIRST.index((name, ged)) + 1}@" == target
                     for _, lg in PRIMARY_TRAN.get(name, ())}
            if primary:   # a label that is already the primary name's TRAN is not repeated as another NAME, and a
                # name in a language the primary name already has a TRAN for gives way to it (Aster's plain アスター
                # beside her kami title)
                blocks = []
                for l in keep:
                    if l.startswith("1 ") or not blocks:
                        blocks.append([l])
                    else:
                        blocks[-1].append(l)
                keep = [l for b in blocks
                        if not (b[0].startswith("1 NAME ") and (b[0][7:].strip() in primary
                                                                or any(f"3 PHRASE {lg} name" == x for lg in langs
                                                                       for x in b)))
                        for l in b]
            links[target] = keep
            continue
        add(f"0 {imap.get(x) or fmap.get(x) or x} {tag}")
        w.extend(fixed)
    # Graft the joined records' family links, ids and citations onto I1, I2, I3, at the end of each record (so a
    # NAME keeps its SURN and other parts directly under it).
    for target, fam_lines in links.items():
        if fam_lines:
            i = w.index(f"0 {target} INDI") + 1
            while i < len(w) and not w[i].startswith("0 "):
                i += 1
            w[i:i] = fam_lines
    # One English primary NAME per person, with the zh, ja and ko forms under it as TRAN.
    out, i = [], 0
    while i < len(w):
        out.append(w[i])
        if w[i].startswith("0 @I") and w[i].endswith(" INDI"):
            j = i + 1
            while j < len(w) and not w[j].startswith("0 "):
                j += 1
            out.extend(name_blocks_to_tran(w[i + 1:j], emma=w[i] == "0 @I2@ INDI"))
            i = j
            continue
        i += 1
    w[:] = [bce_years(line) for line in out]
    w[:] = early_families(w)
    w[:], person, prune_stats = split_and_prune(w, key_xref, n)
    w[:], scripture_stats = scripture_relations(w, key_xref, person)
    scripture_stats.update(prune_stats)
    w[:], n_patr = patronymics(w)
    scripture_stats["patronymic or matronymic surnames marked"] = n_patr
    add("0 TRLR")
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    # Gothic script for everyone, as a standard label (gothic.py).
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import gothic
    w, n_gothic = gothic.add_names(w)
    # The Gaiad legacy numbers held in the pipeline: xrefs, merges, one NOTE per person (gedcom_legacy.py).
    import gedcom_legacy
    w, legacy_stats = gedcom_legacy.apply(w)
    w = walk_order_families(w)
    w, n_old = mark_old_wikibase_ids(w)
    out_path.write_text("\n".join(w) + "\n", encoding="utf-8-sig", newline="\n")
    stats = {"old Wikibase numbers marked old:": n_old, "text individuals": n_text, "ancestry individuals": n - n_text, "families": nf,
             "text individuals with resolved features": n_resolved_text[0],
             "ancestors newly joined to order.life": len(joins), "calendar notes from the tree's own dates": n_cal,
             "link notes newly naming FamilySearch": n_fs, "CJK first names given an English primary name": n_en, "primary names from Wikidata": n_wd, "family-tree surnames": n_ft,
             "ancestry records given order.life's current Wikidata id and name": n_ident}
    if feats:
        stats.update({f"feature: {k}": v for k, v in sorted(feats.counts.items())})
    stats.update(scripture_stats)
    stats["gothic names"] = n_gothic
    stats.update(legacy_stats)
    stats["bytes"] = out_path.stat().st_size
    return stats


_PATRONYMIC_ENDINGS = ("sson", "son", "sen", "s", "sdotter", "dotter", "sdatter", "datter", "sdóttir", "dóttir",
                       "dottir", "ovich", "evich", "ovitch", "ovna", "evna", "ovic", "ević", "ović")
_DAUGHTER = ("dotter", "datter", "dóttir", "dottir", "ovna", "evna")


def _given_first_word(name_line):
    text = name_line[7:].strip()
    before = text.split("/")[0].split()
    return before[0].strip(",.;:'\"()") if before else ""


def _named_after(surname, parent_given):
    """True where the surname is the parent's given name with a patronymic ending: Anders -> Andersson, Andersdotter;
    Gunder -> Gunderson; Ivan -> Ivanovich. The stem may drop the given name's last letter (Olav -> Olsen is not
    caught, by design: only clear cases)."""
    s, g = surname.lower(), parent_given.lower()
    if len(g) < 2:
        return False
    for k in (len(g), len(g) - 1):
        stem = g[:k]
        if k >= 2 and s.startswith(stem) and s[len(stem):] in _PATRONYMIC_ENDINGS:
            return True
    return False


def patronymics(w):
    """Mark a primary surname that is a patronymic or matronymic as such: a patronymic can be a
    surname, marked by a custom tag saying it is a patronymic or matronymic. Only where
    the record itself shows it: the surname is the father's (or mother's) given name with a patronymic ending, so a
    hereditary Andersson whose father is not an Anders is left alone. Layout (the one in queue.md since 2026-10-30;
    the _FATH/_MOTH part decided by the session on 2026-11-27):
        1 NAME Magnus /Magnusson/
        2 SURN Magnusson
        3 _ROLE patronymic
        2 _PATR Magnusson
        3 _FATH Magnus
    and _MATR with _MOTH for a matronymic. Returns (lines, count)."""
    starts = [i for i, l in enumerate(w) if l.startswith("0 ")]
    starts.append(len(w))
    recs = {}
    for a, b in zip(starts, starts[1:]):
        parts = w[a].split()
        if len(parts) >= 3 and parts[2] in ("INDI", "FAM"):
            recs[parts[1]] = (parts[2], a, b)
    first_name, sex = {}, {}
    for x, (tag, a, b) in recs.items():
        if tag == "INDI":
            nl = next((w[k] for k in range(a + 1, b) if w[k].startswith("1 NAME ")), None)
            if nl:
                first_name[x] = (_given_first_word(nl), nl)
            sex[x] = next((w[k][6:].strip() for k in range(a + 1, b) if w[k].startswith("1 SEX ")), "")
    # How each given name is sexed across the whole file: a mother called Pehr or a father called Helga is most often a
    # SEX error in the tree, so the parent's SEX is used only where it agrees with most bearers of the name.
    by_name = {}
    for x, (g, _) in first_name.items():
        if sex.get(x) in ("M", "F"):
            c = by_name.setdefault(g.lower(), {"M": 0, "F": 0})
            c[sex[x]] += 1
    def usual_sex(g):
        c = by_name.get(g.lower(), {"M": 0, "F": 0})
        return "M" if c["M"] > c["F"] else "F" if c["F"] > c["M"] else ""
    parents = {}
    for x, (tag, a, b) in recs.items():
        if tag == "FAM":
            h = next((w[k][7:].strip() for k in range(a + 1, b) if w[k].startswith("1 HUSB ")), None)
            f = next((w[k][7:].strip() for k in range(a + 1, b) if w[k].startswith("1 WIFE ")), None)
            parents[x] = (h, f)
    inserts = {}   # line index -> lines to put after it
    roles = {}
    n = 0
    for x, (tag, a, b) in recs.items():
        if tag != "INDI" or x not in first_name:
            continue
        nl = first_name[x][1]
        m = re.search(r"/([^/]+)/", nl)
        if not m or " " in m.group(1).strip():
            continue
        sur = m.group(1).strip()
        fams = [w[k][7:].strip() for k in range(a + 1, b) if w[k].startswith("1 FAMC ")]
        hit = None
        for fam in fams:
            # by the parent's own SEX, not the family slot (some trees put a father under WIFE): a male parent's
            # name makes a patronymic, a female parent's a matronymic; a parent of unknown sex is not used
            for par in parents.get(fam, (None, None)):
                if par in first_name and _named_after(sur, first_name[par][0])                         and sex.get(par) == usual_sex(first_name[par][0]):
                    if sex.get(par) == "M":
                        hit = ("patronymic", "_PATR", "_FATH", first_name[par][0])
                    elif sex.get(par) == "F":
                        hit = ("matronymic", "_MATR", "_MOTH", first_name[par][0])
                    if hit:
                        break
            if hit:
                break
        if not hit:
            continue
        i = next(k for k in range(a + 1, b) if w[k] == nl)
        j = i + 1
        while j < b and not w[j].startswith(("0 ", "1 ")):
            j += 1
        if any(w[k].startswith(("2 _PATR ", "2 _MATR ")) for k in range(i, j)):
            continue
        s_line = next((k for k in range(i + 1, j) if w[k] == f"2 SURN {sur}"), None)
        role, ptag, ptag2, given = hit
        if s_line is None:
            inserts.setdefault(i, []).extend([f"2 SURN {sur}", f"3 _ROLE {role}"])
        else:
            roles[s_line] = f"3 _ROLE {role}"
        inserts.setdefault(j - 1, []).extend([f"2 {ptag} {sur}", f"3 {ptag2} {given}"])
        n += 1
    out = []
    for k, l in enumerate(w):
        out.append(l)
        if k in roles:
            out.append(roles[k])
        if k in inserts:
            out.extend(inserts[k])
    return out, n


def next_free(path):
    """gaiad.ged, else gaiad1.ged, gaiad2.ged, ...: the first name not yet on disk, numbered as part of
    the generation; in CI the directory is new, so it is always
    gaiad.ged there, and locally each build is a new file, which gets around the deduplication some family tree
    programs do on import."""
    path = Path(path)
    k = 0
    while (cand := path if k == 0 else path.with_name(f"{path.stem}{k}{path.suffix}")).exists():
        k += 1
    return cand


if __name__ == "__main__":
    dest = Path(sys.argv[1]) if len(sys.argv) > 1 else next_free(ROOT / "site" / "gaiad.ged")
    for k, v in build(dest).items():
        print(f"  {k}: {v:,}")
