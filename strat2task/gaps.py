"""What a task or a measure needs that nothing provides. Gaps are computed, never typed and never removed by hand.

A person may accept a gap or put a note on it; both are kept by what the gap is, (task, type, library, wanted), never
by its number, and neither takes it off the list.
"""

from pathlib import Path

from . import catalogue, confirm, conflicts, documents, links, match, status, targets
from .chain import Chain
from .checks import tables
from .model import KIND_LIBRARY, RANK, Refused, once, sort_key

KEY = ("task", "type", "library", "wanted")
ACCEPT_KEYS = (*KEY, "by", "date", "why", "review_by")
NOTE_KEYS = (*KEY, "by", "date", "text")
MEASURE_GAPS = ("no-target", "not-recorded", "suggested-target")
CHAIN_GAPS = ("no-parent", "skipped-level", "stale-source", "conflict")       # about the chain, not the work
_NEXT = {"task": "effect", "effect": "objective", "objective": "strategy"}


def key_of(entry):
    return tuple(entry[name] for name in KEY)


def read(folder):
    """The records a person made about gaps."""
    return {"accept": confirm.read_records(folder, "accept", ACCEPT_KEYS),
            "note": confirm.read_records(folder, "note", NOTE_KEYS)}


def _task_gaps(chain, catalogues, matches, task):
    record = chain.record(task)
    keys = tables(record, "match")
    if not keys:
        yield "no-match", "", "", "the task names no library item"
    for key in keys:
        for kind, wanted, why in match.evaluate(key, catalogues)[1]:
            yield kind, key["library"], wanted, why
    for entry in matches.get(task, []):
        if entry["weak"]:
            wanted = match.key_text(entry) + (f" {entry['platform']}" if entry["platform"] else "")
            yield "weak-item", entry["library"], wanted, f"its status is {entry['status']}: not coverage"
    named = {key["library"] for key in keys}
    for kind in record["kind"]:
        library = KIND_LIBRARY[kind]
        if library is None:
            yield "no-library", "", "", "no library does a task of kind other"
        elif library in ("harden", "assess") and library not in catalogues and library not in named:
            yield "no-library", library, "", f"{library.upper()} has no catalogue"


def _measure_gaps(chain, answers, rid, catalogues):
    record = chain.record(rid)
    case = catalogues.get("case")
    recorded = set(case.vocab.get("measures", [])) if case else set()
    for measure in tables(record, "measure"):
        target = targets.state(chain, answers, rid, measure["id"])
        if target["state"] == "suggested":
            yield "suggested-target", "", measure["id"], f"{target['suggested_by']} suggests a value; nobody has answered"
        elif target["state"] != "set":
            yield "no-target", "", measure["id"], "nobody has said what value is wanted"
        by = measure.get("recorded_by")
        if by is None:
            yield "not-recorded", "case", measure["id"], "declared only: no executor measure records it"
        elif not by.startswith("case:") or by.removeprefix("case:") not in recorded:
            why = "no case snapshot" if case is None else f"{by} is not a measure of the case snapshot"
            yield "not-recorded", "case", measure["id"], why


def _chain_gaps(chain, records, standing, rid):
    """A record with no reason that holds, and every level a declared link steps over."""
    kind = chain.kind(rid)
    if kind == "strategy" or status.unaccepted(chain, records, rid):
        return
    rooted = any(links.state(chain, records, rid, p) == "confirmed" and status.holds(chain, records, p)
                 for p in chain.parents(rid))
    # a record not yet confirmed whose parent a person declared is a question to answer, not yet a gap
    if not rooted and (status.holds(chain, records, rid) or not standing[rid]):
        yield "no-parent", "", _NEXT[kind], f"no confirmed link to a confirmed {_NEXT[kind]} or higher"
    for parent in standing[rid]:
        for level, rank in RANK.items():
            if RANK[kind] < rank < RANK[chain.kind(parent)]:
                yield "skipped-level", "", level, f"the link to {parent} steps over the {level} level"


def build(chain, catalogues, matches, accepts, records=None):
    """Every gap of the chain, numbered in the order of (task or record, type, library, wanted)."""
    if chain.problems:
        raise Refused("the chain fails its checks, so its gaps are not listed")
    records = status.records(chain.folder) if records is None else records
    standing = links.standing(chain, records)
    found = {}
    for rid in chain.ids():
        rows = list(_task_gaps(chain, catalogues, matches, rid)) if chain.kind(rid) == "task" else []
        rows += _measure_gaps(chain, records.get("answers", []), rid, catalogues)
        rows += _chain_gaps(chain, records, standing, rid)
        rows += [("stale-source", "", source, f"it cites {source}, {documents.state(chain.manifest, source)}, "
                  "in words the current version does not hold") for source in documents.stale_sources(chain, rid)]
        for kind, library, wanted, why in rows:
            found.setdefault((rid, kind, library, wanted), why)
    for conflict in once(records, ("conflicts", chain), lambda: conflicts.found(chain, records.get("answers", []))):
        # a model's, unanswered or skipped, is only a question: it must not put a line into a task's prompt
        if conflict["prevails"]["id"] is None and not conflict["label"]:
            found.setdefault((conflict["between"][0], "conflict", "", conflict["id"]),
                             f"{', '.join(conflict['between'])} disagree and nobody has said which prevails")
    accepted = {key_of(e): {name: e[name] for name in ("by", "date", "why", "review_by")}
                for e in accepts if e["by"] in chain.roles["people"]}
    ordered = sorted(found, key=lambda k: (sort_key(k[0]), k[1:]))
    return [{"id": f"G-{number:04}", **dict(zip(KEY, key)), "why": found[key], "serves": links.reached(standing, key[0]),
             "accepted": accepted.get(key)} for number, key in enumerate(ordered, 1)]


def beneath(chain, rid, records=None):
    """The tasks under a strategy or an objective, over the links that count as declared."""
    records = status.records(chain.folder) if records is None else records
    down = once(records, ("down", chain), lambda: links.inverse(links.standing(chain, records)))
    return sorted((r for r in links.reached(down, rid) if chain.kind(r) == "task"), key=sort_key)


def unserved(chain, found, records=None):
    """The objectives nothing serves: no task beneath, or every task beneath has a gap in the work itself."""
    records = status.records(chain.folder) if records is None else records
    gapped = {g["task"] for g in found if g["type"] not in MEASURE_GAPS + CHAIN_GAPS}
    return [rid for rid in chain.ids("objective")
            if not status.unaccepted(chain, records, rid) and set(beneath(chain, rid, records)) <= gapped]


def untraced(chain, records, rid):
    """A task, or another record, whose confirmed trace does not reach a strategy."""
    return status.traced(chain, records, rid)["level"] != "strategy"


def rooted(chain, records):
    """What stands outside a strategy: {"untraced_tasks": [ids], "rooted": [{kind, rooted, records}],
    "levels_without_a_document": [levels]}."""
    counts = []
    for kind in ("objective", "effect", "task"):
        ids = chain.ids(kind)
        inside = sum(status.holds(chain, records, r) and not untraced(chain, records, r) for r in ids)
        counts.append({"kind": kind, "rooted": inside, "records": len(ids)})
    return {"untraced_tasks": [t for t in chain.ids("task") if untraced(chain, records, t)], "rooted": counts,
            "levels_without_a_document": [row["level"] for row in documents.listing(chain) if not row["documents"]]}


def rank(found, chain, records=None):
    """Work and measure gaps under an unserved objective first; then work gaps of traced work, work gaps of untraced
    work, gaps of the chain and gaps of a measure; then by how many objectives sit above, then by number."""
    records = status.records(chain.folder) if records is None else records
    nothing = set(unserved(chain, found, records))
    loose = {rid: untraced(chain, records, rid) for rid in {g["task"] for g in found}}

    def order(gap):
        above = {r for r in [gap["task"], *gap["serves"]] if chain.kind(r) == "objective"}
        kind = 3 if gap["type"] in MEASURE_GAPS else 2 if gap["type"] in CHAIN_GAPS else int(loose[gap["task"]])
        return (kind == 2 or not above & nothing, kind, -len(above), gap["id"])

    return sorted(found, key=order)


def unused(found, accepts):
    """Records about a gap that no longer exists. They apply to nothing else."""
    present = {key_of(g) for g in found}
    return [e for e in accepts if key_of(e) not in present]


def _current(folder, key, by):
    chain = Chain(folder)
    confirm.person(chain.roles, by)
    catalogues = catalogue.load(folder)
    if key not in {key_of(g) for g in build(chain, catalogues, match.resolve(chain, catalogues), [])}:
        raise Refused(f"there is no gap {key!r} now")
    return dict(zip(KEY, key))


def _append(folder, name, keys, entry):
    entries = confirm.read_records(folder, name, keys)
    if entry not in entries:
        confirm.write_records(folder, name, entries + [entry])


def accept(folder, key, by, date, why, review_by):
    """A person accepts a gap until a date. It stays listed."""
    folder = Path(folder)
    entry = {**_current(folder, key, by), "by": by, "date": confirm.check_date(date),
             "why": confirm.check_line("why", why), "review_by": confirm.check_date(review_by)}
    _append(folder, "accept", ACCEPT_KEYS, entry)


def note(folder, key, by, date, text):
    """A person puts a line of evidence on a gap, for example PATH's sentence why there is no route."""
    folder = Path(folder)
    entry = {**_current(folder, key, by), "by": by, "date": confirm.check_date(date),
             "text": confirm.check_line("text", text)}
    _append(folder, "note", NOTE_KEYS, entry)
