"""Text of a tasking or a chain record, one section at a time. The first line always says what it rests on."""

from . import documents, gaps, status
from .checks import strings, tables
from .prompt import LEAD, SEEN, held

SECTIONS = ("summary", "trace", "measures", "matches", "gaps", "prompt", "case", "path")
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
    return f"status: {state} (chain) | rests on: {'; '.join(rests) or 'nothing'} | gaps: {len(tasking['gaps'])}"


def _who(entry):
    """The bracket after a statement of the summary."""
    below = entry["status"] in ("invalid", "proposed", "stale")
    if entry["basis"] == "cited":
        return f"cited {', '.join(entry['at'])}" + (f"; {entry['status']}" if below else "")
    return ", ".join([entry["status"], *entry["confirmed_by"]])


def _summary(tasking):
    role, task = tasking["role"], tasking["task"]
    out = [f"Task {task['id']} [{role['id']} {role['title']}]: {task['statement']}"]
    for entry in tasking["trace"]:
        word = "creates" if entry["kind"] == "effect" else "for    "
        out.append(f"  {word} {entry['id']} {entry['statement']}   ({_who(entry)})")
    if tasking["gate"] != "none":
        out.append("  gate    confirm-chain: NOT CONFIRMED; do not act on this")
    return out


def _trace(tasking):
    def line(e, what):
        by = f" by {', '.join(e['confirmed_by'])}" if e["confirmed_by"] else ""
        return f"{e['id']} {what} [{held(e)}]{by}: {e['statement']}"

    return [line(e, e["kind"]) for e in tasking["trace"]] + [line(e, "undesired effect") for e in tasking["undesired"]]


def measure_line(kind, rid, found):
    target = "none" if found.get("target") is None else f"{found['target']} (by {found['target_by']})"
    return (f"{kind} {rid} {found['id']}: {found['question']} | {found['indicator']} | target {target} | "
            f"{found.get('recorded_by') or 'declared'}")


def _measures(tasking):
    out = [measure_line(kind, m["record"], m) for kind in ("mop", "moe") for m in tasking["measures"][kind]]
    return out + [measure_line("moe (undesired)", m["record"], m)
                  for e in tasking["undesired"] for m in e["measures"]]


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


def text(tasking, section):
    """One section of a tasking, after its status line."""
    if section == "summary":
        body = _summary(tasking)
    elif section == "trace":
        body = _trace(tasking)
    elif section == "measures":
        body = _measures(tasking)
    elif section == "matches":
        body = _matches(tasking)
    elif section == "gaps":
        body = gap_lines(tasking["gaps"])
    elif section == "prompt":
        body = tasking["prompt"].rstrip("\n").split("\n")
    elif section in ("case", "path"):
        body = [f"not available: {tasking['for'][section + '_reason']}"]
    else:
        raise ValueError(f"unknown section {section!r}")
    return capped("\n".join([header(tasking), *body]) + "\n")


def markdown(tasking):
    """The same content as the JSON, for reading."""
    parts = [f"# {tasking['id']}"]
    for section in SECTIONS:
        parts.append(f"## {section}\n\n```text\n{text(tasking, section)}```")
    return "\n\n".join(parts) + "\n"


def record_text(chain, states, found, rid, section):
    """One section of a chain record; found: every gap of the chain."""
    mine = [g for g in found if g["task"] == rid]
    first = (f"status: {status.of(chain, states, rid)} (chain) | rests on: nothing (a chain record) | "
             f"gaps: {len(mine)}")

    def line(one):
        record = chain.record(one)
        basis = record["basis"] + (f" {', '.join(strings(record.get('at')))}" if record["basis"] == "cited" else "")
        told = "".join(f" ({note})" for note in documents.notes(chain, one))
        return f"{one} {chain.kind(one)} [{status.of(chain, states, one)}; {basis}]: {record['statement']}{told}"

    if section == "summary":
        body = [line(rid), f"  above: {', '.join(chain.ancestors(rid)) or 'nothing'}",
                f"  beneath: {', '.join(chain.descendants(rid)) or 'nothing'}"]
        tasks = gaps.beneath(chain, rid)
        if tasks:
            body.append(f"  tasks beneath: {', '.join(tasks)}")
    elif section == "trace":
        body = [line(one) for one in [rid, *chain.ancestors(rid)]]
    elif section == "measures":
        body = [measure_line(m["kind"], rid, m) for m in tables(chain.record(rid), "measure")] or ["none"]
    else:
        body = gap_lines(mine)
    return capped("\n".join([first, *body]) + "\n")
