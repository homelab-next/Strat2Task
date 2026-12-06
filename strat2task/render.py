"""Text of a tasking or a chain record, one section at a time. The first line always says what it rests on."""

import json

from . import documents, gaps, status, targets
from .checks import label, show, strings, tables
from .model import dumps
from .prompt import LEAD, SEEN, conflict_lines, held, target_text, to_heed

SECTIONS = ("summary", "trace", "measures", "matches", "gaps", "conflicts", "prompt", "case", "path")
RECORD_SECTIONS = ("summary", "trace", "measures", "gaps")
MAX_ANSWER = 60_000
_CUT = f"\n[cut at {MAX_ANSWER} characters; the tasking JSON holds all of it]\n"


def capped(text):
    return text if len(text) <= MAX_ANSWER else text[:MAX_ANSWER - len(_CUT)] + _CUT


def header(tasking):
    snapshots = tasking["header"]["snapshots"]
    rests = [" ".join(str(word) for word in (r["library"], r["item"], r["platform"], r["status"]) if word)
             + f" (snapshot {snapshots[r['library']]['taken']})" for r in tasking["rests_on"]]
    state = tasking["reviewed_by"] or tasking["status"]
    parts = [f"status: {state} ({', '.join(tasking['confirmed_by']) or 'not confirmed'})", _traced(tasking)]
    if tasking["trace_status"] != tasking["status"]:
        parts.append(f"trace status: {tasking['trace_status']}")
    if tasking["above_not_accepted"]:
        names = ", ".join(f"{e['id']} [{_short(e['why'])}]" for e in tasking["above_not_accepted"])
        parts.append(f"above, not accepted: {names}")
    parts += [f"rests on: {'; '.join(rests) or 'nothing'}", f"gaps: {len(tasking['gaps'])}"]
    return " | ".join(parts)


def _traced(tasking):
    level = tasking["traced_to"]["level"]
    if level == "strategy":
        return "traced to: strategy"
    highest = next((f" {e['id']}" for e in reversed(tasking["trace"]) if e["kind"] == level), "")
    return f"traced to: {level}{highest}, NOT TO A STRATEGY"


def _short(why):
    """The word in the bracket of the status line."""
    if why.startswith("inferred"):
        return "inferred"
    return why.split()[0] if why.startswith("beyond") else why.split(" is ")[-1]


def _who(entry):
    """The bracket after a statement of the summary."""
    below = entry["status"] in ("invalid", "proposed", "stale")
    label = f"; {entry['label']}" if entry["label"] else ""
    if entry["basis"] == "cited":
        return f"cited {', '.join(entry['at'])}" + (f"; {entry['status']}" if below else "") + label
    return ", ".join([entry["status"], *entry["confirmed_by"]]) + label


def _summary(tasking):
    role, task = tasking["role"], tasking["task"]
    label = f"   ({task['label']})" if task["label"] else ""
    out = [f"Task {task['id']} [{role['id']} {role['title']}]: {task['statement']}{label}"]
    for entry in tasking["trace"]:
        word = "creates" if entry["kind"] == "effect" else "for    "
        out.append(f"  {word} {entry['id']} {entry['statement']}   ({_who(entry)})")
    for entry in tasking["above_not_accepted"]:
        out.append(f"  above, not accepted: {entry['id']} {entry['statement']}   ({_who(entry)}; {entry['why']})")
    out += [f"  conflict {line}" for conflict in to_heed(tasking) for line in conflict_lines(conflict)]
    if tasking["gate"] != "none":
        out.append("  gate    confirm-chain: NOT CONFIRMED; do not act on this")
    return out


def _trace(tasking):
    def line(e, what):
        by = f" by {', '.join(e['confirmed_by'])}" if e["confirmed_by"] else ""
        link = f" {{link {e['link']}}}" if e.get("link") not in (None, "confirmed") else ""
        return f"{e['id']} {what} [{held(e)}]{by}{link}: {e['statement']}"

    out = [line(e, e["kind"]) for e in tasking["trace"]]
    out += [f"above, not accepted ({e['why']}): {line(e, e['kind'])}" for e in tasking["above_not_accepted"]]
    out += [line(e, "undesired effect") for e in tasking["undesired"]]
    out += [f"document {d['id']} {d['title']} [{d['level']}; {d['state']}]" for d in tasking["documents"]]
    return out


def measure_line(kind, rid, found):
    return (f"{kind} {rid} {found['id']}: {found['question']} | {found['indicator']} | {target_text(found)} | "
            f"{found.get('recorded_by') or 'declared'}")


def recorded_line(found):
    """The last values a measure was given, with their dates; never a word on what they mean."""
    if not found:
        return ""
    return " | recorded: " + ", ".join(f"{date} {json.dumps(value, ensure_ascii=False)}" for date, value in found[-3:])


def _measures(tasking, recorded):
    every = [(kind, m) for kind in ("mop", "moe") for m in tasking["measures"][kind]]
    every += [("moe (undesired)", m) for e in tasking["undesired"] for m in e["measures"]]
    return [measure_line(kind, m["record"], m) + recorded_line(recorded(m["record"], m["id"])) for kind, m in every]


def _matches(tasking):
    out = []
    for m in tasking["matches"]:
        if m["library"] == "path":
            out.append(f"path {','.join(m['starts'])} -> {','.join(m['goals'])}: route {m['route']}")
        else:
            out.append(f"{m['library']} {m['id']}" + (f" {m['platform']}" if m["platform"] else "") + f": {m['status']}")
        if m["status"] not in SEEN:
            out.append(f"  {LEAD}")
        if m["sections"]:
            out.append(f"  sections: {', '.join(m['sections'])}")
        if m["action_effect"]:
            out.append(f"  action_effect: {m['action_effect']}")
        out.append(f"  item {m['item_sha256'] or 'none'} snapshot {m['snapshot_sha256']}")
        if m["plan_sha256"]:
            out.append(f"  plan_sha256 {m['plan_sha256']}")
        out += [f"  pull: {command}" for command in m["pull"]["commands"]]
        if m["pull"]["note"]:
            out.append(f"  {m['pull']['note']}")
    return out or ["no resolved match"]


def gap_lines(found):
    out = []
    for gap in found:
        words = [gap["id"], gap["task"], gap["type"], gap["library"], f"({gap['wanted']})" if gap["wanted"] else ""]
        mark = f" [accepted by {gap['accepted']['by']}]" if gap["accepted"] else ""
        out.append(f"{' '.join(w for w in words if w)}: {gap['why']}{mark}")
    return out or ["none"]


def _case(tasking):
    found = tasking["for"]["case"]
    if found is None:
        return [f"no export for CASE: {tasking['for']['case_reason']}"]
    return [*found["objective"].rstrip("\n").split("\n"), "start:",
            *dumps(found["start"]).rstrip("\n").split("\n"), *found["not_written"]]


def _path(tasking):
    found = tasking["for"]["path"]
    if found is None:
        return [f"no export for PATH: {tasking['for']['path_reason']}"]
    return [*dumps(found["body"]).rstrip("\n").split("\n"), found["command"], *found["not_written"]]


def text(tasking, section, recorded=lambda record, measure: []):
    """One section of a tasking, after its status line. recorded: the (date, value) history of a record's measure,
    which only an answer to a question shows; a tasking holds none."""
    if section == "summary":
        body = _summary(tasking)
    elif section == "trace":
        body = _trace(tasking)
    elif section == "measures":
        body = _measures(tasking, recorded)
    elif section == "matches":
        body = _matches(tasking)
    elif section == "gaps":
        body = gap_lines(tasking["gaps"])
    elif section == "prompt":
        body = tasking["prompt"].rstrip("\n").split("\n")
    elif section == "case":
        body = _case(tasking)
    elif section == "path":
        body = _path(tasking)
    elif section == "conflicts":
        body = [line for conflict in tasking["conflicts"] for line in conflict_lines(conflict)] or ["none"]
    else:
        raise ValueError(f"unknown section {section!r}")
    return capped("\n".join([header(tasking), *body]) + "\n")


def markdown(tasking):
    """The same content as the JSON, for reading."""
    parts = [f"# {tasking['id']}"]
    for section in SECTIONS:
        parts.append(f"## {section}\n\n```text\n{text(tasking, section)}```")
    return "\n\n".join(parts) + "\n"


def record_measure(chain, states, rid, measure):
    """A measure of a chain record with its target's state."""
    held_ = targets.state(chain, states.get("answers", []), rid, measure["id"])
    return {**measure, "target": held_["value"], "target_state": held_["state"], "target_by": held_["by"],
            "suggested_by": held_["suggested_by"], "why": held_["why"]}


def record_label(chain, states, rid):
    """The brackets after a chain record's statement."""
    found = [status.label(chain, states, states.get("answers", []), rid), *documents.notes(chain, rid)]
    return "".join(f" ({one})" for one in found if one)


def record_text(chain, states, found, rid, section, recorded=lambda record, measure: []):
    """One section of a chain record; found: every gap of the chain."""
    mine = [g for g in found if g["task"] == rid]
    first = (f"status: {status.of(chain, states, rid)} (chain) | rests on: nothing (a chain record) | "
             f"gaps: {len(mine)}")

    def line(one):
        if chain.problems_of(one):
            return f"{label({'id': one}, show(one))} {chain.kind(one)} [invalid]: (not served: it fails a check)"
        record = chain.record(one)
        basis = record["basis"] + (f" {', '.join(strings(record.get('at')))}" if record["basis"] == "cited" else "")
        return (f"{one} {chain.kind(one)} [{status.of(chain, states, one)}; {basis}]: {record['statement']}"
                f"{record_label(chain, states, one)}")

    if section == "summary":
        traced = status.traced(chain, states, rid)
        body = [line(rid), f"  above: {', '.join(chain.ancestors(rid)) or 'nothing'}",
                f"  traced to: {traced['level']}",
                *(f"  above, not accepted: {one['id']} ({one['why']})" for one in traced["above"]),
                f"  beneath: {', '.join(chain.descendants(rid)) or 'nothing'}"]
        tasks = gaps.beneath(chain, rid, states)
        if tasks:
            body.append(f"  tasks beneath: {', '.join(tasks)}")
    elif section == "trace":
        body = [line(one) for one in [rid, *chain.ancestors(rid)]]
    elif section == "measures":
        body = [measure_line(m["kind"], rid, record_measure(chain, states, rid, m))
                + recorded_line(recorded(rid, m["id"])) for m in tables(chain.record(rid), "measure")] or ["none"]
    else:
        body = gap_lines(mine)
    return capped("\n".join([first, *body]) + "\n")
