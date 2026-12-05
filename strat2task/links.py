"""A link child -> parent, and who confirmed that this wording serves that wording.

A link is declared in the child (supports, creates) or in a [[link]] table of any chain file; s2t link appends one to
chain/links.toml, which only code writes. It is confirmed by the pair of both records' wording hashes, so a
change of words at either end makes the link stale and leaves the records' own confirmations as they are; a target is
not what a link joins.
"""

import tomllib
from pathlib import Path

from . import checks, confirm, sources, targets, tomlout
from .chain import Chain
from .model import SCHEMAS, Refused, by_model, once, sha256, sort_key
from .sources import read_records, write_records

KEYS = ("child", "parent", "child_sha256", "parent_sha256", "by", "date")
MARKS = {"migrated": bool}
FILE = "links"                              # records/links.toml, of [[link]] tables


def declared(chain):
    """[(child, parent, who declared it)] in a fixed order; a pair declared twice is one link. An author of "" is the
    person whose file it is."""
    return [(child, parent, chain.link_authors[child, parent])
            for child in chain.ids() for parent in chain.parents(child)]


def key(chain, child, parent):
    """The stable key of the question about one link: it changes when either end's words do."""
    return sha256(["link", [child, parent], [chain.wording_sha256(child), chain.wording_sha256(parent)]])[:16]


def declare(folder, child, parent):
    """Append a person's [[link]] to chain/links.toml; False when the pair is already declared."""
    folder = Path(folder)
    chain = Chain(folder)
    if parent in chain.parents(child) and not by_model(chain.link_authors[child, parent]):
        return False
    child_kind, parent_kind = chain.kind(child), chain.kind(parent)
    if not checks.may_link(child_kind, parent_kind):
        raise Refused(f"{child} is a {child_kind} and {parent} a {parent_kind}; a link goes to a higher level")
    candidate = {**chain.data, "link": [*chain.data["link"], {"child": child, "parent": parent}]}
    new = set(checks.chain_problems(candidate, chain.roles)) - set(checks.chain_problems(chain.data, chain.roles))
    if new:
        raise Refused("; ".join(sorted(new)[:5]))
    path = sources.subfolder(folder, "chain", make=True) / "links.toml"
    found = []
    if path.exists() or path.is_symlink():
        try:
            data = tomllib.loads(sources.read_regular(path, checks.MAX_FILE).decode("utf-8"))
        except (ValueError, RecursionError):
            raise Refused("chain/links.toml: not TOML") from None
        found = data.get("link", [])
        if data.get("schema") != SCHEMAS["chain"] or set(data) - {"schema", "link"}:
            raise Refused("chain/links.toml holds something s2t link did not write; it is not rewritten")
    sources.write_text(path, tomlout.dumps({"schema": SCHEMAS["chain"],
                                            "link": [*found, {"child": child, "parent": parent}]}))
    return True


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
    added, names, chain = [], [], Chain(folder) if pairs else None
    for child, parent in sorted(set(pairs), key=lambda p: (sort_key(p[0]), sort_key(p[1]))):
        confirm.served(chain, child)
        confirm.person(chain.roles, by)
        if parent not in chain.parents(child):
            raise Refused(f"{child}: no link to {parent!r} is declared")
        entry = {"child": child, "parent": parent, "child_sha256": chain.wording_sha256(child),
                 "parent_sha256": chain.wording_sha256(parent), "by": by, "date": date}
        if identity(entry) not in known:
            added.append(entry)
            names.append(f"{child} -> {parent}")
    if added:
        write_records(folder, FILE, old + added, table="link")
    return names


def state(chain, records, child, parent):
    """confirmed (an entry by a person who may confirm the child's level names both current hashes), declined (a
    person answered skip), stale (entries for other versions), suggested (a model's, not answered) or proposed (a
    person's, not confirmed)."""
    return once(records, ("link", chain, child, parent), lambda: _state(chain, records, child, parent))


def _state(chain, records, child, parent):
    found = []
    for entry in records.get("link", []):
        if (entry["child"], entry["parent"]) == (child, parent):
            try:
                confirm.may_confirm(chain.roles, entry["by"], chain.kind(child))
            except Refused:
                continue
            found.append(entry)
    if any((e["child_sha256"], e["parent_sha256"]) == (chain.wording_sha256(child), chain.wording_sha256(parent))
           for e in found):
        return "confirmed"
    answers = records.get("answers", [])
    if answers:
        wanted = key(chain, child, parent)
        if any(a.get("key") == wanted and a.get("answer") == "skip"
               and targets.allowed(chain, a.get("by"), chain.kind(child)) for a in answers):
            return "declined"
    if found:
        return "stale"
    return "suggested" if by_model(chain.link_authors.get((child, parent), "")) else "proposed"


def standing(chain, records):
    """{child: its parents that count as declared}: a person's declaration, or a model's that a person confirmed."""
    def counts(child, parent):
        found = state(chain, records, child, parent)
        return found == "confirmed" or (found != "declined" and not by_model(chain.link_authors[child, parent]))

    return once(records, ("standing", chain),
                lambda: {child: [p for p in chain.parents(child) if counts(child, p)] for child in chain.ids()})


def reached(graph, rid):
    """Everything reached from rid over {node: [next]}, level by level, sorted within a level."""
    out, level, seen = [], [rid], {rid}
    while level:
        level = sorted({n for node in level for n in graph.get(node, [])} - seen, key=sort_key)
        seen.update(level)
        out += level
    return out


def inverse(graph):
    out = {node: [] for node in graph}
    for child in sorted(graph, key=sort_key):
        for parent in graph[child]:
            out[parent].append(child)
    return out


def beneath(chain, records, rid):
    """What a subtree confirmation covers under rid: records reached over links that count as declared, and no
    inferred record, which a person takes by name or by answering."""
    found = reached(inverse(standing(chain, records)), rid)
    return [one for one in found if chain.record(one).get("basis") != "inferred"]
