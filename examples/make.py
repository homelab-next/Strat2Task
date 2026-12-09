"""Make the invented examples BY RUNNING the library: `python3 examples/make.py FOLDER` (a folder that holds no cycle1, guidance or
cycle2 yet).

Nothing here is real. cycle1: an invented strategy folder of ten records in Strat2Task's own schema (roles, not persons), with small
snapshots of two sibling catalogues (item IDs that those libraries really hold; the rest invented), made into the first document by
`s2t phase`. guidance: the owner's guidance as a text file and some proposals (two taken by a person, two not), made into a document
that shows the degraded path and its gaps. cycle2: the first document, a small document shaped like LEARN's with one lesson addressed
to s2t and one to another module, and one decision, made into the second document: almost nothing changes. A test makes the examples
again and compares them, byte for byte, with the committed ones.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from strat2task import __version__, confirm  # noqa: E402
from strat2task.model import sha256 as model_sha256  # noqa: E402
from strat2task.spine import phasedoc, records  # noqa: E402

T1, T2, T_GUIDE = "2026-12-10T09:00:00Z", "2026-12-17T09:00:00Z", "2026-12-12T09:00:00Z"
T_LEARN = "2026-12-16T09:00:00Z"
PERSON = "person:a.rivera"

ROLES = '''[roles."leader"]
title = "Leader"

[roles."PD-WRL-001"]
title = "Defensive Cybersecurity"

[roles."PD-WRL-003"]
title = "Incident Response"

[roles."PD-WRL-004"]
title = "Infrastructure Support"

[roles."PD-WRL-006"]
title = "Threat Analysis"

[people."a.rivera"]
roles = ["leader", "PD-WRL-006"]
'''


def table(level, ident, **fields):
    lines = [f"[[{level}]]", f'id = "{ident}"']
    for key, value in fields.items():
        lines.append(f"{key} = " + json.dumps(value))
    return "\n".join(lines) + "\n"


def measure(kind, mid, question, indicator, target):
    return (f"\n[[{kind}.measure]]\nid = \"{mid}\"\nkind = \"{'moe' if kind == 'effect' else 'mop'}\"\nquestion = \"{question}\"\n"
            f"indicator = \"{indicator}\"\ntarget = \"{target}\"\ntarget_by = \"{PERSON}\"\nrecorded_by = \"case:{mid}\"\n")


def strategy_folder(folder):
    (folder / "chain").mkdir(parents=True)
    head = 'schema = "s2t-chain/1"\n\n'
    (folder / "roles.toml").write_text(ROLES, encoding="utf-8")
    (folder / "chain" / "strategy.toml").write_text(head + table(
        "strategy", "S-01", statement="Stolen staff credentials must not give an intruder a lasting hold on our systems.",
        basis="asserted", by=PERSON, owner_role="leader"), encoding="utf-8")
    objectives = [("O-01", "An intruder's persistence on a workstation is found within 24 hours."),
                  ("O-02", "No standard account can create a lasting hold on a workstation.")]
    (folder / "chain" / "objectives.toml").write_text(head + "\n".join(table(
        "objective", i, supports=["S-01"], statement=s, basis="proposed", author=PERSON) for i, s in objectives), encoding="utf-8")
    effects = [
        ("E-01", "O-01", "Every new scheduled task on a workstation is known and explained.", ["hunt:T1053.005", "scheduled tasks"],
         ("unexplained-scheduled-tasks", "How many scheduled tasks on workstations have no known owner?", "count at the weekly check", "0")),
        ("E-02", "O-02", "A standard account cannot read the credential store on a workstation.", ["hunt:T1003.001", "harden:M1018"],
         ("credential-store-reads", "How many reads of the credential store come from a standard account?",
          "count at the weekly check", "0"))]
    (folder / "chain" / "effects.toml").write_text(head + "\n".join(
        table("effect", i, supports=[o], kind="desired", statement=s, basis="proposed", author=PERSON, concerns=c) + measure("effect", *m)
        for i, o, s, c, m in effects), encoding="utf-8")
    tasks = [
        ("T-01", "E-01", "Hunt for scheduled-task persistence on workstations.", "PD-WRL-006", ["hunt"], ["hunt:T1053.005"],
         ("hunts-run", "Was the hunt run this week?", "hunt runs per week", "1")),
        ("T-02", "E-01", "Plan the removal of a confirmed scheduled-task persistence.", "PD-WRL-003", ["respond"], ["clear:T1053.005"],
         ("removals-planned", "Does each confirmed persistence have a removal plan?", "share of confirmed cases with a plan", "100")),
        ("T-03", "E-02", "Restrict who can read the credential store on workstations.", "PD-WRL-004", ["harden"],
         ["harden:M1018", "hunt:T1003.001"],
         ("groups-restricted", "Which workstation groups are restricted?", "share of workstation groups restricted", "100")),
        ("T-04", "E-02", "Hunt for reads of the credential store by unexpected processes.", "PD-WRL-006", ["hunt"], ["hunt:T1003.001"],
         ("credential-hunts-run", "Was the hunt run this week?", "hunt runs per week", "1")),
        ("T-05", "E-01", "Explain who created a given scheduled task.", "PD-WRL-001", ["investigate"], ["scheduled tasks"],
         ("creators-named", "Is each examined task given a named creator?", "share of examined tasks with a named creator", "100"))]
    (folder / "chain" / "tasks.toml").write_text(head + "\n".join(
        table("task", i, creates=[e], statement=s, role=r, kind=k, basis="proposed", author=PERSON, concerns=c) + measure("task", *m)
        for i, e, s, r, k, c, m in tasks), encoding="utf-8")


def snapshot(library, items, title_of):
    doc = {"schema": "library-catalogue/1", "library": library, "version": "0.0.0-invented", "taken": "2026-12-05", "vocab": {},
           "items": [{"id": i, "kind": kind, "title": title_of[i], "sections": ["summary"], "status": "drafted",
                      "sha256": model_sha256([library, i])} for i, kind in items]}
    doc["content_sha256"] = model_sha256({k: v for k, v in doc.items() if k not in ("content_sha256", "taken")})
    return json.dumps(doc, indent=1, sort_keys=True) + "\n"


def s2t(*argv):
    done = subprocess.run([sys.executable, "-B", "-m", "strat2task", *map(str, argv)], capture_output=True, cwd=REPO,
                          env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "LC_ALL": "C", "TZ": "UTC"}, timeout=300)
    return done.returncode, done.stdout.decode("utf-8"), done.stderr.decode("utf-8")


def must(*argv, codes=(0,)):
    code, out, err = s2t(*argv)
    assert code in codes, (argv, code, err)
    return out


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def cycle1(root):
    folder = root / "cycle1" / "strategy"
    strategy_folder(folder)
    write(folder / "catalogues" / "hunt.json", snapshot("hunt", [("T1003.001", "plan"), ("T1053.005", "plan")],
                                                        {"T1003.001": "LSASS Memory", "T1053.005": "Scheduled Task"}))
    write(folder / "catalogues" / "harden.json", snapshot("harden", [("M1018", "measure")], {"M1018": "User Account Management"}))
    must("--data", folder, "check")
    # a person confirms at a terminal; here the library's own function stands in for that person, as a scorer's hand does in EVAL's
    confirm.add(folder, ["S-01", "O-01", "O-02", "E-01", "E-02", "T-01", "T-02", "T-03", "T-04", "T-05"], "a.rivera", "2026-12-05")
    must("phase", folder, "--case", "C-EXAMPLE", "--made-at", T1, "--out", root / "cycle1", codes=(0,))
    return root / "cycle1" / phasedoc.file_name("s2t", T1)


GUIDANCE = [
    "Guidance for the coming year (invented).",
    "We keep our people's credentials out of an intruder's hands.",
    "Every new service on a server is known to someone.",
    "Servers are looked at by someone who knows what they should be doing.",
    "Hunt for services that nobody installed on purpose.",
    "Explain who owns each service we find.",
    "A word from the leader on why this matters.",
    "Review all of this next spring.",
]
PROPOSALS = [  # (line index, kind, id or None, text, by, taken_by)
    (1, "strategy", "S-01", "People's credentials are kept out of an intruder's hands.", "person:a.rivera", "person:a.rivera"),
    (2, "objective", "O-01", "Every new service on a server is known to someone.", "person:a.rivera", "person:a.rivera"),
    (3, "effect", None, "Servers are looked at by someone who knows what they should be doing.", "model:drafting-assistant", None),
    (4, "task", None, "Hunt for services that nobody installed on purpose.", "model:drafting-assistant", None),
    (5, "task", "T-02", "Explain who owns each service we find.", "person:a.rivera", "person:a.rivera"),
]


def degraded(root):
    folder = root / "guidance"
    write(folder / "guidance.txt", "\n".join(GUIDANCE) + "\n")
    for n, (line, kind, ident, text, by, taken) in enumerate(PROPOSALS, 1):
        form = records.form("proposal", library="s2t", file="guidance.txt", text=GUIDANCE[line], line=line + 1)
        form = form.replace('id = ""   # a plain token you choose, used once among the proposals and decisions handed in',
                            f'id = "prop-{n:02d}"').replace('by = "person:"   # who proposed it', f'by = "{by}"   # who proposed it')
        form = form.replace('taken_by = ""', f'taken_by = "{taken}"' if taken else 'taken_by = ""')
        form = form.replace('kind = ""\nid = ""', f'kind = "{kind}"\nid = "{ident or ""}"').replace('text = ""\n', f'text = "{text}"\n')
        write(folder / "proposals" / f"proposal-{n:02d}.toml", form)
    must("phase", folder / "guidance.txt", folder / "proposals", "--case", "C-EXAMPLE", "--made-at", T_GUIDE, "--out", folder)
    return folder / phasedoc.file_name("s2t", T_GUIDE)


def learn_document(folder, first):
    """A small document shaped like LEARN's: a lead that asks for attention and two proposals that ask for a change, addressed to s2t (one
    asks for a task to be retired), a proposal addressed to another module. Its items are `proposed`, as LEARN leaves them until somebody
    takes them."""
    items = [
        phasedoc.new_item("LED-0001", "lead", "Look again at why the weekly hunt of scheduled tasks was not run in the second week.",
                          state="proposed", carried=True, for_="s2t", asks="attention"),
        phasedoc.new_item("PRP-0001", "proposal", "Reword E-01 so that it says which workstation groups it covers.",
                          state="proposed", carried=True, for_="s2t", asks="change"),
        phasedoc.new_item("PRP-0002", "proposal", "Add the second approver to the weekly check.", state="proposed", carried=True, for_="plans", asks="change"),
        phasedoc.new_item("PRP-0003", "proposal", "Retire T-04: the hunt for reads of the credential store repeats T-03.",
                          state="proposed", carried=True, for_="s2t", asks="change"),
    ]
    data = {"library": "learn", "version": "0.1.0", "case": "C-EXAMPLE", "made_at": T_LEARN, "items": items, "built_from": [],
            "headline": "One lead and three proposals; three are for s2t.", "revised_from": None}
    new, _ = phasedoc.prepare(data)
    name = phasedoc.file_name("learn", T_LEARN)
    write(folder / name, phasedoc.render(new))
    return name


def decision_of(library, item, ident, decision, reason=""):
    form = records.form("decision", library=library, id=item["id"], sha256=item["sha256"])
    form = form.replace('id = ""   # a plain token you choose, used once among the proposals and decisions handed in', f'id = "{ident}"')
    form = form.replace('decision = ""', f'decision = "{decision}"').replace('reason = ""', f'reason = "{reason}"')
    return form.replace('by = "person:"', f'by = "{PERSON}"').replace('made_at = ""', f'made_at = "{T_LEARN}"')


def cycle2(root, first):
    folder = root / "cycle2"
    learn = learn_document(folder, first)
    data = phasedoc.parse(first)[0]
    t05 = next(i for i in data["items"] if i["id"] == "T-05")
    write(folder / "decision.toml", decision_of("s2t", t05, "dec-retire-t05", "reject", "Nobody uses what it produces."))
    # a person's accept of two lessons: the retirement is applied, the rewording is a person's edit of the strategy folder
    lessons = {i["id"]: i for i in phasedoc.parse(folder / learn)[0]["items"]}
    write(folder / "decision-lesson-retire.toml", decision_of("learn", lessons["PRP-0003"], "dec-lesson-retire", "accept"))
    write(folder / "decision-lesson-reword.toml", decision_of("learn", lessons["PRP-0001"], "dec-lesson-reword", "accept"))
    # what a run of T-01 recorded, and what a scorer wrote of T-02: both are shown beside the task, and edit neither
    run = {"schema": "s2t-outcome/1", "library": "s2t", "version": __version__, "tasking": "TK-T-01", "tasking_sha256": "1" * 64,
           "task_sha256": "2" * 64, "executor": "weekly-hunt-runner", "run": "run-1", "date": "2026-12-14",
           "measures": [{"id": "hunts-run", "value": 1}]}
    write(folder / "outcome.json", json.dumps(run, indent=1, sort_keys=True) + "\n")
    write(folder / "ledger.toml", 'schema = "eval-ledger/1"\nguide = "' + "0" * 64 + '"\n\n[[row]]\nrow = "ROW-s2t-T-02"\nitem = "T-02"\nscore = "partly"\n')
    must("phase", first, folder / phasedoc.file_name("learn", T_LEARN), folder / "decision.toml", folder / "decision-lesson-retire.toml",
         folder / "decision-lesson-reword.toml", folder / "outcome.json",
         folder / "ledger.toml", "--case", "C-EXAMPLE", "--made-at", T2, "--out", folder)


def main(argv):
    root = Path(argv[0])
    assert root.is_dir() and not any((root / n).exists() for n in ("cycle1", "guidance", "cycle2")), "an empty folder, please"
    first = cycle1(root)
    degraded(root)
    cycle2(root, first)
    print(__version__)


if __name__ == "__main__":
    main(sys.argv[1:])
