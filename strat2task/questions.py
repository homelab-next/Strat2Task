"""The one queue of questions a person can answer, computed from the folder. Reading it writes nothing.

Everything here is plain data (it goes through json as it is), so that a screen, a terminal or an agent can show it. An
agent may read it; this module imports none of what records an answer.
"""

from pathlib import Path

from . import conflicts, documents, links, sources, status, targets
from .chain import Chain
from .checks import SUGGESTED, strings, tables
from .model import CAPS, QUESTION_KINDS, RANK, Records, Refused, by_model, sha256, sort_key

EVERY = ["accept", "edit", "skip"]
GROUP_CAP = CAPS["questions_per_group"]


def record_key(chain, kind, rid):
    """The stable key of a parent or confirm question: it changes when the record's own words do."""
    return sha256([kind, [rid], [chain.sha256(rid)]])[:16]


def _skipped(chain, answers, key, level):
    return any(a.get("key") == key and a.get("answer") == "skip" and targets.allowed(chain, a.get("by"), level)
               for a in answers)


def _words(chain, records, rid):
    """One record as a question shows it, with the label of what a model wrote."""
    record = chain.record(rid)
    label = status.label(chain, records, records.get("answers", []), rid)
    told = "".join(f" [{note}]" for note in [label, *documents.notes(chain, rid)] if note)
    return f"{rid} {chain.kind(rid)}{told}: {record['statement']}"


def _lines_of(chain, rid):
    span = sources.reader(chain.folder, chain.manifest)
    out = []
    for locator in strings(chain.record(rid).get("at")):
        try:
            out.append({"locator": locator, "text": span(locator)})
        except Refused:
            continue
    return out


def where(folder, rid):
    """The chain file and line that hold a record, for a person to edit."""
    for path in sorted(sources.subfolder(folder, "chain").glob("*.toml")):
        try:
            text = sources.read_regular(path, 1_000_000).decode("utf-8")
        except (Refused, UnicodeDecodeError):
            continue
        for number, line in enumerate(text.splitlines(), 1):
            parts = line.partition("#")[0].split("=")
            if len(parts) == 2 and parts[0].strip() == "id" and parts[1].strip().strip("\"'") == rid:
                return f"chain/{path.name}:L{number}"
    return f"chain/{SUGGESTED}"


def _question(kind, key, subjects, group, text, context, options, suggested=None, why=None, records=None):
    return {"key": key, "kind": kind, "subjects": subjects, "records": records or subjects[:1], "group": group,
            "text": text, "context": context, "suggested": suggested, "why": why, "options": list(options)}


def _group(chain, standing, rid):
    return standing[rid][0] if standing[rid] else rid


def target_lines(chain, rid):
    """The targets that confirming rid confirms too."""
    return [f"target {measure}: {value} ({by})" for measure, value, by in chain.covered_targets(rid)]


def _record_questions(chain, records, standing, rid):
    answers = records.get("answers", [])
    state = status.of(chain, records, rid)
    if state not in ("proposed", "stale"):
        return
    record, level = chain.record(rid), chain.kind(rid)
    above = [_words(chain, records, p) for p in chain.parents(rid)]
    below = [_words(chain, records, c) for c in chain.children(rid)]
    if record.get("basis") == "inferred":
        key = record_key(chain, "parent", rid)
        if not _skipped(chain, answers, key, level):
            hung = f"from {', '.join(chain.children(rid))}" if chain.children(rid) else \
                f"under {', '.join(chain.parents(rid))}"
            origin = f"inferred by {record['author']} {hung}"
            yield _question("parent", key, [rid], rid, f"Is this yours? {_words(chain, records, rid)}",
                            [origin, *target_lines(chain, rid), *below, *above], EVERY, record["statement"], origin)
        return
    key = record_key(chain, "confirm", rid)
    if not _skipped(chain, answers, key, level):
        yield _question("confirm", key, [rid], _group(chain, standing, rid),
                        f"Confirm {_words(chain, records, rid)}",
                        [status.reason(chain, records, rid), *target_lines(chain, rid),
                         f"to edit it: {where(chain.folder, rid)}", *above],
                        ("accept", "skip"), record["statement"])


def _link_questions(chain, records):
    for child, parent, author in links.declared(chain):
        state = links.state(chain, records, child, parent)
        if state not in ("suggested", "proposed", "stale") or "invalid" in (
                status.of(chain, records, child), status.of(chain, records, parent)):
            continue
        if state != "suggested" and not (status.holds(chain, records, child) and status.holds(chain, records, parent)):
            continue                        # the records are asked about first
        told = f"suggested by {author}" if state == "suggested" else state
        yield _question("link", links.key(chain, child, parent), [child, parent], parent,
                        f"Does {child} serve {parent}? [{told}]",
                        [_words(chain, records, child), _words(chain, records, parent)], ("accept", "skip"),
                        records=[child, parent])


def _target_questions(chain, records):
    for rid in chain.ids():
        if status.of(chain, records, rid) == "invalid":
            continue
        for measure in tables(chain.record(rid), "measure"):
            found = targets.state(chain, records.get("answers", []), rid, measure["id"])
            if found["state"] != "suggested":
                continue
            model = found["suggested_by"]
            yield _question("target", targets.key(rid, measure["id"], found["value"], model), [rid, measure["id"]],
                            rid, f"Target for {rid} {measure['id']}: {found['value']} [suggested by {model}]?",
                            [_words(chain, records, rid), f"measure: {measure['question']} ({measure['indicator']})",
                             f"why ({model}): {found['why'] or 'not said'}"], EVERY, found["value"], found["why"])


def _conflict_questions(chain, records):
    answers = records.get("answers", [])
    for found in conflicts.found(chain, answers):
        key = conflicts.key(chain, found)
        level = conflicts.level(chain, found["between"])
        if found["prevails"]["id"] is not None or _skipped(chain, answers, key, level):
            continue
        computed, author = found["computed"], found["author"]
        told = f" [suggested by {author}]" if by_model(author) else ""
        says = f"by {computed['ground']}, {computed['id']} would prevail" if computed["id"] else \
            "the documents do not say which prevails"
        yield _question("conflict", key, [found["id"]], found["id"],
                        f"{found['id']}{told}: {' and '.join(found['between'])} disagree: {found['about']}",
                        [*(_words(chain, records, rid) for rid in found["between"]), says,
                         f"to name one: {', '.join(found['between'])} or {conflicts.BOTH}"],
                        EVERY if computed["id"] else ("edit", "skip"), computed["id"], found["about"],
                        records=list(found["between"]))


def open(chain, records, answers):
    """Every question open now, in the order they are asked: by kind, then top down, then by ID."""
    if chain.problems:
        raise Refused("the chain fails its checks, so nothing is asked about it: " + "; ".join(chain.problems[:5]))
    records = Records({**records, "answers": answers})
    standing = links.standing(chain, records)
    found = [q for rid in chain.ids() for q in _record_questions(chain, records, standing, rid)]
    found += _link_questions(chain, records)
    found += _target_questions(chain, records)
    found += _conflict_questions(chain, records)

    def order(question):
        first = question["records"][0]
        rank = max(RANK[chain.kind(rid)] for rid in question["records"])
        return (QUESTION_KINDS.index(question["kind"]), -rank, sort_key(question["group"]), sort_key(first),
                question["subjects"][1:])

    return sorted(found, key=order)


def narrowed(chain, found, kinds=None, under=None, limit=None):
    if kinds:
        unknown = sorted(set(kinds) - set(QUESTION_KINDS))
        if unknown:
            raise Refused(f"kind: not one of {', '.join(QUESTION_KINDS)}")
        found = [q for q in found if q["kind"] in kinds]
    if under is not None:
        chain.record(under)
        down = {under, *links.reached(links.inverse({c: chain.parents(c) for c in chain.ids()}), under)}
        found = [q for q in found if down & set(q["records"])]
    return found if limit is None else found[:max(limit, 0)]


def grouped(found):
    """[{"kind", "group", "shown": at most 20 keys, "more": how many beyond}] in the order of the queue."""
    out = {}
    for question in found:
        out.setdefault((question["kind"], question["group"]), []).append(question["key"])
    cap = CAPS["questions_per_group"]
    return [{"kind": kind, "group": group, "shown": keys[:cap], "more": max(len(keys) - cap, 0)}
            for (kind, group), keys in out.items()]


def queue(folder, kinds=None, under=None, limit=None):
    """{"answered", "left", "questions", "groups"} of a strategy folder; left counts before limit."""
    chain = Chain(folder)
    records = status.records(Path(folder))
    found = narrowed(chain, open(chain, records, records["answers"]), kinds, under)
    shown = found if limit is None else found[:max(limit, 0)]
    return {"answered": len(records["answers"]), "left": len(found), "questions": shown, "groups": grouped(shown)}


def details(folder, key):
    """The trace and the source lines of an open question."""
    chain = Chain(folder)
    records = status.records(Path(folder))
    question = next((q for q in open(chain, records, records["answers"]) if q["key"] == key), None)
    if question is None:
        raise Refused("that question is not open now")
    ids = []
    for rid in question["records"]:
        ids += [one for one in [rid, *chain.ancestors(rid)] if one not in ids]
    trace = [{"id": rid, "kind": chain.kind(rid), "statement": chain.record(rid)["statement"],
              "status": status.of(chain, records, rid), "label": status.label(chain, records, records["answers"], rid)}
             for rid in ids]
    return {"question": question, "trace": trace, "lines": [line for rid in ids for line in _lines_of(chain, rid)]}
