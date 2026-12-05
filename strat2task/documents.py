"""The documents of a folder: what level each speaks at, which is newer, which is only linked.

Nothing here is part of a record's hash. A new version is a new source; recite carries a citation to it only when the
same words stand there, and otherwise leaves the record on the old one, with a gap for a person to look at.
"""

from pathlib import Path

from . import sources
from .checks import strings, tables
from .grounding import _quoted, fold
from .model import KINDS, LEVEL_OF, LEVELS, Refused, sort_key

RECITE_KEYS = ("id", "from", "to")
SUPERSEDED = "cites a superseded version"
_SHORT = 10                                 # lines a quote is first looked for in


def set(folder, source_id, **fields):
    """Say something about a document; the stored text is never touched."""
    manifest = sources.load_manifest(folder)
    entry = sources.entry_of(manifest, source_id)
    entry.update(sources.described(fields))
    return sources.write_manifest(folder, manifest["sources"])


def add_link(folder, link, level, title):
    """Record a document that is only linked: its ID. Nothing can cite a line of it."""
    folder = Path(folder)
    given = sources.described({"link": link, "level": level, "title": title})
    missing = [key for key in ("link", "level", "title") if key not in given]
    if missing:
        raise Refused(f"{', '.join(missing)}: a linked document needs it")
    manifest = sources.load_manifest(folder)
    number = max((int(e["id"][1:]) for e in manifest["sources"]), default=0) + 1
    source_id = f"S{number}"
    entry = {"id": source_id, "name": given["title"], "text": False, **given}
    folder.mkdir(parents=True, exist_ok=True)
    sources.write_manifest(folder, [*manifest["sources"], entry])
    return source_id


def replaced_by(manifest, source_id):
    return next((e["id"] for e in manifest.get("sources", []) if e.get("replaces") == source_id), None)


def latest(manifest, source_id):
    while replaced_by(manifest, source_id):
        source_id = replaced_by(manifest, source_id)
    return source_id


def state(manifest, source_id):
    """"current", "superseded by S4" or "not brought in"."""
    entry = sources.entry_of(manifest, source_id)
    newer = replaced_by(manifest, source_id)
    if newer:
        return f"superseded by {newer}"
    return "not brought in" if entry.get("text") is False else "current"


def _source_of(locator):
    match = sources.LOCATOR.fullmatch(locator) if isinstance(locator, str) else None
    return f"S{match[1]}" if match else None


def locators(record):
    """Every line locator a record holds: its own and its targets'."""
    return strings(record.get("at")) + [m["target_by"] for m in tables(record, "measure")
                                        if _source_of(m.get("target_by"))]


def named(record):
    """The sources a record cites by line or names in ref."""
    found = {_source_of(l) for l in locators(record)} | {s for s in strings(record.get("ref"))}
    return sorted(found - {None}, key=lambda s: (len(s), s))


def superseded(manifest, record):
    """The superseded sources a record still cites by line."""
    cited = {_source_of(l) for l in locators(record)} - {None}
    return sorted((s for s in cited if replaced_by(manifest, s)), key=lambda s: (len(s), s))


def notes(chain, rid):
    """What a reader must be told about the documents a record names."""
    record, out = chain.record(rid), []
    for source_id in strings(record.get("ref")):
        try:
            found = sources.entry_of(chain.manifest, source_id)
        except Refused:
            continue
        end = "not brought in, not checked" if found.get("text") is False else "not checked"
        out.append(f"referring to {source_id} ({end})")
    if superseded(chain.manifest, record):
        out.append(SUPERSEDED)
    return out


def listing(chain):
    """Per level, each document with its state and how many records cite it; levels with none are listed too."""
    out = []
    for level in LEVELS:
        found = [{**{key: e.get(key) for key in ("id", "title", "name", "version", "issued", "authority")},
                  "state": state(chain.manifest, e["id"]),
                  "cited": sum(e["id"] in named(chain.record(rid)) for rid in chain.ids())}
                 for e in chain.manifest["sources"] if e.get("level") == level]
        if found or level != "unstated":
            out.append({"level": level, "documents": found})
    return out


def same_words(record, old, new):
    """Whether the lines `new` hold what the record rests on in the lines `old`."""
    if record.get("derived") is True or record.get("basis") != "cited":
        return record.get("basis") == "cited" and fold(old) == fold(new)
    return _quoted(str(record.get("statement", "")), new)


def _find(record, old, text, source_id):
    """The first, shortest span of a source that holds the same words, as a locator, or None."""
    lines = text.split("\n")
    longest = min(sources.MAX_LINES, max(_SHORT, old.count("\n") + 3))
    for length in range(1, longest + 1):
        for first in range(1, len(lines) - length + 2):
            if same_words(record, old, "\n".join(lines[first - 1:first - 1 + length])):
                return f"{source_id}:L{first}" + (f"-{first + length - 1}" if length > 1 else "")
    return None


def recite(chain):
    """[{"id", "from", "to": a locator of the current version, or None}] for each citation of a superseded one."""
    out = []
    span = sources.reader(chain.folder, chain.manifest)
    whole = {}
    for kind in KINDS:
        for rid in chain.ids(kind):
            record = chain.record(rid)
            for locator in strings(record.get("at")):
                source_id = _source_of(locator)
                if source_id is None or not replaced_by(chain.manifest, source_id):
                    continue
                newest, to = latest(chain.manifest, source_id), None
                try:
                    old = span(locator)
                    if newest not in whole:
                        entry = sources.entry_of(chain.manifest, newest)
                        whole[newest] = sources.stored_bytes(chain.folder, entry).decode("utf-8-sig").replace("\r", "")
                    text = whole[newest].rstrip("\n")
                    derived = record.get("derived") is True
                    if derived or (record.get("basis") == "cited" and _quoted(str(record.get("statement", "")), text)):
                        to = _find(record, old, text, newest)
                except (Refused, UnicodeDecodeError):
                    to = None
                out.append({"id": rid, "from": locator, "to": to})
    return out


def recite_write(folder, found):
    """Keep the citations that were carried, in records/recite.toml; what was newly written."""
    old = sources.read_records(folder, "recite", RECITE_KEYS)
    new = [{key: f[key] for key in RECITE_KEYS} for f in found if f["to"]]
    new = [e for e in new if e not in old]
    if new:
        sources.write_records(folder, "recite", old + new)
    return new


def stale_sources(chain, rid):
    return superseded(chain.manifest, chain.record(rid))


def mismatches(chain):
    """A record citing a document that says it speaks at another level: a warning, for real documents mix levels."""
    out = []
    levels = {e["id"]: e.get("level", "unstated") for e in chain.manifest.get("sources", [])}
    for rid in sorted(chain.ids(), key=sort_key):
        kind = chain.kind(rid)
        for source_id in named(chain.record(rid)):
            if levels.get(source_id, "unstated") not in ("unstated", LEVEL_OF[kind]):
                out.append(f"{rid}: at: level-mismatch: cites {source_id}, a {levels[source_id]} document, "
                           f"for {'an' if kind[0] in 'aeo' else 'a'} {kind}")
    return out
