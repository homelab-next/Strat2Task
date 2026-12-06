"""An invented strategy folder for tests (the worked example of the design), built from dicts."""

import copy
import json
import re
import tempfile
from pathlib import Path

from strat2task import sources as intake_, tomlout
from strat2task.model import sha256

FIXTURES = Path(__file__).parent / "fixtures"

SOURCE_NAME = "security-strategy-2027.txt"
SOURCE = """Security strategy 2027 (invented example)

1. Stolen staff credentials must not give an intruder a lasting hold on our systems.
2. We must know within one working day when a workstation runs code we did not approve.

By the end of 2027, an intruder's persistence on a workstation is found within 24 hours.
"""


def _measure(mid, kind, question, indicator, target=None):
    out = {"id": mid, "kind": kind, "question": question, "indicator": indicator, "recorded_by": f"case:{mid}"}
    if target is not None:
        out.update(target=target, target_by="person:a.rivera")
    return out


def _task(tid, statement, role, kinds, measure, matches=(), **more):
    out = {"id": tid, "creates": ["E-01"], "statement": statement, "role": role, "kind": kinds,
           "basis": "proposed", "author": "person:a.rivera", **more, "measure": [measure]}
    if matches:
        out["match"] = list(matches)
    return out


CHAIN = {
    "strategy": [
        {"id": "S-01", "statement": "Stolen staff credentials must not give an intruder a lasting hold on our systems.",
         "basis": "cited", "at": ["S1:L3"], "owner_role": "leader", "period": "2027"},
    ],
    "objective": [
        {"id": "O-01", "supports": ["S-01"],
         "statement": "An intruder's persistence on a workstation is found within 24 hours.",
         "basis": "cited", "at": ["S1:L6"], "author": "person:a.rivera"},
    ],
    "effect": [
        {"id": "E-01", "supports": ["O-01"], "kind": "desired",
         "statement": "Every new scheduled task on a workstation is known and explained.",
         "basis": "proposed", "author": "person:a.rivera", "attack": ["T1053.005"],
         "measure": [{"id": "unexplained-scheduled-tasks", "kind": "moe",
                      "question": "How many scheduled tasks on workstations have no known owner?",
                      "indicator": "count at the weekly check", "target": "0", "target_by": "person:a.rivera",
                      "recorded_by": "case:unexplained-scheduled-tasks"}]},
        {"id": "E-02", "supports": ["O-01"], "kind": "undesired",
         "statement": "Analysts spend the week explaining routine software updates.",
         "basis": "asserted", "by": "person:a.rivera",
         "measure": [_measure("benign-explained-per-week", "moe",
                              "How much analyst time goes on explaining routine updates?",
                              "benign explanations written per week")]},
    ],
    "task": [
        _task("T-01", "Hunt for scheduled-task persistence on workstations.", "PD-WRL-006", ["hunt"],
              _measure("hunts-run", "mop", "Was the hunt run this week?", "hunt runs per week", "1"),
              [{"library": "hunt", "id": "T1053.005", "platform": "windows",
                "section": ["hypothesis", "steps", "benign"]}],
              conditions="Weekly; process-creation and task-scheduler records for all workstation groups are "
                         "available."),
        _task("T-02", "Plan the removal of a confirmed scheduled-task persistence.", "PD-WRL-003", ["respond"],
              _measure("removals-planned", "mop", "Does each confirmed persistence have a removal plan?",
                       "share of confirmed cases with a plan", "100"),
              [{"library": "clear", "id": "T1053.005"}]),
        _task("T-03", "Explain who created a given scheduled task.", "PD-WRL-001", ["investigate", "route"],
              _measure("creator-explained", "mop", "Was the creating account named?",
                       "share of examined tasks with a named creator", "100"),
              [{"library": "case", "id": "investigation"},
               {"library": "path", "starts": ["host"], "goals": ["account"]}],
              asked="Who created this scheduled task?"),
        _task("T-04", "Stop standard users creating scheduled tasks.", "PD-WRL-004", ["harden"],
              _measure("groups-restricted", "mop", "How many workstation groups restrict task creation?",
                       "share of workstation groups restricted", "100"),
              [{"library": "harden", "id": "M1026"}]),
        _task("T-05", "Check each quarter that new scheduled tasks are still being explained.", "PD-WRL-001",
              ["hunt"],
              _measure("quarterly-checks", "mop", "Was the quarterly check done?", "checks done per quarter", "1")),
    ],
}

_NICE = {"PD-WRL-001": "Defensive Cybersecurity", "PD-WRL-003": "Incident Response",
         "PD-WRL-004": "Infrastructure Support", "PD-WRL-006": "Threat Analysis"}
ROLES = {
    "synthetic": True,
    "roles": {"leader": {"title": "Leader"}, **{key: {"title": value} for key, value in _NICE.items()}},
    "people": {"a.rivera": {"roles": ["leader", "PD-WRL-006"]}, "m.okafor": {"roles": ["PD-WRL-001"]}},
}

EXAMPLE = {"sources": {SOURCE_NAME: SOURCE}, "chain": CHAIN, "roles": ROLES}


def example():
    return copy.deepcopy(EXAMPLE)


def _pairs(table):
    return [f"{tomlout._key(k)} = {tomlout._value(v, k)}" for k, v in table.items()]


def chain_toml(kind, records, schema="s2t-chain/1"):
    """The text of one chain file: [[kind]] tables, each followed by its [[kind.<sub>]] tables."""
    lines = [f'schema = "{schema}"']
    for record in records:
        subs = {k: v for k, v in record.items() if isinstance(v, list) and v and isinstance(v[0], dict)}
        lines += ["", f"[[{kind}]]", *_pairs({k: v for k, v in record.items() if k not in subs})]
        for name, tables in subs.items():
            for table in tables:
                lines += ["", f"[[{kind}.{name}]]", *_pairs(table)]
    return "\n".join(lines) + "\n"


def roles_toml(roles):
    lines = _pairs({k: v for k, v in roles.items() if not isinstance(v, dict)})
    for group in ("roles", "people"):
        for name, table in roles.get(group, {}).items():
            lines += ["", f"[{group}.{json.dumps(name)}]", *_pairs(table)]
    if "may_confirm" in roles:
        lines += ["", "[may_confirm]", *_pairs(roles["may_confirm"])]
    return "\n".join(lines) + "\n"


def sealed(data):
    """A snapshot with the content_sha256 its publisher would give it."""
    body = {k: v for k, v in data.items() if k not in ("content_sha256", "taken")}
    return {**data, "content_sha256": sha256(body)}


def make_folder(tmp, sources=None, chain=None, roles=None, catalogues=None, records=None):
    """A strategy folder under tmp. sources: {file name: text}; chain: {kind: [record]}; roles: a dict; catalogues:
    {library: dict}; records: {name: [entry]}. EXAMPLE where nothing is given."""
    texts = EXAMPLE["sources"] if sources is None else sources
    chain = EXAMPLE["chain"] if chain is None else chain
    roles = EXAMPLE["roles"] if roles is None else roles
    catalogues = example_catalogues() if catalogues is None else catalogues
    folder = Path(tmp) / "strategy"
    originals = Path(tmp) / "originals"
    folder.mkdir()
    originals.mkdir()
    files = []
    for name, text in texts.items():
        (originals / name).write_text(text, encoding="utf-8")
        files.append(originals / name)
    if files:
        intake_.intake(folder, files)
    (folder / "chain").mkdir()
    for kind, entries in chain.items():
        (folder / "chain" / f"{kind}.toml").write_text(chain_toml(kind, entries), encoding="utf-8")
    (folder / "roles.toml").write_text(roles_toml(roles), encoding="utf-8")
    if catalogues:
        (folder / "catalogues").mkdir()
        for library, data in catalogues.items():
            (folder / "catalogues" / f"{library}.json").write_text(json.dumps(sealed(data)), encoding="utf-8")
    if records:
        (folder / "records").mkdir()
        for name, entries in records.items():
            (folder / "records" / f"{name}.toml").write_text(tomlout.dumps({name: entries}), encoding="utf-8")
    return folder


def folder_in(case, **parts):
    """make_folder in a temporary directory that the test case removes."""
    tmp = tempfile.TemporaryDirectory()
    case.addCleanup(tmp.cleanup)
    return make_folder(tmp.name, **parts)


def record(chain, rid):
    return next(r for entries in chain.values() for r in entries if r["id"] == rid)


CONFIRMED = ["S-01", "O-01", "E-01", "E-02", "T-01", "T-02", "T-03", "T-04"]      # all but T-05
DATE = "2026-12-05"


def confirm_example(folder, ids=CONFIRMED):
    """Confirm the records and the links among them."""
    from strat2task import confirm
    confirm.add(folder, list(ids), "a.rivera", DATE, subtree=True)
    return folder


def rewrite(folder, chain):
    for kind, entries in chain.items():
        (folder / "chain" / f"{kind}.toml").write_text(chain_toml(kind, entries), encoding="utf-8")


def example_catalogues():
    return {path.stem: json.loads(path.read_text(encoding="utf-8"))
            for path in sorted((FIXTURES / "catalogues").glob("*.json"))}


def resolved(folder):
    """(chain, catalogues, matches, gaps) of a strategy folder, with its accept records."""
    from strat2task import catalogue, gaps, match
    from strat2task.chain import Chain
    chain, found = Chain(folder), catalogue.load(folder)
    matches = match.resolve(chain, found)
    return chain, found, matches, gaps.build(chain, found, matches, gaps.read(folder)["accept"])


def built(folder, task="T-01"):
    """(tasking, chain, catalogues) of one task of a strategy folder."""
    from strat2task import catalogue, tasking
    from strat2task.chain import Chain
    chain, found = Chain(folder), catalogue.load(folder)
    return tasking.build(chain, tasking.records(folder), found, task), chain, found


# design 11.10: the second document, a task with nothing above it, and what a model suggests
SOURCE2_NAME = "operations-plan-2027.txt"
SOURCE2 = """Operations plan 2027 (invented example)

Persistence work is planned once a year.
Persistence on a workstation is found within one working day.
"""
O2 = {"id": "O-02", "statement": "Persistence on a workstation is found within one working day.",
      "basis": "cited", "at": ["S2:L4"], "author": "person:a.rivera"}
T6 = {"id": "T-06", "statement": "Hunt for new services installed on servers.", "role": "PD-WRL-006",
      "kind": ["hunt"], "basis": "proposed", "author": "person:a.rivera",
      "measure": [_measure("service-hunts-run", "mop", "Was the service hunt run this week?", "hunt runs per week",
                           "1")],
      "match": [{"library": "hunt", "id": "T1543.003"}]}
MODEL = "model:local-example"
E3 = {"id": "E-03", "kind": "desired", "statement": "Every new service on a server is known and explained.",
      "basis": "inferred", "author": MODEL,
      "measure": [{"id": "unexplained-services", "kind": "moe",
                   "question": "How many services on servers have no known owner?",
                   "indicator": "count at the weekly check"}]}
LINK_T6 = {"child": "T-06", "parent": "E-03", "author": MODEL}
TARGET_E2 = {"record": "E-02", "measure": "benign-explained-per-week", "target": "5", "by": MODEL,
             "why": "one a working day"}
CONFLICT = {"id": "C-01", "between": ["O-01", "O-02"], "about": "24 hours against one working day",
            "author": MODEL}


def suggestions(*kinds):
    """What s2t suggest is given: {table: [entry]} of the named tables."""
    every = {"effect": [E3], "link": [LINK_T6], "target": [TARGET_E2], "conflict": [CONFLICT]}
    return copy.deepcopy({kind: every[kind] for kind in kinds or every})


def with_t6():
    data = example()
    data["chain"]["task"].append(copy.deepcopy(T6))
    return data["chain"]


def with_documents(tmp_case, chain=None, authority=(7, 5), issued=(None, None), records=None, confirmed=()):
    """A folder with both documents of design 11.10 and O-02, and nothing a model suggested yet."""
    from strat2task import documents
    chain = with_t6() if chain is None else chain
    if not any(r["id"] == "O-02" for r in chain["objective"]):
        chain["objective"].append(copy.deepcopy(O2))
    folder = folder_in(tmp_case, sources={SOURCE_NAME: SOURCE, SOURCE2_NAME: SOURCE2}, chain=chain, records=records)
    for source_id, level, rank, date in zip(("S1", "S2"), (None, "operational"), authority, issued):
        documents.set(folder, source_id, authority=rank, level=level, issued=date)
    if confirmed:
        confirm_example(folder, confirmed)
    return folder


def design_1110(tmp_case, confirm=(*CONFIRMED, "T-05", "O-02", "T-06"), kinds=()):
    """The folder of design 11.10, everything a person wrote confirmed (T-05 too unless told otherwise), with what the
    model suggests added."""
    from strat2task import suggest
    folder = with_documents(tmp_case, confirmed=list(confirm))
    suggest.add(folder, suggestions(*kinds))
    return folder


def _yaml_scalar(text):
    """One scalar of the shape the CASE export writes: double-quoted, a number, true or false, or plain words."""
    if text.startswith('"'):
        return json.loads(text)
    if text in ("true", "false"):
        return text == "true"
    if text[:1].isdigit() or (text[:1] == "-" and text[1:2].isdigit()):
        return float(text) if "." in text else int(text)
    assert text[:1].isalpha() and not any(c in text for c in ':#"{}[]&*!|>%@`\t'), f"not a plain scalar: {text!r}"
    return text


def read_objective(text):
    """A strict reader of a CASE objective manifest as the export writes it: anything else fails."""
    out, under = {}, None
    for line in text.split("\n")[:-1]:
        flow = re.fullmatch(r"  - \{ (.*) \}", line)
        if flow and under == "measures":
            pairs = re.findall(r'(\w+): ("(?:[^"\\]|\\.)*"|[^,]*)(?:, |$)', flow[1])
            assert ", ".join(f"{k}: {v}" for k, v in pairs) == flow[1], f"not a flow map: {line!r}"
            out["measures"].append({k: _yaml_scalar(v) for k, v in pairs})
            continue
        found = re.fullmatch(r"( {2})?(\w+):(?: (.*))?", line)
        assert found, f"not a line of this shape: {line!r}"
        indent, key, value = found.groups()
        if indent:
            assert under == "chain" and value
            out[under][key] = _yaml_scalar(value)
        elif value is None:
            under = key
            out[key] = [] if key == "measures" else {}
        else:
            out[key], under = ([], None) if value == "[]" else (_yaml_scalar(value), None)
    assert text.endswith("\n")
    return out


def outside_a_repository(case):
    """A temporary folder with no .git above it, which an export may be written into. The usual temporary folder may
    have one, so the one in memory is used where there is one."""
    tmp = tempfile.TemporaryDirectory(dir="/dev/shm" if Path("/dev/shm").is_dir() else None)
    case.addCleanup(tmp.cleanup)
    found = Path(tmp.name).resolve()
    if any((one / ".git").exists() for one in (found, *found.parents)):
        case.skipTest("every temporary folder here is inside a repository")
    return found
