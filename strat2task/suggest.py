"""What a model may add to a chain, all of it labelled until a person answers: records it quotes from a document (cited)
or words itself (inferred), links, targets, conflicts.

Only chain/suggested.toml is written. Every entry names its model; nothing here says "asserted", names a person,
confirms or answers, and nothing here can: this module imports none of what does.
"""

import json
import tomllib
from pathlib import Path

from . import checks, grounding, sources, tomlout
from .chain import Chain
from .checks import MODEL, label, show
from .model import SCHEMAS, Refused, canonical, sort_key

RECORDS = ("strategy", "objective", "effect", "task")
TABLES = (*RECORDS, "link", "target", "conflict")
_NEVER = ("by", "was", "was_author", "derived")        # derived would loosen the quote check


def render(data):
    """The TOML of a suggestions file or of chain/suggested.toml: a fixed order of tables."""
    out = [f"schema = {tomlout._string(SCHEMAS['chain'], 'schema')}"]
    for name in (*RECORDS, *checks.EXTRA):
        for table in data.get(name, []):
            subs = {k: v for k, v in table.items() if isinstance(v, list) and v and isinstance(v[0], dict)}
            plain = {k: v for k, v in table.items() if k not in subs}
            out.append("\n".join([f"[[{name}]]", *tomlout._lines(plain)]))
            for key, tables in sorted(subs.items()):
                out += ["\n".join([f"[[{name}.{key}]]", *tomlout._lines(one)]) for one in tables]
    return "\n\n".join(out) + "\n"


def parse(path):
    """A TOML file as data, without trusting it."""
    try:
        return tomllib.loads(sources.read_regular(path, checks.MAX_FILE).decode("utf-8"))
    except (ValueError, RecursionError):
        raise Refused(f"{Path(path).name!r}: not TOML") from None


def current(folder):
    """What chain/suggested.toml holds now."""
    path = sources.subfolder(folder, "chain") / checks.SUGGESTED
    if not path.exists() and not path.is_symlink():
        return {}
    data = parse(path)
    if data.pop("schema", None) != SCHEMAS["chain"] or not all(
            key in (*RECORDS, *checks.EXTRA) and isinstance(value, list)
            and all(isinstance(v, dict) for v in value) for key, value in data.items()):
        raise Refused(f"chain/{checks.SUGGESTED}: not what code writes; it is not rewritten")
    return data


def write(folder, data):
    sources.write_text(sources.subfolder(folder, "chain", make=True) / checks.SUGGESTED, render(data))


def _says_person(value):
    if isinstance(value, str):
        return value.strip().lower().startswith("person:")
    items = value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()
    return any(map(_says_person, items))


def problems(data, chain):
    """Why the entries of a suggestions file are not a model's to add; the chain's own checks come after."""
    if not isinstance(data, dict):
        return ["suggestions: not a table"]
    data = {key: value for key, value in data.items() if (key, value) != ("schema", SCHEMAS["chain"])}
    out = [f"suggestions: {show(key)}: only {', '.join(TABLES)} may be suggested" for key in sorted(data)
           if key not in TABLES]
    for key in TABLES:
        value = data.get(key, [])
        if not isinstance(value, list) or not all(isinstance(v, dict) for v in value):
            out.append(f"suggestions: {key}: not a list of tables")
            continue
        for number, entry in enumerate(value, 1):
            name = label({"id": entry.get("id") or entry.get("record") or entry.get("child")}, f"{key} {number}")
            if _says_person(entry):
                out.append(f"{name}: a suggestion names no person")
            if key in RECORDS:
                if entry.get("basis") not in ("cited", "inferred"):
                    out.append(f"{name}: basis: a suggested record is cited (a literal quote) or inferred")
                if entry.get("basis") == "inferred" and "at" in entry:
                    out.append(f"{name}: at: an inferred record cites nothing")
                if not (isinstance(entry.get("author"), str) and MODEL.fullmatch(entry["author"])):
                    out.append(f"{name}: author: not model:<name>")
                out += [f"{name}: {k}: a suggested record has none" for k in _NEVER if k in entry]
            else:
                who = entry.get("by" if key == "target" else "author")
                if not (isinstance(who, str) and MODEL.fullmatch(who)):
                    out.append(f"{name}: {'by' if key == 'target' else 'author'}: not model:<name>")
    if not out and not any(data.get(key) for key in TABLES):
        out.append("suggestions: nothing in the file")
    return out


def _sorted_record(record):
    return {key: sorted(value, key=canonical) if key == "measure" and isinstance(value, list) else value
            for key, value in record.items()}


def _merge(chain, old, data):
    """(chain/suggested.toml as it would be, the chain as it would load, a line per new entry)."""
    new = {key: list(value) for key, value in old.items()}
    candidate = {key: list(value) for key, value in chain.data.items()}
    added = []
    ids = set(chain.ids())
    for kind in RECORDS:
        for record in map(_sorted_record, data.get(kind, [])):
            rid = record.get("id")
            if rid in ids:
                if any(canonical(_sorted_record(r)) == canonical(record) for r in old.get(kind, [])):
                    continue
                raise Refused(f"{label(record, kind)}: id: already in the chain")
            ids.add(rid)
            new.setdefault(kind, []).append(record)
            candidate[kind].append(record)
            added.append(f"{kind} {label(record, kind)}")
    declared = {(child, parent) for child, parent, _ in checks.declarations(chain.data)}
    for link in data.get("link", []):
        pair = (link.get("child"), link.get("parent"))
        if all(isinstance(one, str) for one in pair) and pair in declared:
            continue
        declared.add(tuple(map(str, pair)))
        new.setdefault("link", []).append(link)
        candidate["link"].append(link)
        added.append(f"link {label({'id': pair[0]}, '?')} -> {label({'id': pair[1]}, '?')}")
    for entry in data.get("target", []):
        same = (entry.get("record"), entry.get("measure"))
        if canonical(entry) in [canonical(e) for e in new.get("target", [])]:
            continue
        for held in (new, candidate):               # another value is another question: it replaces the old one
            held["target"] = [e for e in held.get("target", []) if (e.get("record"), e.get("measure")) != same]
            held["target"].append(entry)
        added.append(f"target of {label({'id': same[0]}, '?')}")
    for entry in data.get("conflict", []):
        cid = entry.get("id")
        if any(canonical(entry) == canonical(e) for e in old.get("conflict", [])):
            continue
        if any(cid == e.get("id") for e in candidate["conflict"]):
            raise Refused(f"{label(entry, 'conflict')}: id: already in the chain")
        new.setdefault("conflict", []).append(entry)
        candidate["conflict"].append(entry)
        added.append(f"conflict {label(entry, '?')}")
    return new, candidate, added


def _order(new):
    out = {}
    for key, value in new.items():
        if key in checks.EXTRA:
            out[key] = sorted(value, key=canonical)
        else:
            out[key] = sorted(value, key=lambda r: (sort_key(checks.record_id(r)), canonical(r)))
    return out


def _checked(chain, data, folder):
    return set(checks.chain_problems(data, chain.roles)) | set(grounding.problems(data, chain.manifest, folder, chain.roles))


def _nothing(wrong):
    error = Refused("nothing added: " + "; ".join(wrong[:5]))
    error.lines = list(wrong)
    raise error


def prepare(folder, data):
    """(what chain/suggested.toml would hold, a line per entry newly added), every check made; writes nothing. A
    Refused has every problem as its lines. One bad entry refuses all."""
    folder = Path(folder)
    chain = Chain(folder)
    wrong = problems(data, chain)
    if not wrong:
        try:
            json.dumps(data)
        except (TypeError, ValueError):
            wrong = ["suggestions: holds a value that is not text, a list or a table"]
    if wrong:
        _nothing(wrong)
    new, candidate, added = _merge(chain, current(folder), data)
    if not added:
        return {}, []
    try:
        broken = _checked(chain, candidate, folder) - _checked(chain, chain.data, folder)
        text = render(_order(new))
    except (TypeError, AttributeError) as error:
        raise Refused(f"nothing added: a value of the wrong shape ({str(error)[:100]})") from None
    if broken:
        _nothing(sorted(broken))
    if len(text.encode("utf-8")) > checks.MAX_FILE:
        raise Refused(f"nothing added: chain/{checks.SUGGESTED} would be over {checks.MAX_FILE} bytes")
    return _order(new), added


def add(folder, data):
    """Merge a suggestions file into chain/suggested.toml; a line per entry newly added. One bad entry adds nothing."""
    new, added = prepare(folder, data)
    if added:
        write(Path(folder), new)
    return added
