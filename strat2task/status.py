"""The chain status of a record, computed from the files and the records and never typed.

invalid < proposed < stale < confirmed < reviewed < exercised. A confirmation counts only when the person may confirm
that level and only for the hash it names; a review only from someone who neither wrote nor confirmed that version.
"exercised" waits for outcomes and is not returned yet.
"""

from . import confirm, links, migrate
from .model import Refused


def records(folder):
    """The records the status is computed from. A confirmation made before a record had its own hash is read as the
    exact conversion of it (migrate.plan), first, so that a later entry still has the last word."""
    older = migrate.plan(folder)
    return {"confirm": older["confirm"] + confirm.entries(folder), "review": older["review"] + confirm.reviews(folder),
            "link": older["link"] + links.read(folder)}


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
    current = chain.sha256(rid)
    return sorted({e["by"] for e in _confirmations(chain, records, rid) if e["sha256"] == current})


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


def _state(chain, records, rid):
    problems = chain.problems_of(rid)
    if problems:
        return "invalid", f"invalid: {problems[0]}"
    entries = _confirmations(chain, records, rid)
    current = chain.sha256(rid)
    if not any(e["sha256"] == current for e in entries):
        if not entries:
            return "proposed", f"proposed: nobody has confirmed {rid}"
        return "stale", f"stale: {rid} has changed since it was confirmed"
    for above in chain.ancestors(rid):
        state = _state(chain, records, above)[0]
        if state == "stale":
            return "stale", f"stale: {above} above it is stale since {rid} was confirmed"
        if state in ("invalid", "proposed"):
            return "proposed", f"proposed: {above} above it is {state}"
    verdicts = _verdicts(chain, records, rid)
    failed = sorted(by for by, verdict in verdicts.items() if verdict != "pass")
    if failed:
        return "confirmed", f"confirmed: a review by {', '.join(failed)} failed"
    passed = sorted(by for by, verdict in verdicts.items() if verdict == "pass")
    if passed:
        who = "model" if all(by.startswith("model:") for by in passed) else "person"
        return "reviewed", f"reviewed ({who}): {', '.join(passed)}"
    return "confirmed", f"confirmed: {', '.join(confirmed_by(chain, records, rid))}; no independent review"


def of(chain, records, rid):
    return _state(chain, records, rid)[0]


def reason(chain, records, rid):
    return _state(chain, records, rid)[1]
