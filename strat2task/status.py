"""The chain status of a record, computed from the files and the records and never typed, and how far up it is traced.

A record's status is its own: nothing above it changes it. How far its reasons reach is traced(): over links that are
confirmed to records that are confirmed.

invalid < proposed < stale < confirmed < reviewed < exercised. A confirmation counts only when the person may confirm
that level and only for the hash it names; a review only from someone who neither wrote nor confirmed that version, and only a
person's review makes a record reviewed or takes that away. A reviewed task is exercised when an outcome of its current
version (task_sha256) reports every measure of performance; what is linked above it later changes nothing.
"""

from . import confirm, links, migrate, outcome
from .model import CHAIN_STATUS, RANK, Records, Refused, by_model, once, sort_key
from .sources import read_records

ANSWER_KEYS = ("key", "kind", "answer", "value", "by", "date")
ANSWER_MARKS = {"subjects": list, "added": list}


def answers(folder):
    """The entries of records/answers.toml, which only answers.record writes."""
    return read_records(folder, "answers", ANSWER_KEYS, ANSWER_MARKS, table="answer")


def records(folder):
    """The records the status is computed from. A confirmation made before a record had its own hash is read as the
    exact conversion of it (migrate.plan), first, so that a later entry still has the last word."""
    older = migrate.plan(folder)
    return Records(confirm=older["confirm"] + confirm.entries(folder), review=older["review"] + confirm.reviews(folder),
                   link=older["link"] + links.read(folder), answers=answers(folder), outcome=outcome.read(folder)[0])


def _confirmations(chain, records, rid):
    out = []
    for entry in records.get("confirm", []):
        if entry["id"] == rid:
            try:
                confirm.may_confirm(chain.roles, entry["by"], chain.kind(rid))
            except Refused:
                continue
            out.append(entry)
    return out


def confirmed_by(chain, records, rid):
    """Who confirmed the current version."""
    def found():
        current = chain.sha256(rid)
        return sorted({e["by"] for e in _confirmations(chain, records, rid) if e["sha256"] == current})

    return list(once(records, ("confirmed_by", chain, rid), found))


def _writers(record):
    out = set()
    for key in ("author", "by"):
        value = record.get(key)
        if isinstance(value, str):
            out.add(value.removeprefix("person:"))
    return out


def _verdicts(chain, records, rid):
    """{independent reviewer: latest verdict on the current version}."""
    current, out = chain.sha256(rid), {}
    excluded = _writers(chain.record(rid)) | set(confirmed_by(chain, records, rid))
    for entry in records.get("review", []):
        by = entry["by"]
        known = by in chain.roles["people"] or by.startswith("model:")
        if entry["id"] == rid and entry["sha256"] == current and known and by not in excluded:
            out[by] = entry["verdict"]
    return out


def _run(chain, records, rid):
    """The latest outcome that shows this version of a task was run and measured, or None."""
    if chain.kind(rid) != "task" or not records.get("outcome"):
        return None
    mine = [m["id"] for m in chain.record(rid).get("measure", []) if m["kind"] == "mop"]
    known = set(mine) | {m["id"] for one in chain.ancestors(rid) for m in chain.record(one).get("measure", [])}
    current = chain.sha256(rid)
    for entry in reversed(records["outcome"]):
        reported = {m["id"] for m in entry["measures"]}
        if entry["tasking"] == f"TK-{rid}" and entry["task_sha256"] == current and mine \
                and set(mine) <= reported <= known:
            return entry
    return None


def _state(chain, records, rid):
    return once(records, ("state", chain, rid), lambda: _computed(chain, records, rid))


def _computed(chain, records, rid):
    problems = chain.problems_of(rid)
    if problems:
        return "invalid", f"invalid: {problems[0]}"
    entries = _confirmations(chain, records, rid)
    current = chain.sha256(rid)
    if not any(e["sha256"] == current for e in entries):
        if not entries:
            return "proposed", f"proposed: nobody has confirmed {rid}"
        wording = chain.wording_sha256(rid)
        if wording != current and any(e.get("scheme") == 2 and e["sha256"] == wording for e in entries):
            return "stale", (f"stale: {rid} was confirmed before its targets were part of a confirmation; the person "
                             "runs s2t migrate --carry, or confirms it again")
        return "stale", f"stale: {rid} has changed since it was confirmed"
    # only a person's review gives or takes the word: anyone can type "model:<name>", so a model's verdict is only told
    verdicts = _verdicts(chain, records, rid)
    people = {by: verdict for by, verdict in verdicts.items() if not by_model(by)}
    told = ""
    for word, wanted in (("passed", True), ("failed", False)):
        models = sorted(by for by, verdict in verdicts.items() if by_model(by) and (verdict == "pass") is wanted)
        told += f"; model review {word}: {', '.join(models)}" if models else ""
    failed = sorted(by for by, verdict in people.items() if verdict != "pass")
    if failed:
        return "confirmed", f"confirmed: a review by {', '.join(failed)} failed{told}"
    if people:
        word = f"reviewed (person): {', '.join(sorted(people))}{told}"
        run = _run(chain, records, rid)
        if run:
            return "exercised", f"exercised: {word}; run {run['run']} by {run['executor']} on {run['date']}"
        return "reviewed", word
    return "confirmed", f"confirmed: {', '.join(confirmed_by(chain, records, rid))}; no independent review{told}"


def of(chain, records, rid):
    return _state(chain, records, rid)[0]


def reason(chain, records, rid):
    return _state(chain, records, rid)[1]



def holds(chain, records, rid):
    """Whether the record is confirmed or better."""
    return CHAIN_STATUS.index(of(chain, records, rid)) >= CHAIN_STATUS.index("confirmed")


def unaccepted(chain, records, rid):
    """An inferred record no person has taken."""
    return chain.record(rid).get("basis") == "inferred" and not holds(chain, records, rid)


def label(chain, records, answers, rid):
    """Where a record's words came from, when a model had them first; None otherwise. It is never erased."""
    record = chain.record(rid)
    if record.get("basis") == "inferred":
        who = confirmed_by(chain, records, rid) if holds(chain, records, rid) else []
        end = f"accepted by {', '.join(who)}" if who else "not accepted"
        return f"inferred by {record.get('author')}, {end}"
    if by_model(record.get("author")) and not holds(chain, records, rid):
        return f"written by {record['author']}, not accepted"
    if "was_author" in record:
        return (f"asserted by {str(record.get('by')).removeprefix('person:')} "
                f"(was inferred by {record['was_author']})")
    return None


def traced(chain, records, rid):
    """{"level": the highest kind reached from rid, "through": every record reached over confirmed links to records
    confirmed or better (nearest first), "above": every other record declared above, with why it does not count}."""
    through, level, seen = [], [rid], {rid}
    while level:
        level = sorted({p for node in level for p in chain.parents(node)
                        if p not in seen and links.state(chain, records, node, p) == "confirmed"
                        and holds(chain, records, p)}, key=sort_key)
        seen.update(level)
        through += level
    above = []
    for other in chain.ancestors(rid):
        if other in seen:
            continue
        below = [c for c in chain.children(other) if c in seen]
        states = [links.state(chain, records, c, other) for c in below]
        if unaccepted(chain, records, other):
            why = "inferred, not accepted"
        elif not holds(chain, records, other):
            why = f"{other} is {of(chain, records, other)}"
        elif states:
            why = f"link {states[0]}"
        else:
            why = "beyond a link that does not count"
        above.append({"id": other, "why": why})
    highest = max((chain.kind(one) for one in seen), key=lambda kind: RANK[kind])
    return {"level": highest, "through": through, "above": above}


def trace_status(chain, records, rid):
    """The weakest status along the confirmed trace, rid's own included."""
    found = [of(chain, records, one) for one in [rid, *traced(chain, records, rid)["through"]]]
    return min(found, key=CHAIN_STATUS.index)
