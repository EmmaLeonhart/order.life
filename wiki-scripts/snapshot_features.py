"""The gaiad.ged person features without the old Wikibase's tables (2026-12-04, the inochi-no-michikyo rework item:
the old Wikibase on its way out of order.life).

gedcom_features.Features reads persons/edges/spouses/labels/cladoplasts/canonical_line/cjk_labels_verified/monarchs
.tsv, all derived from the old Wikibase and keyed by its bare Q. This module freezes what Features gives the build into
one table, wikibase/analysis/person_features_by_authority.tsv, keyed by authority UUID (authority/individuals.tsv,
column old_wikibase) with the old item as old:Qn beside it:

  * each person's row as the build reads it (label, sex, wikidata_qid, geni_id, gedcom), and
  * each call of Features.lines(q) the build made, in order: its lines, the Chinese names it took and its counts.

SnapshotFeatures replays that table. The one thing still computed live is the name-only features of an ancestry record
with no order.life id (readings, neo-kun'yomi, a generated Chinese name), which need no old-Wikibase data.

    python wiki-scripts/snapshot_features.py      # record: builds gaiad.ged once with the old tables, writes the table

The old tables it recorded from were removed on 2026-12-04, so the table is final: it cannot be re-recorded, and
that is intended (the old Wikibase "is not a thing that should exist"). Changes go into the table itself.
"""
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TABLE = ROOT / "wikibase" / "analysis" / "person_features_by_authority.tsv"
INDIVIDUALS = ROOT / "authority" / "individuals.tsv"
COLS = ("label", "sex", "wikidata_qid", "geni_id", "gedcom")
RECORDING = False
csv.field_size_limit(10 ** 8)


def make():
    """The Features object the build uses: the replay when the table exists and nothing is being recorded."""
    sys.path.insert(0, str(HERE))
    if TABLE.exists() and not RECORDING:
        return SnapshotFeatures()
    from gedcom_features import Features
    if RECORDING:
        return _recorder(Features)()
    return Features()


def _recorder(Features):
    class Recording(Features):
        def __init__(self):
            super().__init__()
            self.calls = defaultdict(list)
            self.zh_start = sorted(self.zh_taken)

        def lines(self, qid):
            if str(qid).startswith("ancestry:"):
                return super().lines(qid)
            before_taken, before_counts = set(self.zh_taken), Counter(self.counts)
            out = super().lines(qid)
            counts = Counter(self.counts)
            counts.subtract(before_counts)
            self.calls[qid].append({"lines": out, "taken": sorted(self.zh_taken - before_taken),
                                    "counts": {k: v for k, v in counts.items() if v}})
            return out
    return Recording


def _uuids():
    by_old = {}
    with open(INDIVIDUALS, encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh, delimiter="\t", quoting=csv.QUOTE_NONE):
            if r.get("redirect", "-") not in ("", "-"):
                continue
            for o in (r.get("old_wikibase") or "").split("|"):
                if o.startswith("old:"):
                    by_old.setdefault(o[4:], r["uuid"])
    return by_old


def record(out_ged):
    global RECORDING
    RECORDING = True
    import build_gaiad_ged
    holder = {}
    real_make = make

    def keep():
        holder["f"] = real_make()
        return holder["f"]
    sys.modules[__name__].make = keep
    try:
        build_gaiad_ged.build(out_ged)
    finally:
        sys.modules[__name__].make = real_make
        RECORDING = False
    f = holder["f"]
    uu = _uuids()
    with open(TABLE, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("uuid\told_qid\t" + "\t".join(COLS) + "\tzh_taken_at_start\tcalls\n")
        start = f.zh_start
        fh.write("\t\t" + "\t" * len(COLS) + json.dumps(start, ensure_ascii=False) + "\t\n")
        for q in sorted(f.persons, key=lambda q: (len(q), q)):
            r = f.persons[q]
            cells = [(r.get(c) or "").replace("\t", " ").replace("\n", " ") for c in COLS]
            calls = json.dumps(f.calls.get(q, []), ensure_ascii=False) if q in f.calls else ""
            fh.write(f"{uu.get(q, '')}\told:{q}\t" + "\t".join(cells) + f"\t\t{calls}\n")
    print(f"{len(f.persons)} people, {len(f.calls)} with recorded feature calls -> {TABLE}")


class SnapshotFeatures:
    def __init__(self):
        sys.path.insert(0, str(HERE))
        import export_gedcom7 as g7
        from export_gedcom import SEX_FEMALE, SEX_MALE
        self.persons, self.calls, self.zh_taken = {}, {}, set()
        with open(TABLE, encoding="utf-8", newline="") as fh:
            rd = csv.DictReader(fh, delimiter="\t", quoting=csv.QUOTE_NONE)
            for r in rd:
                if not r["old_qid"]:
                    self.zh_taken.update(json.loads(r["zh_taken_at_start"] or "[]"))
                    continue
                q = r["old_qid"][4:]
                self.persons[q] = {"qid": q, **{c: r[c] for c in COLS}}
                # wikidata_qid is stored wd:Qn (every stored Q carries its namespace, 2026-12-04); bare in use
                self.persons[q]["wikidata_qid"] = self.persons[q]["wikidata_qid"].removeprefix("wd:")
                if r["calls"]:
                    self.calls[q] = json.loads(r["calls"])
        self.sex_of = {q: "M" if r.get("sex") == SEX_MALE else "F" if r.get("sex") == SEX_FEMALE else "U"
                       for q, r in self.persons.items()}
        self._used = Counter()
        self.counts = Counter()
        # For the live name-only features: what Features.lines needs for a person order.life does not hold.
        self.canon, self.labels, self.cladoplasts, self.cjk = {}, defaultdict(list), defaultdict(list), defaultdict(dict)
        self.temple, self.horus, self.abrahamic, self.precision = {}, {}, {}, {}
        self.readings = g7.load_readings()

    def lines(self, qid):
        if not str(qid).startswith("ancestry:"):
            cs = self.calls.get(qid)
            if not cs:
                return []
            i = self._used[qid]
            self._used[qid] += 1
            c = cs[min(i, len(cs) - 1)]
            self.zh_taken.update(c["taken"])
            self.counts.update(c["counts"])
            return list(c["lines"])
        from gedcom_features import Features
        return Features.lines(self, qid)


if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    import snapshot_features   # the build imports it by this name; record through that module, not __main__
    snapshot_features.record(sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "scratch-gaiad-recording.ged"))
