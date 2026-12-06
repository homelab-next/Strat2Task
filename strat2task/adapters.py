"""Catalogue snapshots into the strategy folder, and what a newer one would change.

A library that writes its own catalogue (`<command> catalogue --json`) is taken as it is: a person or a host runs that
command, since Strat2Task starts nothing, and gives the file here to be checked and copied. Files are only read; the
only thing written is catalogues/<library>.json of the strategy folder.
"""

import json
from pathlib import Path

from . import catalogue, gaps, match, sources, status
from .chain import Chain
from .confirm import check_date
from .model import Refused, dumps


def read(path):
    """The whole of one snapshot file that passes its check."""
    try:
        data = json.loads(sources.read_regular(path, catalogue.MAX_FILE).decode("utf-8"),
                          object_pairs_hook=catalogue._no_twice)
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


