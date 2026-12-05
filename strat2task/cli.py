"""The command line. Exit 0; 1 for a failed check or a refusal; 2 for usage it does not know.

The strategy folder is --data, else S2T_DATA, else the invented example in the package, which is only read.
"""

import argparse
import os
import sys
from pathlib import Path

from . import confirm, sources, status
from .chain import Chain
from .checks import show, strings
from .model import CHAIN_STATUS, KINDS, Refused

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


def _loaded(folder, rid=None):
    """The chain; with rid, refused when it or something above it fails a check."""
    chain = Chain(folder)
    if rid is not None:
        problems = chain.problems_of(rid)
        if problems:
            raise Refused(f"{rid} is not served, it or something above it fails a check: " + "; ".join(problems[:5]))
    return chain


def _intake(args):
    manifest = sources.intake(_writable(args.data), args.files)
    for entry in manifest["sources"]:
        print(f"{entry['id']}  {entry['sha256'][:12]}  {entry['name']}")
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
    for line in chain.warnings:
        print(f"warning: {line}")
    if not chain.problems:
        print("clean")
    return 1 if chain.problems else 0


def _confirm(args):
    folder = _writable(args.data)
    ids = list(args.ids)
    if args.subtree:
        chain = Chain(folder)
        ids = [rid for given in args.ids for rid in chain.subtree(given)]
    added = confirm.add(folder, ids, args.by, args.date)
    print(f"confirmed by {args.by}: {', '.join(added)}" if added else "nothing new to confirm")
    return 0


def _review(args):
    folder = _writable(args.data)
    confirm.review(folder, args.id, args.by, args.date, args.verdict, args.notes)
    print(f"review recorded; {args.id} is {status.reason(Chain(folder), status.records(folder), args.id)}")
    return 0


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
        print(f"{rid}  {chain.kind(rid):9}  {found:9}  {words}")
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
    for rid in [args.id, *chain.ancestors(args.id)]:
        record = chain.record(rid)
        print(f"{rid}  {chain.kind(rid):9}  {status.of(chain, records, rid):9}  {record['statement']}"
              f"  ({basis_of(record)})")
    return 0


def _parser():
    top = argparse.ArgumentParser(prog="s2t", description="From a strategy to taskings. It takes no action.")
    top.add_argument("--data", help="the strategy folder (also S2T_DATA)")
    commands = top.add_subparsers(dest="command", required=True)

    def command(name, run, help):
        one = commands.add_parser(name, help=help)
        one.set_defaults(run=run)
        return one

    command("intake", _intake, "copy source documents in").add_argument("files", nargs="+")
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
    listed = command("list", _list, "the records that match")
    listed.add_argument("--level", choices=KINDS)
    listed.add_argument("--role")
    listed.add_argument("--status", choices=CHAIN_STATUS)
    command("trace", _trace, "a record and everything above it").add_argument("id")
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
