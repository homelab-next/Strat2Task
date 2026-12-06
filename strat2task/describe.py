"""What Strat2Task emits, as library-describe/1: its schemas, commands, tools and words.

It reads no strategy folder, so it is public and the same wherever it is asked. The examples name the invented folder in
the repository, from whose top they are run.
"""

from . import __version__, contract
from .model import ACTION_EFFECTS, CHAIN_STATUS, GAP_TYPES, KINDS, SCHEMAS
from .render import SECTIONS

# each chain status: (tier, what it means); model.CHAIN_STATUS gives the order, weakest first
STATUS = {
    "invalid": ("none", "fails a check, and is not served"),
    "proposed": ("draft", "passes the checks; nobody has confirmed this version"),
    "stale": ("draft", "was confirmed, and has changed since"),
    "confirmed": ("checked", "a person allowed to confirm that level confirmed this version"),
    "reviewed": ("checked", "a person who neither wrote nor confirmed it passed this version"),
    "exercised": ("proven", "reviewed, and a recorded run of this version of the task reports its measures of "
                            "performance; it does not say the strategy is working"),
}
GATES = ("none", "confirm-chain")
TITLES = {"summary": "Summary", "trace": "Why", "measures": "Measures", "matches": "Material", "gaps": "Gaps",
          "conflicts": "Conflicts", "prompt": "Prompt", "case": "For CASE", "path": "For PATH"}
_EXAMPLE = ("--data", "strat2task/data/example")

SCHEMAS_SAID = {
    SCHEMAS["tasking"]: {"private": True, "maps": ["header.snapshots"],
                         "hash": {"field": "header.tasking_sha256", "without": ["header.tasking_sha256"]}},
    contract.DESCRIBE: {"private": False, "hash": None},
    contract.ANSWER: {"private": True, "hash": None},
    SCHEMAS["outcome"]: {"private": True, "form": "json", "hash": None},
}


def _command(name, emits, arguments, example, unknown=None, private=True):
    out = {"name": name, "emits": emits, "arguments": list(arguments),
           "example": [*(_EXAMPLE if private else ()), *example, "--json"]}
    if unknown:
        out["unknown"] = [*_EXAMPLE, *unknown, "--json"]
    return out


def _commands():
    answer = contract.ANSWER
    return [
        _command("describe", contract.DESCRIBE, (), ("describe",), private=False),
        _command("tasking", SCHEMAS["tasking"], ("id",), ("tasking", "T-01"), ("tasking", "T-99")),
        _command("get", answer, ("id", "section"), ("get", "TK-T-01"), ("get", "T-99")),
        _command("list", answer, ("level", "role", "status"), ("list",)),
        _command("trace", answer, ("id",), ("trace", "T-01"), ("trace", "T-99")),
        _command("match", answer, ("id",), ("match", "T-01"), ("match", "T-99")),
        _command("gaps", answer, ("type",), ("gaps",)),
        _command("check", answer, (), ("check",)),
        _command("questions", answer, ("kind", "under"), ("questions",)),
    ]


# the MCP server's tools, each with the command it answers as
TOOLS = ("brief", "describe", "find", "gaps", "get", "list", "questions")


def build():
    return {
        "schema": contract.DESCRIBE, "contract": contract.CONTRACT, "library": contract.TOKEN,
        "version": __version__, "title": "Strategy to tasks: a checked chain, and one tasking per task",
        "schemas": {name: dict(rule) for name, rule in SCHEMAS_SAID.items()},
        "commands": _commands(),
        "tools": [{"name": f"{contract.TOKEN}_{command}", "command": command} for command in TOOLS],
        "vocab": {
            "status": [{"word": word, "tier": STATUS[word][0], "means": STATUS[word][1]} for word in CHAIN_STATUS],
            "status_scope": None,
            "sections": [{"name": name, "title": TITLES[name], "per_platform": False} for name in SECTIONS],
            "kinds": list(KINDS),
            # what a matched library item does, as that library labels it; Strat2Task itself does nothing
            "action_effect": list(ACTION_EFFECTS),
            "gates": list(GATES),
            "gap_types": list(GAP_TYPES),
        },
        "private_inputs": ["--data", "S2T_DATA"],
        "exit": {"0": "done", "1": "refused or a failed check", "2": "input it does not know"},
        "limits": {"text": 60_000, "list": 200},
    }
