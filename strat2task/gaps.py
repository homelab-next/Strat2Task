"""What a task or a measure needs that nothing provides. Gaps are computed, never typed and never removed by hand.

A person may accept a gap or put a note on it; both are kept by what the gap is, (task, type, library, wanted), never
by its number, and neither takes it off the list.
"""

from pathlib import Path

from . import catalogue, confirm, match
from .chain import Chain
from .checks import tables
from .model import KIND_LIBRARY, Refused, sort_key

KEY = ("task", "type", "library", "wanted")
ACCEPT_KEYS = (*KEY, "by", "date", "why", "review_by")
NOTE_KEYS = (*KEY, "by", "date", "text")
MEASURE_GAPS = ("no-target", "not-recorded")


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


def _measure_gaps(record, catalogues):
    case = catalogues.get("case")
    recorded = set(case.vocab.get("measures", [])) if case else set()
    for measure in tables(record, "measure"):
        if "target" not in measure:
            yield "no-target", "", measure["id"], "nobody has said what value is wanted"
        by = measure.get("recorded_by")
        if by is None:
            yield "not-recorded", "case", measure["id"], "declared only: no executor measure records it"
        elif not by.startswith("case:") or by.removeprefix("case:") not in recorded:
            why = "no case snapshot" if case is None else f"{by} is not a measure of the case snapshot"
            yield "not-recorded", "case", measure["id"], why


def build(chain, catalogues, matches, accepts):
    """Every gap of the chain, numbered in the order of (task or record, type, library, wanted)."""
    if chain.problems:
        raise Refused("the chain fails its checks, so its gaps are not listed")
    found = {}
    for rid in chain.ids():
        rows = list(_task_gaps(chain, catalogues, matches, rid)) if chain.kind(rid) == "task" else []
        rows += _measure_gaps(chain.record(rid), catalogues)
        for kind, library, wanted, why in rows:
            found.setdefault((rid, kind, library, wanted), why)
    accepted = {key_of(e): {name: e[name] for name in ("by", "date", "why", "review_by")}
                for e in accepts if e["by"] in chain.roles["people"]}
    ordered = sorted(found, key=lambda k: (sort_key(k[0]), k[1:]))
    return [{"id": f"G-{number:04}", **dict(zip(KEY, key)), "why": found[key], "serves": chain.ancestors(key[0]),
             "accepted": accepted.get(key)} for number, key in enumerate(ordered, 1)]


def beneath(chain, rid):
    """The tasks under a strategy or an objective."""
    return sorted((r for r in chain.descendants(rid) if chain.kind(r) == "task"), key=sort_key)


def unserved(chain, found):
    """The objectives nothing serves: no task beneath, or every task beneath has a gap that is not about a measure."""
    gapped = {g["task"] for g in found if g["type"] not in MEASURE_GAPS}
    return [rid for rid in chain.ids("objective") if set(beneath(chain, rid)) <= gapped]


def rank(found, chain):
    """Gaps under an unserved objective first, then by how many objectives sit above them, gaps of the work before
    gaps of a measure, then by number."""
    nothing = set(unserved(chain, found))

    def order(gap):
        above = {r for r in [gap["task"], *gap["serves"]] if chain.kind(r) == "objective"}
        return (not above & nothing, -len(above), gap["type"] in MEASURE_GAPS, gap["id"])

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
