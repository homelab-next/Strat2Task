"""The export for PATH: the body of its explore request, types only. Strat2Task never calls PATH.

Only a match that resolved against the snapshot is written, so a type the snapshot does not name cannot reach it. One
match is one question: joining two would ask for a route nobody declared.
"""

import shlex

from .match import INVENTORY, key_text
from .model import Refused


def _match(tasking):
    """(the path match that is asked, the others)."""
    task = tasking["task"]["id"]
    if tasking["gate"] != "none":
        raise Refused(f"{task} is {tasking['status']}: a person must confirm it before it is exported")
    found = [m for m in tasking["matches"] if m["library"] == "path"]
    if found:
        return found[0], found[1:]
    if any(g["library"] == "path" for g in tasking["gaps"]):
        raise Refused(f"no path match of {task} is in the snapshot; see its gaps")
    raise Refused(f"{task} has no match for PATH")


def body(tasking):
    """The body of POST /v1/explore."""
    match = _match(tasking)[0]
    goals = [{"kind": "inventory", "inventory": goal.removeprefix(INVENTORY)} if goal.startswith(INVENTORY)
             else {"kind": "type", "type": goal} for goal in match["goals"]]
    return {"starts": [{"type": start} for start in match["starts"]], "goals": goals}


def command(tasking):
    """The command line that asks PATH the same."""
    match = _match(tasking)[0]
    return shlex.join(["pivot", "routes", *(w for s in match["starts"] for w in ("--start", s)),
                       *(w for g in match["goals"] for w in ("--goal", g))])


def report(tasking):
    return [f"not written: path {key_text(other)}" for other in _match(tasking)[1]]
