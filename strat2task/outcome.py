"""Outcomes (s2t-outcome/1): what a run of a tasking recorded, as files in records/outcomes/.

An executor writes one, or a person does from what the executor said; Strat2Task only reads them. It computes from
them whether a reviewed task has been run and measured, and the history of a measure. It never says whether a value is
good: a run shows that the work was done and measured, not that the strategy is working.
"""

import json
import math
import re
import tomllib

from . import sources
from .checks import TOKEN
from .confirm import check_date
from .model import SCHEMAS, Refused
from .spine import records

KEYS = ("schema", "library", "version", "tasking", "tasking_sha256", "task_sha256", "executor", "run", "date",
        "measures")
HUNT_SCHEMA = "hunt-outcome/1"
DISPOSITIONS = ("confirm", "refute", "open")          # HUNT's
MAX_FILE = 100_000
MAX_FILES = 2000
MAX_TEXT = 200
MAX_MEASURES = 200
MAX_PROBLEMS = 20
_SHA = re.compile(r"[0-9a-f]{64}")
_TASKING = re.compile(r"TK-T-[0-9]{2,4}")


def _line(value):
    return isinstance(value, str) and 0 < len(value) <= MAX_TEXT and value.isprintable()


def _value(value):
    if isinstance(value, float):
        return math.isfinite(value)
    return isinstance(value, (bool, int)) and abs(value) < 10 ** 15 or _line(value)


def _is_date(value):
    try:
        check_date(value)
    except Refused:
        return False
    return True


def _shape(data):
    """What is wrong with an outcome by itself."""
    if not isinstance(data, dict):
        return ["not a table"]
    if data.get("schema") != SCHEMAS["outcome"]:
        return ["schema: not " + SCHEMAS["outcome"]]
    out = [f"{key}: missing" for key in KEYS if key not in data]
    out += [f"unknown key {key[:60]!r}" for key in data if key not in KEYS]
    if out:
        return out
    for key, ok in (("library", data["library"] == "s2t"), ("version", _line(data["version"])),
                    ("tasking", isinstance(data["tasking"], str) and _TASKING.fullmatch(data["tasking"])),
                    ("tasking_sha256", isinstance(data["tasking_sha256"], str)
                     and _SHA.fullmatch(data["tasking_sha256"])),
                    ("task_sha256", isinstance(data["task_sha256"], str) and _SHA.fullmatch(data["task_sha256"])),
                    ("executor", _line(data["executor"])), ("run", _line(data["run"])),
                    ("date", _is_date(data["date"])),
                    ("measures", isinstance(data["measures"], list) and 0 < len(data["measures"]) <= MAX_MEASURES)):
        if not ok:
            out.append(f"{key}: not allowed")
    if out:
        return out
    seen = set()
    for number, measure in enumerate(data["measures"], 1):
        if not (isinstance(measure, dict) and set(measure) == {"id", "value"} and _line(measure["id"])):
            out.append(f"measure {number}: not an id and a value")
        elif not _value(measure["value"]):
            out.append(f"measure {number}: value: a number, true, false or one line of 1 to {MAX_TEXT} characters")
        elif measure["id"] in seen:
            out.append(f"measure {number}: reported twice")
        else:
            seen.add(measure["id"])
    return out[:MAX_PROBLEMS]


def problems(data, tasking):
    """Why data is not an outcome of this tasking. A hash of an older version is not a problem: it is only not counted."""
    out = _shape(data)
    if out:
        return out
    if data["tasking"] != tasking["id"]:
        return [f"tasking: not {tasking['id']}"]
    known = {m["id"] for kind in ("mop", "moe") for m in tasking["measures"][kind]}
    return [f"measure {n}: no such measure in {tasking['id']}"
            for n, m in enumerate(data["measures"], 1) if m["id"] not in known]


def _no_twice(pairs):
    out = dict(pairs)
    if len(out) != len(pairs):
        raise ValueError("a key is given twice")
    return out


def parse(path):
    """The JSON of one outcome file; Refused when it cannot be read as JSON."""
    try:
        return json.loads(sources.read_regular(path, MAX_FILE).decode("utf-8"), object_pairs_hook=_no_twice)
    except (ValueError, RecursionError):
        raise Refused("not JSON, or a key is given twice") from None


def read(folder):
    """(the outcomes of records/outcomes/*.json that are whole, sorted by date and run; why any other is not)."""
    try:
        sources.subfolder(folder, "records")
        where = sources.subfolder(sources.subfolder(folder, "records"), "outcomes")
    except Refused as error:
        return [], [str(error)]
    paths = sorted(where.glob("*.json")) if where.is_dir() else []
    if len(paths) > MAX_FILES:
        return [], [f"records/outcomes: over {MAX_FILES} files"]
    found, wrong = [], []
    for path in paths:
        try:
            data = parse(path)
            if isinstance(data, dict) and data.get("schema") == records.OUTCOME:      # the family's outcome, read beside ours
                bad = records.problems(data)                                         # it is whole or it is wrong; it is not a run
                if not bad:
                    continue
            else:
                bad = _shape(data)
        except Refused as error:
            bad = [str(error)]
        if bad:
            wrong.append(f"records/outcomes/{path.name!r}: {'; '.join(bad[:5])}")
        else:
            found.append(data)
    return sorted(found, key=lambda o: (o["date"], o["run"], o["tasking"])), wrong


def history(folder, measure_id, taskings=None):
    """[(date, value)] of a measure, oldest first; taskings: only the outcomes of these."""
    return values(read(folder)[0], measure_id, taskings)


def values(outcomes, measure_id, taskings=None):
    return [(o["date"], m["value"]) for o in outcomes if taskings is None or o["tasking"] in taskings
            for m in o["measures"] if m["id"] == measure_id]


def blank(tasking):
    """An outcome to fill in: what the tasking says is there, nothing of the result."""
    return {"schema": SCHEMAS["outcome"], "library": "s2t", "version": tasking["version"], "tasking": tasking["id"],
            "tasking_sha256": tasking["header"]["tasking_sha256"], "task_sha256": tasking["header"]["task_sha256"],
            "executor": "", "run": "", "date": "",
            "measures": [{"id": m["id"], "value": None} for m in tasking["measures"]["mop"]]}


def stale(data, tasking):
    """What a reader should know of a whole outcome that does not match the tasking as it is now."""
    if data["task_sha256"] != tasking["header"]["task_sha256"]:
        return "the task has changed since this run, so the run is kept and does not count"
    if data["tasking_sha256"] != tasking["header"]["tasking_sha256"]:
        return "the tasking has changed since this run; the task has not, so the run counts"
    return None


def hunt_record(path):
    """The TOML of a hunt-outcome/1 file."""
    try:
        return tomllib.loads(sources.read_regular(path, MAX_FILE).decode("utf-8"))
    except (ValueError, RecursionError):
        raise Refused("not TOML") from None


def hunt_join(record, taskings):
    """[{"tasking", "same_plan"}] of the taskings that asked for a hunt of this technique on this platform; same_plan:
    whether the plan they pointed at is the one that was run. Only these keys of the record are read: a host and what
    was carried from it are another's business. It is kept nowhere and changes no status."""
    if record.get("schema") != HUNT_SCHEMA:
        raise Refused("schema: not " + HUNT_SCHEMA)
    technique, platform, plan = (record.get(k) for k in ("technique", "platform", "plan_sha256"))
    for key, ok in (("technique", isinstance(technique, str) and TOKEN.fullmatch(technique)),
                    ("platform", isinstance(platform, str) and _line(platform)),
                    ("plan_sha256", isinstance(plan, str) and _SHA.fullmatch(plan)),
                    ("disposition", record.get("disposition") in DISPOSITIONS)):
        if not ok:
            raise Refused(f"{key}: not allowed")
    out = []
    for tasking in taskings:
        asked = [m for m in tasking["matches"] if m["library"] == "hunt" and m["id"] == technique
                 and m["platform"] in (None, platform.lower())]
        if asked:
            out.append({"tasking": tasking["id"], "same_plan": any(m["plan_sha256"] == plan for m in asked)})
    return out
