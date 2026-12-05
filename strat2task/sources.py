"""The sources of a strategy folder: UTF-8 text files copied in unchanged, hashed, addressed by line.

A source is data from outside. It is bounded here, never executed, and nothing but a plain file inside the folder is
read: no link, no path taken from a file's content. A size over a cap refuses the file; nothing is cut. The other
modules read and write the folder's files through here too.
"""

import hashlib
import json
import os
import re
import stat
import tempfile
import tomllib
from pathlib import Path

from . import tomlout
from .model import SCHEMAS, Refused, dumps

MAX_SOURCE = 2_000_000                      # bytes
MAX_SOURCES = 100
MAX_TOTAL = 20_000_000                      # bytes, all sources together
MAX_NAME = 200
MAX_LINES = 50                              # in one locator
MAX_SPAN = 20_000                           # characters
MAX_MANIFEST = 1_000_000
MAX_RECORDS = 2_000_000                     # bytes of one records file
MAX_VALUE = 500                             # characters of one value in one

LOCATOR = re.compile(r"S([1-9][0-9]{0,2}):L([1-9][0-9]{0,6})(?:-([1-9][0-9]{0,6}))?")
_SID = re.compile(r"S[1-9][0-9]{0,2}")
_SHA = re.compile(r"[0-9a-f]{64}")
try:
    _FLAGS = os.O_NOFOLLOW | os.O_NONBLOCK
except AttributeError:      # a system without them; the link test in read_regular still holds
    _FLAGS = 0


def read_regular(path, cap):
    """The bytes of a plain file of at most cap bytes. A link, anything else and a larger file are refused."""
    path = Path(path)
    try:
        if path.is_symlink():
            raise Refused(f"{path.name!r}: a link is not read")
        if not path.is_file():
            raise Refused(f"{path.name!r}: not a file")
        with os.fdopen(os.open(path, os.O_RDONLY | _FLAGS), "rb") as handle:
            if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                raise Refused(f"{path.name!r}: not a file")
            data = handle.read(cap + 1)
    except OSError as error:
        raise Refused(f"{path.name!r}: cannot be read ({error.strerror})") from None
    if len(data) > cap:
        raise Refused(f"{path.name!r}: over {cap} bytes")
    return data


def subfolder(folder, name, make=False):
    """folder/name, which may be absent but is never a link or a file."""
    path = Path(folder) / name
    if path.is_symlink() or (path.exists() and not path.is_dir()):
        raise Refused(f"{name}: not a folder (a link is not followed)")
    if make:
        path.mkdir(parents=True, exist_ok=True)
    return path


def write_text(path, text):
    """Replace path with text in one step. A link or anything but a plain file at path is refused."""
    path = Path(path)
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise Refused(f"{path.name!r}: not a plain file, so it is not written")
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=".s2t-")
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(text.encode("utf-8"))
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _record_value(value, kind):
    """Whether one value of a records file is of its kind: text, a list of text, or exactly a number or true/false."""
    if kind is str:
        return isinstance(value, str) and len(value) <= MAX_VALUE and value.isprintable()
    if kind is list:
        return isinstance(value, list) and all(_record_value(item, str) for item in value)
    return type(value) is kind


def read_records(folder, name, keys, optional=None, table=None):
    """The entries of records/<name>.toml: [[<table or name>]] tables of exactly the text keys, plus the optional
    {key: type} ones."""
    path = subfolder(folder, "records") / f"{name}.toml"
    table, optional = table or name, optional or {}
    if not path.exists() and not path.is_symlink():
        return []
    try:
        data = tomllib.loads(read_regular(path, MAX_RECORDS).decode("utf-8"))
    except (ValueError, RecursionError):
        raise Refused(f"records/{name}.toml: not TOML") from None
    entries = data.get(table)
    if set(data) != {table} or not isinstance(entries, list) or not all(
            isinstance(e, dict) and set(keys) <= set(e) <= {*keys, *optional}
            and all(_record_value(v, optional.get(k, str)) for k, v in e.items()) for e in entries):
        raise Refused(f"records/{name}.toml: not a list of [[{table}]] tables with {', '.join(keys)}")
    return entries


def write_records(folder, name, entries, table=None):
    text = tomlout.dumps({table or name: entries})
    if len(text.encode("utf-8")) > MAX_RECORDS:
        raise Refused(f"records/{name}.toml would be over {MAX_RECORDS} bytes")
    write_text(subfolder(folder, "records", make=True) / f"{name}.toml", text)


def _lines(data):
    lines = data.decode("utf-8-sig").replace("\r", "").split("\n")
    if lines[-1] == "":
        lines.pop()
    return lines


def _stored(entry):
    """The file name of a source inside the folder: its id and a plain extension, nothing else of the name."""
    _, dot, tail = entry["name"].rpartition(".")
    tail = tail.lower()
    return f"{entry['id']}.{tail if dot and re.fullmatch(r'[a-z0-9]{1,8}', tail) else 'txt'}"


def _entry_ok(entry):
    return (isinstance(entry, dict) and isinstance(entry.get("id"), str) and bool(_SID.fullmatch(entry["id"]))
            and isinstance(entry.get("name"), str) and len(entry["name"]) <= MAX_NAME and entry["name"].isprintable()
            and isinstance(entry.get("sha256"), str) and bool(_SHA.fullmatch(entry["sha256"])))


def load_manifest(folder):
    """The manifest of a strategy folder; an empty one when there is none."""
    path = Path(folder) / "manifest.json"
    if not path.exists() and not path.is_symlink():
        return {"schema": SCHEMAS["sources"], "sources": []}
    try:
        manifest = json.loads(read_regular(path, MAX_MANIFEST).decode("utf-8"))
        entries = manifest["sources"]
        if (manifest["schema"] != SCHEMAS["sources"] or not isinstance(entries, list) or len(entries) > MAX_SOURCES
                or not all(_entry_ok(entry) for entry in entries)
                or len({entry["id"] for entry in entries}) != len(entries)):
            raise ValueError
    except (KeyError, TypeError, ValueError, RecursionError):
        raise Refused("manifest.json is not a source manifest") from None
    return manifest


def intake(folder, files):
    """Copy each file to folder/sources/S<n>.<ext> and add it to folder/manifest.json, which is returned. A file whose
    bytes are already a source adds nothing, and a stored copy is never rewritten. Nothing is written unless every
    file is accepted."""
    folder = Path(folder)
    manifest = load_manifest(folder)
    entries = list(manifest["sources"])
    known = {entry["sha256"] for entry in entries}
    total = sum(entry.get("bytes", 0) for entry in entries if isinstance(entry.get("bytes"), int))
    number = max((int(entry["id"][1:]) for entry in entries), default=0)
    copies = []
    for path in map(Path, files):
        name = "".join(c if c.isprintable() else "_" for c in path.name)
        if len(name) > MAX_NAME:
            raise Refused(f"a file name is over {MAX_NAME} characters")
        data = read_regular(path, MAX_SOURCE)
        try:
            lines = _lines(data)
        except UnicodeDecodeError:
            raise Refused(f"{name!r}: not UTF-8 text") from None
        if b"\0" in data:
            raise Refused(f"{name!r}: not text")
        digest = hashlib.sha256(data).hexdigest()
        if digest in known:
            continue
        known.add(digest)
        number += 1
        total += len(data)
        if number > MAX_SOURCES or total > MAX_TOTAL:
            raise Refused(f"{name!r}: over {MAX_SOURCES} sources or {MAX_TOTAL} bytes together")
        entry = {"id": f"S{number}", "name": name, "sha256": digest, "bytes": len(data), "lines": len(lines)}
        entries.append(entry)
        copies.append((_stored(entry), data))
    manifest = {"schema": SCHEMAS["sources"], "sources": entries}
    folder.mkdir(parents=True, exist_ok=True)
    target = subfolder(folder, "sources", make=True)
    for name, data in copies:
        try:
            with open(target / name, "xb") as handle:
                handle.write(data)
        except FileExistsError:
            raise Refused(f"sources/{name} exists and is not in the manifest; it is not overwritten") from None
    write_text(folder / "manifest.json", dumps(manifest))
    return manifest


def entry_of(manifest, source_id):
    for entry in manifest.get("sources", []):
        if _entry_ok(entry) and entry["id"] == source_id:
            return entry
    raise Refused(f"unknown source {source_id!r}")


def stored_bytes(folder, entry):
    """The stored copy of a source as it is now."""
    return read_regular(subfolder(folder, "sources") / _stored(entry), MAX_SOURCE)


def changed(folder, entry):
    """Why the stored copy is not the one taken in, or None."""
    try:
        data = stored_bytes(folder, entry)
    except Refused as error:
        return str(error)
    if hashlib.sha256(data).hexdigest() != entry["sha256"]:
        return f"source {entry['id']} has changed since intake: a changed source is a new source"
    return None


def parse_locator(locator):
    """(source id, first line, last line) of S1:L3 or S1:L3-5."""
    match = LOCATOR.fullmatch(locator) if isinstance(locator, str) else None
    if match is None:
        raise Refused(f"bad locator {str(locator)[:60]!r}: not S<n>:L<a> or S<n>:L<a>-<b>")
    first = int(match[2])
    last = first if match[3] is None else int(match[3])
    if last < first or last - first >= MAX_LINES:
        raise Refused(f"bad locator {locator!r}: reversed, or more than {MAX_LINES} lines")
    return f"S{match[1]}", first, last


def reader(folder, manifest):
    """span(locator) over a folder, each stored copy read once and only if it still has its hash."""
    read = {}

    def lines_of_source(source_id):
        if source_id not in read:
            entry = entry_of(manifest, source_id)
            why = changed(folder, entry)
            read[source_id] = why or _lines(stored_bytes(folder, entry))
        if isinstance(read[source_id], str):
            raise Refused(read[source_id])
        return read[source_id]

    def span(locator):
        source_id, first, last = parse_locator(locator)
        try:
            lines = lines_of_source(source_id)
        except UnicodeDecodeError:
            raise Refused(f"source {source_id}: not UTF-8 text") from None
        if last > len(lines):
            raise Refused(f"bad locator {locator!r}: the source has {len(lines)} lines")
        text = "\n".join(lines[first - 1:last])
        if len(text) > MAX_SPAN:
            raise Refused(f"bad locator {locator!r}: over {MAX_SPAN} characters; cite a smaller part")
        return text

    return span


def span(folder, manifest, locator):
    """The text of the lines a locator names, from a stored copy that still has its hash."""
    return reader(folder, manifest)(locator)
