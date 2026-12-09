"""What `phase` reads: a strategy folder as the family's records (one s2t-record/1 for each record), and those records checked.

A strategy folder keeps its records in chain/*.toml, which the family's reader (one level deep, one record to a file) cannot
see. So a strategy folder given to `phase` is read here, by Strat2Task's own checks, and turned into the folder the family's
reader would read if each record were its own file: `export` writes exactly that folder, and `phase` on either gives the same
document. A strategy folder that fails its checks is not used (an input that could not be used at all).
"""

import json
import re
import tomllib
from pathlib import Path

from . import catalogue, status
from .chain import Chain
from .checks import CONCERN_REF, CONCERN_WORD, tables
from .model import CHAIN_STATUS, KINDS, MEASURE_KINDS, PREFIX, Refused, by_model, sort_key
from .spine import inputs
from .spine.canon import sha256
from .spine.text import TOKEN, one_line

RECORD = "s2t-record/1"
SHAPE = {kind: re.compile(PREFIX[kind] + r"-[0-9]{2,}") for kind in KINDS}
KEYS = {"schema", "id", "level", "statement", "basis", "author", "up", "kind", "role", "role_title", "owner_role", "measure",
        "concerns", "status", "suggested", "at", "own_sha256"}
MEASURE_KEYS = {"id", "kind", "indicator", "question", "target", "target_by", "recorded_by"}
CONFIRMED = ("confirmed", "reviewed", "exercised")      # the chain statuses a person's confirmation gives


def is_strategy_folder(path):
    path = Path(path)
    return path.is_dir() and (path / "chain").is_dir() and not path.is_symlink()


def _measures(record):
    out = []
    for measure in tables(record, "measure"):
        out.append({k: v for k, v in sorted(measure.items()) if k in MEASURE_KEYS and isinstance(v, str)})
    return out


def records_of(folder):
    """[(file name, record)] of a strategy folder that passes its checks, in order of ID; Refused where it does not."""
    chain = Chain(folder)
    if chain.problems:
        raise Refused("the strategy folder fails its checks")
    held = status.records(folder)
    out = []
    for kind in KINDS:
        for rid in chain.ids(kind):
            raw = chain.record(rid)
            word = status.of(chain, held, rid)
            role = raw.get("role") if isinstance(raw.get("role"), str) else None
            rec = {"schema": RECORD, "id": rid, "level": kind, "statement": raw.get("statement"), "basis": raw.get("basis"),
                   "author": raw.get("author") or raw.get("by") or "", "up": chain.parents(rid), "status": word,
                   "suggested": bool(by_model(raw.get("author")) or raw.get("basis") == "inferred") and word not in CONFIRMED}
            if kind == "task":
                rec["kind"] = list(raw.get("kind", []))
                rec["own_sha256"] = chain.sha256(rid)      # the task's content hash: what a run's `task_sha256` was taken from
            elif kind == "effect":
                rec["kind"] = raw.get("kind")
            if role:
                rec["role"] = role
                title = chain.roles["roles"].get(role, {}).get("title")
                if title:
                    rec["role_title"] = title
            for key in ("owner_role",):
                if isinstance(raw.get(key), str):
                    rec[key] = raw[key]
            if raw.get("at"):
                rec["at"] = [a for a in raw["at"] if isinstance(a, str)]
            if kind != "strategy":
                rec["measure"] = _measures(raw)
            if kind in ("effect", "task"):
                rec["concerns"] = [c for c in raw.get("concerns", []) if isinstance(c, str)]
            out.append((f"{rid}.json", {k: v for k, v in rec.items() if v is not None}))
    return out


def snapshots_of(folder):
    """[(file name, data)] of the library snapshots of a strategy folder that Strat2Task's own reading accepts."""
    where = Path(folder) / "catalogues"
    out = []
    for path in sorted(where.glob("*.json")) if where.is_dir() else []:
        try:
            data = json.loads(path.read_bytes().decode("utf-8"))
        except (ValueError, OSError, RecursionError):
            continue
        if not catalogue.problems(data):
            out.append((path.name, data))
    return out


def export(folder, out):
    """Write the records of a strategy folder, and its snapshots, as the folder of the family's records `phase` reads."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for name, rec in [*records_of(folder), *snapshots_of(folder)]:
        (out / name).write_text(json.dumps(rec, sort_keys=True, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def files_of_records(folder):
    """{record ID: the path, relative to the folder with `/`, of the chain file its record lives in}."""
    where, found = Path(folder) / "chain", {}
    for path in sorted(where.glob("*.toml")) if where.is_dir() else []:
        try:
            data = tomllib.loads(path.read_bytes().decode("utf-8"))
        except (ValueError, OSError, RecursionError):
            continue
        for kind in KINDS:
            for table in data.get(kind, []) if isinstance(data.get(kind), list) else []:
                if isinstance(table, dict) and isinstance(table.get("id"), str):
                    found.setdefault(table["id"], f"chain/{path.name}")
    return found


def member_of(inp):
    """The hash of the file a record lives in, where its input is a folder read whole (revision 5.1); else the record's own hash."""
    return getattr(inp, "member", None) or inp.sha256


def strategy_input(path, registry):
    """The Input the family's reader makes of the strategy folder: EVERY regular file under it, named and hashed as the vendored `inputs` does
    (a folder is its whole tree). Its children are the records Strat2Task's own checks read out of chain/*.toml, each carrying the hash of the
    file it lives in, and the snapshots it accepts; an `unused` Input where the folder fails its checks."""
    path = Path(path)
    try:
        members = sorted([*records_of(path), *snapshots_of(path)], key=lambda pair: pair[0])
    except (Refused, OSError, ValueError, RecursionError, UnicodeError):
        return inputs.Input(path.name, "unused", why="a strategy folder that fails its checks, so it was not used", fault=True)
    found = inputs.read_folder(path, registry)
    if found.kind != "folder":
        return found
    hashes, where = dict(found.files), files_of_records(path)
    children = []
    for name, rec in members:
        child = inputs.Input(name, "catalogue" if rec.get("schema") == catalogue.SCHEMAS["catalogue"] else "record", sha256(rec), rec)
        if rec.get("schema") == RECORD:
            child.rel = where.get(rec["id"], name)
            child.member = hashes.get(child.rel)
        else:
            child.rel = f"catalogues/{name}"
            child.member = hashes.get(child.rel)
        children.append(child)
    found.children = children
    return found


def read_all(paths, registry):
    """The inputs, read as the family reads them, except that a strategy folder's records are the ones its own checks read."""
    items = [strategy_input(p, registry) if is_strategy_folder(p) else inputs.read_input(p, registry) for p in paths]
    return inputs.Loaded(items, registry)


# ---------------------------------------------------------------- one record checked

def _text(value, cap=400):
    line, cut = one_line(value, cap)
    return None if cut or not line else line


def problem_of(rec):
    """Why an s2t-record/1 cannot be used, or None. Said in words that quote nothing of the record."""
    if not isinstance(rec, dict) or set(rec) - KEYS:
        return "has a key a record of Strat2Task does not have"
    kind = rec.get("level")
    if kind not in KINDS or not isinstance(rec.get("id"), str) or not SHAPE[kind].fullmatch(rec["id"]):
        return "its level or its ID is not one of Strat2Task's"
    if not isinstance(rec.get("statement"), str) or _text(rec["statement"]) is None:
        return "its statement is empty, not text or over 400 characters"
    if rec.get("status") not in CHAIN_STATUS or not isinstance(rec.get("suggested"), bool):
        return "its status is not one of the chain's"
    up = rec.get("up")
    if not isinstance(up, list) or not all(isinstance(u, str) and any(s.fullmatch(u) for s in SHAPE.values()) for u in up) \
            or len(up) > 50:
        return "its links upward are not IDs of records"
    for key in ("role", "role_title", "owner_role", "basis", "author"):
        if key in rec and (not isinstance(rec[key], str) or len(rec[key]) > 200):
            return f"its {key} is not text"
    if "kind" in rec and not (isinstance(rec["kind"], str) or (isinstance(rec["kind"], list) and all(isinstance(k, str) for k in rec["kind"]))):
        return "its kind is not text"
    if "own_sha256" in rec and not (isinstance(rec["own_sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", rec["own_sha256"])):
        return "its content hash is not a SHA-256"
    concerns = rec.get("concerns", [])
    if not isinstance(concerns, list) or len(concerns) > 50 or not all(
            isinstance(c, str) and (CONCERN_REF.fullmatch(c) or CONCERN_WORD.fullmatch(c)) for c in concerns):
        return "its concerns are not references or plain words"
    measures = rec.get("measure", [])
    if not isinstance(measures, list) or len(measures) > 6:
        return "its measures are not a short list of tables"
    for m in measures:
        if not isinstance(m, dict) or set(m) - MEASURE_KEYS or not all(isinstance(v, str) for v in m.values()):
            return "a measure is not a table of text"
        if ("kind" in m and m["kind"] not in MEASURE_KINDS) or not TOKEN.fullmatch(m.get("id", "")) or _text(m.get("indicator", "")) is None:
            return "a measure has no plain ID or indicator of its own, or a kind that is not mop or moe"
    return None


def key(rec):
    return sort_key(rec["id"])

