"""Who stands behind which version of a record. Only a person's command writes here, by the record's hash.

records/<name>.toml holds one list of tables; the other records of a person (reviews, accepted gaps, notes) are read
and written by the same two functions.
"""

import datetime
import re
import tomllib
from pathlib import Path

from . import sources, tomlout
from .chain import Chain
from .checks import show
from .model import Refused, sort_key

MAX_RECORDS = 2_000_000                     # bytes of one records file
MAX_VALUE = 500                             # characters of one value in one
CONFIRM_KEYS = ("id", "sha256", "by", "date")
REVIEW_KEYS = ("id", "sha256", "by", "date", "verdict", "notes")
VERDICTS = ("pass", "fail")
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


def read_records(folder, name, keys):
    """The entries of records/<name>.toml: tables of exactly these text keys."""
    path = sources.subfolder(folder, "records") / f"{name}.toml"
    if not path.exists() and not path.is_symlink():
        return []
    try:
        data = tomllib.loads(sources.read_regular(path, MAX_RECORDS).decode("utf-8"))
    except (ValueError, RecursionError):
        raise Refused(f"records/{name}.toml: not TOML") from None
    entries = data.get(name)
    if set(data) != {name} or not isinstance(entries, list) or not all(
            isinstance(e, dict) and set(e) == set(keys)
            and all(isinstance(v, str) and len(v) <= MAX_VALUE and v.isprintable() for v in e.values())
            for e in entries):
        raise Refused(f"records/{name}.toml: not a list of [[{name}]] tables with {', '.join(keys)}")
    return entries


def write_records(folder, name, entries):
    text = tomlout.dumps({name: entries})
    if len(text.encode("utf-8")) > MAX_RECORDS:
        raise Refused(f"records/{name}.toml would be over {MAX_RECORDS} bytes")
    sources.write_text(sources.subfolder(folder, "records", make=True) / f"{name}.toml", text)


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
    kind = chain.kind(rid)
    problems = chain.problems_of(rid)
    if problems:
        raise Refused(f"{rid} or something above it fails a check: " + "; ".join(problems[:5]))
    return chain, kind


def add(folder, ids, by, date):
    """Confirm the current version of each record; the IDs newly written. One refusal writes nothing."""
    folder = Path(folder)
    check_date(date)
    entries = read_records(folder, "confirm", CONFIRM_KEYS)
    known = {(e["id"], e["sha256"], e["by"]) for e in entries}
    added = []
    for rid in sorted(set(ids), key=sort_key):
        chain, kind = loaded(folder, rid)
        may_confirm(chain.roles, by, kind)
        if (rid, chain.sha256(rid), by) not in known:
            added.append({"id": rid, "sha256": chain.sha256(rid), "by": by, "date": date})
    if added:
        write_records(folder, "confirm", entries + added)
    return [e["id"] for e in added]


def read(folder):
    return read_records(folder, "confirm", CONFIRM_KEYS)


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
    entries = read_records(folder, "review", REVIEW_KEYS)
    entry = {"id": rid, "sha256": chain.sha256(rid), "by": by, "date": date, "verdict": verdict, "notes": notes}
    mine = [e for e in entries if (e["id"], e["by"]) == (rid, by)]
    if not mine or mine[-1] != entry:
        write_records(folder, "review", entries + [entry])
