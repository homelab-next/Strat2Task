"""Helpers of the phase tests: an invented complete strategy folder (the one examples/make.py builds), the folder of s2t-record/1
files that a strategy folder is read as, small hand-made records, the command run in this process and in a fresh one, and HUB where it
is beside the repository. Every temporary folder is removed by its exact path when the test ends."""

import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
HUB = REPO.parent / "HUB"
HUB_THERE = (HUB / "hublib" / "lint.py").is_file() and (HUB / "hublib" / "conformance.py").is_file()
REGISTRY = REPO / "strat2task" / "spine" / "data" / "registry.toml"
T1, T2, T3 = "2026-12-10T09:00:00Z", "2026-12-17T09:00:00Z", "2026-12-24T09:00:00Z"
sys.path.insert(0, str(REPO / "examples"))
sys.path.insert(0, str(REPO))

import make  # noqa: E402  the examples' own builder: the complete invented folder

from strat2task import cli, phase_input  # noqa: E402
from strat2task.spine import phasedoc, records  # noqa: E402


def tmp(case):
    path = Path(tempfile.mkdtemp(dir="/dev/shm" if os.path.isdir("/dev/shm") else None))
    case.addCleanup(lambda: __import__("shutil").rmtree(path, ignore_errors=True))
    return path


def complete(case, confirmed=True):
    """The complete invented strategy folder (ten records, snapshots of two libraries), in a folder named `strategy`. `confirmed`:
    True, nine records confirmed by a person and T-05 not (it is `proposed`); "all", every record; False, none."""
    root = tmp(case)
    folder = root / "strategy"
    make.strategy_folder(folder)
    (folder / "catalogues").mkdir()
    (folder / "catalogues" / "hunt.json").write_text(make.snapshot(
        "hunt", [("T1003.001", "plan"), ("T1053.005", "plan")], {"T1003.001": "LSASS Memory", "T1053.005": "Scheduled Task"}), encoding="utf-8")
    (folder / "catalogues" / "harden.json").write_text(make.snapshot(
        "harden", [("M1018", "measure")], {"M1018": "User Account Management"}), encoding="utf-8")
    if confirmed:
        from strat2task import confirm
        confirm.add(folder, ["S-01", "O-01", "O-02", "E-01", "E-02", "T-01", "T-02", "T-03", "T-04"] + (["T-05"] if confirmed == "all" else []),
                    "a.rivera", "2026-12-05")
    return folder


def flat(case, recs, name="records"):
    """A folder of s2t-record/1 files: the records as the family's reader would read a strategy folder."""
    folder = tmp(case) / name
    folder.mkdir()
    for rec in recs:
        write(folder, f"{rec['id']}.json", {"schema": phase_input.RECORD, "status": "confirmed", "suggested": False, "up": [], **rec})
    return folder


def rec(ident, level, statement, up=(), **more):
    return {"id": ident, "level": level, "statement": statement, "basis": "asserted", "author": "person:a.rivera",
            "up": list(up), **more}


def mop(ident="m1", target=None):
    return {"id": ident, "kind": "mop", "indicator": "things done per week", **({"target": target} if target else {})}


def moe(ident="m2", target=None):
    return {"id": ident, "kind": "moe", "indicator": "things seen at the weekly check", **({"target": target} if target else {})}


def proposal(folder, number, source_file, source_text, kind, text, ident="", by="person:a.rivera", taken="person:a.rivera", line=1,
             library="s2t"):
    """A phase-proposal/1 file in `folder`, made from the family's own form."""
    form = records.form("proposal", library=library, file=source_file, text=source_text, line=line)
    form = form.replace('id = ""   # a plain token you choose, used once among the proposals and decisions handed in', f'id = "prop-{number}"')
    form = form.replace('by = "person:"   # who proposed it', f'by = "{by}"   # who proposed it')
    form = form.replace('taken_by = ""', f'taken_by = "{taken}"' if taken else 'taken_by = ""')
    form = form.replace('kind = ""\nid = ""', f'kind = "{kind}"\nid = "{ident}"').replace('text = ""\n', f'text = "{text}"\n')
    return write(folder, f"proposal-{number}.toml", form)


def learn_document(folder, items, made_at=T2, name=None):
    """A small document shaped like LEARN's: items are (ID, kind, text, addressed to)."""
    rows = [phasedoc.new_item(i, k, t, carried=True, for_=to) for i, k, t, to in items]
    new, _ = phasedoc.prepare({"library": "learn", "version": "0.1.0", "case": "C-1", "made_at": made_at, "items": rows, "built_from": [],
                               "headline": "Some leads and proposals.", "revised_from": None})
    return write(folder, name or phasedoc.file_name("learn", made_at), phasedoc.render(new))


def whole_chain():
    """Four records, one of each level, whole in everything but `concerns`."""
    return [rec("S-01", "strategy", "Keep the lights on."),
            rec("O-01", "objective", "The lights are on every day.", ["S-01"]),
            rec("E-01", "effect", "No room is dark.", ["O-01"], kind="desired", measure=[moe(target="0")], concerns=["lighting"]),
            rec("T-01", "task", "Check each room.", ["E-01"], kind=["investigate"], role="PD-WRL-001", role_title="Defensive Cybersecurity",
                measure=[mop(target="1")], concerns=["lighting"])]


def write(folder, name, value):
    path = Path(folder) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(value, bytes):
        path.write_bytes(value)
    elif isinstance(value, str):
        path.write_text(value, encoding="utf-8")
    else:
        path.write_text(json.dumps(value, indent=1, sort_keys=True), encoding="utf-8")
    return path


def inproc(*argv):
    """(exit code, stdout, stderr) of `s2t phase ...` run in this process."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main(["phase", *map(str, argv)])
    return code, out.getvalue(), err.getvalue()


def cmd(*argv, env=None):
    """(exit code, stdout, stderr) of a fresh process of the command."""
    done = subprocess.run([sys.executable, "-B", "-m", "strat2task", *map(str, argv)], capture_output=True, cwd=REPO, timeout=300,
                          env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(REPO), **(env or {})})
    return done.returncode, done.stdout.decode("utf-8"), done.stderr.decode("utf-8")


def data(*argv, made_at=T1):
    """The data block of the document the inputs give, whatever the exit code (0 or 3)."""
    code, out, err = inproc(*argv, "--case", "C-1", "--made-at", made_at, "--json")
    assert code in (0, 3), (code, err)
    return json.loads(out)


def document(case, argv, made_at=T1, out=None):
    """(the path of the file written with --out, its data)."""
    folder = out or tmp(case)
    code, text, err = inproc(*argv, "--case", "C-1", "--made-at", made_at, "--out", folder)
    assert code in (0, 3), (code, err)
    path = folder / phasedoc.file_name("s2t", made_at)
    return path, phasedoc.parse(path)[0]


def lint(path, *inputs):
    """(problems, notes) of HUB's independent checker run on a document, with the registry this module's spine holds."""
    done = subprocess.run([sys.executable, "-B", "-m", "hublib.lint", str(path), *map(str, inputs), "--registry", str(REGISTRY)],
                          capture_output=True, cwd=HUB, timeout=300, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    lines = done.stdout.decode("utf-8").splitlines()
    return [l for l in lines if l.startswith("problem:")], [l for l in lines if l.startswith("note:")], done.stdout.decode("utf-8")


# What the family's checkers cannot see: the IDs inside a strategy folder's chain/*.toml. They read a file as a record only where its schema is in
# the registry (s2t-chain/1 is not), so each says of every item that rests on a record of the folder that its input, and the member it names, does
# not hold the ID, and that a cause naming the file's hash is not among the inputs. Everything else they check passes; `without_known_limit` is a
# list of problems less those lines and nothing else, and the test that says so is `test_phase_native_store.py`.
NOT_HELD = re.compile(r"(?:problem: 17\.[58] )?(?:item '?[^' ]+'? rests on '?[^' ]+'?, which (?:its input|the member it names) does not hold"
                      r"|the cause of '?[^' ]+'? is not among the inputs)")


def without_known_limit(problems):
    return [p for p in problems if not NOT_HELD.fullmatch(p)]


def lint_native(path, *inputs):
    """`lint` where a strategy folder is among the inputs: the problems less the lines `NOT_HELD` names (see above)."""
    problems, notes, text = lint(path, *inputs)
    return without_known_limit(problems), notes, text


def exported(case, folder):
    """A strategy folder as the folder of records the family's reader reads, under the same name."""
    out = tmp(case) / Path(folder).name
    phase_input.export(folder, out)
    return out


def item(doc, ident):
    return next(i for i in doc["items"] if i["id"] == ident)


def gap_ids(doc):
    return [g["id"] for g in doc["gaps"]]


class Case(unittest.TestCase):
    """A TestCase with the helpers bound."""

    def tmp(self):
        return tmp(self)

    def person_decision(self, ident, doc, decision="reject", by="person:a.rivera", made_at=T2, proposal=None, item_id=None):
        got = item(doc, item_id or ident)
        form = records.form("decision", library="s2t", id=item_id or ident, sha256=got["sha256"])
        form = form.replace('id = ""   # a plain token you choose, used once among the proposals and decisions handed in', f'id = "{ident}"')
        form = form.replace('decision = ""', f'decision = "{decision}"').replace('reason = ""', 'reason = "Not needed."')
        form = form.replace('by = "person:"', f'by = "{by}"').replace('made_at = ""', f'made_at = "{made_at}"')
        if proposal:
            form = form.replace('# proposal = ""', f'proposal = "{proposal}"')
        return form

