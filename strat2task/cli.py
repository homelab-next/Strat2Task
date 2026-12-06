"""The command line. Exit 0; 1 for a failed check or a refusal; 2 for usage it does not know.

The strategy folder is --data, else S2T_DATA, else the invented example in the package, which is only read.
"""

import argparse
import datetime
import os
import sys
from pathlib import Path

from . import ask, catalogue, confirm, documents, export_case, export_path, gaps, links, match, migrate, outcome, prompt, questions, render, sources, status, suggest, tasking
from .chain import Chain
from .checks import label as checks_label, show, strings, tables
from .model import CHAIN_STATUS, GAP_TYPES, KINDS, LEVELS, Refused, dumps, sort_key

PACKAGE = Path(__file__).resolve().parent
EXAMPLE = PACKAGE / "data" / "example"
CHAIN_FILES = {"strategy": "strategy", "objective": "objectives", "effect": "effects", "task": "tasks"}

TEMPLATES = {
    "strategy": '''schema = "s2t-chain/1"

# [[strategy]]
# id        = "S-01"
# statement = "words quoted literally from a source line"
# basis     = "cited"                 # cited | asserted (then: by = "person:<name>", no at)
# at        = ["S1:L3"]
# owner_role = "leader"
''',
    "objective": '''schema = "s2t-chain/1"

# [[objective]]
# id        = "O-01"
# supports  = ["S-01"]
# statement = "one result to reach, with no ways or means"
# basis     = "proposed"              # cited | asserted | proposed
# author    = "person:a.rivera"
''',
    "effect": '''schema = "s2t-chain/1"

# [[effect]]
# id        = "E-01"
# supports  = ["O-01"]
# kind      = "desired"               # desired | undesired
# statement = "a condition that can be observed"
# basis     = "proposed"
# author    = "person:a.rivera"
#
# [[effect.measure]]
# id        = "a-measure"
# kind      = "moe"
# question  = "what do we want to know?"
# indicator = "what is counted, and when"
# target    = "0"                     # optional; never a model's
# target_by = "person:a.rivera"       # or a source line that holds the number
# recorded_by = "case:a-measure"      # optional
''',
    "task": '''schema = "s2t-chain/1"

# [[task]]
# id        = "T-01"
# creates   = ["E-01"]
# statement = "Verb first: the piece of work."
# role      = "PD-WRL-006"            # an ID of roles.toml
# kind      = ["hunt"]                # hunt respond investigate route harden assess other
# basis     = "proposed"
# author    = "person:a.rivera"
#
# [[task.measure]]
# id        = "a-measure"
# kind      = "mop"
# question  = "was it done?"
# indicator = "what is counted, and when"
#
# [[task.match]]
# library   = "hunt"
# id        = "T1053.005"
''',
}
ROLES_TEMPLATE = '''# synthetic = true            # only for an invented strategy

# [roles."leader"]
# title = "Leader"

# [people."a.rivera"]
# roles = ["leader"]
'''


def _writable(folder):
    if folder.resolve() == PACKAGE or PACKAGE in folder.resolve().parents:
        raise Refused("the packaged example is only read; copy it, or name your folder with --data or S2T_DATA")
    return folder


def _persons(command):
    """The one gate of every command that records a person's decision: only a person at a terminal gets past it. No
    flag, variable or file opens it; a host that signs people in calls the library, not this."""
    if not _terminal():
        raise Refused(f"{command} records a person's decision, so it runs only for a person at a terminal; an agent "
                      'reads with "s2t questions --json" and proposes with "s2t suggest"')


def _loaded(folder, rid=None):
    """The chain; with rid, refused when it or something above it fails a check."""
    chain = Chain(folder)
    if rid is not None:
        problems = chain.problems_of(rid)
        if problems:
            raise Refused(f"{rid} is not served, it or something above it fails a check: " + "; ".join(problems[:5]))
    return chain


DECIDING = ("authority", "issued", "replaces")         # what a conflict's winner is computed from


def _ranks(args):
    """These decide which side of a conflict prevails, so only a listed person at a terminal gives them."""
    for key in DECIDING:
        if getattr(args, key) is not None:
            _persons(f"--{key}")
            confirm.person(Chain(args.data).roles, _who(args))


def _intake(args):
    _ranks(args)
    manifest = sources.intake(_writable(args.data), args.files, **_said(args))
    for entry in manifest["sources"]:
        print(f"{entry['id']}  {entry.get('sha256', 'not brought in')[:14]}  {entry['name']}")
    return 0


def _said(args):
    """What the command line says about a document; a flag not given is not said."""
    return {key: getattr(args, key) for key in sources.DESCRIBED if getattr(args, key, None) is not None}


def _document(args):
    _ranks(args)
    folder = _writable(args.data)
    if args.id == "add":
        source_id = documents.add_link(folder, args.link, args.level, args.title)
    else:
        source_id = args.id
        documents.set(folder, source_id, **_said(args))
    print(f"{source_id}: {documents.state(sources.load_manifest(folder), source_id)}")
    return 0


def _documents(args):
    for row in documents.listing(Chain(args.data)):
        if not row["documents"]:
            print(f"{row['level']}: no document")
            continue
        print(f"{row['level']}:")
        for one in row["documents"]:
            words = one["title"] or one["name"]
            version = f" version {one['version']}" if one["version"] else ""
            rank = "not set" if one["authority"] is None else one["authority"]
            print(f"  {one['id']}  {words}{version}  [{one['state']}; authority {rank}; "
                  f"cited by {one['cited']}]")
    return 0


def _recite(args):
    folder = _writable(args.data)
    found = documents.recite(Chain(folder))
    documents.recite_write(folder, found)
    for one in found:
        end = f"carried to {one['to']}" if one["to"] else "not carried: the current version does not hold the words"
        print(f"{one['id']}  {one['from']}  {end}")
    if not found:
        print("no record cites a superseded document")
    return 0


def _new(args):
    folder = _writable(args.data)
    folder.mkdir(parents=True, exist_ok=True)
    where = sources.subfolder(folder, "chain", make=True)
    wanted = [(where / f"{CHAIN_FILES[kind]}.toml", TEMPLATES[kind]) for kind in KINDS]
    for path, text in [*wanted, (folder / "roles.toml", ROLES_TEMPLATE)]:
        if path.exists() or path.is_symlink():
            print(f"kept     {path.relative_to(folder)}")
        else:
            sources.write_text(path, text)
            print(f"written  {path.relative_to(folder)}")
    return 0


def _check(args):
    chain = Chain(args.data)
    for line in chain.problems:
        print(line)
    for line in [*chain.warnings, *outcome.read(args.data)[1]]:
        print(f"warning: {line}")
    if not chain.problems:
        print("clean")
    return 1 if chain.problems else 0


def _confirm(args):
    _persons("confirm")
    folder = _writable(args.data)
    ids = list(args.ids)
    if args.subtree:
        chain, records = Chain(folder), status.records(folder)
        for given in args.ids:
            chain.record(given)
        ids = list(args.ids) + [rid for given in args.ids for rid in links.beneath(chain, records, given)]
    added = confirm.add(folder, ids, args.by, args.date, subtree=args.subtree)
    chain = Chain(folder)
    for rid in added:
        for measure, value, by in chain.covered_targets(rid):
            print(f"  {rid} target {measure}: {value} ({by})")
    print(f"confirmed by {args.by}: {', '.join(added)}" if added else "nothing new to confirm")
    return 0


def _review(args):
    if not str(args.by).startswith("model:"):       # a model's review is nobody's decision: it changes no status
        _persons("review")
    folder = _writable(args.data)
    confirm.review(folder, args.id, args.by, args.date, args.verdict, args.notes)
    print(f"review recorded; {args.id} is {status.reason(Chain(folder), status.records(folder), args.id)}")
    return 0


def _link(args):
    _persons("link")
    folder = _writable(args.data)
    confirm.person(Chain(folder).roles, _who(args))     # the file names nobody; a person of roles.toml still must
    if links.declare(folder, args.child, args.parent):
        print(f"declared in chain/links.toml: {args.child} -> {args.parent}; not confirmed")
    else:
        print(f"already declared: {args.child} -> {args.parent}")
    return 0


def _suggest(args):
    added = suggest.add(_writable(args.data), suggest.parse(args.file))
    print("\n".join(["added to chain/suggested.toml, not accepted:", *added]) if added else "nothing new to add")
    return 0


def _questions(args):
    found = questions.queue(args.data, args.kind and [args.kind], args.under)
    if args.json:
        print(dumps(found), end="")
        return 0
    by_key = {q["key"]: q for q in found["questions"]}
    print(f"status: {found['left']} questions open, {found['answered']} answered | a person answers them: s2t ask")
    for group in found["groups"]:
        more = f", {group['more']} more" if group["more"] else ""
        print(f"{group['kind']} under {group['group']}: {len(group['shown'])} shown{more}")
        for key in group["shown"]:
            print(f"  {key}  {by_key[key]['text']}")
            for line in by_key[key]["context"]:
                print(f"      {line}")
    return 0


def _terminal():
    """Whether a person is plausibly at both ends. A guard against accident, not against a faked terminal."""
    return sys.stdin.isatty() and sys.stdout.isatty()


def _who(args):
    """--by, else S2T_BY, else the only person of roles.toml."""
    by = args.by or os.environ.get("S2T_BY")
    if by:
        return by
    people = sorted(Chain(args.data).roles["people"])
    if len(people) != 1:
        raise Refused("who are you? give --by NAME or set S2T_BY")
    return people[0]


def _ask(args):
    if not _terminal():
        raise Refused('answers are a person\'s: read the questions with "s2t questions --json", propose with '
                      '"s2t suggest"')
    folder = _writable(args.data)
    if args.sheet:
        print(f"{len(ask.sheet(folder, args.sheet))} open questions written to {Path(args.sheet).name}")
        return 0
    by = _who(args)
    date = args.date or datetime.date.today().isoformat()          # the one place a clock is read
    if args.apply:
        result = ask.apply(folder, args.apply, by, date, input, print)
        print(f"{result['applied']} applied, {result['not_open']} not open, {result['refused']} left out")
        return 0
    ask.run(folder, by, date, input, print, args.kind and [args.kind], args.under, args.limit)
    return 0


def _migrate(args):
    folder = _writable(args.data)
    if args.carry:
        return _carry(args, folder)
    lines = migrate.run(folder)
    print("\n".join(["migrated (exact):", *lines]) if lines else "nothing to migrate")
    waiting = migrate.pending(folder)
    if waiting:
        print("made before targets were part of a confirmation, so not counted until that person carries them "
              "(s2t migrate --carry) or confirms again:")
        for one in waiting:
            print(f"  {migrate.line(one)}")
    return 0


def _carry(args, folder):
    """A person says again, with the targets as they are now, what they confirmed or reviewed without them."""
    _persons("migrate --carry")
    by = _who(args)
    confirm.person(Chain(folder).roles, by)
    waiting = migrate.pending(folder, by)
    if not waiting:
        print(f"nothing of {by} waits to be carried")
        return 0
    for one in waiting:
        print(f"  {migrate.line(one)}")
    print("type y to carry these onto the targets as they are now:")
    try:
        said = input().strip()
    except EOFError:
        said = ""
    if said != "y":
        print("nothing carried")
        return 0
    print(f"{len(migrate.carry(folder, by))} carried as {by}")
    return 0


def _suggested(chain, records, rid):
    """The targets of a record that a model had a hand in, each as every output words it."""
    out = ""
    for measure in tables(chain.record(rid), "measure"):
        held = render.record_measure(chain, records, rid, measure)
        if held["target_state"] in ("suggested", "skipped") or held["suggested_by"]:
            out += f" | {measure['id']}: {prompt.target_text({**held, 'why': None})}"
    return out


def _list(args):
    chain = Chain(args.data)
    records = status.records(args.data)
    for rid in chain.ids(args.level):
        record = chain.record(rid)
        if args.role and args.role not in (record.get("role"), record.get("owner_role")):
            continue
        found = status.of(chain, records, rid)
        if args.status and found != args.status:
            continue
        words = "(not served: it fails a check)" if found == "invalid" else record["statement"]
        if found != "invalid":
            words += render.record_label(chain, records, rid) + _suggested(chain, records, rid)
        print(f"{checks_label({'id': rid}, show(rid))}  {chain.kind(rid):9}  {found:9}  {words}")
    return 0


def basis_of(record):
    """How a record's statement is held up: its source lines, a person, or nobody yet."""
    basis = record.get("basis")
    if basis == "cited":
        return f"cited {', '.join(strings(record.get('at')))}"
    if basis == "asserted":
        return f"asserted by {str(record.get('by')).removeprefix('person:')}"
    return str(basis)


def _trace(args):
    chain = _loaded(args.data, args.id)
    records = status.records(args.data)
    above = [args.id, *chain.ancestors(args.id)]
    for rid in above:
        if chain.problems_of(rid):
            print(f"{checks_label({'id': rid}, show(rid))}  {chain.kind(rid):9}  invalid    (not served: it fails a check)")
            continue
        record = chain.record(rid)
        label = status.label(chain, records, records["answers"], rid)
        basis = ", ".join(one for one in [basis_of(record), label, *documents.notes(chain, rid)] if one)
        states = [links.state(chain, records, child, rid) for child in above if rid in chain.parents(child)]
        link = "" if not states or "confirmed" in states else f"  [link {states[0]}]"
        print(f"{rid}  {chain.kind(rid):9}  {status.of(chain, records, rid):9}  {record['statement']}  ({basis}){link}")
    return 0


def _weakest(found):
    return min(found, key=CHAIN_STATUS.index, default="proposed")


class _Matched:
    """The chain, its snapshots, matches and gaps, read once; the first line of every answer about them."""

    def __init__(self, args, tasks=None):
        self.chain = Chain(args.data)
        if self.chain.problems:
            print("status: invalid (chain)")
            for line in self.chain.problems:
                print(line)
            raise Refused("the chain fails its checks and is not matched")
        self.catalogues = catalogue.load(args.data)
        self.matches = match.resolve(self.chain, self.catalogues)
        self.records = gaps.read(args.data)
        self.states = status.records(args.data)
        self.gaps = gaps.build(self.chain, self.catalogues, self.matches, self.records["accept"], self.states)
        found = [status.of(self.chain, self.states, rid) for rid in tasks or self.chain.ids("task")]
        print(f"status: {_weakest(found)} (chain, weakest task) | gaps: {len(self.gaps)}")
        for line in self.catalogues.problems:
            print(f"not loaded: {line}")
        self.code = 1 if self.catalogues.problems else 0


def match_line(entry):
    """One resolved match, in its library's words."""
    if entry["library"] == "path":
        what, state = f"{','.join(entry['starts'])} -> {','.join(entry['goals'])}", f"route {entry['route']}"
    else:
        what, state = entry["id"] + (f" {entry['platform']}" if entry["platform"] else ""), entry["status"]
    return f"{entry['library']} {what}: {state} (snapshot {entry['taken']})"


def _match(args):
    if args.id and Chain(args.data).kind(args.id) != "task":
        raise Refused(f"{args.id} is not a task; only tasks are matched")
    found = _Matched(args, [args.id] if args.id else None)
    for task in [args.id] if args.id else found.chain.ids("task"):
        for entry in found.matches[task]:
            sections = f" [{', '.join(entry['sections'])}]" if entry["sections"] else ""
            print(f"{task}  {match_line(entry)}{sections}")
        mine = [g["id"] for g in found.gaps if g["task"] == task]
        if not found.matches[task]:
            print(f"{task}  no match (gaps: {', '.join(mine) or 'none'})")
        elif mine:
            print(f"{task}  gaps: {', '.join(mine)}")
    return found.code


def gap_line(gap):
    library = f" {gap['library']}" if gap["library"] else ""
    wanted = f" ({gap['wanted']})" if gap["wanted"] else ""
    above = f" \u2014 under {', '.join(gap['serves'])}" if gap["serves"] else ""
    return f"{gap['task']} {gap['type']}{library}{wanted}{above}"


def _gaps(args):
    found = _Matched(args)
    states = found.states
    for rid in gaps.unserved(found.chain, found.gaps, states):
        label = render.record_label(found.chain, states, rid)
        print(f"unserved: {rid} {found.chain.record(rid)['statement']}{label}")
    loose = False
    for gap in gaps.rank(found.gaps, found.chain, states):
        if args.type and gap["type"] != args.type:
            continue
        untraced = gap["type"] not in gaps.MEASURE_GAPS + gaps.CHAIN_GAPS \
            and gaps.untraced(found.chain, states, gap["task"])
        if untraced and not loose:
            print("not traced to a strategy:")
        elif loose and not untraced:
            print("the rest:")
        loose = untraced
        taken = gap["accepted"]
        mark = f"  [accepted by {taken['by']}, review by {taken['review_by']}]" if taken else ""
        print(f"{gap['id']} {gap_line(gap)}{mark}")
        print(f"    {gap['why']}")
        for entry in found.records["note"]:
            if gaps.key_of(entry) == gaps.key_of(gap):
                print(f"    note {entry['by']} {entry['date']}: {entry['text']}")
    for name in ("accept", "note"):
        for entry in gaps.unused(found.gaps, found.records[name]):
            print(f"unused {name} record: {show(entry['task'])} {show(entry['type'])} {show(entry['wanted'])}")
    return found.code


def _gap(args):
    _persons(f"gap {args.action}")
    folder = _writable(args.data)
    found = _Matched(args)
    gap = next((g for g in found.gaps if g["id"] == args.gap), None)
    if gap is None:
        raise Refused(f"no gap {show(args.gap)} now; see s2t gaps")
    if args.action == "accept":
        gaps.accept(folder, gaps.key_of(gap), args.by, args.date, args.why, args.review_by)
    else:
        gaps.note(folder, gaps.key_of(gap), args.by, args.date, args.text)
    print(f"{args.action} recorded: {gap_line(gap)}")
    return found.code


def _coverage(args):
    found = _Matched(args)
    chain = found.chain
    nothing = set(gaps.unserved(chain, found.gaps, found.states))
    for rid in chain.ids("strategy") + chain.ids("objective"):
        tasks = gaps.beneath(chain, rid, found.states)
        matched = sum(any(not m["weak"] for m in found.matches[t]) for t in tasks)
        print(f"{rid}: {len(tasks)} tasks, {matched} matched, {len(tasks) - matched} gaps")
        if rid in nothing:
            print("  unserved")
        below = set(chain.subtree(rid))
        silent = sorted((g for g in found.gaps if g["type"] == "not-recorded" and g["task"] in below),
                        key=lambda g: (sort_key(g["task"]), g["wanted"]))
        names = ", ".join(f"{g['task']} {g['wanted']}" for g in silent) or "none"
        print(f"  measures not recorded: {names}")
    _rooted(chain, found.states)
    return found.code


def _rooted(chain, states):
    found = gaps.rooted(chain, states)
    loose = found["untraced_tasks"]
    print(f"not traced to a strategy: {len(loose)} task{'' if len(loose) == 1 else 's'} ({', '.join(loose) or 'none'})")
    counts = "; ".join(f"{row['kind']} {row['rooted']} of {row['records']}" for row in found["rooted"])
    print(f"rooted in a confirmed strategy: {counts}")
    print(f"levels with no document: {', '.join(found['levels_without_a_document']) or 'none'}")


def _task_id(chain, given):
    rid = given.removeprefix("TK-")
    if chain.kind(rid) != "task":
        raise Refused(f"{rid} is not a task; only a task has a tasking")
    return rid


def _snapshots(folder):
    """The snapshots, refused when any file is not loaded: a tasking says nothing about half of them."""
    found = catalogue.load(folder)
    if found.problems:
        raise Refused("; ".join(found.problems[:5]))
    return found


def _built(folder, chain, catalogues, tasks):
    """The taskings of these tasks, each passed by the independent linter. The records are read once to build and once
    to look, however many tasks there are."""
    states, looked, out = tasking.records(folder), tasking.records(folder), []
    for task in tasks:
        one = tasking.build(chain, states, catalogues, task)
        wrong = tasking.problems(one, chain, catalogues, looked)
        if wrong:
            raise Refused(f"TK-{task} does not pass its linter: " + "; ".join(wrong[:5]))
        out.append(one)
    return out


def _elsewhere(args):
    """--out as a path that nothing is read from: not the packaged example, not the chain's own folders."""
    out = Path(args.out)
    if out.is_symlink():
        raise Refused("--out is a link")
    where, data = _writable(out).resolve(), args.data.resolve()
    if any(where == data / name or data / name in where.parents
           for name in ("sources", "chain", "records", "catalogues")):
        raise Refused("--out is a folder the chain is read from")
    return out


def _out_folder(args):
    if args.out is None:
        return sources.subfolder(_writable(args.data), "taskings", make=True)
    out = _elsewhere(args)
    out.mkdir(parents=True, exist_ok=True)
    return out


def _tasking(args):
    if (args.id is None) != args.all:
        print("usage: s2t tasking ID | --all [--out DIR]", file=sys.stderr)
        return 2
    chain, catalogues = Chain(args.data), _snapshots(args.data)
    if chain.problems:
        raise Refused("the chain fails its checks: " + "; ".join(chain.problems[:5]))
    tasks = chain.ids("task") if args.all else [_task_id(chain, args.id)]
    built = _built(args.data, chain, catalogues, tasks)
    if not args.all and args.out is None:
        print(dumps(built[0]), end="")
        return 0
    out = _out_folder(args)
    for one in built:                       # every target is looked at before any is written
        for name in (f"{one['id']}.json", f"{one['id']}.md"):
            if (out / name).is_symlink():
                raise Refused(f"{name} is a link, so nothing is written")
    for one in built:
        sources.write_text(out / f"{one['id']}.json", dumps(one))
        sources.write_text(out / f"{one['id']}.md", render.markdown(one))
        print(render.header(one) + f" | written {one['id']}")
    return 0


def _export(args):
    chain, catalogues = Chain(args.data), _snapshots(args.data)
    task = _task_id(chain, args.id)
    _loaded(args.data, task)
    one = _built(args.data, chain, catalogues, [task])[0]
    if args.executor == "path":
        print(dumps(export_path.body(one)), end="")
        print(export_path.command(one))
        for line in export_path.report(one):
            print(line, file=sys.stderr)
        return 0
    for path in export_case.write(one, _elsewhere(args), args.allow_repo):
        print(f"written  {path.name}")
    for line in export_case.report(one):
        print(line)
    return 0


def _recorded(chain, folder):
    """The history of a measure: a task's from its own tasking, an effect's from every tasking beneath it."""
    found = outcome.read(folder)[0]

    def history(record, measure_id):
        beneath = [record, *chain.descendants(record)] if found else []
        return outcome.values(found, measure_id, {f"TK-{one}" for one in beneath if chain.kind(one) == "task"})

    return history


def _outcome(args):
    chain, catalogues = Chain(args.data), _snapshots(args.data)
    if args.action == "new":
        task = _task_id(chain, args.id)
        _loaded(args.data, task)
        print(dumps(outcome.blank(_built(args.data, chain, catalogues, [task])[0])), end="")
        return 0
    if args.action == "hunt":
        return _hunt_outcome(args, chain, catalogues)
    data = outcome.parse(Path(args.file))
    wanted = data.get("tasking") if isinstance(data, dict) else None
    one, wrong = None, []
    if isinstance(wanted, str) and wanted.startswith("TK-"):
        task = _task_id(chain, wanted)
        _loaded(args.data, task)
        one = _built(args.data, chain, catalogues, [task])[0]
        wrong = outcome.problems(data, one)
    else:
        wrong = ["tasking: missing, or not TK-<task id>"]
    for line in wrong:
        print(line)
    if not wrong:
        note = outcome.stale(data, one)
        print(f"note: {note}" if note else "clean")
    return 1 if wrong else 0


def _hunt_outcome(args, chain, catalogues):
    record = outcome.hunt_record(Path(args.file))
    if chain.problems:
        raise Refused("the chain fails its checks: " + "; ".join(chain.problems[:5]))
    found = outcome.hunt_join(record, _built(args.data, chain, catalogues, chain.ids("task")))
    for one in found:
        which = "this plan" if one["same_plan"] else "another version of this plan"
        print(f"{one['tasking']}: asked for {which}; disposition {record['disposition']}")
    if not found:
        print(f"no tasking of this chain asked for a hunt of {record['technique']} on {record['platform'].lower()}")
    return 0 if found else 1


def _get(args):
    chain, catalogues = Chain(args.data), _snapshots(args.data)
    if args.id.startswith("TK-"):
        task = _task_id(chain, args.id)
        _loaded(args.data, task)
        one = _built(args.data, chain, catalogues, [task])[0]
        print(render.text(one, args.section, _recorded(chain, args.data)), end="")
        return 0
    chain = _loaded(args.data, args.id)
    if args.section not in render.RECORD_SECTIONS:
        raise Refused(f"a chain record has no section {args.section}; ask for the tasking, TK-<task id>")
    records = gaps.read(args.data)
    found = gaps.build(chain, catalogues, match.resolve(chain, catalogues), records["accept"])
    print(render.record_text(chain, status.records(args.data), found, args.id, args.section,
                             _recorded(chain, args.data)), end="")
    return 0


def _parser():
    top = argparse.ArgumentParser(prog="s2t", description="From a strategy to taskings. It takes no action.")
    top.add_argument("--data", help="the strategy folder (also S2T_DATA)")
    commands = top.add_subparsers(dest="command", required=True)

    def command(name, run, help):
        one = commands.add_parser(name, help=help)
        one.set_defaults(run=run)
        return one

    taken = command("intake", _intake, "copy source documents in")
    taken.add_argument("files", nargs="+")
    described = command("document", _document, "describe a document (ID), or record a linked one (add)")
    described.add_argument("id", help="S<n>, or add")
    described.add_argument("--link", help="where the document lives; never opened")
    for one in (taken, described):
        one.add_argument("--level", choices=LEVELS)
        one.add_argument("--title")
        one.add_argument("--version")
        one.add_argument("--issued", help="YYYY-MM-DD; a person's")
        one.add_argument("--replaces", help="the source this is a newer version of; a person's")
        one.add_argument("--authority", type=int, help="1 to 9: whose word carries when two disagree; a person's")
        one.add_argument("--by", help="who you are, with --authority, --issued or --replaces (also S2T_BY, or the only person of "
                                      "roles.toml)")
    command("documents", _documents, "the documents of each level, and the levels that have none")
    command("recite", _recite, "carry citations to a newer version where the same words stand")
    command("new", _new, "commented templates to fill in by hand")
    command("check", _check, "check the chain")
    confirmed = command("confirm", _confirm, "record who stands behind records, by hash")
    confirmed.add_argument("ids", nargs="+")
    confirmed.add_argument("--subtree", action="store_true", help="and everything beneath")
    reviewed = command("review", _review, "record a second pair of eyes on a record")
    reviewed.add_argument("id")
    for one in (confirmed, reviewed):
        one.add_argument("--by", required=True)
        one.add_argument("--date", required=True, help="YYYY-MM-DD")
    reviewed.add_argument("--verdict", required=True, choices=confirm.VERDICTS)
    reviewed.add_argument("--notes", required=True)
    linked = command("link", _link, "declare that a record serves a higher one (chain/links.toml)")
    linked.add_argument("child")
    linked.add_argument("parent")
    linked.add_argument("--by", help="who you are (also S2T_BY, or the only person of roles.toml)")
    command("suggest", _suggest, "add what a model suggests, labelled, to chain/suggested.toml").add_argument("file")
    asked = command("questions", _questions, "the open questions; reads only")
    asked.add_argument("--json", action="store_true", help="as data, for a program to read")
    asked.add_argument("--kind", choices=questions.QUESTION_KINDS)
    asked.add_argument("--under", help="only what concerns this record or something beneath it")
    prompted = command("ask", _ask, "the open questions one at a time, for a person at a terminal")
    prompted.add_argument("--by", help="who you are (also S2T_BY, or the only person of roles.toml)")
    prompted.add_argument("--date", help="YYYY-MM-DD, else today")
    prompted.add_argument("--kind", choices=questions.QUESTION_KINDS)
    prompted.add_argument("--under", help="only what concerns this record or something beneath it")
    prompted.add_argument("--limit", type=int, help="stop after this many")
    modes = prompted.add_mutually_exclusive_group()
    modes.add_argument("--sheet", help="write the questions to this file, to fill in an editor")
    modes.add_argument("--apply", help="apply a filled sheet, after showing what it would do")
    moved = command("migrate", _migrate, "write older confirmations as own-hash and link confirmations, exactly")
    moved.add_argument("--carry", action="store_true",
                       help="a person's: carry your confirmations of scheme 2 onto the targets as they are now")
    moved.add_argument("--by", help="who you are, with --carry (also S2T_BY, or the only person of roles.toml)")
    listed = command("list", _list, "the records that match")
    listed.add_argument("--level", choices=KINDS)
    listed.add_argument("--role")
    listed.add_argument("--status", choices=CHAIN_STATUS)
    command("trace", _trace, "a record and everything above it").add_argument("id")
    command("match", _match, "what the snapshots hold for each task").add_argument("id", nargs="?")
    command("gaps", _gaps, "what nothing does, worst first").add_argument("--type", choices=GAP_TYPES)
    command("coverage", _coverage, "per strategy and objective: matched, gaps, measures not recorded")
    written = command("tasking", _tasking, "write the tasking of a task, or of all")
    written.add_argument("id", nargs="?")
    written.add_argument("--all", action="store_true")
    written.add_argument("--out", help="a folder for JSON and Markdown (--all: default <data>/taskings)")
    targets_ = command("export", _export, "files for an executor, in a folder you name").add_subparsers(
        dest="executor", required=True)
    for_case = targets_.add_parser("case", help="a CASE objective manifest and the arguments of a case")
    for_case.add_argument("id", help="a task, or TK-<task id>")
    for_case.add_argument("--out", required=True, help="a folder outside every repository")
    for_case.add_argument("--allow-repo", action="store_true", help="write into a repository: an invented example only")
    targets_.add_parser("path", help="print the body of PATH's explore request and its command line").add_argument(
        "id", help="a task, or TK-<task id>")
    runs = command("outcome", _outcome, "what a run of a tasking recorded; reads only").add_subparsers(
        dest="action", required=True)
    runs.add_parser("new", help="print an s2t-outcome/1 of a task to fill in").add_argument("id")
    runs.add_parser("check", help="check a filled one; it is saved by putting it in records/outcomes/").add_argument(
        "file")
    runs.add_parser("hunt", help="which taskings asked for the hunt a hunt-outcome/1 reports").add_argument("file")
    one = command("get", _get, "one section of a record or a tasking")
    one.add_argument("id", help="a chain record, or TK-<task id>")
    one.add_argument("--section", choices=render.SECTIONS, default="summary")
    actions = command("gap", _gap, "a person's record on one gap").add_subparsers(dest="action", required=True)
    accepted = actions.add_parser("accept", help="accept it until a date; it stays listed")
    accepted.add_argument("--why", required=True)
    accepted.add_argument("--review-by", required=True, help="YYYY-MM-DD")
    noted = actions.add_parser("note", help="put a line of evidence on it")
    noted.add_argument("--text", required=True)
    for one in (accepted, noted):
        one.add_argument("gap", help="G-0001, as s2t gaps numbers it now")
        one.add_argument("--by", required=True)
        one.add_argument("--date", required=True, help="YYYY-MM-DD")
    return top


def main(argv=None):
    try:
        args = _parser().parse_args(argv)
    except SystemExit as stop:
        return stop.code if isinstance(stop.code, int) else 2
    args.data = Path(args.data or os.environ.get("S2T_DATA") or EXAMPLE)
    try:
        return args.run(args)
    except Refused as error:
        print(f"refused: {error}", file=sys.stderr)
    except OSError as error:
        name = show(Path(error.filename).name) if isinstance(error.filename, str) else "a file"
        print(f"refused: {name}: {error.strerror}", file=sys.stderr)
    return 1
