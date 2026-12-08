"""The vocabularies every check uses, and the one exception."""

import hashlib
import json
import re


class Refused(Exception):
    pass


class UnknownId(Refused):
    """An ID there is not, with the nearest valid ones: a hint, never a substitute."""

    def __init__(self, message, nearest=()):
        super().__init__(message)
        self.nearest = list(nearest)


class UnknownSection(Refused):
    pass


class Records(dict):
    """The records one command read, with what it has already computed from them. Nothing here outlives the command, and
    a Records is not changed once something has been computed from it."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.known = {}


def once(records, key, compute):
    """compute(), once for each key of a Records; every time for anything else."""
    known = getattr(records, "known", None)
    if known is None:
        return compute()
    if key not in known:
        known[key] = compute()
    return known[key]


KINDS = ("strategy", "objective", "effect", "task")
PREFIX = {"strategy": "S", "objective": "O", "effect": "E", "task": "T"}     # id: <P>-<2 to 4 digits>
BASIS = {"strategy": ("cited", "asserted", "inferred"), "objective": ("cited", "asserted", "proposed", "inferred"),
         "effect": ("cited", "asserted", "proposed", "inferred"), "task": ("cited", "asserted", "proposed", "inferred")}
EFFECT_KINDS = ("desired", "undesired")
TASK_KINDS = ("hunt", "respond", "investigate", "route", "harden", "assess", "other")
LIBRARIES = ("hunt", "clear", "case", "path", "harden", "assess")
# the family's libraries a snapshot may be of, and a `concerns` entry may name: the registry's tokens and their aliases
FAMILY_LIBRARIES = ("hunt", "clear", "harden", "assess", "learn", "asq", "goals", "loadout", "detect", "publish", "plans",
                    "dissect", "eval", "path", "case")
FAMILY_ALIASES = {"attackhunt": "hunt", "attackclear": "clear", "attackharden": "harden", "attackassess": "assess",
                  "pivot": "path", "workbench": "case", "research-workbench": "case"}
SNAPSHOT_LIBRARIES = (*FAMILY_LIBRARIES, *FAMILY_ALIASES)
KIND_LIBRARY = {"hunt": "hunt", "respond": "clear", "investigate": "case", "route": "path",
                "harden": "harden", "assess": "assess", "other": None}
MEASURE_KINDS = ("mop", "moe")
LEVELS = ("strategic", "operational", "tactical", "task", "unstated")
LEVEL_OF = {"strategy": "strategic", "objective": "operational", "effect": "tactical", "task": "task"}
RANK = {"task": 0, "effect": 1, "objective": 2, "strategy": 3}        # a link goes to a higher rank
ACTION_EFFECTS = ("read-only", "changes", "destructive")       # CLEAR's label, called action_effect here
GAP_TYPES = ("no-match", "no-library", "no-catalogue", "no-item", "no-section", "no-platform", "no-type",
             "no-route", "weak-item", "no-target", "not-recorded", "no-parent", "skipped-level", "suggested-target",
             "stale-source", "conflict")
WEAK = ("skeleton", "not-covered", "external", "rejected", "planned", "weak-fit")     # nothing usable is there
CHAIN_STATUS = ("invalid", "proposed", "stale", "confirmed", "reviewed", "exercised")     # weakest first
ANSWERS = ("accept", "edit", "skip")
QUESTION_KINDS = ("parent", "link", "confirm", "target", "conflict")         # the order they are asked in
SCHEMAS = {"chain": "s2t-chain/1", "tasking": "s2t-tasking/2",
           "catalogue": "library-catalogue/1", "sources": "s2t-sources/2", "outcome": "s2t-outcome/1"}
CAPS = {"statement": 240, "conditions": 300, "question": 200, "indicator": 200, "asked": 200,
        "records_per_kind": 400, "measures_per_record": 6, "matches_per_task": 8,
        "why": 200, "about": 200, "title": 120, "questions_per_group": 20, "target": 200, "objective_depth": 3}


def canonical(value):
    """The one JSON text of a value, for hashing."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def sha256(value):
    """The SHA-256 of a value's canonical JSON."""
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def dumps(value):
    """The JSON text every written file has."""
    return json.dumps(value, sort_keys=True, ensure_ascii=False, indent=1) + "\n"


def sort_key(record_id):
    """S-02 before S-100."""
    match = re.fullmatch(r"([A-Z])-([0-9]+)", record_id)
    return (match[1], int(match[2]), record_id) if match else ("~", 0, record_id)


def _distance(a, b):
    row = list(range(len(b) + 1))
    for i, left in enumerate(a, 1):
        last, row[0] = row[0], i
        for j, right in enumerate(b, 1):
            last, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, last + (left != right))
    return row[-1]


def by_model(author):
    """Whether what has this author was declared by a model."""
    return str(author).partition(":")[0].strip().lower() == "model"


def nearest(wanted, known, n=3):
    """The n known names closest to wanted by edit distance, ties by name. A hint for a message, never a substitute."""
    wanted = wanted[:100]
    return sorted(known, key=lambda name: (_distance(wanted, name[:100]),
                                          _distance(wanted.lower(), name[:100].lower()), name))[:n]
