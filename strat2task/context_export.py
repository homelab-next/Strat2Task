"""s2t context export: the `objectives` part of a pack, derived from what the chain has confirmed.

One item for each confirmed objective and task, so that the family's other libraries can order their work by what the
organisation has decided without reading a strategy folder. Nothing a person has not confirmed is exported, nor a
record a model worded itself (basis inferred); what is left out is counted, not hidden. The items are code's
(origin derived, by s2t:chain), so a reader holds them as proposed and they choose an order only when a person accepts
them. No host, address, e-mail or person is written: a statement that holds the shape of one is left out. No clock is
read: the date is given.
"""

import re
from datetime import date as _date
from pathlib import Path

from . import context, status, tomlout
from .chain import Chain
from .export_case import _in_a_repository
from .model import Refused
from .sources import write_text

PACKAGE = Path(__file__).resolve().parent
KINDS = ("objective", "task")
INPUTS = ("sources", "chain", "records", "catalogues")
# what a statement may not hold: an address, an e-mail, a host name, a person
SHAPES = (re.compile(r"(?<![\d.])\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}(?!\d)"),
          re.compile(r"[0-9A-Fa-f]{0,4}(?::[0-9A-Fa-f]{0,4}){3,}"),
          re.compile(r"\S+@\S+\.\S+"),
          re.compile(r"\b[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b"),
          re.compile(r"\bperson:"))


def _tags(chain, records, rid, key):
    """The tags of the record and of the confirmed effects it is next to: the effect a task creates, or one that
    supports an objective."""
    near = [rid]
    if chain.kind(rid) == "task":
        near += chain.parents(rid)
    else:
        near += [c for c in chain.children(rid) if chain.kind(c) == "effect"]
    found = []
    for one in near:
        if one != rid and (chain.kind(one) != "effect" or not status.holds(chain, records, one)):
            continue
        for tag in chain.record(one).get(key) or []:
            if isinstance(tag, str) and tag not in found:
                found.append(tag)
    return sorted(found)


def _why_not(chain, records, rid):
    """Why a record is not exported, or None."""
    if not status.holds(chain, records, rid):
        return status.of(chain, records, rid)
    record = chain.record(rid)
    if record.get("basis") == "inferred":
        return "inferred"
    statement = record.get("statement", "")
    said, changed = context.line_of(statement)
    if changed or len(statement) > context.TEXT_CAP:
        return "its statement is not one printable line of a bounded length"
    if any(shape.search(statement) for shape in SHAPES):
        return "its statement holds the shape of a host, an address, an e-mail or a person"
    return None


def build(folder, date):
    """(the text of a library-context/1 holding only [[objectives]], [(id, why not)])."""
    try:
        _date.fromisoformat(date)
    except (TypeError, ValueError):
        raise Refused("--date is a date like 2026-12-06") from None
    chain = Chain(folder)
    if chain.problems:
        raise Refused("the chain fails its checks: " + "; ".join(chain.problems[:5]))
    records = status.records(folder)
    kept, left = [], []
    for rid in chain.ids():
        if chain.kind(rid) not in KINDS:
            continue
        why = _why_not(chain, records, rid)
        (left if why else kept).append((rid, why))
    out = [f'schema = "{context.CONTEXT}"', f"as_of = {tomlout._string(date, 'as_of')}"]
    for number, (rid, _) in enumerate(sorted(kept, key=lambda row: (KINDS.index(chain.kind(row[0])), len(row[0]), row[0])), 1):
        # a priority is the place in this list: objectives, then tasks, each in the chain's order
        item = {"id": "s2t-" + rid.lower(), "origin": "derived", "by": "s2t:chain", "basis": "inferred"}
        lines = [f"{key} = {tomlout._string(value, key)}" for key, value in item.items()]
        said = {"library": "s2t", "id": rid, "item_sha256": chain.sha256(rid)}
        lines.append("from = { " + ", ".join(f"{k} = {tomlout._string(v, k)}" for k, v in said.items()) + " }")
        lines.append(f"statement = {tomlout._string(context.line_of(chain.record(rid)['statement'])[0], 'statement')}")
        lines.append(f"priority = {number}")
        for key in ("attack", "csf"):
            tags = _tags(chain, records, rid, key)
            if tags:
                lines.append(f"{key} = {tomlout._value(tags, key)}")
        lines.append(f"ref = {tomlout._string(rid, 'ref')}")
        out += ["", "[[objectives]]", *lines]
    return "\n".join(out) + "\n", left, len(kept)


def check_out(out, data):
    """The file to write, when it may be: not a link, not in a repository, not in the packaged example or among the
    folders the chain is read from."""
    out = Path(out)
    if out.is_symlink():
        raise Refused("--out is a link")
    where = out.resolve()
    if PACKAGE in where.parents or where == PACKAGE or PACKAGE.joinpath("data") in where.parents:
        raise Refused("the packaged example is only read: name a file elsewhere")
    if _in_a_repository(where.parent if where.parent.exists() else where):
        raise Refused("--out is inside a repository's working tree; a pack is private and lives outside every repository")
    base = Path(data).resolve()
    if any(where == base / name or base / name in where.parents for name in INPUTS):
        raise Refused("--out is a folder the chain is read from")
    if where.exists() and not where.is_file():
        raise Refused("--out is not a plain file")
    return out


def run(args, vocab):
    """The command: (data, notes, code)."""
    out = check_out(args.out, args.data) if args.out else None
    text, left, count = build(args.data, args.date)
    if out is not None:
        write_text(out, text)
    said = f"{count} exported, {len(left)} left out"
    notes = [said + (": " + ", ".join(f"{rid} ({why})" for rid, why in left) if left else "")]
    return {"text": text, "exported": count, "left_out": len(left), "left": [{"id": r, "why": w} for r, w in left],
            "written": out.name if out is not None else None}, notes, 0
