"""Catalogue snapshots (library-catalogue/1): what each sibling library has, as a file in the strategy folder.

Nothing of a sibling is imported or called. An ID, section, platform, status or type goes into a command an executor
may run, so each is a plain token; a snapshot that fails a check is not loaded at all.

Within one schema number a library may add keys. A key this reader does not know, at the top, in an item or in vocab,
is ignored and dropped; every key it knows is checked, and another schema number is refused.
"""

import json
import re

from . import sources
from .checks import PLATFORM, TOKEN, show
from .model import ACTION_EFFECTS, SCHEMAS, SNAPSHOT_LIBRARIES, Refused, nearest, sha256

MAX_FILE = 10_000_000
MAX_FILES = 20
MAX_ITEMS = 5000
MAX_LIST = 5000
MAX_SECTIONS = 50
MAX_TITLE = 300

_TOP = ("schema", "library", "version", "content_sha256", "items", "vocab")
_ITEM = ("id", "kind", "title", "sections", "status", "sha256")
_VOCAB = ("types", "measures", "reach")
_UNHASHED = ("content_sha256", "taken")      # what content_sha256 does not cover
_KEPT = (*_ITEM, "action_effect", "plan_sha256")          # all that is held of an item; the rest is another library's business
ITEM_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:@-]{0,99}")        # a plain token, and the `@` of `det.<slug>@<n>`
_SHA = re.compile(r"[0-9a-f]{64}")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def _is(pattern, value):
    return isinstance(value, str) and bool(pattern.fullmatch(value))


def _tokens(value, cap=MAX_LIST):
    return isinstance(value, list) and len(value) <= cap and all(_is(TOKEN, item) for item in value)


def _missing(table, required):
    return [f"{k}: missing" for k in required if k not in table]


def _status_ok(status):
    if status is None:                                      # the library states none
        return True
    if isinstance(status, str):
        return bool(TOKEN.fullmatch(status))
    return isinstance(status, dict) and 0 < len(status) <= MAX_SECTIONS and all(
        PLATFORM.fullmatch(k) and _is(TOKEN, v) for k, v in status.items())


def _item_problems(item):
    if not isinstance(item, dict):
        return ["not a table"]
    out = _missing(item, _ITEM)
    if out:
        return out
    title = item["title"]
    checks = (("id", _is(ITEM_ID, item["id"])), ("kind", _is(TOKEN, item["kind"])),
              ("title", isinstance(title, str) and 0 < len(title) <= MAX_TITLE and title.isprintable()),
              ("sections", _tokens(item["sections"], MAX_SECTIONS)), ("status", _status_ok(item["status"])),
              ("sha256", _is(_SHA, item["sha256"])),
              ("action_effect", item.get("action_effect", ACTION_EFFECTS[0]) in ACTION_EFFECTS),
              ("plan_sha256", "plan_sha256" not in item or _is(_SHA, item["plan_sha256"])))
    return [f"{key}: not allowed" for key, ok in checks if not ok]


def problems(data):
    """Why a snapshot is not one."""
    if not isinstance(data, dict):
        return ["not a table"]
    if "schema" in data and data["schema"] != SCHEMAS["catalogue"]:      # first: nothing else of another is read
        return ["schema: not allowed"]
    out = _missing(data, _TOP)
    if out:
        return out
    for key, ok in (("library", data["library"] in SNAPSHOT_LIBRARIES),
                    ("version", _is(TOKEN, data["version"])), ("content_sha256", _is(_SHA, data["content_sha256"])),
                    ("taken", "taken" not in data or _is(_DATE, data["taken"])),
                    ("items", isinstance(data["items"], list) and len(data["items"]) <= MAX_ITEMS),
                    ("vocab", isinstance(data["vocab"], dict))):
        if not ok:
            out.append(f"{key}: not allowed")
    if out:
        return out
    seen = set()
    for number, item in enumerate(data["items"], 1):
        name = show(item.get("id", number)) if isinstance(item, dict) else str(number)
        out += [f"item {name}: {what}" for what in _item_problems(item)]
        if isinstance(item, dict) and isinstance(item.get("id"), str):
            if item["id"] in seen:
                out.append(f"item {name}: id used twice")
            seen.add(item["id"])
    vocab = data["vocab"]
    out += [f"vocab {k}: not a list of names" for k in ("types", "measures") if k in vocab and not _tokens(vocab[k])]
    reach = vocab.get("reach", {})
    if not isinstance(reach, dict) or len(reach) > MAX_LIST or not all(
            TOKEN.fullmatch(k) and _tokens(v) for k, v in reach.items()):
        out.append("vocab reach: not a map of type to a list of types")
    # the file is whole: a word changed by hand shows. It says nothing of who made it
    if not out and data["content_sha256"] != sha256({k: v for k, v in data.items() if k not in _UNHASHED}):
        out.append("content_sha256: not allowed (it is not the hash of this snapshot)")
    return out


class Catalogue:
    """What is used of a snapshot that passed problems(). sha256 is of the whole file, what it ignores included."""

    def __init__(self, data):
        self.library, self.version = data["library"], data["version"]
        self.vocab = {k: v for k, v in data["vocab"].items() if k in _VOCAB}
        self.taken = data.get("taken", "undated")
        self.sha256 = sha256(data)
        self.content_sha256 = data["content_sha256"]          # the library's own, which a later date does not change
        self._items = {item["id"]: {k: v for k, v in item.items() if k in _KEPT} for item in data["items"]}

    def item(self, item_id):
        """The item of exactly this ID, or None."""
        return self._items.get(item_id)

    def titles(self):
        """(ID, title) of every item."""
        return [(item_id, item["title"]) for item_id, item in self._items.items()]

    def nearest(self, item_id, n=3):
        return nearest(item_id, self._items, n)


class Catalogues(dict):
    """{library: Catalogue}, and why any file was not loaded."""

    def __init__(self):
        super().__init__()
        self.problems = []


def _no_twice(pairs):
    out = dict(pairs)
    if len(out) != len(pairs):
        raise ValueError("a key is given twice")
    return out


def load(folder):
    """The snapshots of folder/catalogues/*.json. A file that fails is not loaded and is reported."""
    found = Catalogues()
    try:
        where = sources.subfolder(folder, "catalogues")
    except Refused as error:
        found.problems.append(str(error))
        return found
    paths = sorted(where.glob("*.json")) if where.is_dir() else []
    if len(paths) > MAX_FILES:
        found.problems.append(f"catalogues: over {MAX_FILES} files")
        return found
    files = {}
    for path in paths:
        name = f"catalogues/{path.name!r}"
        try:
            text = sources.read_regular(path, MAX_FILE).decode("utf-8")
            data = json.loads(text, object_pairs_hook=_no_twice)
            wrong = problems(data)
            read = None if wrong else Catalogue(data)      # an ignored value is still hashed, so it can still fail
        except Refused as error:
            wrong = [str(error)]
        except RecursionError:
            wrong = ["nested too deeply"]
        except UnicodeEncodeError:
            wrong = ["holds a text that is not Unicode"]
        except ValueError as error:
            wrong = [f"not JSON ({str(error)[:100]})"]
        if wrong:
            found.problems.append(f"{name}: {'; '.join(wrong[:5])}")
        else:
            files.setdefault(read.library, []).append((path.name, read))
    for library, given in sorted(files.items()):
        if len(given) > 1:
            found.problems.append(f"catalogues: two files for {library}, so neither is loaded: "
                                  + ", ".join(repr(n) for n, _ in given))
        else:
            found[library] = given[0][1]
    return found
