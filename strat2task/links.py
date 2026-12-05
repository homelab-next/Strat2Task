"""A link child -> parent, and who confirmed that this wording serves that wording.

A link is declared in the child (supports, creates). It is confirmed by the pair of both records' own hashes, so a
change at either end makes the link stale and leaves the records' own confirmations as they are.
"""

from pathlib import Path

from . import confirm
from .model import Refused, sort_key
from .sources import read_records, write_records

KEYS = ("child", "parent", "child_sha256", "parent_sha256", "by", "date")
MARKS = {"migrated": bool}
FILE = "links"                              # records/links.toml, of [[link]] tables


def declared(chain):
    """[(child, parent, who declared it)] in a fixed order."""
    out = []
    for child in chain.ids():
        record = chain.record(child)
        author = str(record.get("author") or record.get("by") or "")
        out += [(child, parent, author) for parent in chain.parents(child)]
    return out


def read(folder):
    return read_records(folder, FILE, KEYS, MARKS, table="link")


def identity(entry):
    return tuple(entry[key] for key in ("child", "parent", "child_sha256", "parent_sha256", "by"))


def add(folder, pairs, by, date):
    """A person confirms each (child, parent); what was newly written. One refusal writes nothing."""
    folder = Path(folder)
    confirm.check_date(date)
    old = read(folder)
    known = {identity(e) for e in old}
    added, names = [], []
    for child, parent in sorted(set(pairs), key=lambda p: (sort_key(p[0]), sort_key(p[1]))):
        chain, _ = confirm.loaded(folder, child)
        confirm.person(chain.roles, by)
        if parent not in chain.parents(child):
            raise Refused(f"{child}: no link to {parent!r} is declared")
        entry = {"child": child, "parent": parent, "child_sha256": chain.sha256(child),
                 "parent_sha256": chain.sha256(parent), "by": by, "date": date}
        if identity(entry) not in known:
            added.append(entry)
            names.append(f"{child} -> {parent}")
    if added:
        write_records(folder, FILE, old + added, table="link")
    return names


def state(chain, records, child, parent):
    """confirmed (an entry by a person who may confirm the child's level names both current hashes), stale (entries
    for other versions) or proposed."""
    found = []
    for entry in records.get("link", []):
        if (entry["child"], entry["parent"]) == (child, parent):
            try:
                confirm.may_confirm(chain.roles, entry["by"], chain.kind(child))
            except Refused:
                continue
            found.append(entry)
    if any((e["child_sha256"], e["parent_sha256"]) == (chain.sha256(child), chain.sha256(parent)) for e in found):
        return "confirmed"
    return "stale" if found else "proposed"
