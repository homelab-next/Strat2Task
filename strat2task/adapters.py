"""Catalogue snapshots into the strategy folder, and what a newer one would change.

A library that writes its own catalogue (`<command> catalogue --json`) is taken as it is (PATH's is restated): a person or a host runs that
command, since Strat2Task starts nothing, and gives the file here to be checked and copied. Files are only read; the
only thing written is catalogues/<library>.json of the strategy folder.
"""

import json
from pathlib import Path

from . import catalogue, gaps, match, sources, status
from .chain import Chain
from .confirm import check_date
from .model import SCHEMAS, Refused, dumps, sha256


def _from_path(data):
    """PATH's own catalogue (0.17.0: no vocab; items with no sections or status; its types as items; an ID unique only
    within its kind) as a snapshot this reader takes. Its own content_sha256 is checked first and kept as
    source_content_sha256. Anything else is returned as it is, for the check to judge."""
    if not isinstance(data, dict) or "vocab" in data or data.get("library") != "path" \
            or data.get("schema") != SCHEMAS["catalogue"]:
        return data
    items = data.get("items")
    if data.get("content_sha256") != sha256({k: v for k, v in data.items() if k not in catalogue._UNHASHED}):
        raise Refused("content_sha256: not the hash of this file")
    if not isinstance(items, list) or not all(
            isinstance(i, dict) and all(isinstance(i.get(k), str) for k in ("id", "kind", "title", "sha256"))
            for i in items):
        raise Refused("an item has no id, kind, title or sha256: not PATH's catalogue as this adapter knows it")
    types = sorted({i["id"] for i in items if i["kind"] == "type"})
    if not types:
        raise Refused("no item of the kind type, so no types: not PATH's catalogue as this adapter knows it")
    # a match names an inventory, a pivot or a playbook; a source may share its inventory's ID and is not matched
    kept = [{**i, "sections": [], "status": "listed"} for i in items if i["kind"] in ("inventory", "pivot", "playbook")]
    out = {**data, "items": kept, "vocab": {"types": types}, "source_content_sha256": data["content_sha256"]}
    out["content_sha256"] = sha256({k: v for k, v in out.items() if k not in catalogue._UNHASHED})
    return out


def read(path):
    """The whole of one snapshot file that passes its check."""
    try:
        data = json.loads(sources.read_regular(path, catalogue.MAX_FILE).decode("utf-8"),
                          object_pairs_hook=catalogue._no_twice)
        data = _from_path(data)
        wrong = catalogue.problems(data)
        if not wrong:
            catalogue.Catalogue(data)               # what is ignored is still hashed, so it can still fail
    except (ValueError, RecursionError):
        raise Refused(f"{Path(path).name!r}: not a JSON file of a snapshot") from None
    if wrong:
        raise Refused(f"{Path(path).name!r}: {'; '.join(wrong[:5])}")
    return data


def write(folder, data):
    """data as catalogues/<library>.json; refused beside another file of the same library, since then neither loads."""
    where = sources.subfolder(folder, "catalogues", make=True)
    library = data["library"]
    mine = where / f"{library}.json"
    for path in sorted(where.glob("*.json")):
        if path != mine:
            try:
                other = read(path)["library"]
            except Refused:
                continue
            if other == library:
                raise Refused(f"catalogues/{path.name!r} is already the {library} snapshot; remove it first")
    text = dumps(data)
    if len(text.encode("utf-8")) > catalogue.MAX_FILE:
        raise Refused(f"the {library} snapshot would be over {catalogue.MAX_FILE} bytes")
    sources.write_text(mine, text)
    return mine


def copy(folder, library, source, date):
    """Check a snapshot a library wrote and copy it in, taken on the day given."""
    check_date(date)
    data = read(source)
    if data["library"] != library:
        raise Refused(f"that file is the library {data['library']}'s, not {library}'s")
    return write(folder, {**data, "taken": date})


def _resolved(chain, catalogues, records):
    found = match.resolve(chain, catalogues)
    keyed = {}
    for task, entries in found.items():
        for entry in entries:
            words = [entry["library"], match.key_text(entry), entry["platform"]]
            keyed[task, " ".join(w for w in words if w)] = entry
    open_ = {gaps.key_of(g) for g in gaps.build(chain, catalogues, found, [], records)}
    return keyed, open_


_FIELDS = (("status", "status"), ("route", "route"), ("item_sha256", "item"), ("plan_sha256", "plan"))


def diff(folder, old, new):
    """(what of this chain's matches and gaps changes from the snapshot file old to new, whether a match vanishes)."""
    chain = Chain(folder)
    if chain.problems:
        raise Refused("the chain fails its checks: " + "; ".join(chain.problems[:5]))
    old, new = catalogue.Catalogue(read(old)), catalogue.Catalogue(read(new))
    if old.library != new.library:
        raise Refused(f"two libraries, {old.library} and {new.library}, are not compared")
    others, records = catalogue.load(folder), status.records(folder)
    before, before_gaps = _resolved(chain, {**others, old.library: old}, records)
    after, after_gaps = _resolved(chain, {**others, new.library: new}, records)
    lines, vanished = [], False
    for key in sorted(set(before) | set(after)):
        name = f"{key[0]} {key[1]}"
        if key not in after:
            lines.append(f"{name}: vanished")
            vanished = True
        elif key not in before:
            lines.append(f"{name}: now resolves")
        else:
            for field, word in _FIELDS:
                was, now = before[key].get(field), after[key].get(field)
                if was != now:
                    lines.append(f"{name}: {word} {was} -> {now}" if field in ("status", "route")
                                 else f"{name}: the {word} changed")
    for word, keys in (("closes", before_gaps - after_gaps), ("opens", after_gaps - before_gaps)):
        lines += [f"gap {word}: {task} {kind}{' ' + library if library else ''} ({wanted})"
                  for task, kind, library, wanted in sorted(keys)]
    return lines or [f"{new.library}: no match of this chain changes"], vanished


