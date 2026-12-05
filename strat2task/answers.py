"""A person's answers to the questions. This module is the only writer of records/answers.toml.

It is what a host application calls (a terminal, a web page): each function takes plain values, among them who the
person is, and returns plain data that goes through json as it is. WHO THE PERSON IS must come from the host, which
has signed them in; here the name is only checked against roles.toml and that person's roles. There is no sign-in and
no terminal here: a host that lets an agent choose `by` has let it answer. Nothing an agent reaches imports this.
"""

import re
from pathlib import Path

from . import confirm, conflicts, links, questions, sources, status, suggest, tomlout
from .chain import Chain
from .checks import chain_problems, show, text_problems
from .model import ANSWERS, CAPS, Refused, by_model

KEYS = (*status.ANSWER_KEYS, *status.ANSWER_MARKS)
ACCEPT_ALL = ("link", "confirm", "target")          # a parent and a conflict are asked one at a time
SHEET_WORDS = {"a": "accept", "s": "skip"}
_FILES = ("confirm", "links", "answers")
_KEY = re.compile(r"[0-9a-f]{16}")                       # what questions.py gives a question


def read(folder):
    return status.answers(folder)


def _open(folder):
    chain = Chain(folder)
    records = status.records(folder)
    return chain, {q["key"]: q for q in questions.open(chain, records, records["answers"])}


def _may(chain, question, by):
    """Refused unless by is a person who may confirm the level of what is asked about."""
    if by_model(by):
        raise Refused(f"by: {show(by)}: a model answers nothing; only a person does")
    level = conflicts.level(chain, question["records"]) if question["kind"] == "conflict" \
        else chain.kind(question["subjects"][0])
    confirm.may_confirm(chain.roles, by, level)


def value_of(question, answer, value):
    """What is kept as the answer's value; Refused when the answer does not fit the question."""
    if answer not in ANSWERS or answer not in question["options"]:
        raise Refused(f"answer: {show(answer)} is not one of {', '.join(question['options'])}")
    if answer == "accept":
        return question["suggested"] if question["kind"] in ("target", "conflict") else ""
    if answer == "skip":
        return ""
    if not isinstance(value, str) or not value.strip():
        raise Refused("value: an edit needs the new words or number")
    if question["kind"] == "conflict":
        if value not in (*question["records"], conflicts.BOTH):
            raise Refused(f"value: name {', '.join(question['records'])} or {conflicts.BOTH}")
        return value
    found = text_problems("target" if question["kind"] == "target" else "statement", value)
    if found:
        raise Refused(f"value: {'; '.join(found)}")
    return value


def _held(folder):
    """(confirmations, links) as the files have them."""
    return confirm.entries(folder), links.read(folder)


def _names(confirmations, linked):
    # a confirmation carried to a newer scheme goes by the name it had, so that undo still finds it
    return ([f"confirm:{e['id']}:{e.get('carried_from', e['sha256'])}" for e in confirmations],
            [f"link:{e['child']}:{e['parent']}:{e['child_sha256']}:{e['parent_sha256']}" for e in linked])


def _retype(folder, rid, change):
    """Rewrite one record of chain/suggested.toml; Refused when the chain would gain a problem."""
    data = suggest.current(folder)
    chain = Chain(folder)
    before = set(chain_problems(chain.data, chain.roles))
    for kind in suggest.RECORDS:
        for number, record in enumerate(data.get(kind, [])):
            if record.get("id") != rid:
                continue
            new = change(dict(record))
            candidate = {**chain.data, kind: [new if r.get("id") == rid else r for r in chain.data[kind]]}
            broken = set(chain_problems(candidate, chain.roles)) - before
            if broken:
                raise Refused("; ".join(sorted(broken)[:5]))
            data[kind][number] = new
            suggest.write(folder, data)
            return
    raise Refused(f"{rid} is not a record of chain/suggested.toml")


def _own(record, statement, by):
    return {**{k: v for k, v in record.items() if k != "author"}, "statement": statement, "basis": "asserted",
            "by": f"person:{by}", "was": record["statement"], "was_author": record["author"]}


def _inferred(record):
    return {**{k: v for k, v in record.items() if k not in ("by", "was", "was_author")}, "statement": record["was"],
            "basis": "inferred", "author": record["was_author"]}


def _perform(folder, question, answer, value, by, date):
    """Do what the answer asks of the other records; what was newly written, for undo."""
    kind, subjects = question["kind"], question["subjects"]
    new_files = [f"new:{name}" for name in _FILES
                 if not (sources.subfolder(folder, "records") / f"{name}.toml").exists()]
    before = _names(*_held(folder))
    added = []
    if kind == "link" and answer == "accept":
        links.add(folder, [(subjects[0], subjects[1])], by, date)
    elif kind in ("confirm", "parent") and answer == "accept":
        confirm.add(folder, [subjects[0]], by, date)
    elif kind == "parent" and answer == "edit":
        rid = subjects[0]
        _retype(folder, rid, lambda record: _own(record, value, by))
        try:
            confirm.add(folder, [rid], by, date)
        except Refused:
            _retype(folder, rid, _inferred)
            raise
        added.append(f"retyped:{rid}")
    after = _names(*_held(folder))
    for old, new in zip(before, after):
        added += [name for name in new if name not in old]
    return added + new_files


_ADDED = 2000                 # more than the names of what one answer writes can take


def _room(entries):
    """Refused when records/answers.toml could not take these entries."""
    if len(tomlout.dumps({"answer": entries}).encode("utf-8")) + _ADDED > sources.MAX_RECORDS:
        raise Refused(f"records/answers.toml would be over {sources.MAX_RECORDS} bytes, so nothing is done")


def record(folder, question, answer, value, by, date):
    """Record one answer and carry it out; the entry written. The question is looked up again by its key: nothing else
    of what the caller passes is believed."""
    folder = Path(folder)
    confirm.check_date(date)
    chain, found = _open(folder)
    current = found.get(question.get("key")) if isinstance(question, dict) else None
    if current is None:
        raise Refused("that question is not open now")
    _may(chain, current, by)
    value = value_of(current, answer, value)
    old = read(folder)
    entry = {"key": current["key"], "kind": current["kind"], "answer": answer, "value": value, "by": by, "date": date,
             "subjects": list(current["subjects"]), "added": []}
    _room(old + [entry])                              # before anything is done that undo would need this entry for
    entry["added"] = _perform(folder, current, answer, value, by, date)
    sources.write_records(folder, "answers", old + [entry], table="answer")
    return entry


def answer(folder, key, answer, value, by, date):
    """record() by key: {the entry, "answered", "left"}."""
    entry = record(folder, {"key": key}, answer, value, by, date)
    after = questions.queue(folder)
    return {**entry, "answered": after["answered"], "left": after["left"]}


def person(folder, by):
    """Refused unless by is a person of the folder's roles.toml."""
    if by_model(by):
        raise Refused(f"by: {show(by)}: a model answers nothing; only a person does")
    confirm.person(Chain(folder).roles, by)


def plan_batch(folder, keys, by):
    """The questions an accept-all would answer; Refused when they may not be answered at once by this person."""
    chain, found = _open(Path(folder))
    if not keys or len(set(keys)) != len(keys) or any(key not in found for key in keys):
        raise Refused("accept all: name open questions, each once")
    chosen = [found[key] for key in keys]
    if any(q["kind"] not in ACCEPT_ALL for q in chosen):
        raise Refused(f"accept all is for {', '.join(ACCEPT_ALL)}; a parent and a conflict are answered one at a time")
    if len({(q["kind"], q["group"]) for q in chosen}) != 1 or len(chosen) > CAPS["questions_per_group"]:
        raise Refused(f"accept all: the questions of one group, at most {CAPS['questions_per_group']}")
    for question in chosen:
        _may(chain, question, by)
    return chosen


def batch(folder, keys, by, date):
    """Accept every question of one group at once (links, confirmations and targets only); the entries written. All of
    them are checked before the first is recorded."""
    confirm.check_date(date)
    plan_batch(folder, keys, by)
    return [record(Path(folder), {"key": key}, "accept", "", by, date) for key in keys]


def _remove(entries, wanted, identify, entry):
    return [e for e in entries
            if not (identify(e) in wanted and e["by"] == entry["by"] and e["date"] == entry["date"]
                    and "migrated" not in e)]


def undo(folder, by):
    """Remove that person's latest answer and what it wrote; a sentence saying what."""
    folder = Path(folder)
    chain = Chain(folder)
    confirm.person(chain.roles, by)
    old = read(folder)
    mine = [number for number, entry in enumerate(old) if entry["by"] == by]
    if not mine:
        raise Refused(f"{by} has no answer to undo")
    entry = old.pop(mine[-1])
    added = set(entry.get("added", []))
    retyped = [name.partition(":")[2] for name in sorted(added) if name.startswith("retyped:")]
    typed = {r.get("id") for kind in suggest.RECORDS for r in suggest.current(folder).get(kind, [])
             if "was" in r and "was_author" in r}
    for rid in retyped:                                     # all looked at before anything is changed
        if rid not in typed:
            raise Refused(f"records/answers.toml says {show(rid)} was retyped, and chain/suggested.toml holds no "
                          "earlier wording of it; nothing is undone")
    confirmations, linked = _held(folder)
    kept = _remove(confirmations, added, lambda e: _names([e], [])[0][0], entry)
    kept_links = _remove(linked, added, lambda e: _names([], [e])[1][0], entry)
    for rid in retyped:
        _retype(folder, rid, _inferred)
    for name, entries, was, table in (("confirm", kept, confirmations, None), ("links", kept_links, linked, "link"),
                                      ("answers", old, None, "answer")):
        if entries == was:
            continue
        if not entries and f"new:{name}" in added:
            (sources.subfolder(folder, "records") / f"{name}.toml").unlink(missing_ok=True)
        else:
            sources.write_records(folder, name, entries, table=table)
    return f"undone: {entry['answer']} on {entry['kind']} {' '.join(entry['subjects'])}"


def _filled(entries):
    """([(key, answer, value)] of the entries of a sheet that hold an answer, [refusals]). A key that is not shaped as
    a question's is not repeated anywhere: a sheet may have been prepared by an agent."""
    out, wrong = [], []
    for number, entry in enumerate(entries if isinstance(entries, list) else [], 1):
        given = entry.get("answer") if isinstance(entry, dict) else None
        if not isinstance(given, str) or not given.strip() or not isinstance(entry.get("key"), str):
            continue
        if not _KEY.fullmatch(entry["key"]):
            wrong.append({"key": f"entry {number}", "why": "its key is not a question's key"})
            continue
        what = SHEET_WORDS.get(given.strip(), "edit")
        out.append((entry["key"], what, given.strip() if what == "edit" else ""))
    return out, wrong


def review_sheet(folder, entries, by):
    """What applying a filled sheet would do, writing nothing: {"by", "items", "counts", "not_open", "refused"}."""
    chain, found = _open(Path(folder))
    confirm.person(chain.roles, by)
    filled, wrong = _filled(entries)
    out = {"by": by, "items": [], "counts": dict.fromkeys(ANSWERS, 0), "not_open": [], "refused": wrong}
    seen = set()
    for key, what, value in filled:
        if key not in found:
            out["not_open"].append(key)
            continue
        if key in seen:
            continue
        try:
            _may(chain, found[key], by)
            value_of(found[key], what, value)
        except Refused as error:
            out["refused"].append({"key": key, "why": str(error)})
            continue
        seen.add(key)
        out["items"].append({"key": key, "answer": what, "value": value, "question": found[key]["text"]})
        out["counts"][what] += 1
    return out


def apply_sheet(folder, entries, by, date):
    """Record what review_sheet finds applicable, in the sheet's order: {"applied", "not_open", "refused"}."""
    confirm.check_date(date)
    found = review_sheet(folder, entries, by)
    out = {"applied": [], "not_open": list(found["not_open"]), "refused": list(found["refused"])}
    for item in found["items"]:
        try:
            out["applied"].append(record(folder, {"key": item["key"]}, item["answer"], item["value"], by, date))
        except Refused as error:
            out["refused"].append({"key": item["key"], "why": str(error)})
    return out
