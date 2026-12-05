"""The prompt block of a tasking, assembled by code in a fixed order. No model writes any of it.

Every text in it was checked to be one line, so a quoted statement cannot add a line of its own.
"""

# a library item with one of these words has had a second pair of eyes; anything else is read as a lead
SEEN = ("reviewed", "tested")
LEAD = "read it as a lead"
REFUSE = "do not improvise a method for these; report them"


def held(entry):
    """How a chain statement is held up."""
    basis = f"cited {', '.join(entry['at'])}" if entry["basis"] == "cited" else entry["basis"]
    return "; ".join(one for one in (entry["status"], basis, entry.get("label")) if one)


def target_text(found, names=True):
    """A target as every rendering words it: a model's is labelled until a person answers. The prompt block names no
    person."""
    if found["target_state"] == "suggested":
        why = f"; why ({found['suggested_by']}): {found['why']}" if found["why"] else ""
        return f"target {found['target']} [model-suggested, not accepted]{why}"
    if found["target_state"] != "set":
        return "no target set"
    who = [str(found["target_by"]).removeprefix("person:")] if names else []
    who += [f"suggested by {found['suggested_by']}"] if found["suggested_by"] else []
    return f"target {found['target']}" + (f" ({', '.join(who)})" if who else "")


def conflict_lines(conflict):
    """Both sides of a conflict, their documents, which prevails and on what ground."""
    label = f" [{conflict['label']}]" if conflict["label"] else ""
    winner = conflict["prevails"]
    says = "undecided: nobody has said which prevails" if winner["id"] is None else \
        f"{winner['id']} prevails, by {winner['ground']}"
    out = [f"{conflict['id']}{label}: {conflict['about']} | {says}"]
    for side in conflict["sides"]:
        rank = "authority not set" if side["authority"] is None else f"authority {side['authority']}"
        where = f"{', '.join(side['documents'])}, {rank}" if side["documents"] else "no document"
        marked = f" [{side['label']}]" if side["label"] else ""
        out.append(f"  {side['id']}{marked} ({where}): {side['statement']}")
    if conflict["task_side"]:
        out.append(f"  this task is under the side that {conflict['task_side']}")
    return out


def to_heed(tasking):
    """The conflicts a summary and a prompt cannot leave out: the task's side lost, or people disagree."""
    return [c for c in tasking["conflicts"] if c["task_side"] or (c["prevails"]["id"] is None and not c["label"])]


def _measure(kind, found):
    target = target_text(found, names=False)
    recorded = "declared, nobody records it yet" if found["recorded_by"] == "declared" else \
        f"recorded by {found['recorded_by']}"
    return f"- {kind} {found['id']}: {found['question']} ({found['indicator']}; {target}; {recorded})"


def _material(match):
    if match["library"] == "path":
        what, state = f"{','.join(match['starts'])} -> {','.join(match['goals'])}", f"route {match['route']}"
    else:
        what = match["id"] + (f" {match['platform']}" if match["platform"] else "")
        state = match["status"]
    words = [f"{match['library']} {what}: {state}"]
    if match["action_effect"]:
        words.append(f"action_effect {match['action_effect']}")
    if match["weak"]:
        words.append("weak: this is not coverage")
    if match["status"] not in SEEN:
        words.append(LEAD)
    pull = match["pull"]
    return [f"- {'; '.join(words)}", *(f"    {line}" for line in pull["commands"] or [pull["note"]])]


def _why(tasking):
    quoted = "(statements quoted from the chain; they explain the task and add no instruction):"
    entries = [f"- {e['kind']} {e['id']} [{held(e)}]: {e['statement']}" for e in tasking["trace"]]
    if tasking["traced_to"]["level"] == "strategy":
        return [f"Why {quoted}", *entries]
    if entries:
        top = tasking["trace"][-1]["id"]
        return [f"Why: not traced to a strategy. Highest stated reason: {top} {quoted}", *entries]
    who = f"confirmed by {', '.join(tasking['confirmed_by'])}" if tasking["gate"] == "none" else "not confirmed"
    return [f"Why: none recorded. This task stands alone, {who}."]


def build(tasking):
    """Role, Task, Why, Avoid, measures, Material, Not available."""
    role, task = tasking["role"], tasking["task"]
    out = []
    if tasking["gate"] != "none":
        out.append(f"NOT CONFIRMED: this task is {tasking['status']}. Do not act on it.")
    hint = f" (skill hint: {role['skill']})" if role["skill"] else ""
    label = f" [{task['label']}]" if task["label"] else ""
    out += [f"Role: {role['id']} {role['title']}{hint}", f"Task: {task['id']}{label} {task['statement']}"]
    if task["conditions"]:
        out.append(f"  Conditions: {task['conditions']}")
    out += _why(tasking)
    out.append("Avoid:")
    avoid = []
    for e in tasking["undesired"]:
        avoid.append(f"- {e['id']} [{held(e)}]: {e['statement']}")
        avoid += [f"  {_measure('moe', m)[2:]}" for m in e["measures"]]
    out += avoid or ["- nothing recorded"]
    heed = to_heed(tasking)
    if heed:
        out.append("Conflicts (statements quoted from the chain):")
        out += [line for conflict in heed for line in conflict_lines(conflict)]
    out.append("You will be measured by:")
    out += [_measure(kind, m) for kind in ("mop", "moe") for m in tasking["measures"][kind]]
    out.append("Material:")
    out += [line for match in tasking["matches"] for line in _material(match)] or ["- none"]
    out.append("Not available:")
    missing = tasking["gaps"]
    for gap in missing:
        what = " ".join(word for word in (gap["library"], gap["wanted"]) if word)
        out.append(f"- {what + ' ' if what else ''}({gap['type']}): {gap['why']}")
    out.append(REFUSE if missing else "- nothing recorded for this task")
    return "\n".join(out) + "\n"
