#!/usr/bin/env python3
"""gaiad.ged: the current Wikibase of wiki.order.life down to Adam and Eve, then Emma's full family tree below them.

    python wiki-scripts/wikibase_gedcom.py [--out FILE]        from the order.life repo; build.py runs it in the pipeline

Emma, 2026-12-23: each midnight download of the Wikibase is committed and pushed, "and then that would trigger a pipeline that
would rebuild the gedcom file"; below Adam the tree the site already had is "much more preferable".

1. Every Gaiad character on the Wikibase (P31 = in:Q3535) is a person, @I<n>@ for in:Q<n>, read from wikibase/in-items. A
   cladoplast's surname is the clade's name, from "subject named as" on P74. Sexes: the wiki's family links, then
   wikibase/sources/gaiad-sexes.tsv (stated or guessed; never left unknown: "no sex being given breaks the gedcom build").
2. Gaiad/ancestry/emma-ancestry.ged (every source joined) follows, then the export of Adam's descendants
   (wikibase/sources/adam-descendants.ged), all joined on FamilySearch and Wikidata ids alone, never on a name. Emma, same night: "a
   join of my ancestral file alongside the Atom export that we're running right now and every other thing like this". Where two
   trees name different parents, both couples stay (Emma, 2026-10-04: the parentage is disputed).
   On both sides: the Wikibase's name, dates and parents stand. Old Wikibase numbers in it are written old:Qn, never identity.
   wikibase/sources/gaiad-features.ged adds names in other scripts, notes and character pages (which carry the portraits), joined
   on the permanent id (P48).
3. Whoever the tree gives Adam and Eve as parents or ancestors is left out: above them the Wikibase is the authority.
4. Someone who may be living is written as "Living", with sex and links only (Emma's own record excepted): this repo is public.
5. --keys writes the keys table (Emma, 2026-12-24: "you have to build a keys table thing"): one row per person of the finished
   file, with the GEDCOM id, the Wikibase item, the permanent id and the Wikidata, FamilySearch, Geni and old Wikibase ids. It is
   read off the finished records, so it is what the joins really did. People written as "Living" are not in it.
Reads files in this repo only. The run stops if a link is broken. People who come out as their own ancestor are listed in
the --loops file, and nothing is cut to hide them.
"""
import argparse, collections, datetime, glob, itertools, json, os, re, sys
from concurrent.futures import ThreadPoolExecutor
sys.stdout.reconfigure(encoding="utf-8")
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
SRC = "wikibase/sources/"
EXPORTS = ["Gaiad/ancestry/emma-ancestry.ged", SRC + "adam-descendants.ged"]      # joined in this order; another tree is one more line
ap = argparse.ArgumentParser()
ap.add_argument("--items", default="wikibase/in-items"); ap.add_argument("--out", default="site/gaiad.ged")
ap.add_argument("--loops", help="also list the people who come out as their own ancestor in this file")
ap.add_argument("--keys", help="also write the keys table: one row per person, every id that person carries")
ap.add_argument("--key-clashes", help="also list the ids that two different people carry in this file")
a = ap.parse_args()
os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)


def load(f):
    e = json.load(open(f, encoding="utf-8")); return e["id"], e


def values(e, p):
    out = []
    for s in e.get("claims", {}).get(p, []):
        if s.get("rank") != "deprecated" and "datavalue" in s["mainsnak"]:
            v = s["mainsnak"]["datavalue"]["value"]
            out.append(v["id"] if isinstance(v, dict) and "id" in v else v)
    return out


with ThreadPoolExecutor(16) as ex:
    W = dict(ex.map(load, glob.glob(a.items + "/**/Q*.json", recursive=True)))
PEOPLE = {q for q, e in W.items() if q == "Q2" or "Q3535" in values(e, "P31")}
# no P31 but a relative who is a person (Phobos, Deimos): a person whose P31 is missing. A generation's "father" is a generation, so it stays out.
UNMARKED = {q for q, e in W.items() if q not in PEOPLE and any(x in PEOPLE for p in ("P22", "P25", "P26", "P40") for x in values(e, p))}
print("people without P31 on the wiki:", " ".join("in:" + q for q in sorted(UNMARKED)) or "none")
WORDS = {q: next((e["labels"][l]["value"] for l in ("en", "mul") if l in (e.get("labels") or {})), "in:" + q) for q, e in W.items() if q not in PEOPLE}
W = {q: e for q, e in W.items() if q in PEOPLE | UNMARKED}
for l in open(SRC + "wrong-wikidata-ids.tsv", encoding="utf-8"):         # items carrying a namesake's Wikidata id: nothing that id brought in is used
    f = l.rstrip("\n").split("\t")
    if f[6] == "wrong" and f[3].removeprefix("wd:") in values(W.get(f[0].removeprefix("in:"), {}), "P1"):
        for p in ("P1", "P2889", "P2600", "P569", "P570"):
            W[f[0].removeprefix("in:")]["claims"].pop(p, None)
label = lambda q: next((W[q]["labels"][l]["value"] for l in ("en", "mul") if l in W[q].get("labels", {})), "in:" + q)
wid = lambda q: "I" + q[1:]
ROSTER = collections.defaultdict(list)                    # Wikidata's FamilySearch ids, refreshed daily by the genealogy pipeline
for l in open(SRC + "wikidata-familysearch.tsv", encoding="utf-8"):
    w, x = l.rstrip("\n").split("\t")[:2]
    ROSTER[w.removeprefix("wd:")].append(x)

parents, sex, couples = collections.defaultdict(lambda: ([], [])), {}, set()     # child -> (fathers, mothers)
for q, e in W.items():
    for i, p in enumerate(("P22", "P25")):
        for x in values(e, p):
            if x in W:
                parents[q][i].append(x); sex.setdefault(x, "MF"[i])
ADOPTED, DOUBT = set(), {}                                  # (child, parent) marked on the wiki: P1039 "adoptive father", P5102 "disputed", "possibly" and so on
for q, e in W.items():
    for p in ("P22", "P25"):
        for s in e.get("claims", {}).get(p, []):
            x = s["mainsnak"].get("datavalue", {}).get("value", {}).get("id")
            marks = lambda k: [v["datavalue"]["value"]["id"] for v in s.get("qualifiers", {}).get(k, []) if "datavalue" in v]
            if "Q7332" in marks("P1039"):
                ADOPTED.add((q, x))
            if marks("P5102"):
                DOUBT[q, x] = ("father: " if p == "P22" else "mother: ") + ", ".join(map(WORDS.get, marks("P5102")))
for q, e in W.items():
    for x in values(e, "P26"):
        if x in W and x != q:
            couples.add(frozenset((q, x)))
for _ in range(3):
    for c in couples:
        x, y = c
        for m, n in ((x, y), (y, x)):
            if m in sex and n not in sex:
                sex[n] = "F" if sex[m] == "M" else "M"
for l in open(SRC + "gaiad-sexes.tsv", encoding="utf-8").read().splitlines()[1:]:
    q, _, x, _ = l.removeprefix("in:").split("\t")
    if q in W:
        sex.setdefault(q, x)
for q, e in W.items():                                                            # parenthood stated on the parent only
    for c in values(e, "P40"):
        if c in W and q not in parents[c][0] + parents[c][1]:
            i = 1 if sex.get(q) == "F" else 0
            if not parents[c][i]:
                parents[c][i].append(q)

fams = collections.OrderedDict()                                                  # (husband, wife) -> children


def family(h, w, child=None):
    kids = fams.setdefault((h, w), [])
    if child and child not in kids:
        kids.append(child)


num = lambda q: int(q[1:])
for q in sorted(W, key=num):
    f, m = parents[q]
    for x in [x for x in f if (q, x) in ADOPTED]:                                 # an adoptive father is a family of his own, never paired with the mother
        family(wid(x), None, wid(q))
    f = [x for x in f if (q, x) not in ADOPTED]
    for i in range(max(len(f), len(m))):
        family(wid(f[i]) if i < len(f) else None, wid(m[i]) if i < len(m) else None, wid(q))
for c in sorted(couples, key=lambda c: sorted(map(num, c))):
    x, y = sorted(c, key=lambda q: (sex.get(q, "M") == "F", num(q)))
    family(wid(x), wid(y))


def when(v):
    y, m, d = re.match(r"([+-]\d+)-(\d\d)-(\d\d)", v["time"]).groups()
    pr = v.get("precision", 9); y = int(y)
    t = (f"{int(d)} " if pr >= 11 and d != "00" else "") + (["", "JAN ", "FEB ", "MAR ", "APR ", "MAY ", "JUN ", "JUL ", "AUG ", "SEP ", "OCT ", "NOV ", "DEC "][int(m)] if pr >= 10 else "")
    return ("ABT " if pr < 9 else "") + t + str(abs(y)) + (" BCE" if y < 0 else "")


NAMES = {}
# given names, family names and patronymics from Wikidata (Emma, 2026-12-25: yes), used only while the item still has that Wikidata id
for l in open(SRC + "wikidata-names.tsv", encoding="utf-8").read().splitlines()[1:]:
    q, _, w, given, family_, patr = l.removeprefix("in:").split("\t")
    if q in W and w.removeprefix("wd:") in values(W[q], "P1"):
        NAMES[q] = (given, family_, patr, "")
NAMES["Q2"] = ("Emma", "Leonhart", "", "")                                         # her own name: her Wikidata item is never read for this


def name_parts(q, bare):
    """The wiki's name with its surname marked where Wikidata's family name begins or ends it; then, only where that says more
    (a surname or patronymic the wiki's name lacks, or the given name behind a bare surname), the full name in parts."""
    given, family, patr, _ = NAMES.get(q, ("", "", "", ""))
    F = sorted((x for x in family.split(" | ") if x), key=len, reverse=True)
    pick = lambda t: next((x for x in t.split(" | ") if x and x in bare), t.split(" | ")[0])      # of alternatives, the one the wiki uses
    end = next((x for x in F if bare == x or bare.endswith(" " + x)), "")
    front = "" if end else next((x for x in F if bare.startswith(x + " ")), "")
    g = bare[:len(bare) - len(end)].strip() if end else bare[len(front):].strip()
    r = ["1 NAME " + (f"{g} /{end}/".strip() if end else f"/{front}/ {g}" if front else bare)]
    r += ([f"2 GIVN {g}"] if g else []) + ([f"2 SURN {end or front}"] if end or front else [])
    f, given, patr = end or front or pick(family), pick(given), pick(patr)
    if given and (patr or f and not (end or front) or end == bare):
        full = " ".join(x for x in (given, patr, f"/{f}/" if f else "") if x)
        r = ([] if full == bare else r) + [f"1 NAME {full}"] + ([] if full == bare else ["2 TYPE Wikidata name parts"]) + [f"2 GIVN {given}"]
        r += ([f"2 _PATR {patr}"] if patr else []) + ([f"2 SURN {f}"] if f else [])
    return r


EXID = (("P2889", "https://www.familysearch.org/tree/person/details/"), ("P2600", "https://www.geni.com/profile/index/"), ("P1", "http://www.wikidata.org/entity/"))
FEATURES = {}
for b in re.split(r"\n(?=0 )", open(SRC + "gaiad-features.ged", encoding="utf-8").read()):
    if m := re.match(r"0 @([0-9a-f-]{36})@ INDI\n", b):
        FEATURES[m[1]] = [l for l in b.split("\n")[1:] if l]


def with_features(q, r):
    f = next((FEATURES[u] for u in values(W[q], "P48") if u in FEATURES), [])
    if not f:
        return r
    end = next((i for i, l in enumerate(f) if i and l[0] == "1"), len(f)) if f[0].startswith("1 NAME") else 0
    at = next(i for i in range(1, len(r)) if r[i][0] == "1")                       # after the first NAME and its parts
    return r[:at] + f[1:end] + r[at:] + f[end:]


records, fsid = collections.OrderedDict(), {}
for q in sorted(W, key=num):
    e = W[q]; r = []; bare = re.sub(r" \(.*\)$", "", label(q))
    clade = next((x["datavalue"]["value"] for s in e.get("claims", {}).get("P74", []) for x in s.get("qualifiers", {}).get("P1810", []) if "datavalue" in x), None)
    r += [f"1 NAME {bare} /{clade}/", f"2 GIVN {bare}", f"2 SURN {clade}"] if clade else name_parts(q, bare)
    for al in e.get("aliases", {}).get("en", []):
        r += [f"1 NAME {al['value']}", "2 TYPE AKA"]
    r.append("1 SEX " + sex.get(q, "U"))
    for p, tag in (("P569", "BIRT"), ("P570", "DEAT")):
        for v in values(e, p):
            r += [f"1 {tag}", f"2 DATE {when(v)}"]
    r += [f"1 REFN in:{q}", "2 TYPE wiki.order.life"]
    r += [y for p, u in EXID for x in values(e, p) for y in (f"1 EXID {x}", "2 TYPE " + u)]
    r += [f"1 NOTE Cladoplast of {clade or ''} (wd:{x})".replace("of  (", "of (") for x in values(e, "P74")]
    r += ["1 SOUR @WIKIBASE@", f"2 PAGE https://wiki.order.life/wiki/Item:{q}"]
    records[wid(q)] = with_features(q, r)
    for x in values(e, "P2889"):
        fsid[x] = wid(q)
for l in open(SRC + "wikibase-fs-accepted.tsv", encoding="utf-8").read().splitlines()[1:]:       # pairs read one by one (family place and name)
    q, _, x = l.removeprefix("in:").split("\t")[:3]
    assert q in W, l
    fsid.setdefault(x, wid(q))
for q, e in W.items():                                    # and the ids Wikidata gives the same person (P1), never over the wiki's own
    for w in values(e, "P1"):
        for x in ROSTER.get(w, ()):
            fsid.setdefault(x, wid(q))

wdid = {w: wid(q) for q, e in W.items() for w in values(e, "P1")}
MON = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()


def tidy(block):
    """The tree's own family links go (they are rebuilt), its old Wikibase numbers become old:Qn, and ISO dates GEDCOM dates."""
    out, skip = [], False
    for l, n in zip(block, block[1:] + [""]):
        if l[0] in "01":
            skip = l.startswith(("1 FAMC", "1 FAMS"))
        if l.startswith("1 _FSFTID "):
            out += ["1 EXID " + l[10:].strip(), "2 TYPE https://www.familysearch.org/tree/person/details/"]
            continue
        if skip:
            continue
        if re.match(r"1 REFN Q\d", l) and n.strip() == "2 TYPE order.life":
            l = "1 REFN old:" + l[7:].strip()
        elif l.strip() == "2 TYPE order.life":
            l = "2 TYPE the old Wikibase's number, not an identity"
        elif l.startswith("2 DATE "):
            l = re.sub(r"\b(\d{4})-(\d\d)-(\d\d)\b", lambda m: f"{int(m[3])} {MON[int(m[2]) - 1]} {m[1]}", l)
            l = re.sub(r"\bB\.? ?C\.?(?!E)", "BCE", l)
        out.append(l)
    return out


def years(block, tags):
    """The years of a record's events: B.C. negative."""
    out = []
    for d in re.findall(r"^1 (?:%s)\b(?:\n[2-9].*)*?\n2 DATE (.*)" % tags, "\n".join(block), re.M):
        y = re.findall(r"\b\d{3,4}\b", d)
        out += [-int(y[-1]) if re.search(r"B\.? ?C", d) or int(y[-1]) > datetime.date.today().year else int(y[-1])] if y else []      # 3800 with no "BC" is B.C.
    return out


def possibly_living(own, fam):
    """Whoever was, or by the nearest dated relatives may have been, born in the last 110 years, with no dated or placed death."""
    born = {x: min(y) for x, b in own.items() if (y := years(b, "BIRT|CHR"))}
    for x, b in own.items():
        if x not in born and (y := years(b, "DEAT|BURI")):
            born[x] = min(y) - 60
    near = collections.defaultdict(set)
    for h, w, c in fam.values():
        for p in h + w:
            near[p] |= {(k, 30) for k in c} | {(q, 0) for q in h + w if q != p}
            for k in c:
                near[k].add((p, -30))
    est, todo = dict(born), collections.deque(born)
    while todo:
        x = todo.popleft()
        for y, d in sorted(near[x]):
            if y not in est:
                est[y] = est[x] + d; todo.append(y)
    dead = lambda b: re.search(r"^1 (?:DEAT|BURI)\b.*(?:\n[2-9].*)*?\n2 (?:DATE|PLAC) ", "\n".join(b), re.M)
    return {x for x, b in own.items() if "1 NAME Living" in b or est.get(x, -9999) >= datetime.date.today().year - 110 and not dead(b)}


if "Q2" in W and label("Q2") == "Emma Leonhart":                                  # her own record in the export of her ancestors
    fsid["PFR5-LDS"] = "I2"
taken = collections.Counter()
SAME = [l.split("\t")[:2] for l in open(SRC + "same-person.tsv", encoding="utf-8").read().splitlines()[1:]]      # wd:Qn, the other id
SAME = [(w.removeprefix("wd:"), y) for w, y in SAME]
TOP = {x for x in ("I1214", "I1215") if x in records}                              # Adam and Eve
assert len(TOP) == 2 and label("Q1214") == "Adam" and label("Q1215") == "Eve", "Adam and Eve are not where they were"
for path in EXPORTS:
    who, own, fam = {}, {}, {}
    text = open(path, encoding="utf-8-sig").read().replace("\r", "")
    blocks = [b.split("\n") for b in re.split(r"\n(?=0 )", text)]
    for b in blocks:
        m = re.match(r"0 @([^@]+)@ (INDI|FAM)", b[0])
        if not m:
            continue
        if m[2] == "INDI":
            ids = [l[7:].strip() for l, n in zip(b, b[1:]) if l.startswith("1 EXID ") and "familysearch.org" in n] + [l[10:].strip() for l in b if l.startswith("1 _FSFTID ")]
            wds = [l[7:].strip() for l, n in zip(b, b[1:]) if l.startswith("1 EXID Q") and "wikidata.org" in n]
            who[m[1]] = next((fsid[x] for x in ids if x in fsid), None) or next((wdid[x] for x in wds if x in wdid), None) or (m[1] if path == EXPORTS[0] else "P" + ids[0].replace("-", "") if ids else f"X{EXPORTS.index(path)}{m[1]}")
            own[m[1]] = tidy([l for l in b[1:] if l.strip()])
        else:
            g = lambda t: [re.search(r"@([^@]+)@", l)[1] for l in b if l.startswith(f"1 {t} ")]
            fam[m[1]] = (g("HUSB")[:1], g("WIFE")[:1], g("CHIL"))
    # one person written twice in a tree, once under each id: pairs checked on dates and relatives (same-person.tsv)
    at = {}
    for x, b in own.items():
        for l, n in zip(b, b[1:]):
            if l.startswith("1 EXID "):
                at.setdefault(l[7:].strip(), x)
    twin = {}                                                                     # tree id -> the tree id of the copy it joins
    for w, y in SAME:
        g, h = at.get(w), at.get(y)
        if g and h and who[g] != who[h]:
            keep, drop = (h, g) if re.match(r"I\d+$", who[h]) and who[h] in records else (g, h)
            twin[drop] = keep
    # RootsMagic writes "nobody" as person 0
    fam = {f: tuple([x for x in side if x in who] for side in sides) for f, sides in fam.items()}
    living = possibly_living(own, fam)
    for d, k in twin.items():
        if d not in living and k not in living:
            old, new = who[d], who[k]; taken["written twice, joined"] += 1
            who.update({x: new for x, v in who.items() if v == old})
    # above Adam and Eve: every ancestor an export gives them, unless also a descendant of theirs
    up, down = collections.defaultdict(set), collections.defaultdict(set)
    for h, w, c in fam.values():
        for k in c:
            for p in h + w:
                up[who[k]].add(who[p]); down[who[p]].add(who[k])

    def walk(start, graph):
        seen, todo = set(start), list(start)
        while todo:
            for x in graph[todo.pop()] - seen:
                seen.add(x); todo.append(x)
        return seen
    above = walk(TOP, up) - walk(TOP, down)
    for x, block in own.items():
        i = who[x]
        for l, n in zip(block, block[1:] + [""]):                                 # the next tree joins on this one's ids too
            if l.startswith("1 EXID ") and "familysearch.org" in n and i not in above:
                fsid.setdefault(l[7:].strip(), i)
        if i in above or i.startswith("I") and i in taken:
            taken["above Adam and Eve, left out"] += i in above
            continue
        if i in records and i.startswith("I"):
            taken["already on the Wikibase"] += 1; taken[i] += 1
            names = [] if i == "I2" else [l for l in block if re.match(r"1 NAME ", l)]
            have = set(records[i])
            if "1 SEX U" in records[i]:
                records[i][records[i].index("1 SEX U")] = next((l for l in block if l.startswith("1 SEX ")), "1 SEX U")
            records[i] += [y for l in names[:1] for y in (l, "2 TYPE AKA")]
            for l, n in zip(block, block[1:] + [""]):                             # its ids, unless the wiki's record already says them
                if l.startswith("1 EXID ") and l not in have:
                    records[i] += [l, n]; have.add(l)
            records[i].append("1 SOUR @TREES@")
        elif i in records:
            taken["in both trees"] += 1
            if (x in twin or x in twin.values()) and "1 NAME Living" not in records[i]:                   # the copy read second brings its ids, its name, and dates the first lacks
                r = records[i]; first = r[0][7:].replace("/", "").strip() if r[0].startswith("1 NAME") else ""
                got = [l for l in block if l.startswith("1 NAME ")][:1]
                if got and got[0] not in r:
                    if first.upper() in ("", "NN", "N.N.", "UNKNOWN") or first.startswith("NN "):      # a real name goes before a placeholder
                        r[:0] = got
                    else:
                        r += [got[0], "2 TYPE AKA"]
                for j, l in enumerate(block):
                    if l.startswith(("1 EXID ", "1 REFN old:", "1 UID ")) and l not in r:
                        r += block[j:j + 2]
                    elif re.match(r"1 (?:BIRT|DEAT)\b", l) and not any(z.startswith(l[:6]) for z in r):
                        r += [l] + list(itertools.takewhile(lambda z: z[0] != "1", block[j + 1:]))
        else:
            if x in living:                                              # order.life is a public repo
                block = ["1 NAME Living"] + [l for l in block if l.startswith("1 SEX ")]; taken["written as Living"] += 1
            records[i] = block + ["1 SOUR @TREES@"]; taken["added from " + path.rsplit("/", 1)[1]] += 1
    couples_of = collections.defaultdict(list)                                    # child -> the couples an earlier tree gave
    for k, v in fams.items():
        for c in v:
            couples_of[c].append(set(k) - {None})
    has_parents = {c for (h, w), kids in fams.items() for c in kids if c.startswith("I")}
    for h, w, c in fam.values():
        h, w = (next((who[x] for x in s if who[x] not in above), None) for s in (h, w))
        kids = [who[k] for k in c if who[k] not in above and who[k] not in has_parents and who[k] not in TOP]
        if h and h == w:
            taken["family with one person as both husband and wife, skipped"] += 1; continue
        kids = [k for k in kids if not any(c & {h, w} for c in couples_of[k])]     # the same couple, or half of it, is there already
        taken["children given a second couple of parents"] += sum(bool(couples_of[k]) for k in kids)
        if h and w or (h or w) and kids or len(kids) > 1:
            family(h, w)
            for k in kids:
                if k not in (h, w):
                    family(h, w, k)

for (h, w), kids in fams.items():                                                 # a sex no record gives: husband or wife says it
    for p, x in ((h, "M"), (w, "F")):
        if p and not any(l.startswith("1 SEX ") and l[6:7] in ("M", "F") for l in records[p]):
            records[p] = [l for l in records[p] if not l.startswith("1 SEX ")] + ["1 SEX " + x]
print("Wikibase people with no sex:", " ".join(f"in:{q} {label(q)}" for q in W if not {"1 SEX M", "1 SEX F"} & set(records[wid(q)])) or "none")
famc, fams_of = collections.defaultdict(list), collections.defaultdict(list)
fid = {k: f"F{i}" for i, k in enumerate(fams, 1)}
for (h, w), kids in fams.items():
    for p in (h, w):
        if p:
            fams_of[p].append(fid[h, w])
    for k in kids:
        famc[k].append(fid[h, w])
# checks: every link resolves, nobody is their own ancestor
assert all(x in records for k, kids in fams.items() for x in [y for y in k if y] + kids), "a family names someone who is not there"
kidsof = collections.defaultdict(set)
for (h, w), kids in fams.items():
    for p in (h, w):
        if p:
            kidsof[p] |= set(kids)
# people who are their own ancestor: contradictions in the sources, listed beside the GEDCOM and never cut by this script
parentsof = collections.defaultdict(set)
for p, v in kidsof.items():
    for k in v:
        parentsof[k].add(p)
left = set(records)
for graph_in, graph_out in ((parentsof, kidsof), (kidsof, parentsof)):            # peel off everyone with no parents left, then no children left
    n = {x: len(graph_in[x] & left) for x in left}; todo = [x for x in left if not n[x]]
    while todo:
        x = todo.pop(); left.discard(x)
        for k in graph_out[x]:
            if k in left:
                n[k] -= 1
                if not n[k]:
                    todo.append(k)
loops, order, seen = [], [], set()
for s0 in sorted(left):                                                           # strongly connected components, Kosaraju's two passes
    if s0 in seen:
        continue
    seen.add(s0); stack = [(s0, iter(kidsof[s0] & left))]
    while stack:
        x, it = stack[-1]
        k = next((k for k in it if k not in seen), None)
        if k is None:
            order.append(x); stack.pop()
        else:
            seen.add(k); stack.append((k, iter(kidsof[k] & left)))
done = set()
for s0 in reversed(order):
    if s0 in done:
        continue
    ring, todo = {s0}, [s0]; done.add(s0)
    while todo:
        for x in parentsof[todo.pop()] & left:
            if x in done:
                continue
            done.add(x); ring.add(x); todo.append(x)
    if len(ring) > 1:
        loops.append(sorted(ring))
name = lambda i: next((l[7:] for l in records[i] if l.startswith("1 NAME ")), "").replace("/", "")
with open(a.loops or os.devnull, "w", encoding="utf-8", newline="\n") as fh:
    fh.write("loop\tperson\tname\tparents_in_loop\n")
    for j, ring in enumerate(sorted(loops, key=lambda r: (len(r), r)), 1):
        for i in ring:
            fh.write(f"{j}\t{i}\t{name(i)}\t{' '.join(sorted(parentsof[i] & set(ring)))}\n")

KINDS = (("wikidata", "wikidata.org", "wd:"), ("familysearch", "familysearch.org", ""), ("geni", "geni.com", ""))
holders = collections.defaultdict(set)                                            # (kind, id) -> the people who carry it
table = []
for i, r in records.items():
    if "1 NAME Living" in r:
        continue
    k = collections.defaultdict(dict)                                             # dicts keep the order and drop repeats
    for l, n in zip(r, r[1:] + [""]):
        if l.startswith("1 EXID "):
            for kind, site, ns in KINDS:
                if site in n:
                    k[kind][ns + l[7:].strip().removeprefix("wd:")] = 1
        elif l.startswith("1 REFN old:"):
            k["old_wikibase"][l[7:].strip()] = 1
        elif l.startswith("1 UID "):
            k["permanent_id"][l[6:].strip()] = 1
    if i[1:].isdigit() and "Q" + i[1:] in W and i[0] == "I":
        k["wikibase"]["in:Q" + i[1:]] = 1
        for u in values(W["Q" + i[1:]], "P48"):
            k["permanent_id"][u] = 1
    for kind in ("wikidata", "familysearch", "geni", "permanent_id"):
        for x in k[kind]:
            holders[kind, x].add(i)
    table.append([i, name(i).strip()] + [" ".join(k[c]) for c in ("wikibase", "permanent_id", "wikidata", "familysearch", "geni", "old_wikibase")])
clashes = sorted((kind, x, sorted(v)) for (kind, x), v in holders.items() if len(v) > 1)
for path, rows in ((a.keys, [["gedcom_id", "name", "wikibase", "permanent_id", "wikidata", "familysearch", "geni", "old_wikibase"]] + table),
                   (a.key_clashes, [["kind", "id", "people", "names"]] + [[kind, x, " ".join(v), " | ".join(map(name, v))] for kind, x, v in clashes])):
    if path:
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.writelines("\t".join(c.replace("\t", " ") for c in row) + "\n" for row in rows)
print(f"keys table: {len(table)} people;", "ids carried by two people:", dict(collections.Counter(c[0] for c in clashes)) or "none")

now = datetime.datetime.now()
out = ["0 HEAD", "1 GEDC", "2 VERS 7.0", "1 SCHMA", "2 TAG _FSFTID https://order.life/gedcom/_FSFTID", "1 SOUR ORDERLIFE", "2 NAME The Gaiad - order.life",
       "1 DATE " + now.strftime("%d %b %Y").upper().lstrip("0"), "1 NOTE The people of the Gaiad from the Wikibase of wiki.order.life down to Adam and Eve,", "2 CONT then Emma Leonhart's family tree."]
couple_of = {v: k for k, v in fid.items()}


def famc_lines(i, f):
    """The link to a family, saying so when the father there is adoptive or a parent there is doubted."""
    pairs = [("Q" + i[1:], "Q" + x[1:]) for x in couple_of[f] if x and i[0] == x[0] == "I"]
    said = [DOUBT[k] for k in pairs if k in DOUBT]
    return [f"1 FAMC @{f}@"] + (["2 PEDI ADOPTED"] if any(k in ADOPTED for k in pairs) else []) + (["2 STAT CHALLENGED", "3 PHRASE " + "; ".join(said)] if said else [])


TREE_SOURCES = [b for b in blocks if re.match(r"0 @[^@]+@ (SOUR|REPO|SNOTE)", b[0])]
for i, r in records.items():
    out += [f"0 @{i}@ INDI"] + r + [l for f in famc[i] for l in famc_lines(i, f)] + [f"1 FAMS @{f}@" for f in fams_of[i]]
for (h, w), kids in fams.items():
    out += [f"0 @{fid[h, w]}@ FAM"] + ([f"1 HUSB @{h}@"] if h else []) + ([f"1 WIFE @{w}@"] if w else []) + [f"1 CHIL @{k}@" for k in kids]
out += [l for b in TREE_SOURCES for l in b if l.strip()]
defined = {m[1] for l in out for m in [re.match(r"0 @([^@]+)@", l)] if m}
missing = {x for l in out if l[0] != "0" for x in re.findall(r"^\d (?:SOUR|SNOTE|OBJE|REPO) @([^@]+)@", l)} - defined
for x in sorted(missing):
    out += [f"0 @{x}@ SOUR", f"1 TITL {x}"]
os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
open(a.out, "w", encoding="utf-8", newline="\n").write("\n".join(out + ["0 TRLR", ""]))
reach, todo = {"I1"}, ["I1"]
while todo:
    for k in kidsof[todo.pop()] - reach:
        reach.add(k); todo.append(k)
print(f"{a.out}: {len(records)} people ({len(W)} from the Wikibase), {len(fams)} families, {len(reach)} descend from Aster")
print({k: v for k, v in taken.items() if not re.match(r"I\d+$", k)})
print(f"loops of ancestry: {len(loops)}, {sum(map(len, loops))} people", [len(r) for r in loops], "from the Wikibase:", [i for r in loops for i in r if i.startswith("I")])
