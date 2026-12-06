"""The export for CASE: its kind: objective manifest and the arguments of a case, written into a folder a person names.

Nothing is written into CASE and nothing of CASE is called. Only what a person set is written: a measure CASE records,
with a target a person or a source line set. Everything left out is named. Scope (starting values, the window, the
marking) is never written: it is the executor's.
"""

import json
import re
from pathlib import Path

from .model import Refused, dumps
from .sources import write_text

NOT_STATED = "not stated"
_LEVELS = (("strategic", "strategy"), ("operational", "objective"), ("tactical", "effect"))
# a text YAML reads as itself unquoted; a comma ends a value only inside a flow map
_PLAIN = re.compile(r"[A-Za-z](?:[A-Za-z0-9 .,'()/_-]*[A-Za-z0-9.)'])?")
_WORDS = frozenset(("true", "false", "null", "yes", "no", "on", "off"))
_NUMBER = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?")


def _scalar(value, flow=False):
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if _PLAIN.fullmatch(value) and value.lower() not in _WORDS and not (flow and "," in value):
        return value
    return json.dumps(value, ensure_ascii=False)


def emit(manifest):
    """The YAML of one objective manifest, in exactly the shape CASE writes its sample."""
    out = [f"{key}: {_scalar(manifest[key])}" for key in ("kind", "id", "title")]
    out.append("chain:")
    out += [f"  {key}: {_scalar(manifest['chain'][key])}" for key in ("strategic", "operational", "tactical", "task")]
    out.append("measures:" if manifest["measures"] else "measures: []")
    for measure in manifest["measures"]:
        words = ", ".join(f"{key}: {_scalar(measure[key], True)}" for key in ("id", "kind", "title", "target"))
        out.append(f"  - {{ {words} }}")
    return "\n".join(out) + "\n"


def _allowed(tasking):
    """The CASE loop the tasking rests on; Refused when it may not be exported."""
    task = tasking["task"]["id"]
    if tasking["gate"] != "none":
        raise Refused(f"{task} is {tasking['status']}: a person must confirm it before it is exported")
    loops = sorted(m["id"] for m in tasking["matches"] if m["library"] == "case" and m["status"] == "built")
    if not loops:
        raise Refused(f"{task} has no match that is a built CASE loop, so there is nothing to start")
    return loops[0]


def _value(target):
    """CASE compares a value with its target: a number or true/false is written as one."""
    if target in ("true", "false"):
        return target == "true"
    if _NUMBER.fullmatch(target):
        return float(target) if "." in target else int(target)
    return target


def _sorted_out(tasking):
    """(the measures written, why each other one is not)."""
    every = [("mop", m, False) for m in tasking["measures"]["mop"]]
    every += [("moe", m, False) for m in tasking["measures"]["moe"]]
    every += [("moe", m, True) for e in tasking["undesired"] for m in e["measures"]]
    written, left, taken = [], [], set()
    for kind, measure, undesired in every:
        case_id = measure["recorded_by"].removeprefix("case:")
        state = measure["target_state"]
        if state == "none":
            why = "it has no target"
        elif state != "set":
            why = f"its target is {state}, not set"
        elif undesired:
            why = "it measures an undesired effect"
        elif measure["recorded_by"] == "declared":
            why = "CASE records no such measure"
        elif case_id in taken:
            why = f"another measure is already written as {case_id}"
        else:
            taken.add(case_id)
            written.append({"id": case_id, "kind": kind, "title": measure["question"],
                            "target": _value(measure["target"])})
            continue
        left.append(f"{measure['record']} {measure['id']}: not written: {why}")
    return written, left


def _manifest_id(tasking):
    return f"s2t-{tasking['task']['id'].lower()}"


def objective(tasking):
    """The YAML of the objective manifest. A level the task is not traced to reads "not stated"."""
    _allowed(tasking)
    chain = {}
    for key, kind in _LEVELS:
        # the trace holds only what counts, nearest first; an effect to avoid is not what the task is for
        found = [e["statement"] for e in tasking["trace"]
                 if e["kind"] == kind and e.get("effect_kind") != "undesired"]
        chain[key] = found[0] if found else NOT_STATED
    chain["task"] = tasking["task"]["statement"]
    return emit({"kind": "objective", "id": _manifest_id(tasking), "title": tasking["task"]["statement"],
                 "chain": chain, "measures": _sorted_out(tasking)[0]})


def report(tasking):
    """What of the tasking's measures the manifest leaves out, and why."""
    return _sorted_out(tasking)[1]


def start(tasking):
    """The arguments of `investigate start` a tasking can know."""
    starts = sorted({s for m in tasking["matches"] if m["library"] == "path" for s in m["starts"]})
    skill = tasking["role"]["skill"]
    return {"loop": _allowed(tasking), "objective": _manifest_id(tasking), "title": tasking["task"]["statement"],
            "asked": tasking["task"].get("asked") or "",
            "why": " ".join(f"{e['id']}: {e['statement']}" for e in tasking["trace"]) or "none recorded",
            "start_types": starts, "skills": [skill] if skill else []}


def _in_a_repository(folder):
    return any((one / ".git").exists() for one in (folder, *folder.parents))


def write(tasking, out, allow_repo=False):
    """objective-<task>.yaml and start-<task>.json in out. Nothing at all is written when anything is refused."""
    task = tasking["task"]["id"]
    texts = {f"objective-{task}.yaml": objective(tasking), f"start-{task}.json": dumps(start(tasking))}
    out = Path(out)
    if out.is_symlink():
        raise Refused("--out is a link")
    if not allow_repo and _in_a_repository(out.resolve()):
        raise Refused("--out is inside a repository's working tree; give --allow-repo for an invented example")
    for name in texts:
        if (out / name).is_symlink():
            raise Refused(f"{name} is a link, so nothing is written")
    out.mkdir(parents=True, exist_ok=True)
    for name, text in texts.items():
        write_text(out / name, text)
    return [out / name for name in texts]
