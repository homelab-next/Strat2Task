"""One tasking per task, written by code: why, who, how we will know, with what, and what is missing.

The same chain, records and snapshots give the same bytes. A tasking holds pointers and hashes, never a library's
text, and no host, account, address or time window: scope is the executor's.
"""

import json
import re
import shlex

from . import __version__, checks, conflicts, documents, export_case, export_path, gaps, links, match, prompt, sources, status, targets
from .checks import strings, tables
from .model import CHAIN_STATUS, SCHEMAS, Records, Refused, once, sha256 as hash_of, sort_key

# the command that fetches an item, as each library spells its own; the others have none that is known
COMMANDS = {"hunt": ("hunt", "hunt_get"), "clear": ("clearplan", None)}
_NICE = re.compile(r"[A-Z]{2}-WRL-[0-9]{3}")
_ORDER = ("effect", "objective", "strategy")
TOKEN = "s2t"                  # this library's name in the contract the libraries share


def records(folder):
    """The records a tasking is built from."""
    return Records({**status.records(folder), "accept": gaps.read(folder)["accept"]})


def _resolved(chain, states, catalogues, accepts):
    """(the matches, the gaps) of the whole chain, computed once for a command that writes many taskings."""
    snapshots = tuple(sorted((name, c.sha256) for name, c in catalogues.items()))
    matches = once(states, ("matches", chain, snapshots), lambda: match.resolve(chain, catalogues))
    taken = tuple(tuple(sorted(entry.items())) for entry in accepts)
    return matches, once(states, ("gaps", chain, snapshots, taken),
                         lambda: gaps.build(chain, catalogues, matches, accepts, states))


def _pull(entry):
    library = entry["library"]
    if library == "path":
        words = ["pivot", "routes", *(w for s in entry["starts"] for w in ("--start", s)),
                 *(w for g in entry["goals"] for w in ("--goal", g))]
        return {"commands": [shlex.join(words)], "mcp": [], "note": None}
    if library not in COMMANDS:
        return {"commands": [], "mcp": [], "note": f"no pull command is known for {library}; read {entry['id']} there"}
    command, tool = COMMANDS[library]
    commands, calls = [], []
    for section in entry["sections"] or [None]:
        arguments = {"id": entry["id"], "section": section, "platform": entry["platform"]}
        arguments = {key: value for key, value in arguments.items() if value is not None}
        flags = [w for key, value in arguments.items() if key != "id" for w in (f"--{key}", value)]
        commands.append(shlex.join([command, "get", entry["id"], *flags]))
        if tool:
            calls.append({"tool": tool, "arguments": arguments})
    return {"commands": commands, "mcp": calls, "note": None}


def _target(chain, states, rid, measure_id):
    """What a measure of a tasking says of its target. A skipped one carries nothing of what was suggested."""
    found = targets.state(chain, states.get("answers", []), rid, measure_id)
    out = {"target": None, "target_by": None, "target_state": found["state"], "suggested_by": None, "why": None}
    if found["state"] == "suggested":
        out.update(target=found["value"], suggested_by=found["suggested_by"], why=found["why"])
    elif found["state"] == "set":
        by = found["by"]
        out.update(target=found["value"], suggested_by=found["suggested_by"], why=found["why"],
                   target_by=by if sources.LOCATOR.fullmatch(by) else f"person:{by}")
    return out


def _measures(chain, states, rid, kind, catalogues):
    case = catalogues.get("case")
    recorded = {f"case:{m}" for m in case.vocab.get("measures", [])} if case else set()
    return [{"record": rid, "id": m["id"], "question": m["question"], "indicator": m["indicator"],
             **_target(chain, states, rid, m["id"]),
             "recorded_by": m["recorded_by"] if m.get("recorded_by") in recorded else "declared"}
            for m in tables(chain.record(rid), "measure") if m["kind"] == kind]


def _label(chain, states, rid):
    """Where the words came from when a model had them, and what a reader must know of the documents they name."""
    found = [status.label(chain, states, states.get("answers", []), rid), *documents.notes(chain, rid)]
    return "; ".join(one for one in found if one) or None


def _link(chain, states, rid, lower):
    """The state of the link that reaches rid from the nearest of the records in lower, or None."""
    found = [links.state(chain, states, child, rid) for child in lower if rid in chain.parents(child)]
    return "confirmed" if "confirmed" in found else (found[0] if found else None)


def _entry(chain, states, rid):
    record, kind = chain.record(rid), chain.kind(rid)
    out = {"id": rid, "kind": kind, "statement": record["statement"], "basis": record["basis"],
           "at": strings(record.get("at")), "by": record.get("by"), "status": status.of(chain, states, rid),
           "confirmed_by": status.confirmed_by(chain, states, rid), "label": _label(chain, states, rid)}
    if kind == "effect":
        out["effect_kind"] = record["kind"]
    return out


def _by_level(chain, found):
    """Effects, then objectives, then the strategy; within a level the order given (nearest first)."""
    return sorted(found, key=lambda rid: _ORDER.index(chain.kind(rid)))


def _above(chain, states, task):
    """(traced(), the entries of the confirmed trace, the entries declared above that do not count)."""
    traced = status.traced(chain, states, task)
    through = _by_level(chain, traced["through"])
    reached = [task, *traced["through"]]
    trace = [{**_entry(chain, states, rid), "link": _link(chain, states, rid, reached)} for rid in through]
    why = {one["id"]: one["why"] for one in traced["above"]}
    beyond = [{**_entry(chain, states, rid), "link": _link(chain, states, rid, [task, *chain.ancestors(task)]),
               "why": why[rid]} for rid in _by_level(chain, list(why))]
    return traced, trace, beyond


def _conflicts(chain, states, task):
    found = once(states, ("conflicts", chain), lambda: conflicts.found(chain, states.get("answers", [])))
    mine = {task, *chain.ancestors(task)}
    out = []
    for one in conflicts.touching(chain, found, task):
        winner = one["prevails"]["id"]
        lost = winner not in (None, conflicts.BOTH) and winner not in mine and bool(mine & set(one["between"]))
        out.append({**{key: one[key] for key in ("id", "about", "author", "label", "between", "prevails")},
                    "sides": [{**{key: side[key] for key in ("id", "statement", "documents", "authority")},
                               "label": _label(chain, states, side["id"])} for side in one["sides"]],
                    "task_side": "does not prevail" if lost else None})
    return out


def _documents(chain, ids):
    out = []
    for source_id in sorted({s for rid in ids for s in documents.named(chain.record(rid))},
                            key=lambda s: (len(s), s)):
        entry = sources.entry_of(chain.manifest, source_id)
        out.append({"id": source_id, "title": entry.get("title", ""), "level": entry.get("level", "unstated"),
                    "version": entry.get("version", ""), "state": documents.state(chain.manifest, source_id)})
    return out


def _role(chain, role):
    table = chain.roles["roles"][role]
    skill = table.get("skill") or (f"nice-{role.lower()}" if _NICE.fullmatch(role) else None)
    return {"id": role, "title": table["title"], "skill": skill}


def sha256(t):
    """The hash of a tasking, which its header carries."""
    header = {key: value for key, value in t["header"].items() if key != "tasking_sha256"}
    return hash_of({**t, "header": header})


def _gate(state):
    return "none" if CHAIN_STATUS.index(state) >= CHAIN_STATUS.index("confirmed") else "confirm-chain"


def _for(tasking):
    """What the tasking gives each executor that takes more than the tasking itself, or why it gives nothing."""
    out = {}
    try:
        out["path"] = {"body": export_path.body(tasking), "command": export_path.command(tasking),
                       "not_written": export_path.report(tasking)}
        out["path_reason"] = None
    except Refused as error:
        out["path"], out["path_reason"] = None, str(error)
    try:
        out["case"] = {"objective": export_case.objective(tasking), "start": export_case.start(tasking),
                       "not_written": export_case.report(tasking)}
        out["case_reason"] = None
    except Refused as error:
        out["case"], out["case_reason"] = None, str(error)
    return out


def build(chain, records_, catalogues, task_id):
    """The s2t-tasking/2 of one task. A chain that fails its checks gives none."""
    if chain.kind(task_id) != "task":
        raise Refused(f"{task_id} is not a task; only a task has a tasking")
    matches, found = _resolved(chain, records_, catalogues, records_.get("accept", []))
    record = chain.record(task_id)
    traced, trace, beyond = _above(chain, records_, task_id)
    state = status.of(chain, records_, task_id)
    # what to avoid is read off every objective a person declared above, whether or not the trace reaches it
    declared = links.reached(links.standing(chain, records_), task_id)
    objectives = {rid for rid in declared
                  if chain.kind(rid) == "objective" and not status.unaccepted(chain, records_, rid)}
    shown = {e["id"] for e in trace + beyond}
    undesired = [rid for rid in chain.ids("effect")
                 if chain.record(rid)["kind"] == "undesired" and objectives & set(chain.parents(rid))
                 and rid not in shown and not status.unaccepted(chain, records_, rid)]
    served = sorted((e["id"] for e in trace if e["kind"] != "strategy" and e.get("effect_kind") != "undesired"),
                    key=lambda rid: (_ORDER.index(chain.kind(rid)), sort_key(rid)))
    mine = matches[task_id]
    out = {
        "schema": SCHEMAS["tasking"],
        "library": TOKEN,
        "version": __version__,
        "id": f"TK-{task_id}",
        "header": {"task_sha256": chain.sha256(task_id), "s2t_version": __version__,
                   "attack_version": json.loads(checks.ATTACK_IDS.read_text(encoding="utf-8"))["attack_version"],
                   "snapshots": {name: {"sha256": c.sha256, "content_sha256": c.content_sha256, "taken": c.taken,
                                        "version": c.version}
                                 for name, c in sorted(catalogues.items())}},
        "status": state,
        "confirmed_by": status.confirmed_by(chain, records_, task_id),
        "reviewed_by": status.reason(chain, records_, task_id).split(":")[0] if state == "reviewed" else None,
        "traced_to": {"level": traced["level"], "through": traced["through"]},
        "trace_status": status.trace_status(chain, records_, task_id),
        "rests_on": [{"library": m["library"], "item": match.key_text(m), "platform": m["platform"],
                      "status": f"route {m['route']}" if m["library"] == "path" else m["status"]} for m in mine],
        "gate": _gate(state),
        "task": {"id": task_id, "statement": record["statement"], "kind": sorted(record["kind"]),
                 "conditions": record.get("conditions"), "asked": record.get("asked"),
                 "label": _label(chain, records_, task_id)},
        "role": _role(chain, record["role"]),
        "trace": trace,
        "above_not_accepted": beyond,
        "measures": {"mop": _measures(chain, records_, task_id, "mop", catalogues),
                     "moe": [m for rid in served for m in _measures(chain, records_, rid, "moe", catalogues)]},
        "undesired": [{**_entry(chain, records_, rid),
                       "measures": _measures(chain, records_, rid, "moe", catalogues)} for rid in undesired],
        "matches": [{**m, "pull": _pull(m)} for m in mine],
        "gaps": [dict(g) for g in found if g["task"] == task_id],
        "conflicts": _conflicts(chain, records_, task_id),
        "documents": _documents(chain, [task_id, *(e["id"] for e in trace)]),
    }
    out["for"] = _for(out)
    out["prompt"] = prompt.build(out)
    out["header"]["tasking_sha256"] = sha256(out)
    return out


def _match_problem(entry, catalogues):
    catalogue = catalogues.get(entry["library"])
    if catalogue is None or entry["snapshot_sha256"] != catalogue.sha256:
        return "not resolved against the snapshot at hand"
    if entry["library"] == "path":
        types = catalogue.vocab.get("types", [])
        known = all(s in types for s in entry["starts"]) and all(
            catalogue.item(g.removeprefix(match.INVENTORY)) if g.startswith(match.INVENTORY) else g in types
            for g in entry["goals"])
        return None if known else "a type or inventory that is not in the snapshot"
    item = catalogue.item(entry["id"])
    if item is None:
        return f"{checks.show(entry['id'])} is not in the snapshot"
    if item["sha256"] != entry["item_sha256"] or item.get("plan_sha256") != entry.get("plan_sha256") or not set(entry["sections"]) <= set(item["sections"]):
        return f"{entry['id']} is not the item of the snapshot"
    return None


def _lint(t, chain, catalogues, states):
    out = []
    if t["schema"] != SCHEMAS["tasking"]:
        out.append(f"schema: not {SCHEMAS['tasking']}")
    if t["header"].get("tasking_sha256") != sha256(t):
        out.append("hash: the header's hash is not the tasking's")
    task = t["task"]["id"]
    if chain.kind(task) != "task" or t["id"] != f"TK-{task}":
        return [*out, "schema: not the tasking of a task of this chain"]
    traced, trace, beyond = _above(chain, states, task)
    listed, wanted = [e["id"] for e in t["trace"]], [e["id"] for e in trace]
    if listed != wanted:
        out.append(f"trace: the confirmed trace of {task} is {', '.join(wanted) or 'empty'}, in that order")
    if t["traced_to"] != {"level": traced["level"], "through": traced["through"]}:
        out.append(f"traced: {task} is traced to {traced['level']}")
    if [e["id"] for e in t["above_not_accepted"]] != [e["id"] for e in beyond]:
        out.append("traced: the records above that do not count are not the ones listed")
    for entry in [t["task"], *t["trace"], *t["above_not_accepted"], *t["undesired"]]:
        if entry["id"] in chain.ids():
            if entry["statement"] != chain.record(entry["id"])["statement"]:
                out.append(f"statement: {entry['id']} is not worded as the chain words it")
            if entry["label"] != _label(chain, states, entry["id"]):
                out.append(f"label: {entry['id']} does not carry its label")
    measures = [*t["measures"]["mop"], *t["measures"]["moe"], *(m for e in t["undesired"] for m in e["measures"])]
    for measure in measures:
        held = _target(chain, states, measure["record"], measure["id"])
        if any(measure[key] != value for key, value in held.items()):
            out.append(f"target: {measure['record']} {measure['id']} is {held['target_state']}")
    expected = {one["id"]: one for one in _conflicts(chain, states, task)}
    present = {one["id"]: one for one in t["conflicts"]}
    out += [f"conflict: {cid} is missing" for cid in sorted(set(expected) - set(present))]
    out += [f"conflict: {cid} does not hold" for cid in sorted(set(present) - set(expected))]
    out += [f"label: {cid} does not carry its label" for cid in sorted(set(present) & set(expected))
            if present[cid]["label"] != expected[cid]["label"]]
    for entry in t["matches"]:
        why = _match_problem(entry, catalogues)
        if why:
            out.append(f"match: {why}")
    expected = {gaps.key_of(g) for g in _resolved(chain, states, catalogues, [])[1] if g["task"] == task}
    present = {gaps.key_of(g) for g in t["gaps"]}
    out += [f"gap: {kind} {library} {wanted} is missing" for _, kind, library, wanted in sorted(expected - present)]
    out += [f"gap: {kind} {library} {wanted} does not hold" for _, kind, library, wanted in sorted(present - expected)]
    state = status.of(chain, states, task)
    if t["gate"] != _gate(state):
        out.append(f"gate: {task} is {state}, so the gate is {_gate(state)}")
    return out


def problems(t, chain, catalogues, states=None):
    """An independent look at a tasking against the chain, the records and the snapshots; [] when it holds. states: the
    records as read for looking, never the object the tasking was built from."""
    try:
        states = records(chain.folder) if states is None else states
        out = _lint(t, chain, catalogues, states)
        if not out and t != build(chain, states, catalogues, t["task"]["id"]):
            out.append("tasking: differs from what the chain, records and snapshots give now")
    except (KeyError, TypeError, AttributeError, Refused) as error:
        return [f"schema: not a tasking ({type(error).__name__})"]
    return out
