"""One tasking per task, written by code: why, who, how we will know, with what, and what is missing.

The same chain, records and snapshots give the same bytes. A tasking holds pointers and hashes, never a library's
text, and no host, account, address or time window: scope is the executor's.
"""

import json
import re
import shlex

from . import __version__, checks, gaps, match, prompt, status
from .checks import strings, tables
from .model import CHAIN_STATUS, SCHEMAS, Refused, sha256 as hash_of, sort_key

# the command that fetches an item, as each library spells its own; the others have none that is known
COMMANDS = {"hunt": ("hunt", "hunt_get"), "clear": ("clearplan", None)}
_NICE = re.compile(r"[A-Z]{2}-WRL-[0-9]{3}")
_ORDER = ("effect", "objective", "strategy")


def records(folder):
    """The records a tasking is built from."""
    return {**status.records(folder), "accept": gaps.read(folder)["accept"]}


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


def _measures(chain, rid, kind, catalogues):
    case = catalogues.get("case")
    recorded = {f"case:{m}" for m in case.vocab.get("measures", [])} if case else set()
    return [{"record": rid, "id": m["id"], "question": m["question"], "indicator": m["indicator"],
             "target": m.get("target"), "target_by": m.get("target_by"),
             "recorded_by": m["recorded_by"] if m.get("recorded_by") in recorded else "declared"}
            for m in tables(chain.record(rid), "measure") if m["kind"] == kind]


def _entry(chain, states, rid):
    record, kind = chain.record(rid), chain.kind(rid)
    out = {"id": rid, "kind": kind, "statement": record["statement"], "basis": record["basis"],
           "at": strings(record.get("at")), "by": record.get("by"), "status": status.of(chain, states, rid),
           "confirmed_by": status.confirmed_by(chain, states, rid)}
    if kind == "effect":
        out["effect_kind"] = record["kind"]
    return out


def _trace(chain, task):
    above = chain.ancestors(task)           # nearest first; the sort keeps that order within a kind
    return sorted(above, key=lambda rid: _ORDER.index(chain.kind(rid)))


def _role(chain, role):
    table = chain.roles["roles"][role]
    skill = table.get("skill") or (f"nice-{role.lower()}" if _NICE.fullmatch(role) else None)
    return {"id": role, "title": table["title"], "skill": skill}


def sha256(t):
    """The hash of a tasking, which its header carries."""
    header = {key: value for key, value in t["header"].items() if key != "tasking_sha256"}
    return hash_of({**t, "header": header})


def build(chain, records_, catalogues, task_id):
    """The s2t-tasking/1 of one task. A chain that fails its checks gives none."""
    if chain.kind(task_id) != "task":
        raise Refused(f"{task_id} is not a task; only a task has a tasking")
    matches = match.resolve(chain, catalogues)
    found = gaps.build(chain, catalogues, matches, records_.get("accept", []), records_)
    record = chain.record(task_id)
    trace = [_entry(chain, records_, rid) for rid in _trace(chain, task_id)]
    state = min([status.of(chain, records_, task_id), *(e["status"] for e in trace)], key=CHAIN_STATUS.index)
    objectives = {e["id"] for e in trace if e["kind"] == "objective"}
    undesired = [rid for rid in chain.ids("effect")
                 if chain.record(rid)["kind"] == "undesired" and objectives & set(chain.parents(rid))
                 and rid not in {e["id"] for e in trace}]
    served = sorted((e["id"] for e in trace if e["kind"] != "strategy" and e.get("effect_kind") != "undesired"),
                    key=lambda rid: (_ORDER.index(chain.kind(rid)), sort_key(rid)))
    mine = matches[task_id]
    out = {
        "schema": SCHEMAS["tasking"],
        "id": f"TK-{task_id}",
        "header": {"chain_sha256": chain.sha256(task_id), "s2t_version": __version__,
                   "attack_version": json.loads(checks.ATTACK_IDS.read_text(encoding="utf-8"))["attack_version"],
                   "snapshots": {name: {"sha256": c.sha256, "taken": c.taken, "version": c.version}
                                 for name, c in sorted(catalogues.items())}},
        "status": state,
        "confirmed_by": status.confirmed_by(chain, records_, task_id),
        "reviewed_by": status.reason(chain, records_, task_id).split(":")[0] if state == "reviewed" else None,
        "rests_on": [{"library": m["library"], "item": match.key_text(m), "platform": m["platform"],
                      "status": f"route {m['route']}" if m["library"] == "path" else m["status"]} for m in mine],
        "gate": "none" if CHAIN_STATUS.index(state) >= CHAIN_STATUS.index("confirmed") else "confirm-chain",
        "task": {"id": task_id, "statement": record["statement"], "kind": sorted(record["kind"]),
                 "conditions": record.get("conditions")},
        "role": _role(chain, record["role"]),
        "trace": trace,
        "measures": {"mop": _measures(chain, task_id, "mop", catalogues),
                     "moe": [m for rid in served for m in _measures(chain, rid, "moe", catalogues)]},
        "undesired": [{**_entry(chain, records_, rid), "measures": _measures(chain, rid, "moe", catalogues)}
                      for rid in undesired],
        "matches": [{**m, "pull": _pull(m)} for m in mine],
        "gaps": [g for g in found if g["task"] == task_id],
        "for": {"case": None, "case_reason": "the export for CASE is not built yet",
                "path": None, "path_reason": "the export for PATH is not built yet"},
    }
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
    if item["sha256"] != entry["item_sha256"] or not set(entry["sections"]) <= set(item["sections"]):
        return f"{entry['id']} is not the item of the snapshot"
    return None


def _lint(t, chain, catalogues):
    out = []
    if t["schema"] != SCHEMAS["tasking"]:
        out.append("schema: not s2t-tasking/1")
    if t["header"].get("tasking_sha256") != sha256(t):
        out.append("hash: the header's hash is not the tasking's")
    task = t["task"]["id"]
    if chain.kind(task) != "task" or t["id"] != f"TK-{task}":
        return [*out, "schema: not the tasking of a task of this chain"]
    above = _trace(chain, task)
    listed = [e["id"] for e in t["trace"]]
    if listed != above:
        out.append(f"trace: the records above {task} are {', '.join(above)}, in that order")
    for entry in [t["task"], *t["trace"], *t["undesired"]]:
        if entry["id"] in chain.ids() and entry["statement"] != chain.record(entry["id"])["statement"]:
            out.append(f"statement: {entry['id']} is not worded as the chain words it")
    for entry in t["matches"]:
        why = _match_problem(entry, catalogues)
        if why:
            out.append(f"match: {why}")
    states = records(chain.folder)
    expected = {gaps.key_of(g)
                for g in gaps.build(chain, catalogues, match.resolve(chain, catalogues), []) if g["task"] == task}
    present = {gaps.key_of(g) for g in t["gaps"]}
    out += [f"gap: {kind} {library} {wanted} is missing" for _, kind, library, wanted in sorted(expected - present)]
    out += [f"gap: {kind} {library} {wanted} does not hold" for _, kind, library, wanted in sorted(present - expected)]
    weakest = min((status.of(chain, states, rid) for rid in [task, *above]), key=CHAIN_STATUS.index)
    gate = "none" if CHAIN_STATUS.index(weakest) >= CHAIN_STATUS.index("confirmed") else "confirm-chain"
    if t["gate"] != gate:
        out.append(f"gate: {task} is {weakest}, so the gate is {gate}")
    return out


def problems(t, chain, catalogues):
    """An independent look at a tasking against the chain, the records and the snapshots; [] when it holds."""
    try:
        out = _lint(t, chain, catalogues)
        if not out and t != build(chain, records(chain.folder), catalogues, t["task"]["id"]):
            out.append("tasking: differs from what the chain, records and snapshots give now")
    except (KeyError, TypeError, AttributeError, Refused) as error:
        return [f"schema: not a tasking ({type(error).__name__})"]
    return out
