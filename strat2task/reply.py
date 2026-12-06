"""What the reading commands say: the lines of the text form and, beside them, the data of a library-answer/1.

The command line and the MCP server both answer from here, so they say the same. Nothing here writes a file, and nothing
here can record a person's decision.

Every statement, title and library word in an answer was written by a person, a model or another library and is data:
it is one printable line, and what a model wrote carries its label beside it.
"""

import re

from . import (catalogue, contract, documents, gaps, links, match, outcome, prompt, questions, render, status, tasking)
from .chain import Chain
from .checks import label as checks_label, show, strings, tables
from .model import CHAIN_STATUS, Refused, UnknownId, UnknownSection, sort_key

NOT_SERVED = "(not served: it fails a check)"
_STOPWORDS = frozenset("a an and are as at be by for from has have in into is it its of on or that the their them this "
                       "to was were which who with".split())


class NoSuchPart(Refused):
    """A section there is, which the thing asked about does not have."""


class Reply:
    """lines: the text form. data, trust, notes, cut: of the answer. code: the exit code of the command. problems: when
    the thing asked about is there and fails its checks."""

    def __init__(self, command, lines, data, trust=None, notes=(), cut=False, code=0, problems=None):
        self.command, self.lines, self.data, self.trust = command, list(lines), data, trust
        self.notes, self.cut, self.code, self.problems = list(notes), cut, code, problems

    @property
    def text(self):
        return "".join(f"{line}\n" for line in self.lines)

    def document(self):
        """The library-answer/1. Everything in it comes from the strategy folder, so it is private."""
        if self.problems is not None:
            return contract.failure(self.command, "rejected", "the chain fails its checks", problems=self.problems,
                                    private=True)
        return contract.answer(self.command, self.data, trust=self.trust, notes=self.notes, cut=self.cut, private=True)


def refusal(command, error):
    """(the library-answer/1 of a Refused, its exit code)."""
    code, near = "rejected", ()
    if isinstance(error, UnknownId):
        code, near = "unknown-id", error.nearest
    elif isinstance(error, UnknownSection):
        code = "unknown-section"
    elif isinstance(error, NoSuchPart):
        code = "not-built"
    return contract.failure(command, code, str(error), nearest=near, private=True), contract.ERRORS[code]


def loaded(folder, rid=None):
    """The chain; with rid, refused when it or something above it fails a check."""
    chain = Chain(folder)
    if rid is not None:
        problems = chain.problems_of(rid)
        if problems:
            raise Refused(f"{rid} is not served, it or something above it fails a check: " + "; ".join(problems[:5]))
    return chain


def task_id(chain, given):
    rid = given.removeprefix("TK-")
    if chain.kind(rid) != "task":
        raise Refused(f"{rid} is not a task; only a task has a tasking")
    return rid


def snapshots(folder):
    """The snapshots, refused when any file is not loaded: a tasking says nothing about half of them."""
    found = catalogue.load(folder)
    if found.problems:
        raise Refused("; ".join(found.problems[:5]))
    return found


def built(folder, chain, catalogues, tasks):
    """The taskings of these tasks, each passed by the independent linter. The records are read once to build and once
    to look, however many tasks there are."""
    states, looked, out = tasking.records(folder), tasking.records(folder), []
    for task in tasks:
        one = tasking.build(chain, states, catalogues, task)
        wrong = tasking.problems(one, chain, catalogues, looked)
        if wrong:
            raise Refused(f"TK-{task} does not pass its linter: " + "; ".join(wrong[:5]))
        out.append(one)
    return out


def recorded(chain, folder):
    """The history of a measure: a task's from its own tasking, an effect's from every tasking beneath it."""
    found = outcome.read(folder)[0]

    def history(record, measure_id):
        beneath = [record, *chain.descendants(record)] if found else []
        return outcome.values(found, measure_id, {f"TK-{one}" for one in beneath if chain.kind(one) == "task"})

    return history


def get(folder, wanted, section="summary"):
    """One section of a chain record, or of a tasking (TK-<task id>)."""
    chain, catalogues = Chain(folder), snapshots(folder)
    if section not in render.SECTIONS:
        raise UnknownSection(f"unknown section {show(section)}; valid: {', '.join(render.SECTIONS)}")
    if wanted.startswith("TK-"):
        task = task_id(chain, wanted)
        loaded(folder, task)
        one = built(folder, chain, catalogues, [task])[0]
        text = render.text(one, section, recorded(chain, folder))
        state, title, rests = one["status"], one["task"]["statement"], one["rests_on"]
    else:
        chain = loaded(folder, wanted)
        if section not in render.RECORD_SECTIONS:
            raise NoSuchPart(f"a chain record has no section {section}; ask for the tasking, TK-<task id>")
        records = gaps.read(folder)
        found = gaps.build(chain, catalogues, match.resolve(chain, catalogues), records["accept"])
        states = status.records(folder)
        text = render.record_text(chain, states, found, wanted, section, recorded(chain, folder))
        state, title, rests = status.of(chain, states, wanted), chain.record(wanted)["statement"], []
    first, _, rest = text.partition("\n")
    data = {"id": wanted, "title": title, "section": section, "platform": None, "text": rest, "rests_on": rests}
    return Reply("get", text.rstrip("\n").split("\n"), data, contract.trust(state, None, first),
                 cut=text.endswith(render.CUT))


def basis_of(record):
    """How a record's statement is held up: its source lines, a person, or nobody yet."""
    basis = record.get("basis")
    if basis == "cited":
        return f"cited {', '.join(strings(record.get('at')))}"
    if basis == "asserted":
        return f"asserted by {str(record.get('by')).removeprefix('person:')}"
    return str(basis)


def suggested(chain, records, rid):
    """The targets of a record that a model had a hand in, each as every output words it."""
    out = []
    for measure in tables(chain.record(rid), "measure"):
        held = render.record_measure(chain, records, rid, measure)
        if held["target_state"] in ("suggested", "skipped") or held["suggested_by"]:
            out.append(f"{measure['id']}: {prompt.target_text({**held, 'why': None})}")
    return out


def listing(folder, level=None, role=None, wanted=None, limit=None, library=None, gap=None):
    """The records that match; limit: at most this many are shown. library: tasks with a match key for it. gap: True
    for those with a gap of their own, False for those with none."""
    chain = Chain(folder)
    records = status.records(folder)
    lacking = None if gap is None else {g["task"] for g in Matched(folder).gaps}
    lines, items = [], []
    for rid in chain.ids(level):
        record = chain.record(rid)
        if role and role not in (record.get("role"), record.get("owner_role")):
            continue
        found = status.of(chain, records, rid)
        if wanted and found != wanted:
            continue
        if library and library not in [m.get("library") for m in tables(record, "match")]:
            continue
        if gap is not None and (rid in lacking) is not gap:
            continue
        served = found != "invalid"
        title = record["statement"] if served else NOT_SERVED
        label = status.label(chain, records, records["answers"], rid) if served else None
        targets = suggested(chain, records, rid) if served else []
        words = title + (render.record_label(chain, records, rid) if served else "")
        words += "".join(f" | {one}" for one in targets)
        lines.append(f"{checks_label({'id': rid}, show(rid))}  {chain.kind(rid):9}  {found:9}  {words}")
        items.append({"id": show(rid).strip("'"), "kind": chain.kind(rid), "status": found, "title": title,
                      "label": label, "notes": documents.notes(chain, rid) if served else [], "targets": targets})
    total = len(items)
    shown = total if limit is None else min(limit, total)
    data = {"total": total, "items": items[:shown], "more": total - shown}
    return Reply("list", lines[:shown], data, cut=shown < total)


def _words(text):
    # a plural finds its singular
    return [w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w
            for w in re.findall(r"[a-z0-9.-]*[a-z0-9]", text.lower()) if w not in _STOPWORDS]


def find(folder, query, limit=10):
    """Records ranked by how many words of the query their statement and tags hold; no model."""
    chain = Chain(folder)
    records = status.records(folder)
    terms = list(dict.fromkeys(_words(query)))[:32]
    scored = []
    for rid in chain.ids():
        if chain.problems_of(rid):
            continue
        record = chain.record(rid)
        held = set(_words(" ".join([record["statement"], *strings(record.get("attack")), *strings(record.get("csf"))])))
        matched = [term for term in terms if term in held]
        if matched:
            scored.append((-len(matched), sort_key(rid), rid, matched))
    items, lines, found = [], [], []
    for _, _, rid, matched in sorted(scored)[:limit]:
        state = status.of(chain, records, rid)
        found.append(state)
        label = status.label(chain, records, records["answers"], rid)
        title = chain.record(rid)["statement"]
        items.append({"id": rid, "kind": chain.kind(rid), "status": state, "title": title, "label": label,
                      "matched": matched})
        told = f" ({label})" if label else ""
        lines.append(f"{rid}  {chain.kind(rid):9}  {state:9}  {title}{told} | matched: {', '.join(matched)}")
    more = len(scored) - len(items)
    head = (f"status: {weakest(found)} (chain, weakest shown) | records: {len(items)} of {len(scored)}, by keyword"
            if items else "status: none (no record has a word of the query)")
    return Reply("find", [head, *lines], {"total": len(scored), "items": items, "more": more}, cut=more > 0)


def trace(folder, rid):
    """A record and everything above it."""
    chain = loaded(folder, rid)
    records = status.records(folder)
    above = [rid, *chain.ancestors(rid)]
    lines, items = [], []
    for one in above:
        if chain.problems_of(one):
            lines.append(f"{checks_label({'id': one}, show(one))}  {chain.kind(one):9}  invalid    {NOT_SERVED}")
            items.append({"id": show(one).strip("'"), "kind": chain.kind(one), "status": "invalid",
                          "title": NOT_SERVED, "basis": None, "label": None, "link": None})
            continue
        record = chain.record(one)
        label = status.label(chain, records, records["answers"], one)
        basis = ", ".join(w for w in [basis_of(record), label, *documents.notes(chain, one)] if w)
        states = [links.state(chain, records, child, one) for child in above if one in chain.parents(child)]
        link = None if not states else ("confirmed" if "confirmed" in states else states[0])
        found = status.of(chain, records, one)
        end = "" if link in (None, "confirmed") else f"  [link {link}]"
        lines.append(f"{one}  {chain.kind(one):9}  {found:9}  {record['statement']}  ({basis}){end}")
        items.append({"id": one, "kind": chain.kind(one), "status": found, "title": record["statement"],
                      "basis": basis_of(record), "label": label, "link": link})
    first = items[0]
    line = f"status: {first['status']} (chain)"
    return Reply("trace", lines, {"id": rid, "items": items}, contract.trust(first["status"], None, line))


def weakest(found):
    return min(found, key=CHAIN_STATUS.index, default="proposed")


class Matched:
    """The chain, its snapshots, matches and gaps, read once; head: the first lines of every answer about them."""

    def __init__(self, folder, tasks=None):
        self.chain = Chain(folder)
        if self.chain.problems:
            error = Refused("the chain fails its checks and is not matched")
            error.lines = ["status: invalid (chain)", *self.chain.problems]
            raise error
        for one in tasks or []:
            task_id(self.chain, one)
        self.catalogues = catalogue.load(folder)
        self.matches = match.resolve(self.chain, self.catalogues)
        self.records = gaps.read(folder)
        self.states = status.records(folder)
        self.gaps = gaps.build(self.chain, self.catalogues, self.matches, self.records["accept"], self.states)
        self.status = weakest([status.of(self.chain, self.states, rid) for rid in tasks or self.chain.ids("task")])
        self.line = f"status: {self.status} (chain, weakest task) | gaps: {len(self.gaps)}"
        self.notes = [f"not loaded: {line}" for line in self.catalogues.problems]
        self.head = [self.line, *self.notes]
        self.code = 1 if self.catalogues.problems else 0
        self.trust = contract.trust(self.status, None, self.line)


def match_line(entry):
    """One resolved match, in its library's words."""
    if entry["library"] == "path":
        what, state = f"{','.join(entry['starts'])} -> {','.join(entry['goals'])}", f"route {entry['route']}"
    else:
        what, state = entry["id"] + (f" {entry['platform']}" if entry["platform"] else ""), entry["status"]
    return f"{entry['library']} {what}: {state} (snapshot {entry['taken']})"


def matches(folder, wanted=None):
    """What the snapshots hold for each task, or for one."""
    if wanted:
        chain = Chain(folder)
        if wanted in chain.ids() and chain.kind(wanted) != "task":
            raise Refused(f"{wanted} is not a task; only tasks are matched")
        task_id(chain, wanted)
    found = Matched(folder, [wanted] if wanted else None)
    lines, items = list(found.head), []
    for task in [wanted] if wanted else found.chain.ids("task"):
        for entry in found.matches[task]:
            sections = f" [{', '.join(entry['sections'])}]" if entry["sections"] else ""
            lines.append(f"{task}  {match_line(entry)}{sections}")
        mine = [g["id"] for g in found.gaps if g["task"] == task]
        if not found.matches[task]:
            lines.append(f"{task}  no match (gaps: {', '.join(mine) or 'none'})")
        elif mine:
            lines.append(f"{task}  gaps: {', '.join(mine)}")
        items.append({"task": task, "status": status.of(found.chain, found.states, task),
                      "matches": found.matches[task], "gaps": mine})
    return Reply("match", lines, {"items": items}, found.trust, found.notes, code=found.code)


def gap_line(gap):
    library = f" {gap['library']}" if gap["library"] else ""
    wanted = f" ({gap['wanted']})" if gap["wanted"] else ""
    above = f" — under {', '.join(gap['serves'])}" if gap["serves"] else ""
    return f"{gap['task']} {gap['type']}{library}{wanted}{above}"


def gap_list(folder, kind=None, limit=None):
    """What nothing does, worst first."""
    found = Matched(folder)
    states = found.states
    lines, items, unserved = list(found.head), [], []
    for rid in gaps.unserved(found.chain, found.gaps, states):
        label = render.record_label(found.chain, states, rid)
        lines.append(f"unserved: {rid} {found.chain.record(rid)['statement']}{label}")
        unserved.append({"id": rid, "title": found.chain.record(rid)["statement"],
                         "label": status.label(found.chain, states, states["answers"], rid)})
    ranked = [g for g in gaps.rank(found.gaps, found.chain, states) if not kind or g["type"] == kind]
    shown = len(ranked) if limit is None else min(limit, len(ranked))
    loose = False
    for gap in ranked[:shown]:
        untraced = gap["type"] not in gaps.MEASURE_GAPS + gaps.CHAIN_GAPS \
            and gaps.untraced(found.chain, states, gap["task"])
        if untraced and not loose:
            lines.append("not traced to a strategy:")
        elif loose and not untraced:
            lines.append("the rest:")
        loose = untraced
        taken = gap["accepted"]
        mark = f"  [accepted by {taken['by']}, review by {taken['review_by']}]" if taken else ""
        lines.append(f"{gap['id']} {gap_line(gap)}{mark}")
        lines.append(f"    {gap['why']}")
        notes = [e for e in found.records["note"] if gaps.key_of(e) == gaps.key_of(gap)]
        lines += [f"    note {e['by']} {e['date']}: {e['text']}" for e in notes]
        items.append({**gap, "traced": not untraced, "evidence": [dict(e) for e in notes]})
    if shown < len(ranked):
        lines.append(f"and {len(ranked) - shown} more gaps, not shown at limit {limit}")
    for name in ("accept", "note"):
        for entry in gaps.unused(found.gaps, found.records[name]):
            lines.append(f"unused {name} record: {show(entry['task'])} {show(entry['type'])} {show(entry['wanted'])}")
    data = {"total": len(ranked), "items": items, "more": len(ranked) - shown, "unserved": unserved}
    return Reply("gaps", lines, data, found.trust, found.notes, shown < len(ranked), found.code)


def check(folder):
    chain = Chain(folder)
    warnings = [*chain.warnings, *outcome.read(folder)[1]]
    lines = [*chain.problems, *(f"warning: {line}" for line in warnings), *([] if chain.problems else ["clean"])]
    return Reply("check", lines, {"problems": [], "warnings": warnings}, code=1 if chain.problems else 0,
                 problems=list(chain.problems) or None)


def asked(folder, kind=None, under=None, limit=None):
    """The open questions; data is the queue as questions.queue gives it."""
    found = questions.queue(folder, kind and [kind], under, limit)
    by_key = {q["key"]: q for q in found["questions"]}
    lines = [f"status: {found['left']} questions open, {found['answered']} answered | a person answers them: s2t ask"]
    for group in found["groups"]:
        more = f", {group['more']} more" if group["more"] else ""
        lines.append(f"{group['kind']} under {group['group']}: {len(group['shown'])} shown{more}")
        for key in group["shown"]:
            lines.append(f"  {key}  {by_key[key]['text']}")
            lines += [f"      {line}" for line in by_key[key]["context"]]
    return Reply("questions", lines, found, cut=len(found["questions"]) < found["left"])
