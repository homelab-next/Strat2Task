"""The family's forms of Strat2Task: `phase` (the phase document, contract 17.2), `catalogue` and `issue new`.

`phase` exits 0 for a document, 3 for a document made with an input that could not be used, 1 for a failed check or a file that
exists, 2 for a bad argument or a path that does not exist. Nothing it prints holds a path of the machine.
"""

import argparse
import sys
from pathlib import Path

from . import catalogue_out, contract, phase
from .model import Refused, UnknownId
from .spine import inputs, phasedoc, records, registry
from .spine.canon import canonical
from .spine.text import is_time, safe_id

TOKEN = contract.TOKEN
OPTIONS_WITH_A_VALUE = ("--data", "--context")


class _Quiet(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def parser():
    one = _Quiet(prog="s2t phase", add_help=False,
                 description="the chain from strategy to task as one Markdown document; it takes no action")
    one.add_argument("inputs", nargs="*", metavar="INPUT")
    one.add_argument("--case")
    one.add_argument("--made-at", dest="made_at")
    one.add_argument("--out")
    one.add_argument("--context", dest="phase_context")
    one.add_argument("--catalogue", action="append", default=[], metavar="FILE")
    one.add_argument("--json", action="store_true")
    return one


def word_of(argv):
    """The index of the command word in a command line: after --data and --context and their values."""
    i = 0
    while i < len(argv) and argv[i].startswith("-"):
        i += 2 if argv[i] in OPTIONS_WITH_A_VALUE else 1
    return i if i < len(argv) else None


def emit(text):
    binary = getattr(sys.stdout, "buffer", None)
    if binary is None:
        sys.stdout.write(text)
        return
    sys.stdout.flush()
    binary.write(text.encode("utf-8"))
    binary.flush()


def _stop(message):
    print(f"{TOKEN}: {message}", file=sys.stderr)
    return 2


USAGE = """usage: s2t phase [INPUT ...] [--case ID] [--made-at TIME] [--out DIR] [--context DIR] [--catalogue FILE] [--json]

The chain from strategy to task as ONE phase document; it takes no action.

  INPUT         any number of paths, in any order: a strategy folder, a folder of records, the owner's text, a catalogue
                snapshot, this module's earlier document, LEARN's document, decisions, proposals, issues, outcomes, a ledger
  --case ID     the case, copied into the document
  --made-at T   the only time in the document, YYYY-MM-DDTHH:MM:SSZ (a clock is never read)
  --out DIR     write S2T_<time>.md there and print its name; needs --made-at; never writes over a file
  --context DIR the private overlay
  --catalogue F a catalogue snapshot, the older spelling of handing it in as an input
  --json        print only the data block

Exit: 0 a document was made; 3 a document was made and an input could not be used; 1 a failed check or a file that exists;
2 a bad argument or a path that does not exist.
"""


def run(argv):
    """`s2t phase ...` with the words after `phase`; the exit code."""
    if "-h" in argv or "--help" in argv:
        emit(USAGE)
        return 0
    try:
        args = parser().parse_intermixed_args(argv)
    except ValueError:
        return _stop("the command line cannot be read: s2t phase [INPUT ...] [--case ID] [--made-at TIME] [--out DIR] "
                     "[--context DIR] [--catalogue FILE] [--json]")
    except SystemExit as stop:
        return stop.code if isinstance(stop.code, int) else 2
    if args.made_at is not None and not is_time(args.made_at):
        return _stop("--made-at is a real UTC time, YYYY-MM-DDTHH:MM:SSZ")
    if args.out and not args.made_at:
        return _stop("--out needs --made-at: the time is given, never read")
    paths = [*args.inputs, *args.catalogue]
    if inputs.missing(paths):
        return _stop("an input does not exist")
    if args.phase_context is not None and not Path(args.phase_context).is_dir():
        return _stop("--context is a folder that does not exist")
    if args.out and not Path(args.out).is_dir():
        return _stop("--out is a folder that does not exist")
    for path in args.catalogue:
        if inputs.read_input(path, registry.default()).kind != "catalogue":
            return _stop("--catalogue is a file that is not a library-catalogue/1")
    try:
        data = phase.build(paths, args.case, args.made_at, registry.default())
    except ValueError:
        print(f"{TOKEN}: the inputs could not be made into a document", file=sys.stderr)
        return 1
    text = phasedoc.render(data)
    if args.out:
        try:
            name = phasedoc.write(args.out, TOKEN, args.made_at, text)
        except FileExistsError:
            print(f"{TOKEN}: the file exists and is never written over", file=sys.stderr)
            return 1
        except (FileNotFoundError, ValueError):
            return _stop("the folder does not exist or the time is not one")
        if not args.json:
            emit(name + "\n")
    if args.json:
        emit(canonical(data).decode("utf-8") + "\n")
    elif not args.out:
        emit(text)
    return phasedoc.exit_code(data)


# ---------------------------------------------------------------- catalogue

def catalogue_command(args):
    from .chain import Chain
    chain = Chain(args.data)
    if chain.problems:
        raise Refused("the chain fails its checks: " + "; ".join(chain.problems[:5]))
    emit(contract.dumps(catalogue_out.build(args.data, chain)))
    return 0


# ---------------------------------------------------------------- issue new, and the check of a phase-outcome/1

def issue_new(args):
    """The blank phase-issue/1 form, filled with what is known of the document and item named."""
    data, item = None, None
    if args.document:
        path = Path(args.document)
        if not path.is_file():
            raise Refused("there is no such document")
        data, _ = phasedoc.parse(path)
        if data is None or data.get("sha256") != phasedoc.data_hash(data):
            raise Refused("the file holds no whole phase document")
    if args.item:
        if data is None:
            raise Refused("an item is named in a document: give the document")
        item = next((i for i in data.get("items", []) if i.get("id") == args.item), None)
        if item is None:
            known = [i["id"] for i in data.get("items", []) if isinstance(i.get("id"), str)]
            raise UnknownId(f"the document has no item {safe_id(args.item)}; nearest: {', '.join(known[:3])}", known[:3])
    kw = {"library": data.get("library", ""), "id": item["id"], "sha256": item.get("sha256", "")} if item else {}
    if data is not None:
        kw.update(document=data["sha256"], phase=data.get("library", ""))
    text = records.form("issue", **kw)
    if getattr(args, "json", False):
        emit(contract.dumps(contract.answer("issue new", {"schema": records.ISSUE, "text": text})))
    else:
        emit(text)
    return 0


def phase_outcome_lines(path):
    """([problems], whether the file is a phase-outcome/1 at all) of a family outcome: its form, and that it names this module."""
    record, notes = records.read(Path(path))
    if record is None or record.get("schema") != records.OUTCOME:
        return [], False
    found = records.problems(record)
    ref = record.get("item") if isinstance(record.get("item"), dict) else {}
    if not found and ref.get("library") not in ("s2t", "strat2task"):
        found = ["item: the outcome names another library's item"]
    return found, True

