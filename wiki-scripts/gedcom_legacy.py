"""
The Gaiad legacy numbers, held in the pipeline: gaiad.ged's numbering, its merges, and one NOTE per person, applied at
the end of build_gaiad_ged.py.

Every current id goes in as a reference number of type "Gaiad legacy number" and into the person's one NOTE (the
links first, then the quotes, then any article); the duplicates the textual identification makes are merged in the
GEDCOM generation, into the earlier one. All of it holds within the pipeline itself.

The build numbers people by position (first appearance in the Gaiad, then the ancestry walk), so every chapter edit
moved everyone after it (from I2663 on, 86,224 people moved between 2026-10-20 and 2026-10-29). So here:

  numbering   wikibase/analysis/gaiad_legacy_numbers.tsv holds each person's number for good (frozen from the live
              file of 2026-10-29 04:19 UTC). Every record is matched to its row by a key that does not move: the UID
              for the text's individuals, an id held by that one person alone (FamilySearch, Geni, Wikidata,
              order.life) for the ancestry, else a name held by that one person alone. It carries
              REFN <number> / TYPE Gaiad legacy number. Someone new gets the next free number, in file
              order, and is written into the table, so the number holds from then on (commit the table).
  order       the @I@ numbers are the order of first appearance, made again at every build with the gaps closed
              (the people are created in order of appearance; the legacy numbers are the internal legacy
              reference numbers, in the REFN). Making each @I@ the legacy number (687c2954b) was a mistake.
  merges      wikibase/analysis/gaiad_legacy_merges.tsv only: "<n> into <m>" moves n's names (as AKA), sources, notes and
              family links onto m and repoints everything at n to m; "<n> drop" removes a record that is not a person.
  one note    all of a person's NOTEs become one, at the place of the first: the links (with the legacy number at
              their head), then the Gaiad's quotes, then the rest.

    python wiki-scripts/gedcom_legacy.py     (no arguments: prints the merge table as it will be applied)

Stdlib only.
"""
import collections
import re
import uuid
from pathlib import Path

ANALYSIS = Path(__file__).resolve().parent.parent / "wikibase" / "analysis"
TABLE = ANALYSIS / "gaiad_legacy_numbers.tsv"
MERGES = ANALYSIS / "gaiad_legacy_merges.tsv"
SPLITS = ANALYSIS / "gaiad_legacy_splits.tsv"
CUTS = ANALYSIS / "gaiad_legacy_cuts.tsv"
BIOS = ANALYSIS / "gaiad_legacy_bios.tsv"   # "<legacy number> <bio>": the bio slot of the note (links, bio, quotes, numbers)
EPIC = ANALYSIS.parent.parent / "Gaiad" / "epic"
NS = uuid.uuid5(uuid.NAMESPACE_URL, "https://order.life/gaiad/individual/")   # as build_gaiad_ged.py
HEADER = "legacy_number\tpart\tfirst_name\tuid\trefn\texid"
POINTER = re.compile(r"^(\d+ (?:[A-Z_]+ )?)@I(\d+)@((?: INDI)?)$")


def load_table():
    rows = [r.split("\t") for r in TABLE.read_text(encoding="utf-8").split("\n")[1:] if r]
    by_uid, ids_of, names = {}, {}, collections.defaultdict(list)
    for num, part, name, uid, refn, exid in rows:
        if part == "text":
            by_uid[uid] = int(num)
        else:
            ids = [x for x in exid.split("|") if x] + [x for x in refn.split("|") if x.startswith("Q")]
            ids_of[int(num)] = ids
            if not ids:
                names[name].append(int(num))
    count = collections.Counter(i for ids in ids_of.values() for i in ids)
    by_id = {i: num for num, ids in ids_of.items() for i in ids if count[i] == 1}
    # an id the frozen file gave two records (a duplicate import) goes to its rows in number order, one per record
    shared = collections.defaultdict(list)
    for num, ids in sorted(ids_of.items()):
        for i in ids:
            if count[i] > 1:
                shared[i].append(num)
    by_name = {name: nums[0] for name, nums in names.items() if len(nums) == 1}
    for name, nums in names.items():   # a name with no id that several records bear: the same, in number order
        if len(nums) > 1:
            shared["name:" + name] = sorted(nums)
    top = max(int(r[0]) for r in rows)
    return by_uid, by_id, by_name, top, shared


#: authority UUID -> the record's number in this build, filled by apply() once every record carries its UUID, so the
#: build-time tables (splits, cuts, merges, bios) can name someone by UUID as well as by legacy number: someone new
#: since the legacy freeze has no number (the project is migrating off the legacy numbers).
BY_UUID = {}
#: authority UUID -> the legacy number of the row that IS that UUID (before redirects), filled in apply(). A merged-away
#: record carries its target's UUID, so only this finds it by its own (2026-12-02, the merges keyed by UUID).
OWN_UUID = {}


def key(x):
    x = x.strip()
    return int(x) if x.isdigit() else OWN_UUID.get(x, BY_UUID.get(x))


def load_splits():
    """gaiad_legacy_splits.tsv: one record that is two people, split at every build (the unmerge of order.life's cycle
    policy). Each row moves, from record <legacy_number> to a new record <new_number> named <new_name>: the NAMEs listed,
    the REFN/EXID values listed, the child link to the family of the parent listed, the spouse families with the spouses
    listed (all by legacy number, which hold across builds) and the Wikidata links listed out of its note.
    <move_primary_trans> yes: the old primary name's translations go to the new name (they were the other half's).
    <old_primary>: the name the old record keeps as its primary, when its primary moved."""
    if not SPLITS.exists():
        return []
    rows = [r.split("\t") for r in SPLITS.read_text(encoding="utf-8").split("\n")[1:] if r.strip()]
    lst = lambda s: [x for x in s.split("|") if x]
    # The file stores old:Qn (an old Wikibase REFN) and wd:Qn (a Wikidata EXID or link), every stored Q carrying its
    # namespace (2026-12-04); the records at this stage still hold them bare, so the prefix is dropped to match.
    bare = lambda s: [x.split(":", 1)[1] if x.startswith(("old:", "wd:")) else x for x in lst(s)]
    return [dict(n=key(r[0]), m=int(r[1]), name=r[2], names=lst(r[3]), ids=bare(r[4]),
                 child_of={key(x) for x in lst(r[5])} - {None}, spouses={key(x) for x in lst(r[6])} - {None},
                 links=bare(r[7]),
                 primary_trans=r[8].strip() == "yes", old_primary=r[9].strip())
            for r in rows]


def split_records(indis, others, pos):
    """Applies load_splits() to the records (keyed by legacy number) and families (pointers already legacy numbers)."""
    done = 0
    fams = {first.split(" ")[1]: body for first, body in others if first.endswith(" FAM")}
    for s in load_splits():
        n, m = s["n"], s["m"]
        if n not in indis or m in indis:
            continue
        old, new, primary = [], [], None
        old_primary_block, first_kept = None, True
        for b in indis[n]:
            head = b[0]
            if head.startswith("1 NAME "):
                value = head[7:]
                if value == s["name"]:
                    primary = [b[0]] + [l for l in b[1:] if l != "2 TYPE AKA"]
                elif value in s["names"]:
                    new.append(b)
                elif value == s["old_primary"]:
                    old_primary_block = [b[0]] + [l for l in b[1:] if l != "2 TYPE AKA"]
                elif first_kept and s["primary_trans"]:
                    first_kept = False
                    old.append([b[0]] + [l for l in b[1:] if not l.startswith(("2 TRAN", "3 LANG"))])
                    primary = (primary or [f"1 NAME {s['name']}"]) + [l for l in b[1:] if l.startswith(("2 TRAN", "3 LANG"))]
                else:
                    first_kept = False
                    old.append(b)
            elif head.startswith(("1 REFN ", "1 EXID ")) and head[7:].strip() in s["ids"]:
                new.append(b)
            elif head.startswith("1 SEX "):
                old.append(b)
                new.append(b)
            elif head.startswith(("1 FAMC ", "1 FAMS ")):
                f = head.split()[2]
                members = {int(POINTER.match(l).group(2)) for l in fams.get(f, []) if POINTER.match(l)}
                if (head.startswith("1 FAMC ") and members & s["child_of"]) or \
                        (head.startswith("1 FAMS ") and members & s["spouses"]):
                    new.append([f"1 {head.split()[1]} {f}"])
                    fams[f][:] = [l.replace(f"@I{n}@", f"@I{m}@") for l in fams[f]]
                else:
                    old.append(b)
            elif head.startswith("1 NOTE ") and s["links"]:
                text = []
                for l in b:
                    for q in s["links"]:
                        l = l.replace(f"Wikidata https://www.wikidata.org/wiki/{q}; ", "") \
                             .replace(f"; Wikidata https://www.wikidata.org/wiki/{q}", "")
                    text.append(l)
                old.append(text)
            else:
                old.append(b)
        if old_primary_block:
            old.insert(0, old_primary_block)
        new.insert(0, primary or [f"1 NAME {s['name']}"])
        if s["links"]:
            new.append(["1 NOTE Links: " + "; ".join(f"Wikidata https://www.wikidata.org/wiki/{q}" for q in s["links"])])
        new.append([f"1 REFN {m}", "2 TYPE Gaiad legacy number"])
        indis[n], indis[m] = old, new
        pos[m] = pos.get(n, 0) + 0.5   # beside the record it came out of
        done += 1
    return done


def load_cuts():
    """gaiad_legacy_cuts.tsv: a child link that is wrong (an edge the dates or the sources reverse), dropped at every
    build: "<child legacy number> <parent legacy number> why". Every family with that parent and that child loses the
    CHIL line, and the child its FAMC to it."""
    if not CUTS.exists():
        return []
    return [(key(r.split("\t")[0]), key(r.split("\t")[1]))
            for r in CUTS.read_text(encoding="utf-8").split("\n")[1:] if r.strip()]


def cut_links(indis, others):
    done = 0
    for child, parent in load_cuts():
        for first, body in others:
            if not first.endswith(" FAM"):
                continue
            if any(l in (f"1 HUSB @I{parent}@", f"1 WIFE @I{parent}@") for l in body) and f"1 CHIL @I{child}@" in body:
                f = first.split(" ")[1]
                body[:] = [l for l in body if l != f"1 CHIL @I{child}@"]
                if child in indis:
                    indis[child] = [b for b in indis[child] if b[0] != f"1 FAMC {f}"]
                done += 1
    return done


def load_merges():
    """[(n, "into", m) or (n, "drop", None)], from the table only. A tag ID that is not its name's number is a person of
    its own, never a merge (the ID indicates who they are; merges are applied after)."""
    out = []
    if MERGES.exists():
        for r in MERGES.read_text(encoding="utf-8").split("\n")[1:]:
            if r.strip():
                n, action, target = r.split("\t")[:3]
                out.append((key(n), action, key(target) if action == "into" else None))
    return out


def ids_of(body):
    ids = [a[7:].strip() for a in body if a.startswith("1 EXID ")]
    ids += [a[7:].strip() for a, b in zip(body, body[1:] + [""]) if a.startswith("1 REFN ") and b.strip() == "2 TYPE order.life"]
    return ids


def legacy_number(body, by_uid, by_id, by_name, shared=None, used=()):
    for l in body:
        if l.startswith("1 UID ") and l[6:].strip() in by_uid:
            return by_uid[l[6:].strip()]
    ids = ids_of(body)
    for i in ids:
        if i in by_id:
            return by_id[i]
    for i in ids:
        free = [n for n in (shared or {}).get(i, ()) if n not in used]
        if free:
            return free[0]
    if not ids:
        name = next((l[7:] for l in body if l.startswith("1 NAME ")), "")
        free = [n for n in (shared or {}).get("name:" + name, ()) if n not in used]
        return by_name.get(name) or (free[0] if free else None)
    return None


def blocks_of(body):
    blocks = []
    for b in body:
        if b.startswith("1 ") or not blocks:
            blocks.append([b])
        else:
            blocks[-1].append(b)
    return blocks


def one_note(blocks, legacy):
    """One NOTE, in Emma's order (2026-10-29): links, bio, quotes, legacy number(s). legacy: the record's own number
    first, then the numbers merged into it."""
    notes = [b for b in blocks if b[0].startswith("1 NOTE ")]
    links = [b for b in notes if b[0].startswith("1 NOTE Links: ")]
    gaiad = [b for b in notes if b[0].startswith("1 NOTE First named in the Gaiad")]
    rest = [b for b in notes if b not in links and b not in gaiad]
    parts, trans = [], []
    for b in links + rest + gaiad:
        parts.append([b[0][7:]] + [l[7:] for l in b[1:] if l.startswith("2 CONT")])
        tr = [l for l in b[1:] if not l.startswith("2 CONT")]
        for k in range(0, len(tr) - 1):   # one TRAN per language
            if tr[k].startswith("2 TRAN ") and tr[k + 1].startswith("3 LANG ") and tr[k + 1] not in trans:
                trans += tr[k:k + 2]
    word = "number" if len(legacy) == 1 else "numbers"
    if legacy:   # someone new since the freeze has none (2026-11-28)
        parts.append([f"Gaiad legacy {word}: {', '.join(str(x) for x in legacy)}"])
    if not parts:   # someone new with no link, bio, quote or legacy number has no note (2026-12-22)
        return blocks
    lines = []
    for k, text in enumerate(parts):
        lines += ([""] if k else []) + text
    note = [f"1 NOTE {lines[0]}"] + [f"2 CONT {l}".rstrip() for l in lines[1:]] + trans
    at = next((k for k, b in enumerate(blocks) if b[0].startswith("1 NOTE ")), len(blocks))
    kept = [b for b in blocks if not b[0].startswith("1 NOTE ")]
    return kept[:at] + [note] + kept[at:]


AUTHORITY = ANALYSIS.parent.parent / "authority" / "individuals.tsv"
AUTH_NS = uuid.uuid5(uuid.NAMESPACE_URL, "https://order.life/authority/individual/")
AUTH_COLUMNS = ["uuid", "redirect", "wiki_order_life", "familysearch", "geni", "wikidata",
                "gaiad_legacy_number", "gaiad_verse_uid", "emma_ancestry", "old_wikibase", "other"]


class Authority:
    """authority/individuals.tsv, the identity every record carries (replacing the legacy numbers). A record is found by its legacy number (the frozen table), else its verse UID, else an id
    it shares with exactly one row; someone found by none gets a new row once, keyed by the verse UID and ids it has,
    so the next build finds it again. A redirected UUID gives way to its target. Someone with no UID and no id has no
    durable key and gets none."""

    def __init__(self):
        self.rows, self.new = [], []
        if AUTHORITY.exists():
            text = AUTHORITY.read_text(encoding="utf-8").replace("\r", "").split("\n")
            head = text[0].split("\t")
            self.rows = [dict(zip(head, l.split("\t"))) for l in text[1:] if l]
        self.by_uuid = {r["uuid"]: r for r in self.rows}
        self.by_legacy, self.by_vuid, ids = {}, {}, collections.defaultdict(set)
        for r in self.rows:
            for x in filter(None, r.get("gaiad_legacy_number", "").split("|")):
                self.by_legacy[int(x)] = r["uuid"]
            for x in filter(None, r.get("gaiad_verse_uid", "").split("|")):
                self.by_vuid[x] = r["uuid"]
            # never the old Wikibase's Qs (old_wikibase), which are never joined on; Wikidata as stored, wd:Qn
            for c in ("familysearch", "geni", "wikidata"):
                for x in filter(None, r.get(c, "").split("|")):
                    ids[x[3:] if x.startswith("wd:") else x].add(r["uuid"])
        self.by_id = {x: next(iter(s)) for x, s in ids.items() if len(s) == 1}

    def final(self, u):
        seen = set()
        while u in self.by_uuid and self.by_uuid[u].get("redirect", "-") not in ("-", "") and u not in seen:
            seen.add(u)
            u = self.by_uuid[u]["redirect"]
        return u

    def uuid_for(self, legacy, body):
        vuid = next((l[6:].strip() for l in body if l.startswith("1 UID ")), "")
        olq = [a[7:].strip() for a, b in zip(body, body[1:] + [""]) if a.startswith("1 REFN ") and b.strip() == "2 TYPE order.life"]
        exid = [a[7:].strip() for a in body if a.startswith("1 EXID ")]
        ids = exid   # the old-Wikibase REFN Qs (olq) are kept on a new row as old:Qn and never looked up (2026-11-30)
        u = (self.by_legacy.get(legacy) if legacy is not None else None) or self.by_vuid.get(vuid) \
            or next((self.by_id[x] for x in ids if x in self.by_id), None)
        if u:
            return self.final(u)
        if not vuid and not ids:
            return None
        kinds = {"old_wikibase": ["old:" + q for q in olq], "familysearch": [], "geni": [], "wikidata": [], "other": []}
        for x in exid:
            k = ("wikidata" if re.fullmatch(r"Q\d+", x) else "familysearch" if re.fullmatch(r"[0-9A-Z]{4}-[0-9A-Z]{3,4}", x)
                 else "geni" if re.fullmatch(r"6\d{15,18}", x) else "other")
            kinds[k].append("wd:" + x if k == "wikidata" else x)
        # derived from the person's own key, so every build, local or CI (which writes nothing back), gives the same one
        key = vuid or "|".join(sorted(ids))
        row = {"uuid": str(uuid.uuid5(AUTH_NS, key)), "redirect": "-", "gaiad_legacy_number": "", "gaiad_verse_uid": vuid,
               "emma_ancestry": "", **{k: "|".join(sorted(set(v))) for k, v in kinds.items()}}
        self.rows.append(row); self.new.append(row); self.by_uuid[row["uuid"]] = row
        if vuid:
            self.by_vuid[vuid] = row["uuid"]
        for x in ids:
            self.by_id.setdefault(x, row["uuid"])
        return row["uuid"]

    def save(self):
        if not self.new:
            return
        with open(AUTHORITY, "a", encoding="utf-8", newline="\n") as fh:
            for r in self.new:
                fh.write("\t".join(r.get(c, "") for c in AUTH_COLUMNS) + "\n")


def apply(lines, register=True):
    """lines: the whole file. Returns (lines, stats)."""
    by_uid, by_id, by_name, top, shared = load_table()
    # ⛔ THE LEGACY TABLE IS FROZEN (2026-11-28: the project is migrating off the legacy numbers). Someone new gets a working number above the table, so the
    # build's links hold, but no row is written and no "Gaiad legacy number" REFN: their identity is their UUID in
    # authority/individuals.tsv. (A new verse tag had been stamped with a number the table had already given a
    # split-off person, 90850 Prometheus against Bastian, and each build renumbered the split-off.)
    register = False
    frozen_top = top
    authority = Authority()
    OWN_UUID.clear()
    OWN_UUID.update({u: n for n, u in authority.by_legacy.items()})
    head, recs, tail = [], [], []   # recs: [xref, [lines]] for every level-0 record after the header
    for l in lines:
        if l.startswith("0 "):
            if l == "0 TRLR":
                tail.append(l)
                continue
            if l == "0 HEAD":
                head.append(l)
                continue
            recs.append([l, []])
        elif recs:
            recs[-1][1].append(l)
        else:
            head.append(l)

    # numbering: every INDI to its legacy number; the new ones to the next free numbers, in file order
    renum, new_rows, used = {}, [], set()
    pos = {}   # legacy number -> place in the build's own order (first appearance, then the ancestry walk)
    for first, body in recs:
        m = re.match(r"0 @I(\d+)@ INDI$", first)
        if m:
            n = legacy_number(body, by_uid, by_id, by_name, shared, used)
            if n is not None and n not in used:
                renum[int(m.group(1))] = n
                used.add(n)
    for first, body in recs:
        m = re.match(r"0 @I(\d+)@ INDI$", first)
        if m and int(m.group(1)) not in renum:
            top += 1
            renum[int(m.group(1))] = top
            uid = next((l[6:].strip() for l in body if l.startswith("1 UID ")), "")
            name = next((l[7:] for l in body if l.startswith("1 NAME ")), "")
            refn = [x for x in ids_of(body) if x.startswith("Q")]
            exid = [x for x in ids_of(body) if not x.startswith("Q")]
            new_rows.append(f"{top}\t{'text' if uid else 'ancestry'}\t{name}\t{uid}\t{'|'.join(refn)}\t{'|'.join(exid)}")

    def point(l):
        m = POINTER.match(l)
        return f"{m.group(1)}@I{renum.get(int(m.group(2)), int(m.group(2)))}@{m.group(3)}" if m else l

    indis = {}
    others = []
    for first, body in recs:
        first, body = point(first), [point(l) for l in body]
        m = re.match(r"0 @I(\d+)@ INDI$", first)
        if m:
            n = int(m.group(1))
            pos[n] = len(pos)
            # the build's own number stays as a REFN (language_gedcom.py keys its matched names on it) beside this one
            blocks = blocks_of(body)
            at = max((k for k, b in enumerate(blocks) if b[0].startswith("1 REFN ")), default=len(blocks) - 1) + 1
            if n <= frozen_top:   # a number from the frozen table; someone new has a working number only
                blocks.insert(at, [f"1 REFN {n}", "2 TYPE Gaiad legacy number"])
                at += 1
            u = authority.uuid_for(n if n <= frozen_top else None, body)
            if u:
                blocks.insert(at, [f"1 REFN {u}", "2 TYPE order.life authority UUID"])
            indis[n] = blocks
        else:
            others.append([first, body])

    BY_UUID.clear()
    for n, blocks in indis.items():
        for b in blocks:
            if b[0].startswith("1 REFN ") and b[1:2] == ["2 TYPE order.life authority UUID"]:
                u = b[0][7:].strip()
                # two records can carry one UUID until the merges run (2026-12-02: Emma's bio, keyed by her UUID, went
                # to a second record that carried it and was merged away): the record whose own number is the row's wins
                if u not in BY_UUID or authority.by_legacy.get(n) == u:   # its own row, not one redirected to it (12 -> 2)
                    BY_UUID[u] = n
    n_split = split_records(indis, others, pos)
    for n, blocks in indis.items():   # the records the splits made (Danaus, Conrad de Fribourg) take theirs here
        if not any(b[0].startswith("1 REFN ") and b[1:2] == ["2 TYPE order.life authority UUID"] for b in blocks):
            u = authority.uuid_for(n if n <= frozen_top else None, [l for b in blocks for l in b])
            if u:
                at = max((k for k, b in enumerate(blocks) if b[0].startswith("1 REFN ")), default=len(blocks) - 1) + 1
                blocks.insert(at, [f"1 REFN {u}", "2 TYPE order.life authority UUID"])
    n_cut = cut_links(indis, others)

    # merges and drops
    target = {}
    for n, action, m in load_merges():
        target[n] = m

    def final(n):
        seen = set()
        while n in target and target[n] is not None and n not in seen:
            seen.add(n)
            n = target[n]
        return n

    n_merged = n_dropped = 0
    absorbed = collections.defaultdict(list)   # the legacy numbers merged into each survivor
    for n, action, m in load_merges():
        if n not in indis:
            continue
        src = indis.pop(n)
        if action == "drop":
            n_dropped += 1
            continue
        into = final(m)
        if into not in indis:
            indis[n] = src
            continue
        n_merged += 1
        absorbed[into] += [n] + absorbed.pop(n, [])
        dst = indis[into]
        for b in src:
            tag = b[0].split(" ")[1] if " " in b[0] else ""
            if tag == "NAME":
                # the merged record's names go with the others, as AKA; its Gothic form stays out (the survivor has its
                # own), and so do its other-script names, which belong to the merged name
                if any(l.startswith("3 PHRASE ") for l in b[1:]):
                    continue
                have = [k for k, d in enumerate(dst) if d[0].startswith("1 NAME ")]
                if not have:   # a survivor with no name of its own (an unnamed duplicate) takes the merged name as its name
                    dst.insert(0, b)
                    continue
                dst.insert(have[-1] + 1, [b[0], "2 TYPE AKA"] + [l for l in b[1:] if not l.startswith("2 TYPE")])
            elif tag == "NOTE" and b[0].startswith("1 NOTE First named in the Gaiad"):
                continue   # the survivor's own first naming stands; the stanzas stay as its citations
            elif tag == "SEX":
                # the survivor inherits a known sex where it has none or only U
                have = next((d for d in dst if d[0].startswith("1 SEX ")), None)
                if b[0].strip() in ("1 SEX M", "1 SEX F") and (have is None or have[0].strip() == "1 SEX U"):
                    if have is not None:
                        dst.remove(have)
                    at = max(k for k, d in enumerate(dst) if d[0].startswith("1 NAME ")) + 1
                    dst.insert(at, b)
            elif tag in ("SOUR", "NOTE", "FAMC", "FAMS", "OBJE"):
                if b not in dst:
                    dst.append(b)
    gone = {n for n, a, m in load_merges() if n is not None and n not in indis}
    redirect = {n: final(n) for n in gone if target.get(n) is not None}
    dropped = gone - set(redirect)

    def repoint(rec_lines):
        out, skip = [], None
        for l in rec_lines:
            if skip is not None:
                if int(l.split(" ", 1)[0]) > skip:
                    continue
                skip = None
            m = POINTER.match(l)
            if m and int(m.group(2)) in dropped:
                skip = int(l.split(" ", 1)[0])
                continue
            if m and int(m.group(2)) in redirect:
                l = f"{m.group(1)}@I{redirect[int(m.group(2))]}@{m.group(3)}"
            if l in out and POINTER.match(l) and l.startswith("1 "):
                skip = 1   # the same link twice after a merge: keep the first
                continue
            out.append(l)
        return out

    body_out = []
    for first, body in others:
        body_out += [first] + repoint(body)
    n_joined = 0
    indi_out = []
    if BIOS.exists():
        for r in BIOS.read_text(encoding="utf-8").split("\n")[1:]:
            if r.strip():
                num, bio = r.split("\t", 1)
                if key(num) in indis:
                    indis[key(num)].append([f"1 NOTE {bio.strip()}"])
    for n in sorted(indis, key=lambda x: pos.get(x, len(pos) + x)):
        blocks = blocks_of(repoint([l for b in indis[n] for l in b]))
        n_joined += sum(b[0].startswith("1 NOTE ") for b in blocks) > 1
        blocks = one_note(blocks, [x for x in [n] + sorted(absorbed.get(n, [])) if x <= frozen_top])
        indi_out += [f"0 @I{n}@ INDI"] + [l for b in blocks for l in b]

    if register and new_rows:
        with open(TABLE, "a", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(new_rows) + "\n")
    authority.save()   # the people new to the authority file, once; their UUIDs are derived, so a build that does not save gives the same
    # the header and sources first, then the people in order of first appearance, then families and the rest
    head_recs, rest_recs, cur = [], [], None
    for l in body_out:
        if l.startswith("0 "):
            cur = head_recs if re.match(r"0 @(S\d+|SUBM)@", l) else rest_recs
        cur.append(l)
    out, n_fam = one_family_per_couple(head + head_recs + indi_out + rest_recs + tail)
    out, n_self = no_child_of_own_family(out)
    out, n_twice = no_parent_twice(out)
    out = by_first_appearance(out)
    return out, {"Gaiad legacy numbers": len(indis), "new legacy numbers": len(new_rows), "split": n_split, "cut": n_cut, "merged": n_merged,
                 "dropped": n_dropped, "records whose notes were joined into one": n_joined,
                 "families joined after the merges": n_fam,
                 "child links dropped where the child is a parent of the same family": n_self,
                 "families where the merges made one person both parents": n_twice}


def by_first_appearance(lines):
    """Every @I@ to its place in the file, 1, 2, 3 ... with no gaps: the people are already in order of first
    appearance, so this is that order, made again at every build."""
    order = {}
    for l in lines:
        m = re.match(r"0 @I(\d+)@ INDI$", l)
        if m:
            order[int(m.group(1))] = len(order) + 1

    def point(l):
        m = POINTER.match(l)
        return f"{m.group(1)}@I{order.get(int(m.group(2)), int(m.group(2)))}@{m.group(3)}" if m else l
    return [point(l) for l in lines]


def one_family_per_couple(lines):
    """After a merge two families can have the same two parents (Alpha and Omega's, Aster and Andromeda's): the later
    one's children move to the earlier, and every pointer to it goes to the earlier. A family left with no parents and
    no children, or a person listed twice in one family, is cleaned up the same way."""
    recs, cur = [], None
    for l in lines:
        if l.startswith("0 "):
            cur = [l]
            recs.append(cur)
        else:
            cur.append(l)
    first_of, redirect = {}, {}
    fams = {r[0].split(" ")[1]: r for r in recs if r[0].endswith(" FAM")}
    for x, r in fams.items():
        parents = tuple(sorted(l[7:] for l in r if l.startswith(("1 HUSB ", "1 WIFE "))))
        if len(parents) == 2 and parents[0] != parents[1]:
            if parents in first_of:
                keep = fams[first_of[parents]]
                keep.extend(l for l in r if l.startswith("1 CHIL ") and l not in keep)
                redirect[x] = first_of[parents]
            else:
                first_of[parents] = x
    out = []
    for r in recs:
        x = r[0].split(" ")[1] if r[0].startswith("0 @") else None
        if x in redirect:
            continue
        seen, body = set(), [r[0]]
        skip = False
        for l in r[1:]:
            if l.startswith("1 "):
                m = re.match(r"^1 (FAMC|FAMS) (@F\d+@)$", l)
                if m and m.group(2) in redirect:
                    l = f"1 {m.group(1)} {redirect[m.group(2)]}"
                skip = l.startswith(("1 FAMC ", "1 FAMS ", "1 HUSB ", "1 WIFE ", "1 CHIL ")) and l in seen
                seen.add(l)
            if not skip:
                body.append(l)
        out.extend(body)
    return out, len(redirect)


if __name__ == "__main__":
    for n, action, m in load_merges():
        print(n, action, m if m is not None else "")


def no_child_of_own_family(lines):
    """A person who is HUSB or WIFE of a family is never also its CHIL: the CHIL line and the person's FAMC to that
    family are dropped. MyHeritage refuses to export such a file ("families or individuals that are not stored
    properly"); the known cause and fix, from the RootsMagic import of 2026-09-29 (genealogy/new/rootsmagic-import,
    check_gedcom_links.py: "child and spouse in same family")."""
    fam_of, parents, cur = {}, {}, None
    for l in lines:
        if l.startswith("0 "):
            cur = l.split(" ")[1] if l.endswith(" FAM") else None
            if cur:
                parents[cur] = set()
        elif cur and re.match(r"^1 (HUSB|WIFE) @I\d+@$", l):
            parents[cur].add(l.split(" ")[2])
    bad = set()
    cur = None
    for l in lines:
        if l.startswith("0 "):
            cur = l.split(" ")[1] if l.endswith(" FAM") else None
        elif cur and l.startswith("1 CHIL ") and l.split(" ")[2] in parents[cur]:
            bad.add((l.split(" ")[2], cur))
    out, cur = [], None
    for l in lines:
        if l.startswith("0 "):
            cur = l.split(" ")[1]
        elif l.startswith("1 CHIL ") and (l.split(" ")[2], cur) in bad:
            continue
        elif l.startswith("1 FAMC ") and (cur, l.split(" ")[2]) in bad:
            continue
        out.append(l)
    return out, len(bad)


def no_parent_twice(lines):
    """A family whose HUSB and WIFE are the same person after the merges (two verse tags of one man, each recorded as a
    parent of the same children: Temujin and Genghis Khan in ch 204) keeps the HUSB only; the person's second FAMS to
    that family goes too. check_gedcom_links.py fails the deploy on "HUSB is WIFE"."""
    twice, cur, husb = set(), None, None
    for l in lines:
        if l.startswith("0 "):
            cur = l.split(" ")[1] if l.endswith(" FAM") else None
            husb = None
        elif cur and l.startswith("1 HUSB "):
            husb = l.split(" ")[2]
        elif cur and l.startswith("1 WIFE ") and l.split(" ")[2] == husb:
            twice.add(cur)
    out, cur, seen = [], None, set()
    for l in lines:
        if l.startswith("0 "):
            cur = l.split(" ")[1]
            seen = set()
        elif l.startswith("1 WIFE ") and cur in twice:
            continue
        elif l.startswith("1 FAMS ") and l.split(" ")[2] in twice:
            if l in seen:
                continue
            seen.add(l)
        out.append(l)
    return out, len(twice)
