"""The state of a measure's target, computed: set, suggested, skipped or none.

A target in a person's file with a source line or person:<name> is set. One a model wrote, there with
target_by = "model:<name>" or as a [[target]] of chain/suggested.toml, is only suggested until a person answers the
question that names that value: accept or edit sets it, skip leaves no target. Setting a target changes no record's
hash.
"""

from .checks import tables
from .model import by_model, sha256, sort_key


def key(rid, measure_id, value, by):
    """The stable key of the question about one suggested value."""
    return sha256(["target", [rid, measure_id], [value, by]])[:16]


def allowed(chain, by, kind):
    """Whether by is a person of roles.toml who may answer for a record of this kind."""
    person = chain.roles["people"].get(by)
    return bool(person) and bool(set(person["roles"]) & set(chain.roles["may_confirm"].get(kind, ())))


def _measure(chain, rid, measure_id):
    return next((m for m in tables(chain.record(rid), "measure") if m.get("id") == measure_id), {})


def _result(state, value=None, by=None, suggested_by=None, why=None):
    return {"state": state, "value": value, "by": by, "suggested_by": suggested_by, "why": why}


def suggestion(chain, rid, measure_id):
    """(value, model, why) a model suggests for a measure with no person's target, or None."""
    measure = _measure(chain, rid, measure_id)
    if "target" in measure:
        by = str(measure.get("target_by", ""))
        return (measure["target"], by, measure.get("target_why")) if by_model(by) else None
    found = [e for e in chain.data.get("target", [])
             if (e.get("record"), e.get("measure")) == (rid, measure_id) and by_model(e.get("by"))]
    return (found[0].get("target"), found[0].get("by"), found[0].get("why")) if found else None


def state(chain, answers, rid, measure_id):
    """{"state", "value", "by", "suggested_by", "why"}; answers: [{key, answer, value, by}], the latest last."""
    measure = _measure(chain, rid, measure_id)
    found = suggestion(chain, rid, measure_id)
    if found is None:
        if "target" not in measure:
            return _result("none")
        return _result("set", measure["target"], str(measure.get("target_by", "")).removeprefix("person:"))
    value, model, why = found
    wanted = key(rid, measure_id, value, model)
    mine = [a for a in answers if a.get("key") == wanted and allowed(chain, a.get("by"), chain.kind(rid))]
    if not mine:
        return _result("suggested", value, None, model, why)
    last = mine[-1]
    if last["answer"] == "skip":
        return _result("skipped", None, last["by"], model, why)
    return _result("set", last["value"] if last["answer"] == "edit" else value, last["by"], model, why)


def unused(chain):
    """The [[target]] suggestions for a measure that has a target in its own file."""
    out = [e for e in chain.data.get("target", [])
           if e.get("record") in chain.ids() and "target" in _measure(chain, e["record"], e.get("measure"))]
    return sorted(out, key=lambda e: (sort_key(e["record"]), str(e["measure"])))
