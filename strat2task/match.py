"""Resolving a task's match keys against the catalogue snapshots, by code only.

A match names an item (or, for path, types) that is in the snapshot, in exactly that spelling; anything else is a
failure that becomes a gap, never a substitute.
"""

from .checks import tables
from .model import WEAK, Refused

INVENTORY = "inventory:"


def key_text(key):
    """What a match key asks for, as a gap names it."""
    if key.get("library") == "path":
        return f"{','.join(key.get('starts', []))}->{','.join(key.get('goals', []))}"
    return key.get("id", "")


def _entry(key, catalogue, **found):
    out = {"library": catalogue.library, "id": "", "platform": None, "sections": [], "status": "none stated",
           "item_sha256": None, "snapshot_sha256": catalogue.sha256, "taken": catalogue.taken,
           "action_effect": None, "plan_sha256": None, "route": None, "weak": False}
    out.update(found)
    return out


def _item(key, catalogue):
    wanted, platform = key["id"], key.get("platform")
    item = catalogue.item(wanted)
    if item is None:
        near = ", ".join(catalogue.nearest(wanted)) or "the snapshot is empty"
        return None, [("no-item", wanted, f"not in the {catalogue.library} snapshot; nearest: {near}")]
    failures = [("no-section", f"{wanted}#{section}", f"{wanted} has no section {section}")
                for section in key.get("section", []) if section not in item["sections"]]
    status = item["status"]
    if platform is not None and (not isinstance(status, dict) or platform not in status):
        has = ", ".join(sorted(status)) if isinstance(status, dict) else "no platforms"
        failures.append(("no-platform", f"{wanted} {platform}", f"{wanted} states {has}"))
    if failures:
        return None, failures
    if status is None:
        shown, values = "none stated", []
    elif isinstance(status, str):
        shown, values = status, [status]
    elif platform is not None:
        shown, values = status[platform], [status[platform]]
    else:
        shown, values = ", ".join(f"{p} {status[p]}" for p in sorted(status)), list(status.values())
    return _entry(key, catalogue, id=wanted, platform=platform, sections=list(key.get("section", [])), status=shown,
                  item_sha256=item["sha256"], action_effect=item.get("action_effect"),
                  plan_sha256=item.get("plan_sha256"),
                  weak=any(value in WEAK for value in values)), []


def _path(key, catalogue):
    types = set(catalogue.vocab.get("types", []))
    starts, goals, failures = key["starts"], key["goals"], []
    for name in starts:
        if name not in types:
            failures.append(("no-type", name, f"{name} is not a type of the path snapshot"))
    for name in goals:
        if name.startswith(INVENTORY):
            item = catalogue.item(name.removeprefix(INVENTORY))
            if item is None or item["kind"] != "inventory":
                failures.append(("no-item", name, "no such inventory in the path snapshot"))
        elif name not in types:
            failures.append(("no-type", name, f"{name} is not a type of the path snapshot"))
    if failures:
        return None, failures
    reach = catalogue.vocab.get("reach")
    route = "unknown"
    if reach is not None:
        reached = {t for start in starts for t in reach.get(start, [])}
        asked = [g for g in goals if not g.startswith(INVENTORY)]
        failures = [("no-route", f"{','.join(starts)}->{goal}", "the snapshot's type graph does not reach it")
                    for goal in asked if goal not in reached]
        if failures:
            return None, failures
        if len(asked) == len(goals):
            route = "reachable"
    return _entry(key, catalogue, starts=list(starts), goals=list(goals), route=route), []


def evaluate(key, catalogues):
    """(the resolved match or None, [(gap type, wanted, why)]) of one match key."""
    library = key["library"]
    catalogue = catalogues.get(library)
    if catalogue is None:
        if library in ("harden", "assess"):
            return None, [("no-library", key_text(key), f"{library.upper()} has no catalogue")]
        return None, [("no-catalogue", key_text(key), f"no {library} snapshot in catalogues/")]
    return _path(key, catalogue) if library == "path" else _item(key, catalogue)


def resolve(chain, catalogues):
    """{task ID: its resolved matches}. A chain that fails its checks is not matched."""
    if chain.problems:
        raise Refused("the chain fails its checks and is not matched: " + "; ".join(chain.problems[:5]))
    out = {}
    for task in chain.ids("task"):
        found = [evaluate(key, catalogues)[0] for key in tables(chain.record(task), "match")]
        out[task] = sorted((entry for entry in found if entry is not None),
                           key=lambda m: (m["library"], m["id"], m["platform"] or "", m.get("starts", []),
                                          m.get("goals", [])))
    return out
