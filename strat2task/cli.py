"""The command line. Exit 0; 1 for a failed check or a refusal; 2 for usage it does not know.

The strategy folder is --data, else S2T_DATA, else the invented example in the package, which is only read.
"""

import argparse
import datetime
import os
import re
import sys
import traceback
from pathlib import Path

from . import (adapters, ask, brief, confirm, context, context_cli, contract, describe, documents, draft, export_case, export_path, gaps, links,
               llm, migrate, outcome, phase_cli, questions, render, reply, sources, status, suggest)
from .chain import Chain
from .checks import show
from .model import CHAIN_STATUS, GAP_TYPES, KINDS, LEVELS, Refused, UnknownId, UnknownSection, dumps, sort_key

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


DECIDING = ("authority", "issued", "replaces")         # what a conflict's winner is computed from


def _ranks(args):
    """These decide which side of a conflict prevails, so only a listed person at a terminal gives them."""
    for key in DECIDING:
        if getattr(args, key) is not None:
            _persons(f"--{key}")
            confirm.person(Chain(args.data).roles, _who(args))


def _intake(args):
    _ranks(args)
    folder = _writable(args.data)
    before = {entry["id"] for entry in sources.load_manifest(folder)["sources"]}
    manifest = sources.intake(folder, args.files, **_said(args))
    for entry in manifest["sources"]:
        print(f"{entry['id']}  {entry.get('sha256', 'not brought in')[:14]}  {entry['name']}")
    older = {}
    for entry in manifest["sources"]:
        if entry["id"] not in before and entry["name"] in older and "replaces" not in entry:
            print(f"note: {entry['id']} has the name of {older[entry['name']]} and other content; if it is a newer "
                  f"version, say so: s2t document {entry['id']} --replaces {older[entry['name']]}, then s2t recite")
        older[entry["name"]] = entry["id"]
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


def _say(args, found):
    """The text form of a reading command, or with --json its library-answer/1."""
    if getattr(args, "json", False):
        emit(found.document())
    else:
        print(found.text, end="")
    return found.code


def emit(document):
    """Written as UTF-8 whatever the locale says."""
    text, binary = contract.dumps(document), getattr(sys.stdout, "buffer", None)
    if binary is None:
        sys.stdout.write(text)
    else:
        sys.stdout.flush()
        binary.write(text.encode("utf-8"))
        binary.flush()


def _describe(args):
    if not args.json:
        print("usage: s2t describe --json", file=sys.stderr)
        return 2
    emit(describe.build())
    return 0


def _check(args):
    return _say(args, reply.check(args.data))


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


def _draft(args):
    asked = brief.build(args.data, args.mode, getattr(args, "id", None), getattr(args, "level", None),
                        getattr(args, "down_to", None), args.source or ())
    family = context_cli.family_dir(args.context)
    wanted = context_cli.draft_defaults(family)        # a flag wins; a private folder's file comes next
    url = args.base_url or wanted.get("base_url") or llm.DEFAULT_BASE_URL
    token_env = args.token_env if args.token_env is not None else wanted.get("token_env")
    # naming a private folder only adds caution: a model on another machine needs its pack to say it may be
    forbids = family is not None and context.load(family).forbid_remote_models
    path = draft.run(asked, url, args.model, _writable(Path(args.out)), token_env, args.timeout, forbids)
    print(f"written  {path}\nnothing is in the chain: read it, then s2t suggest {path}; a person accepts with s2t ask")
    return 0


def _questions(args):
    return _say(args, reply.asked(args.data, args.kind, args.under))


def _context(args):
    """The context commands answer for themselves (their own exit codes, their own JSON failures)."""
    return context_cli.run(args, emit)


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


def _list(args):
    return _say(args, reply.listing(args.data, args.level, args.role, args.status))


def _trace(args):
    return _say(args, reply.trace(args.data, args.id))


def _match(args):
    return _say(args, reply.matches(args.data, args.id))


def _gaps(args):
    return _say(args, reply.gap_list(args.data, args.type))


def _gap(args):
    _persons(f"gap {args.action}")
    folder = _writable(args.data)
    found = reply.Matched(folder)
    print("\n".join(found.head))
    gap = next((g for g in found.gaps if g["id"] == args.gap), None)
    if gap is None:
        raise Refused(f"no gap {show(args.gap)} now; see s2t gaps")
    if args.action == "accept":
        gaps.accept(folder, gaps.key_of(gap), args.by, args.date, args.why, args.review_by)
    else:
        gaps.note(folder, gaps.key_of(gap), args.by, args.date, args.text)
    print(f"{args.action} recorded: {reply.gap_line(gap)}")
    return found.code


def _coverage(args):
    found = reply.Matched(args.data)
    print("\n".join(found.head))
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
    chain, catalogues = Chain(args.data), reply.snapshots(args.data)
    if chain.problems:
        raise Refused("the chain fails its checks: " + "; ".join(chain.problems[:5]))
    tasks = chain.ids("task") if args.all else [reply.task_id(chain, args.id)]
    built = reply.built(args.data, chain, catalogues, tasks)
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


def _one(args, chain, catalogues, given):
    """The tasking of a task named on the command line."""
    task = reply.task_id(chain, given)
    reply.loaded(args.data, task)
    return reply.built(args.data, chain, catalogues, [task])[0]


def _export(args):
    one = _one(args, Chain(args.data), reply.snapshots(args.data), args.id)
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


def _outcome(args):
    chain, catalogues = Chain(args.data), reply.snapshots(args.data)
    if args.action == "new":
        print(dumps(outcome.blank(_one(args, chain, catalogues, args.id))), end="")
        return 0
    if args.action == "hunt":
        return _hunt_outcome(args, chain, catalogues)
    found, family = phase_cli.phase_outcome_lines(args.file)
    if family:
        for line in found:
            print(line)
        print("" if found else "clean", end="" if found else "\n")
        return 1 if found else 0
    data = outcome.parse(Path(args.file))
    wanted = data.get("tasking") if isinstance(data, dict) else None
    one, wrong = None, ["tasking: missing, or not TK-<task id>"]
    if isinstance(wanted, str) and wanted.startswith("TK-"):
        one = _one(args, chain, catalogues, wanted)
        wrong = outcome.problems(data, one)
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
    found = outcome.hunt_join(record, reply.built(args.data, chain, catalogues, chain.ids("task")))
    for one in found:
        which = "this plan" if one["same_plan"] else "another version of this plan"
        print(f"{one['tasking']}: asked for {which}; disposition {record['disposition']}")
    if not found:
        print(f"no tasking of this chain asked for a hunt of {record['technique']} on {record['platform'].lower()}")
    return 0 if found else 1


def _snapshot(args):
    if args.library == "diff":
        lines, vanished = adapters.diff(args.data, Path(args.old), Path(args.new))
        print("\n".join(lines))
        return 1 if vanished else 0
    path = adapters.copy(_writable(args.data), args.library, Path(args.source), args.date)
    print(f"written  catalogues/{path.name}")
    return 0


def _catalogue(args):
    return phase_cli.catalogue_command(args)


def _issue(args):
    return phase_cli.issue_new(args)


def _get(args):
    return _say(args, reply.get(args.data, args.id, args.section))


def _parser(kind=argparse.ArgumentParser):
    top = kind(prog="s2t", description="From a strategy to taskings. It takes no action.")
    top.add_argument("--data", help="the strategy folder (also S2T_DATA)")
    top.add_argument("--context", help="your one private folder (also FAMILY_PRIVATE_DIR): its pack and its "
                                       "strat2task/ subfolder only; it adds caution and never changes a result")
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
    checked = command("check", _check, "check the chain")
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
    modes_ = command("draft", _draft, "ask a model for a suggestions file; adds nothing to the chain").add_subparsers(
        dest="mode", required=True)
    helps = {"above": "the parents of a record", "below": "what serves a record",
             "from-documents": "the records the documents of a level state", "targets": "targets for measures with none"}
    for name in brief.MODES:
        one = modes_.add_parser(name, help=helps[name])
        if name in ("above", "below"):
            one.add_argument("id")
        elif name == "targets":
            one.add_argument("id", nargs="?")
        else:
            one.add_argument("--level", required=True, choices=brief.LEVELS)
        if name == "below":
            one.add_argument("--down-to", choices=brief.LEVELS[1:], help="the lowest level to draft (default task)")
        one.add_argument("--model", required=True, help="the model's id; it becomes the author of what it writes")
        one.add_argument("--out", required=True, help="a folder outside the strategy folder")
        one.add_argument("--base-url", help=f"an OpenAI-compatible endpoint up to /v1 (default {llm.DEFAULT_BASE_URL}, "
                                            "this machine); another machine only when named here")
        one.add_argument("--token-env", help="the environment variable that holds a bearer token for the endpoint")
        one.add_argument("--timeout", type=float, default=600, help="seconds for one answer (default 600)")
        one.add_argument("--source", action="append", help="show only this document (repeat for more)")
    asked = command("questions", _questions, "the open questions; reads only")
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
    traced = command("trace", _trace, "a record and everything above it")
    traced.add_argument("id")
    matched = command("match", _match, "what the snapshots hold for each task")
    matched.add_argument("id", nargs="?")
    missing = command("gaps", _gaps, "what nothing does, worst first")
    missing.add_argument("--type", choices=GAP_TYPES)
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
    taken_from = command("snapshot", _snapshot, "take a library's snapshot into catalogues/, or compare two")
    which = taken_from.add_subparsers(dest="library", required=True)
    for name in ("hunt", "clear", "case", "path", "harden"):
        own = which.add_parser(name, help=f"check a {name} snapshot and copy it in")
        own.add_argument("--from", dest="source", required=True, help="the file it wrote")
        own.add_argument("--date", required=True, help="the day it was taken, YYYY-MM-DD")
    compared = which.add_parser("diff", help="what of this chain changes from one snapshot file to another")
    compared.add_argument("old")
    compared.add_argument("new")
    runs = command("outcome", _outcome, "what a run of a tasking recorded; reads only").add_subparsers(
        dest="action", required=True)
    runs.add_parser("new", help="print an s2t-outcome/1 of a task to fill in").add_argument("id")
    runs.add_parser("check", help="check a filled one; it is saved by putting it in records/outcomes/").add_argument(
        "file")
    runs.add_parser("hunt", help="which taskings asked for the hunt a hunt-outcome/1 reports").add_argument("file")
    one = command("get", _get, "one section of a record or a tasking")
    one.add_argument("id", help="a chain record, or TK-<task id>")
    one.add_argument("--section", choices=render.SECTIONS, default="summary")
    for reading in (checked, asked, listed, traced, matched, missing, written, one):
        reading.add_argument("--json", action="store_true", help="a document for a program, as the libraries' contract "
                                                                 "says (tasking is JSON either way)")
    command("catalogue", _catalogue, "the records of the chain as a library-catalogue/1").add_argument(
        "--json", action="store_true", help="as library-catalogue/1 (it prints that either way)")
    issued = command("issue", _issue, "a note made on the spot when something got in the way").add_subparsers(
        dest="action", required=True)
    new_issue = issued.add_parser("new", help="print a phase-issue/1 form to fill in, for a document and an item of it")
    new_issue.add_argument("document", nargs="?")
    new_issue.add_argument("item", nargs="?")
    new_issue.add_argument("--json", action="store_true", help="as a library-answer/1")
    command("describe", _describe, "what this library emits, for a program that has never seen it").add_argument(
        "--json", action="store_true", help="as library-describe/1")
    gathered = command("context", _context, "bring what you have: a private folder of plans, lists and guidance")
    steps = gathered.add_subparsers(dest="action", required=True)
    for name, text in (("new", "print the commented template of a context file, or of a proposal for one part"),
                       ("intake", "copy text and Markdown into DIR/sources/ with a manifest and locators"),
                       ("candidates", "what code finds in the sources: technique IDs"),
                       ("brief", "a library-brief/1 for an interpreter, for one part"),
                       ("check", "check context.toml, or a proposal FILE, item by item"),
                       ("show", "the pack as Strat2Task reads it"),
                       ("accept", "a person's act: record an acceptance of items, by hash"),
                       ("export", "the objectives of the chain's confirmed records, as a pack's objectives part")):
        step = steps.add_parser(name, help=text)
        step.add_argument("--json", action="store_true", help="as a library-answer/1")
        if name == "export":
            step.add_argument("--date", required=True, help="YYYY-MM-DD, written as as_of; no clock is read")
            step.add_argument("--out", help="a file outside every repository (default: standard output)")
            continue
        if name == "new":
            step.add_argument("--mode", help="a proposal for one part: " + ", ".join(describe.CONTEXT_MODES))
            continue
        step.add_argument("dir", help="the context folder")
        if name == "intake":
            step.add_argument("files", nargs="+")
        elif name == "brief":
            step.add_argument("--mode", required=True, help=", ".join(describe.CONTEXT_MODES))
            step.add_argument("--page", type=int, default=1)
        elif name == "check":
            step.add_argument("file", nargs="?", help="a proposal, or a context file; default: the folder's own")
        elif name == "accept":
            step.add_argument("items", nargs="+")
            step.add_argument("--by", required=True, help="person:name")
            step.add_argument("--date", required=True, help="YYYY-MM-DD")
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


class _BadArguments(Exception):
    """A command line that cannot be read, where the answer is to be JSON."""


class _AnsweringParser(argparse.ArgumentParser):
    def error(self, message):
        raise _BadArguments(message)


def _without_values(message):
    """argparse's sentence without what the caller typed as a value, which may be a private path."""
    head = "unrecognized arguments: "
    if message.startswith(head):
        flags = [word.split("=", 1)[0] for word in message[len(head):].split() if word.startswith("-")]
        return head + (" ".join(flags) or "a value that nothing takes")
    message = re.sub(r"(?s)invalid choice: .* \(choose", "invalid choice (choose", message)
    message = re.sub(r"(?s)ignored explicit argument .*", "ignored explicit argument", message)
    return re.sub(r"(?s)(ambiguous option: [^=\s]+)=.* (could match)", r"\1 \2", message)


def _refuse_arguments(argv, message):
    """Print the unknown-argument answer; the exit code."""
    words = [word for word, before in zip(argv, ["", *argv]) if before != "--data" and not word.startswith("-")]
    names = {c["name"] for c in describe.build()["commands"]}
    command = words[0] if words and words[0] in names else "unknown"
    if words[:1] == ["context"] and f"context {words[1:2] and words[1]}" in names:
        command = f"context {words[1]}"
    emit(contract.failure(command, "unknown-argument", _without_values(message)[:600], private=True))
    return contract.ERRORS["unknown-argument"]


def main(argv=None):
    argv = [str(word) for word in (sys.argv[1:] if argv is None else argv)]
    at = phase_cli.word_of(argv)
    if at is not None and argv[at] == "phase":
        return phase_cli.run(argv[at + 1:])
    wants_json = any(word.split("=", 1)[0] == "--json" for word in argv)
    try:
        args = _parser(_AnsweringParser if wants_json else argparse.ArgumentParser).parse_args(argv)
    except _BadArguments as error:
        return _refuse_arguments(argv, str(error))
    except SystemExit as stop:
        return stop.code if isinstance(stop.code, int) else 2
    args.data = Path(args.data or os.environ.get("S2T_DATA") or EXAMPLE)
    args.context = None if args.context is None else str(args.context)
    # tasking prints its own document; everything else asked for with --json answers a refusal as an answer too
    answering = wants_json and args.command != "describe"
    try:
        return args.run(args)
    except Refused as error:
        if answering:
            document, code = reply.refusal(args.command, error)
            emit(document)
            return code
        for line in getattr(error, "lines", []):
            print(line)
        print(f"refused: {error}", file=sys.stderr)
        return 2 if isinstance(error, (UnknownId, UnknownSection)) else 1
    except OSError as error:
        name = show(Path(error.filename).name) if isinstance(error.filename, str) else "a file"
        said = f"{name}: {error.strerror}"
        if answering:
            emit(contract.failure(args.command, "internal", "a file could not be read or written: " + said,
                                  private=True))
        else:
            print(f"refused: {said}", file=sys.stderr)
        return 1
    except Exception:       # a program still gets an answer; the detail is not for it
        if not answering:
            raise
        traceback.print_exc()
        emit(contract.failure(args.command, "internal", "a fault; standard error has the detail", private=True))
        return 1
