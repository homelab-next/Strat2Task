"""Mechanical checks of the chain files and roles.toml. A chain with a problem is not served, matched or confirmed.

Every problem is one line: "<record id or file>: <key>: <what>". Nothing here prints.
"""

import functools
import json
import re
import tomllib
import unicodedata
from pathlib import Path

from .model import (BASIS, CAPS, EFFECT_KINDS, FAMILY_ALIASES, FAMILY_LIBRARIES, KIND_LIBRARY, KINDS, LIBRARIES, MEASURE_KINDS, PREFIX, SCHEMAS,
                    TASK_KINDS, RANK, Refused, by_model, canonical, sort_key)
from .sources import read_regular, subfolder

ATTACK_IDS = Path(__file__).parent / "data" / "attack_ids.json"
MAX_FILE = 1_000_000
MAX_FILES = 100
MAX_LIST = 50
MAX_TEXT = 200                  # any text with no cap of its own

# written text names evidence and work, never a security product, a SIEM or a vendor's field (HUNT's list)
DENIED = (
    "splunk", "sourcetype", "elasticsearch", "elastic security", "elastic stack", "kibana", "logstash", "winlogbeat",
    "opensearch", "wazuh", "qradar", "arcsight", "logrhythm", "sumo logic", "graylog", "exabeam", "securonix",
    "datadog", "chronicle", "microsoft sentinel", "azure sentinel", "fortisiem", "insightidr",
    "crowdstrike", "sentinelone", "carbon black", "cortex xdr", "cybereason", "tanium", "trellix", "mcafee",
    "symantec", "sophos", "trend micro", "kaspersky", "rapid7", "palo alto", "fortinet",
    "microsoft defender", "windows defender", "defender for endpoint", "defender for identity",
    "defender for office", "defender for cloud", "sysmon", "osquery", "zeek", "suricata", "snort", "ocsf",
    "deviceprocessevents", "devicenetworkevents", "devicelogonevents", "devicefileevents",
    "data.win.", "win.eventdata.", "win.system.", "winlog.", "_source.", "data_json",
)
_DENIED = [(term, re.compile(r"(?<![a-z0-9])" + re.escape(term) + (r"(?![a-z0-9])" if term[-1].isalnum() else "")))
           for term in DENIED]

# what a statement never holds: a tasking carries no host, account or address
_SHAPES = (
    ("an e-mail address", re.compile(r"[^\s@]@[^\s@]")),
    ("an address", re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?!\d|\.\d)")),
    ("an address", re.compile(r"(?<![\w:])(?:[0-9A-Fa-f]{1,4}:){3,7}[0-9A-Fa-f]{1,4}|[0-9A-Fa-f]{0,4}::[0-9A-Fa-f]{1,4}")),
    ("a host name", re.compile(r"(?<![A-Za-z0-9_-])[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}(?![A-Za-z0-9-])")),
)
_ARTICLES = ("a", "an", "the", "our", "we", "they", "it", "their", "this", "these", "i", "you", "he", "she")
_WAYS = re.compile(r" by \w+ing\b| using | through ", re.IGNORECASE)
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,99}")
PLATFORM = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,59}")
PERSON = re.compile(r"[a-z][a-z0-9._-]{0,63}")
# a `concerns` entry: <library>:<item ID> of a catalogue of the family (a library's token or alias), or a plain subject word
CONCERN_REF = re.compile(r"([a-z][a-z0-9-]{1,19}):([A-Za-z0-9][A-Za-z0-9._:@-]{0,99})")
CONCERN_WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._-]{0,59}")
_CSF = re.compile(r"[A-Z]{2}\.[A-Z]{2}-[0-9]{2}")

# key: type; the keys before the bar are required
_TYPES = {"id": str, "statement": str, "basis": str, "at": list, "by": str, "author": str, "owner_role": str,
          "period": str, "supports": list, "creates": list, "derived": bool, "csf": list, "attack": list,
          "ref": list, "concerns": list, "was": str, "was_author": str, "role": str, "kind": str, "conditions": str, "asked": str, "measure": "tables", "match": "tables"}
_KEYS = {
    "strategy": ("id statement basis", "at by author owner_role period was was_author ref"),
    "objective": ("id statement basis", "supports at by derived author owner_role csf measure was was_author ref"),
    "effect": ("id statement basis kind measure", "supports at by derived author owner_role csf attack concerns was was_author ref"),
    "task": ("id statement role kind basis measure", "creates conditions asked at by author match concerns ref was was_author"),
}
_MEASURE = ("id kind question indicator", "target target_by target_why recorded_by")
_MATCH = ("library", "id platform section starts goals")
_PROSE = ("version", "statement", "conditions", "asked", "period", "was", "question", "indicator", "target", "target_why", "why",
          "about")
_LINK = ("child parent", "author")
# the key each kind declares its upward links in
LINKS = {"objective": "supports", "effect": "supports", "task": "creates"}
# the other tables a chain file may hold, beside the records
EXTRA = ("link", "target", "conflict")
# the one chain file only code writes, which alone holds what a model suggests as tables of its own
SUGGESTED = "suggested.toml"
_SUGGESTED_ONLY = ("target",)
_TARGET = ("record measure target by why", "")
_CONFLICT = ("id between about author", "")
_PERSON_OR_MODEL = re.compile(r"(person|model):[A-Za-z0-9][A-Za-z0-9._/-]{0,99}")
MODEL = re.compile(r"model:[A-Za-z0-9][A-Za-z0-9._/-]{0,99}")


def may_link(child_kind, parent_kind):
    """A link goes to a higher level, any of them; an objective may also support an objective."""
    return RANK[parent_kind] > RANK[child_kind] or (child_kind == parent_kind == "objective")


def declarations(chain):
    """[(child, parent, author)] as the files declare them, from supports, creates and [[link]] tables."""
    out = []
    for kind, key in LINKS.items():
        for record in chain[kind]:
            author = record.get("author") or record.get("by") or ""
            out += [(record_id(record), parent, str(author)) for parent in strings(record.get(key))]
    for link in chain.get("link", []):
        if all(isinstance(link.get(key), str) for key in ("child", "parent")):
            out.append((link["child"], link["parent"], str(link.get("author", ""))))
    return out


def show(value):
    """Untrusted text as a message shows it: quoted, escaped and short."""
    return repr(value)[:60]


@functools.cache
def attack_ids():
    return frozenset(json.loads(ATTACK_IDS.read_text(encoding="utf-8"))["techniques"])


def strings(value):
    """A value as a list of the texts in it; anything of another type is left out."""
    return [item for item in value if isinstance(item, str)] if isinstance(value, list) else []


def tables(record, key):
    value = record.get(key)
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def record_id(record):
    value = record.get("id")
    return value if isinstance(value, str) else ""


def _plain(text):
    """One line with no control, format or line-break character."""
    return not any(unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp", "Cs") for c in text)


def label(record, fallback):
    """The record's ID as the start of a message; a long or unprintable one is not repeated."""
    rid = record_id(record)
    return rid if rid and len(rid) <= 40 and _plain(rid) and ":" not in rid else fallback


def text_problems(key, text, cap=None):
    """Why one text value cannot be written: too long, not one line, or (for prose) shaped like an address."""
    cap = cap or CAPS.get({"target_why": "why", "was": "statement"}.get(key, key), MAX_TEXT)
    if not text.strip():
        return ["empty"]
    if len(text) > cap:
        return [f"over {cap} characters"]
    if not _plain(text):
        return ["holds a line break or a control character"]
    if key in _PROSE:
        return sorted({f"holds something shaped like {what}" for what, pattern in _SHAPES if pattern.search(text)})
    return []


def _denied(value):
    if isinstance(value, str):
        return {term for term, pattern in _DENIED if pattern.search(value.lower())}
    items = value.values() if isinstance(value, dict) else value if isinstance(value, list) else ()
    return set().union(*map(_denied, items)) if items else set()


def _table_problems(table, required, optional, types):
    """[(key, what)] of one table: unknown and missing keys, types, texts."""
    out = [(show(key), "unknown key") for key in sorted(set(table) - {*required, *optional})]
    out += [(key, "missing") for key in required if key not in table]
    for key in sorted(set(table) & {*required, *optional}):
        value, wanted = table[key], types.get(key, str)
        if wanted is str:
            out += [(key, what) for what in text_problems(key, value)] if isinstance(value, str) else [
                (key, "not text")]
        elif wanted is bool:
            out += [] if isinstance(value, bool) else [(key, "not true or false")]
        elif wanted == "tables":
            if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
                out.append((key, "not a list of tables"))
        elif not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            out.append((key, "not a list of text"))
        elif len(value) > MAX_LIST or any(len(item) > MAX_TEXT or not _plain(item) for item in value):
            out.append((key, f"over {MAX_LIST} entries, or an entry too long or not one line"))
    return out


def _measure_problems(kind, record):
    out, seen = [], set()
    measures = tables(record, "measure")
    if len(measures) > CAPS["measures_per_record"]:
        out.append(("measure", f"over {CAPS['measures_per_record']} measures"))
        return out
    wanted = "mop" if kind == "task" else "moe"
    for measure in sorted(measures, key=canonical):
        name = show(measure.get("id", ""))
        out += [(f"measure {name}: {key}", what) for key, what in _table_problems(measure, *map(str.split, _MEASURE), {})]
        mid, mkind = measure.get("id"), measure.get("kind")
        if isinstance(mid, str):
            if not TOKEN.fullmatch(mid):
                out.append((f"measure {name}: id", "letters, digits, dot, dash and colon only"))
            if mid in seen:
                out.append(("measure", f"the id {name} is used twice"))
            seen.add(mid)
        if isinstance(mkind, str) and mkind not in MEASURE_KINDS:
            out.append((f"measure {name}: kind", f"not one of {', '.join(MEASURE_KINDS)}"))
        elif isinstance(mkind, str) and mkind != wanted:
            out.append((f"measure {name}: kind", f"a measure of a {kind} is a {wanted}, not a {mkind}"))
    if kind in ("effect", "task") and "measure" in record and not any(m.get("kind") == wanted for m in measures):
        out.append(("measure", f"a {kind} needs at least one {wanted}"))
    return out


def _match_problems(record):
    out = []
    matches = tables(record, "match")
    kinds = strings(record.get("kind"))
    if len(matches) > CAPS["matches_per_task"]:
        return [("match", f"over {CAPS['matches_per_task']} matches")]
    if matches and "other" in kinds:
        out.append(("match", "a task of kind other has no match"))
    libraries = {KIND_LIBRARY.get(kind) for kind in kinds} - {None}
    types = {"section": list, "starts": list, "goals": list}
    for match in sorted(matches, key=canonical):
        out += [(f"match: {key}", what) for key, what in _table_problems(match, [_MATCH[0]], _MATCH[1].split(), types)]
        library = match.get("library")
        if not isinstance(library, str):
            continue
        if library not in LIBRARIES:
            out.append(("match: library", f"{show(library)} is not one of {', '.join(LIBRARIES)}"))
            continue
        if library not in libraries:
            out.append(("match: library", f"{library} is not the library of any of the task's kinds"))
        if library == "path":
            out += [(f"match: {key}", "a path match needs it") for key in ("starts", "goals") if not match.get(key)]
            out += [(f"match: {key}", "a path match has none") for key in ("id", "platform", "section") if key in match]
        else:
            if "id" not in match:
                out.append(("match: id", f"a {library} match needs it"))
            out += [(f"match: {key}", f"a {library} match has none") for key in ("starts", "goals") if key in match]
        platform = match.get("platform")
        if isinstance(platform, str) and not PLATFORM.fullmatch(platform):
            out.append(("match: platform", "letters, digits, space, dot and dash only"))
        for key in ("id", "section", "starts", "goals"):
            values = [match[key]] if isinstance(match.get(key), str) else strings(match.get(key))
            if not all(TOKEN.fullmatch(value) for value in values):
                out.append((f"match: {key}", "letters, digits, dot, dash and colon only"))
    return out


def concern_kind(entry):
    """`reference` (a library of the family and an item ID), `word` (a plain subject word), or None for neither."""
    match = CONCERN_REF.fullmatch(entry)
    if match:
        return "reference" if match[1] in FAMILY_LIBRARIES or match[1] in FAMILY_ALIASES else None
    return "word" if CONCERN_WORD.fullmatch(entry) else None


def concern_problems(record):
    """[(key, what)] of a record's `concerns`: each entry a <library>:<ID> or a plain word, no entry twice."""
    entries = strings(record.get("concerns"))
    out = [("concerns", f"{show(entry)} is neither <library>:<id> of a library of the family nor a plain word")
           for entry in entries if concern_kind(entry) is None]
    if len(set(entries)) != len(entries):
        out.append(("concerns", "an entry is given twice"))
    return out


def _record_problems(kind, record, roles):
    """[(key, what)] of one record by itself."""
    required, optional = map(str.split, _KEYS[kind])
    types = dict(_TYPES)
    if kind == "task":
        types["kind"] = list
    out = _table_problems(record, required, optional, types)
    rid = record.get("id")
    if isinstance(rid, str) and not re.fullmatch(PREFIX[kind] + r"-[0-9]{2,4}", rid):
        out.append(("id", f"a {kind} is {PREFIX[kind]}-<2 to 4 digits>"))
    basis = record.get("basis")
    if isinstance(basis, str) and basis not in BASIS[kind]:
        out.append(("basis", f"{show(basis)} is not one of {', '.join(BASIS[kind])}"))
    if kind == "effect" and isinstance(record.get("kind"), str) and record["kind"] not in EFFECT_KINDS:
        out.append(("kind", f"not one of {', '.join(EFFECT_KINDS)}"))
    if kind == "task":
        values = strings(record.get("kind"))
        if "kind" in record and (not values or not set(values) <= set(TASK_KINDS)):
            out.append(("kind", f"one or more of {', '.join(TASK_KINDS)}"))
        words = record.get("statement")
        if isinstance(words, str) and words.split() and words.split()[0].lower() in _ARTICLES:
            out.append(("statement", "a task is written verb first, not starting with an article or a pronoun"))
        out += _match_problems(record)
    for key in ("role", "owner_role"):
        value = record.get(key)
        if key in optional + required and isinstance(value, str) and value not in roles.get("roles", {}):
            out.append((key, f"{show(value)} is not a role of roles.toml"))
    if kind == "effect":
        out += [("attack", f"{show(tag)} is not a pinned ATT&CK technique ID")
                for tag in strings(record.get("attack")) if tag not in attack_ids()]
    if kind in ("effect", "task"):
        out += concern_problems(record)
    out += [("csf", f"{show(tag)} is not shaped like a CSF outcome ID")
            for tag in strings(record.get("csf")) if not _CSF.fullmatch(tag)]
    if kind != "strategy":
        out += _measure_problems(kind, record)
    out += [("denied term", repr(term)) for term in sorted(_denied(record))]
    return out


def _supports_graph(chain):
    graph = {record_id(r): [] for r in chain["objective"]}
    for child, parent, _ in declarations(chain):
        if child in graph and parent.startswith("O-"):
            graph[child].append(parent)
    return {node: sorted(set(parents), key=sort_key) for node, parents in graph.items()}


def _reach(graph, start):
    seen, stack = set(), list(graph.get(start, []))
    while stack:
        node = stack.pop()
        if node in graph and node not in seen:
            seen.add(node)
            stack += graph[node]
    return seen


def _nesting_problems(chain):
    graph = _supports_graph(chain)
    reach = {node: _reach(graph, node) for node in graph}
    cycles = {tuple(sorted((m for m in reach[node] if node in reach[m]), key=sort_key))
              for node in graph if node in reach[node]}
    named = {node: label({"id": node}, "objective") for node in graph}
    out = [f"{named[cycle[0]]}: supports: a cycle among {', '.join(named[n] for n in cycle)}"
           for cycle in sorted(cycles)]
    if out:
        return out
    depth, left = {}, set(graph)
    while left:
        ready = [node for node in left if all(s in depth or s not in graph for s in graph[node])]
        for node in ready:
            depth[node] = 1 + max((depth[s] for s in graph[node] if s in depth), default=0)
        left -= set(ready)
    limit = CAPS["objective_depth"]
    return [f"{named[node]}: supports: objectives are nested {depth[node]} deep, more than {limit}"
            for node in sorted(depth, key=sort_key) if depth[node] > limit]


def _inferred_problems(chain, kind_of):
    """An inferred record hangs somewhere: a link from an existing record beneath it, or to one above it."""
    joined = {one for child, parent, _ in declarations(chain)
              if child in kind_of and parent in kind_of and may_link(kind_of[child], kind_of[parent])
              for one in (child, parent)}
    return [f"{label(r, kind)}: link: an inferred record needs a link from a record beneath it or to one above it"
            for kind in KINDS for r in chain[kind] if r.get("basis") == "inferred" and record_id(r) not in joined]


def _link_problems(chain, kind_of, effects):
    out = []
    for number, link in enumerate(chain.get("link", []), 1):
        child, parent = link.get("child"), link.get("parent")
        name = label({"id": child}, f"link number {number}")
        found = [(f"link: {key}", what) for key, what in _table_problems(link, *map(str.split, _LINK), {})]
        author = link.get("author")
        if isinstance(author, str) and not _PERSON_OR_MODEL.fullmatch(author):
            found.append(("link: author", "not person:<name> or model:<name>"))
        if isinstance(child, str) and isinstance(parent, str):
            if child not in kind_of or parent not in kind_of:
                found += [("link", f"{show(one)} is not a record of this chain")
                          for one in (child, parent) if one not in kind_of]
            elif not may_link(kind_of[child], kind_of[parent]):
                found.append(("link", f"{child} is a {kind_of[child]} and {parent} a {kind_of[parent]}; "
                                      "a link goes to a higher level"))
        out += [f"{name}: {key}: {what}" for key, what in found]
    parents = {}
    for child, parent, author in declarations(chain):
        if not by_model(author):                            # a suggestion invalidates nothing
            parents.setdefault(child, set()).add(parent)
    for record in chain["task"]:
        mine = parents.get(record_id(record), set())
        if mine and all(effects.get(p, {}).get("kind") == "undesired" for p in mine):
            out.append(f"{label(record, 'task')}: creates: a task creates at least one desired effect, "
                       "not only undesired ones")
    return out


def _target_table_problems(chain):
    out, seen = [], set()
    records = {record_id(r): r for kind in KINDS for r in chain[kind]}
    for number, entry in enumerate(chain.get("target", []), 1):
        rid, mid = entry.get("record"), entry.get("measure")
        name = label({"id": rid}, f"target number {number}")
        found = [(f"target: {key}", what) for key, what in _table_problems(entry, _TARGET[0].split(), [], {})]
        if isinstance(entry.get("by"), str) and not MODEL.fullmatch(entry["by"]):
            found.append(("target: by", "a suggested target is a model's: model:<name>"))
        if isinstance(rid, str) and rid not in records:
            found.append(("target: record", f"{show(rid)} is not a record of this chain"))
        elif isinstance(rid, str) and isinstance(mid, str):
            if mid not in [m.get("id") for m in tables(records[rid], "measure")]:
                found.append(("target: measure", f"{rid} has no measure {show(mid)}"))
            if (rid, mid) in seen:
                found.append(("target", f"two suggestions for the measure {show(mid)}"))
            seen.add((rid, mid))
        out += [f"{name}: {key}: {what}" for key, what in found]
    return out


def _conflict_problems(chain, kind_of):
    out, seen = [], set()
    for number, entry in enumerate(chain.get("conflict", []), 1):
        name = label(entry, f"conflict number {number}")
        found = _table_problems(entry, _CONFLICT[0].split(), [], {"between": list})
        cid, between, author = entry.get("id"), strings(entry.get("between")), entry.get("author")
        if isinstance(cid, str):
            if not re.fullmatch(r"C-[0-9]{2,4}", cid):
                found.append(("id", "a conflict is C-<2 to 4 digits>"))
            if cid in seen:
                found.append(("id", "used more than once"))
            seen.add(cid)
        if "between" in entry and (len(between) < 2 or len(set(between)) != len(between)):
            found.append(("between", "two or more different records"))
        found += [("between", f"{show(rid)} is not a record of this chain") for rid in between if rid not in kind_of]
        if isinstance(author, str) and not _PERSON_OR_MODEL.fullmatch(author):
            found.append(("author", "not person:<name> or model:<name>"))
        out += [f"{name}: {key}: {what}" for key, what in found]
    return out


def chain_problems(chain, roles):
    """The structural problems of a loaded chain, in a fixed order."""
    out = []
    kind_of = {record_id(r): kind for kind in KINDS for r in chain[kind]}
    effects = {record_id(r): r for r in chain["effect"]}
    for kind in KINDS:
        if len(chain[kind]) > CAPS["records_per_kind"]:
            return [f"{kind}: records: {len(chain[kind])} records, more than {CAPS['records_per_kind']}"]
    for kind in KINDS:
        for number, record in enumerate(chain[kind], 1):
            rid = record_id(record)
            name = label(record, f"{kind} number {number}")
            found = _record_problems(kind, record, roles)
            if kind in LINKS:
                key = LINKS[kind]
                for target in strings(record.get(key)):
                    if target not in kind_of:
                        found.append((key, f"{show(target)} is not a record of this chain"))
                    elif not may_link(kind, kind_of[target]):
                        found.append((key, f"{target} is a {kind_of[target]}; a {kind} {key} only a higher level"))
            out += [f"{name}: {key}: {what}" for key, what in found]
    return out + _inferred_problems(chain, kind_of) + _link_problems(chain, kind_of, effects) + _target_table_problems(chain) \
        + _conflict_problems(chain, kind_of) + _nesting_problems(chain)


def chain_warnings(chain):
    """What a reviewer must answer; wording cannot be judged by pattern alone."""
    return [f"{label(r, 'objective')}: statement: ways-and-means: an objective states a result, not how it is reached"
            for r in chain["objective"] if isinstance(r.get("statement"), str) and _WAYS.search(r["statement"])]


def _toml(path):
    try:
        return tomllib.loads(read_regular(path, MAX_FILE).decode("utf-8"))
    except RecursionError:
        raise Refused(f"{path.name!r}: nested too deeply") from None
    except ValueError as error:
        raise Refused(f"{path.name!r}: not TOML ({str(error)[:120]})") from None


def _origin_problems(name, suggested, data):
    """What may stand in chain/suggested.toml (what a model suggested, and what a person retyped of it) and what may
    stand only there."""
    out = []
    for kind in KINDS:
        values = data.get(kind)
        for record in values if isinstance(values, list) else []:
            if not isinstance(record, dict):
                continue
            who = label(record, kind)
            retyped = "was" in record and "was_author" in record and record.get("basis") == "asserted"
            quoted = record.get("basis") == "cited" and bool(MODEL.fullmatch(str(record.get("author", ""))))
            if suggested and not (record.get("basis") == "inferred" or quoted or retyped):
                out.append(f"{who}: basis: chain/{SUGGESTED} holds only a model's inferred or cited records and what a "
                           "person retyped of one")
            if not suggested and (record.get("basis") == "inferred" or "was" in record or "was_author" in record):
                out.append(f"{who}: basis: an inferred record stands only in chain/{SUGGESTED}, not in {name}")
    for table, who in (("link", "child"), ("conflict", "id")):
        values = data.get(table)
        for entry in values if suggested and isinstance(values, list) else []:
            if isinstance(entry, dict) and not MODEL.fullmatch(str(entry.get("author", ""))):
                out.append(f"{label({'id': entry.get(who)}, table)}: {table}: author: a {table} of chain/{SUGGESTED} "
                           "is a model's, model:<name>")
    return out


def load_chain(folder):
    """(every record of chain/*.toml by kind, each list sorted by ID; the problems of the files themselves)."""
    chain, problems, seen = {kind: [] for kind in (*KINDS, *EXTRA)}, [], {}
    try:
        where = subfolder(folder, "chain")
    except Refused as error:
        return chain, [str(error)]
    paths = sorted(where.glob("*.toml")) if where.is_dir() else []
    if len(paths) > MAX_FILES:
        return chain, [f"chain: over {MAX_FILES} files"]
    for path in paths:
        name = f"chain/{path.name!r}"
        try:
            data = _toml(path)
        except Refused as error:
            problems.append(f"chain: {error}")
            continue
        if data.pop("schema", None) != SCHEMAS["chain"]:
            problems.append(f"{name}: schema: not {SCHEMAS['chain']}")
            continue
        for key, value in data.items():
            if key not in chain or not isinstance(value, list) or not all(isinstance(v, dict) for v in value):
                problems.append(f"{name}: {show(key)}: not a [[strategy]], [[objective]], [[effect]], [[task]] or "
                                "[[link]] table")
                continue
            if key in _SUGGESTED_ONLY and path.name != SUGGESTED:
                problems.append(f"{name}: {key}: only chain/{SUGGESTED}, which code writes, holds [[{key}]] tables")
                continue
            for record in value:
                chain[key].append(record)
                if key in KINDS and record_id(record):
                    seen.setdefault(record_id(record), []).append(path.name)
        problems += _origin_problems(name, path.name == SUGGESTED, data)
    for rid in sorted(seen, key=sort_key):
        if len(seen[rid]) > 1:
            where = ", ".join(map(repr, sorted(seen[rid])))[:200]
            problems.append(f"{label({'id': rid}, show(rid))}: id: used more than once, in {where}")
    for kind in KINDS:
        for record in chain[kind]:
            for key in ("measure", "match"):            # the order of tables in a file means nothing
                if isinstance(record.get(key), list):
                    record[key].sort(key=canonical)
        chain[kind].sort(key=lambda r: (sort_key(record_id(r)), canonical(r)))
    for key in EXTRA:
        chain[key].sort(key=canonical)
    return chain, problems


def load_roles(folder):
    """(roles.toml with its defaults filled in; its problems). People confirm; a model is never a person."""
    out = {"synthetic": False, "forbid_remote_models": False, "roles": {}, "people": {}, "may_confirm": {}}
    problems = []

    def bad(where, what):
        problems.append(f"roles.toml: {where}: {what}")

    try:
        data = _toml(Path(folder) / "roles.toml")
    except Refused as error:
        return out, [f"roles.toml: {error}"]
    for key in sorted(set(data) - set(out)):
        bad(show(key), "unknown key")
    for key in ("synthetic", "forbid_remote_models"):
        if isinstance(data.get(key, False), bool):
            out[key] = data.get(key, False)
        else:
            bad(key, "not true or false")
    groups = {key: data.get(key, {}) for key in ("roles", "people", "may_confirm")}
    for key, value in groups.items():
        if not isinstance(value, dict):
            bad(key, "not a table")
            groups[key] = {}
    for name, role in groups["roles"].items():
        title = role.get("title") if isinstance(role, dict) else None
        if not TOKEN.fullmatch(name) or not isinstance(title, str) or set(role) - {"title", "skill"} \
                or text_problems("title", title) or _denied(role) \
                or ("skill" in role and not (isinstance(role["skill"], str) and TOKEN.fullmatch(role["skill"]))):
            bad(f"roles {show(name)}", "an ID of letters, digits, dot and dash with a title and an optional skill")
            continue
        out["roles"][name] = dict(role)
    for name, person in groups["people"].items():
        held = person.get("roles") if isinstance(person, dict) else None
        if not PERSON.fullmatch(name) or not isinstance(held, list) or set(person) != {"roles"} \
                or not all(isinstance(h, str) and h in out["roles"] for h in held):
            bad(f"people {show(name)}", "a person's name (a.rivera) with roles that roles.toml lists")
            continue
        out["people"][name] = {"roles": list(held)}
    every = sorted(out["roles"])
    out["may_confirm"] = {"strategy": ["leader", "policy-owner"], "objective": ["leader", "policy-owner"],
                          "effect": every, "task": every}
    for kind, held in groups["may_confirm"].items():
        if kind not in KINDS or not isinstance(held, list) or not all(isinstance(h, str) for h in held):
            bad(f"may_confirm {show(kind)}", "a level with a list of role IDs")
            continue
        out["may_confirm"][kind] = list(held)
    return out, problems
