"""What Strat2Task emits, as library-describe/1: its schemas, commands, tools and words.

It reads no strategy folder, so it is public and the same wherever it is asked. The examples name the invented folder in
the repository, from whose top they are run.
"""

from . import __version__, context, contract, phase, phase_input
from .model import ACTION_EFFECTS, CHAIN_STATUS, FAMILY_LIBRARIES, GAP_TYPES, KINDS, SCHEMAS, SNAPSHOT_LIBRARIES
from .spine import phasedoc, records, registry as registry_module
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
    # the family's phase block names the ID shape of each item kind, and `effect` is one of Strat2Task's four
    contract.DESCRIBE: {"private": False, "hash": None, "legacy_keys": ["phase.id_shape.effect", "phase.same_thing.effect"]},
    contract.ANSWER: {"private": True, "hash": None},
    SCHEMAS["outcome"]: {"private": True, "form": "json", "hash": None},
    context.CONTEXT: {"private": True, "form": "toml", "hash": None},
    context.BRIEF: {"private": True, "hash": {"field": "brief_sha256", "without": ["brief_sha256"]}},
    context.PROPOSAL: {"private": True, "form": "toml", "hash": None},
    phasedoc.SCHEMA: {"private": True, "form": "markdown", "hash": {"field": "sha256", "without": ["sha256"]}, "maps": []},
    SCHEMAS["catalogue"]: {"private": True, "hash": {"field": "content_sha256", "without": ["content_sha256", "taken"]}, "maps": []},
    phase_input.RECORD: {"private": True, "form": "json", "hash": None, "maps": []},
    records.OUTCOME: {"private": True, "form": "toml", "hash": None, "maps": []},
    records.ISSUE: {"private": True, "form": "toml", "hash": None, "maps": []},
    records.PROPOSAL: {"private": True, "form": "toml", "hash": None, "maps": []},
    records.DECISION: {"private": True, "form": "toml", "hash": None, "maps": []},
}

# What each part of a context pack is to Strat2Task, and what is said when it is absent. Nothing is required. No part
# changes the chain, a status, a gate or a hash: a pack is material a person takes in, and the interpreter's brief.
CONTEXT_PARTS = (
    {"part": "guidance", "reads": ["title", "source", "authority", "rules"],
     "with": "material for intake --level: the policies and standards the organisation holds are taken in as documents "
             "of a level, and a brief can propose records from them",
     "without": "documents are taken in with intake as before", "default": "no guidance document",
     "applies": "proposed: material only; a person takes it in, and nothing in the chain changes",
     "strengthens_only": True},
    {"part": "objectives", "reads": ["statement", "priority", "ref", "attack", "csf"],
     "with": "material for intake --level objective, and a brief can propose objective records from the statements",
     "without": "objectives come from the documents of the objective level", "default": "no objective supplied",
     "applies": "proposed: material only; an objective counts only when a person confirms the record",
     "strengthens_only": True},
    {"part": "plan", "reads": ["title", "about", "maps_to", "steps"],
     "with": "material for intake --level; draft from-documents proposes records from it",
     "without": "the chain starts from the documents alone", "default": "no plan supplied",
     "applies": "proposed: material only; nothing is placed in the chain until a person accepts it",
     "strengthens_only": True},
    {"part": "people", "reads": ["role", "holder", "party", "may_act", "role_map"],
     "with": "a roles.toml proposal: who holds which role, as something a person checks and then writes",
     "without": "roles.toml is written by hand", "default": "roles.toml as it stands",
     "applies": "proposed: a proposal only; nobody becomes a person who may confirm by being named in a pack",
     "strengthens_only": True},
)
CONTEXT_MODES = tuple(row["part"] for row in CONTEXT_PARTS)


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
        {"name": "phase", "emits": phasedoc.SCHEMA, "arguments": ["input", "case", "made-at", "out", "context", "catalogue", "json"],
         "example": ["phase", "--made-at", "2026-12-10T09:00:00Z", *_EXAMPLE[1:], "--json"]},
        _command("catalogue", SCHEMAS["catalogue"], (), ("catalogue",)),
        _command("issue new", contract.ANSWER, ("document?", "item?"), ("issue", "new"), private=False),
        _command("tasking", SCHEMAS["tasking"], ("id",), ("tasking", "T-01"), ("tasking", "T-99")),
        _command("get", answer, ("id", "section"), ("get", "TK-T-01"), ("get", "T-99")),
        _command("list", answer, ("level", "role", "status"), ("list",)),
        _command("trace", answer, ("id",), ("trace", "T-01"), ("trace", "T-99")),
        _command("match", answer, ("id",), ("match", "T-01"), ("match", "T-99")),
        _command("gaps", answer, ("type",), ("gaps",)),
        _command("check", answer, (), ("check",)),
        _command("questions", answer, ("kind", "under"), ("questions",)),
        *_context_commands(),
    ]


def _context_commands():
    good = "tests/fixtures/context/good"
    answer = contract.ANSWER
    return [
        {"name": "context new", "emits": answer, "arguments": ["mode"], "example": ["context", "new", "--json"]},
        {"name": "context candidates", "emits": answer, "arguments": ["dir"],
         "example": ["context", "candidates", good, "--json"]},
        {"name": "context brief", "emits": context.BRIEF, "arguments": ["dir", "mode", "page"],
         "example": ["context", "brief", good, "--mode", "objectives", "--json"]},
        {"name": "context check", "emits": answer, "arguments": ["dir", "file"],
         "example": ["context", "check", good, "tests/fixtures/context/good-proposal.toml", "--json"]},
        {"name": "context show", "emits": answer, "arguments": ["dir"], "example": ["context", "show", good, "--json"]},
        {"name": "context export", "emits": answer, "arguments": ["date", "out"],
         "example": [*_EXAMPLE, "context", "export", "--date", "2026-12-06", "--json"]},
    ]


# the MCP server's tools, each with the command it answers as
TOOLS = ("brief", "context_brief", "context_check", "context_show", "describe", "find", "gaps", "get", "list",
         "questions")


def _phase():
    """What `phase` says about itself (17.7). The registry's copy of the kinds and shapes is held equal to this by a test."""
    kinds = registry_module.default().find(contract.TOKEN)["kinds"]
    return {
        "inputs": ["phase-document", "record", "folder", "catalogue", "text"],
        "item_kinds": list(kinds), "id_shape": dict(kinds),
        "kinds": [{"kind": kind, "acts": registry_module.default().acts(contract.TOKEN, kind)} for kind in kinds],
        "same_thing": {
            "strategy": "the same ID: the record's own, or the ID a taken proposal gave it, or the item resting on the same line of the owner's text",
            "objective": "the same ID, as for a strategy", "effect": "the same ID, as for a strategy", "task": "the same ID, as for a strategy",
            "word": "the same ID: the one legend item"},
        "catalogues": list(FAMILY_LIBRARIES),
        "siblings": [],
        "reference_content": ["strat2task/data/attack_ids.json (the pinned ATT&CK technique IDs an effect may name)"],
        "case_work": [phase_input.RECORD, "s2t-chain/1 (the chain files of a strategy folder)", "s2t-outcome/1", records.PROPOSAL,
                      records.DECISION, records.OUTCOME, records.ISSUE, phasedoc.SCHEMA],
        "complete_input": "a strategy folder (or a folder of s2t-record/1 files) with a strategy, an objective, an effect and a task, each "
                          "effect with a measure of effectiveness, each task with a measure of performance and a role, every measure "
                          "with a target, every effect and task with `concerns`, and every objective served by a task",
        "also_takes": "the owner's guidance text with proposals a person took; LEARN's document (only what is addressed to s2t); "
                      "decisions and issues; its own earlier document; library catalogue snapshots (to check `concerns`)",
        "registry_kinds": sorted(kinds),
        "decisions": "delegable",
        "measure": "an effect carries its measure of effectiveness (moe) and a task its measure of performance (mop) as `measure`",
        "concerns": "the item key `concerns` (the hub shows it as the Concerns column): each entry is <library>:<id> of a catalogue or a plain word",
    }


def build():
    return {
        "schema": contract.DESCRIBE, "contract": contract.CONTRACT, "part17_revision": phasedoc.REVISION,
        "part17_patch": phasedoc.PATCH, "library": contract.TOKEN,
        "version": __version__, "title": "Strategy to tasks: a checked chain, and one tasking per task",
        "schemas": {name: dict(rule) for name, rule in SCHEMAS_SAID.items()},
        "commands": _commands(),
        "tools": [{"name": f"{contract.TOKEN}_{command}", "command": command.replace("_", " ")} for command in TOOLS],
        "vocab": {
            "status": [{"word": word, "tier": STATUS[word][0], "means": STATUS[word][1]} for word in CHAIN_STATUS],
            "status_scope": None,
            "sections": [{"name": name, "title": TITLES[name], "per_platform": False} for name in SECTIONS],
            "kinds": list(KINDS),
            # what a matched library item does, as that library labels it; Strat2Task itself does nothing
            "action_effect": list(ACTION_EFFECTS),
            "gates": list(GATES),
            "gap_types": list(GAP_TYPES),
            "decision_origins": list(records.ORIGINS), "action_decisions": list(records.DECIDES), "action_tells": list(records.TELLS),
        },
        "context": {"schema": context.CONTEXT, "parts": [dict(row) for row in CONTEXT_PARTS],
                    "fit": list(context.FITS),
                    "interpreter": {"brief": ["context", "brief"], "check": ["context", "check"],
                                    "modes": list(CONTEXT_MODES)},
                    "remote_models": "refused when a private folder is named, unless its context.toml says "
                                     "forbid_remote_models = false; roles.toml's own forbid_remote_models still wins"},
        "snapshots": {"command": ["snapshot", "LIBRARY", "--from", "FILE", "--date", "YYYY-MM-DD"],
                      "libraries": ["hunt", "clear", "case", "path", "harden"], "schema": SCHEMAS["catalogue"],
                      "readable": list(SNAPSHOT_LIBRARIES)},
        "phase": _phase(),
        "private_inputs": ["--data", "--context", "S2T_DATA", "FAMILY_PRIVATE_DIR"],
        "exit": {"0": "done", "1": "refused or a failed check", "2": "input it does not know"},
        "limits": {"text": 60_000, "list": 200},
    }
