"""Who stands behind which version of a record. Only a person's command writes here, by the record's hash.

records/<name>.toml holds one list of tables; the other records of a person (reviews, accepted gaps, notes) are read
and written by the same two functions.
"""

import datetime
import re
from pathlib import Path

from .chain import Chain
from .checks import show
from .model import Refused, sort_key
from .sources import MAX_VALUE, read_records, write_records

CONFIRM_KEYS = ("id", "sha256", "by", "date")
REVIEW_KEYS = ("id", "sha256", "by", "date", "verdict", "notes")
VERDICTS = ("pass", "fail")
SCHEME = 3                                  # what a confirmation's hash covers: the record's own hash, targets included
CONFIRM_MARKS = {"scheme": int, "migrated": bool, "carried_from": str}
REVIEW_MARKS = {"scheme": int, "migrated": bool}
_MODEL = re.compile(r"model:[A-Za-z0-9][A-Za-z0-9._/-]{0,99}")


def check_date(value):
    """YYYY-MM-DD and a real day, as the person gives it; there is no clock here."""
    if isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        try:
            datetime.date.fromisoformat(value)
            return value
        except ValueError:
            pass
    raise Refused(f"date: {show(value)} is not a real YYYY-MM-DD date")


def person(roles, by):
    """The roles a listed person holds. A model is never a person."""
    if str(by).startswith("model:"):
        raise Refused(f"by: {show(by)}: a model confirms, accepts and notes nothing; only a person does")
    if by not in roles["people"]:
        raise Refused(f"by: {show(by)} is not a person of roles.toml")
    return roles["people"][by]["roles"]


def may_confirm(roles, by, kind):
    held = person(roles, by)
    if not set(held) & set(roles["may_confirm"].get(kind, ())):
        allowed = ", ".join(roles["may_confirm"].get(kind, ())) or "nobody"
        raise Refused(f"by: {by} may not confirm a {kind}; it takes one of the roles: {allowed}")


def loaded(folder, rid):
    """The chain and rid's kind; refused when rid or anything above it fails a check."""
    chain = Chain(folder)
    return chain, served(chain, rid)


def served(chain, rid):
    """rid's kind; refused when rid or anything above it fails a check."""
    kind = chain.kind(rid)
    problems = chain.problems_of(rid)
    if problems:
        raise Refused(f"{rid} or something above it fails a check: " + "; ".join(problems[:5]))
    return kind


def entries(folder):
    """records/confirm.toml as written."""
    return read_records(folder, "confirm", CONFIRM_KEYS, CONFIRM_MARKS)


def reviews(folder):
    return read_records(folder, "review", REVIEW_KEYS, REVIEW_MARKS)


def add(folder, ids, by, date, subtree=False):
    """Confirm the current version of each record; the IDs newly written. One refusal writes nothing. With subtree,
    each link a person declared between two of these records is confirmed too."""
    folder = Path(folder)
    check_date(date)
    old = entries(folder)
    known = {(e["id"], e["sha256"], e["by"]) for e in old}
    added, confirmed = [], set()
    chain = Chain(folder) if ids else None
    for rid in sorted(set(ids), key=sort_key):
        kind = served(chain, rid)
        may_confirm(chain.roles, by, kind)
        confirmed.add(rid)
        if (rid, chain.sha256(rid), by) not in known:
            added.append({"id": rid, "sha256": chain.sha256(rid), "by": by, "date": date, "scheme": SCHEME})
    if added:
        write_records(folder, "confirm", old + added)
    if subtree and chain is not None:
        from . import links, status         # both ask this module who may confirm
        records = status.records(folder)
        pairs = [(child, parent) for child, parent, author in links.declared(chain)
                 if child in confirmed and parent in confirmed and not author.startswith("model:")
                 and links.state(chain, records, child, parent) != "declined"]
        links.add(folder, pairs, by, date)
    return [e["id"] for e in added]


def read(folder):
    """Every confirmation of records/confirm.toml, without the marks of how it was written."""
    return [{key: e[key] for key in CONFIRM_KEYS} for e in entries(folder)]


def check_line(key, value, cap=MAX_VALUE):
    if not isinstance(value, str) or not value.strip() or len(value) > cap or not value.isprintable():
        raise Refused(f"{key}: one line of 1 to {cap} characters")
    return value


def review(folder, rid, by, date, verdict, notes):
    """Record a reviewer's verdict on the current version. Whether it counts is status's to decide."""
    check_date(date)
    check_line("notes", notes)
    if verdict not in VERDICTS:
        raise Refused(f"verdict: {show(verdict)} is not {' or '.join(VERDICTS)}")
    chain, _ = loaded(folder, rid)
    if not _MODEL.fullmatch(str(by)) and by not in chain.roles["people"]:
        raise Refused(f"by: {show(by)} is neither a person of roles.toml nor model:<name>")
    old = reviews(folder)
    entry = {"id": rid, "sha256": chain.sha256(rid), "by": by, "date": date, "verdict": verdict, "notes": notes}
    marked = {**entry, "scheme": SCHEME}
    mine = [{k: e[k] for k in REVIEW_KEYS} for e in old if (e["id"], e["by"]) == (rid, by)]
    if not mine or mine[-1] != entry:
        write_records(folder, "review", old + [marked])
