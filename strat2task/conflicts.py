"""Records that disagree: carried, never merged. Both stay, with their tasks.

A conflict is declared ([[conflict]], by a person or, labelled, by a model) or found by code in one case: the same
measure ID under two records with different set targets. Which side prevails is computed from the documents the sides
cite: a strictly higher authority, else a strictly later issue date, else nobody. A side with no document, or whose
documents nobody has given an authority, never prevails by computation. A person's answer overrides, and a model's conflict takes no precedence until one answers.
"""

from . import documents, links, sources, targets
from .checks import strings, tables
from .model import RANK, Refused, by_model, sha256, sort_key

UNDECIDED = {"id": None, "ground": "undecided"}
BOTH = "both"
AUTO = "C-auto-"


def _side(chain, rid):
    record = chain.record(rid)
    cited = []
    for source_id in documents.named(record):
        try:
            cited.append(sources.entry_of(chain.manifest, source_id))
        except Refused:
            continue
    # what the statement rests on: its lines and ref, not a target's line
    own = {documents._source_of(l) for l in strings(record.get("at"))} | set(strings(record.get("ref")))
    cited = [entry for entry in cited if entry["id"] in own]
    authority = max((entry["authority"] for entry in cited if "authority" in entry), default=None)
    dates = [e["issued"] for e in cited if authority is not None and e.get("authority") == authority and "issued" in e]
    return {"id": rid, "statement": record["statement"], "documents": [e["id"] for e in cited],
            "authority": authority, "issued": max(dates, default=None)}


def _computed(sides):
    documented = [side for side in sides if side["authority"] is not None]
    if not documented:
        return dict(UNDECIDED)
    top = max(side["authority"] for side in documented)
    leaders = [side for side in documented if side["authority"] == top]
    if len(leaders) == 1:
        return {"id": leaders[0]["id"], "ground": "authority"}
    if all(side["issued"] for side in leaders):
        last = max(side["issued"] for side in leaders)
        newest = [side for side in leaders if side["issued"] == last]
        if len(newest) == 1:
            return {"id": newest[0]["id"], "ground": "issued"}
    return dict(UNDECIDED)


def level(chain, between):
    """The highest kind among the sides: whoever answers must be allowed to confirm it."""
    return max((chain.kind(rid) for rid in between), key=lambda kind: RANK[kind])


def key(chain, conflict):
    """The stable key of the question about one conflict: it changes when what is asked about does."""
    asked = [[chain.wording_sha256(rid) for rid in conflict["between"]], conflict["about"], conflict["computed"]["id"]]
    return sha256(["conflict", [conflict["id"]], asked])[:16]


def _one(chain, answers, cid, between, about, author):
    sides = [_side(chain, rid) for rid in between]
    computed = _computed(sides)
    out = {"id": cid, "between": between, "about": about, "author": author, "sides": sides, "computed": computed,
           "label": f"suggested by {author}" if by_model(author) else None,
           "prevails": dict(UNDECIDED) if by_model(author) else dict(computed)}
    wanted, kind = key(chain, out), level(chain, between)
    mine = [a for a in answers if a.get("key") == wanted and targets.allowed(chain, a.get("by"), kind)]
    if mine:
        last = mine[-1]
        if last["answer"] == "accept":
            out["label"], out["prevails"] = None, dict(computed)
        elif last["answer"] == "edit" and last["value"] in (*between, BOTH):
            out["label"], out["prevails"] = None, {"id": last["value"], "ground": f"person:{last['by']}"}
        elif last["answer"] == "skip":
            out["prevails"] = dict(UNDECIDED)
    return out


def _targets_apart(chain, answers):
    """{measure ID: {record: set target}} where two records carry it with different set targets."""
    held = {}
    for rid in chain.ids():
        for measure in tables(chain.record(rid), "measure"):
            found = targets.state(chain, answers, rid, measure.get("id"))
            if found["state"] == "set":
                held.setdefault(measure["id"], {})[rid] = found["value"]
    return {mid: values for mid, values in held.items() if len(set(values.values())) > 1}


def found(chain, answers):
    """Every conflict, declared then generated, each sorted by ID."""
    out = []
    for entry in chain.data.get("conflict", []):
        between = sorted({r for r in strings(entry.get("between")) if r in chain.ids()}, key=sort_key)
        if len(between) > 1:
            out.append(_one(chain, answers, str(entry.get("id")), between, str(entry.get("about")),
                            str(entry.get("author"))))
    out.sort(key=lambda c: c["id"])
    for mid, values in sorted(_targets_apart(chain, answers).items()):
        between = sorted(values, key=sort_key)
        about = f"different targets for {mid}: " + ", ".join(f"{rid} {values[rid]}" for rid in between)
        out.append(_one(chain, answers, AUTO + mid, between, about, "code"))
    return out


def touching(chain, conflicts, rid):
    """The conflicts of a record, of anything declared above it and of anything beneath it."""
    mine = {rid, *chain.ancestors(rid), *links.reached(links.inverse({c: chain.parents(c) for c in chain.ids()}), rid)}
    return [conflict for conflict in conflicts if mine & set(conflict["between"])]
