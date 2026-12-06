"""Outcomes: what an executor, or a person for it, reports of one run of a tasking, and the status it can give."""

import copy
import json
import unittest

import support

from strat2task import __version__, confirm, links, outcome, render, status
from strat2task.chain import Chain
from strat2task.model import dumps


def reviewed(case):
    folder = support.confirm_example(support.folder_in(case))
    confirm.review(folder, "T-01", "m.okafor", support.DATE, "pass", "the work creates the effect")
    return folder


def made(folder, task="T-01", values=None, date=support.DATE, run="run-1", **more):
    found = support.built(folder, task)[0]
    values = {m["id"]: 1 for m in found["measures"]["mop"]} if values is None else values
    return {"schema": "s2t-outcome/1", "library": "s2t", "version": __version__, "tasking": f"TK-{task}",
            "tasking_sha256": found["header"]["tasking_sha256"], "task_sha256": found["header"]["task_sha256"],
            "executor": "a.person", "run": run, "date": date,
            "measures": [{"id": k, "value": v} for k, v in values.items()], **more}


def put(folder, data, name="one"):
    where = folder / "records" / "outcomes"
    where.mkdir(parents=True, exist_ok=True)
    (where / f"{name}.json").write_text(dumps(data), encoding="utf-8")


def state(folder, rid="T-01"):
    return status.of(Chain(folder), status.records(folder), rid)


class Format(unittest.TestCase):
    def setUp(self):
        self.folder = reviewed(self)
        self.tasking = support.built(self.folder)[0]

    def test_a_whole_one(self):
        self.assertEqual(outcome.problems(made(self.folder), self.tasking), [])
        # the effect's measure may be reported too
        both = made(self.folder, values={"hunts-run": 1, "unexplained-scheduled-tasks": 3})
        self.assertEqual(outcome.problems(both, self.tasking), [])

    def refused(self, word, change):
        data = made(self.folder)
        change(data)
        found = outcome.problems(data, self.tasking)
        self.assertTrue(any(word in p for p in found), f"{word}: {found}")

    def test_refusals(self):
        self.refused("schema", lambda d: d.update(schema="s2t-outcome/2"))
        self.refused("missing", lambda d: d.pop("run"))
        self.refused("unknown key", lambda d: d.update(verdict="met"))
        self.refused("tasking", lambda d: d.update(tasking="TK-T-02"))
        self.refused("task_sha256", lambda d: d.update(task_sha256="abc"))
        self.refused("executor", lambda d: d.update(executor="a\nstatus: reviewed"))
        self.refused("date", lambda d: d.update(date="2026-02-30"))
        self.refused("run", lambda d: d.update(run=""))
        self.refused("no such measure", lambda d: d["measures"].append({"id": "nothing", "value": 1}))
        self.refused("twice", lambda d: d["measures"].append(dict(d["measures"][0])))
        for value in (None, "", "a\x1b[31m", "x" * 201, [1], float("nan")):
            with self.subTest(value=value):
                self.refused("value", lambda d: d["measures"][0].update(value=value))


class Exercised(unittest.TestCase):
    def setUp(self):
        self.folder = reviewed(self)

    def test_a_reviewed_task_with_every_measure_of_performance_reported(self):
        self.assertEqual(state(self.folder), "reviewed")
        put(self.folder, made(self.folder))
        self.assertEqual(state(self.folder), "exercised")
        self.assertIn("run-1", status.reason(Chain(self.folder), status.records(self.folder), "T-01"))
        found, chain, catalogues = support.built(self.folder)
        self.assertEqual((found["status"], found["gate"]), ("exercised", "none"))
        self.assertTrue(render.text(found, "summary").startswith("status: exercised ("))
        from strat2task import tasking
        self.assertEqual(tasking.problems(found, chain, catalogues), [])

    def test_what_does_not_count(self):
        for name, change in (("another version of the task", lambda d: d.update(task_sha256="0" * 64)),
                             ("no measure of performance", lambda d: d.update(
                                 measures=[{"id": "unexplained-scheduled-tasks", "value": 1}])),
                             ("a measure it does not have", lambda d: d["measures"].append(
                                 {"id": "nothing", "value": 1})),
                             ("another task", lambda d: d.update(tasking="TK-T-02")),
                             ("not an outcome", lambda d: d.update(date="yesterday"))):
            with self.subTest(name=name):
                data = made(self.folder)
                change(data)
                put(self.folder, data)
                self.assertEqual(state(self.folder), "reviewed")

    def test_unreviewed_work_is_not_exercised(self):
        folder = support.confirm_example(support.folder_in(self))
        put(folder, made(folder))
        self.assertEqual(state(folder), "confirmed")

    def test_a_strategy_linked_above_leaves_it_exercised(self):
        put(self.folder, made(self.folder))
        data = support.example()["chain"]
        data["strategy"].append({"id": "S-02", "statement": "Our work is explained.", "basis": "asserted",
                                 "by": "person:a.rivera", "owner_role": "leader"})
        support.rewrite(self.folder, {"strategy": data["strategy"]})
        confirm.add(self.folder, ["S-02"], "a.rivera", support.DATE)
        links.declare(self.folder, "O-01", "S-02")
        links.add(self.folder, [("O-01", "S-02")], "a.rivera", support.DATE)
        self.assertIn("S-02", support.built(self.folder)[0]["traced_to"]["through"])
        self.assertEqual(state(self.folder), "exercised")

    def test_a_file_that_fails_is_reported_by_check(self):
        from test_cli_chain import run
        put(self.folder, made(self.folder, date="yesterday"), "bad")
        (self.folder / "records" / "outcomes" / "link.json").symlink_to(self.folder / "roles.toml")
        code, out, _ = run("--data", self.folder, "check")
        self.assertEqual(code, 0, out)
        self.assertIn("warning: records/outcomes/'bad.json': date", out)
        self.assertIn("warning: records/outcomes/'link.json'", out)


class History(unittest.TestCase):
    def setUp(self):
        self.folder = reviewed(self)
        for number, day in enumerate(("2026-11-01", "2026-11-22", "2026-11-08", "2026-11-15"), 1):
            put(self.folder, made(self.folder, values={"hunts-run": number, "unexplained-scheduled-tasks": 9 - number},
                                  date=day, run=f"run-{number}"), f"o{number}")

    def test_by_date(self):
        self.assertEqual(outcome.history(self.folder, "hunts-run"),
                         [("2026-11-01", 1), ("2026-11-08", 3), ("2026-11-15", 4), ("2026-11-22", 2)])
        self.assertEqual(outcome.history(self.folder, "hunts-run", {"TK-T-02"}), [])

    def test_the_last_three_with_dates_and_no_judgement(self):
        from test_cli_chain import run
        for argv in (("TK-T-01", "--section", "measures"), ("E-01", "--section", "measures")):
            with self.subTest(argv=argv):
                code, out, err = run("--data", self.folder, "get", *argv)
                self.assertEqual(code, 0, err)
                line = next(x for x in out.split("\n") if "unexplained-scheduled-tasks" in x)
                self.assertIn("recorded: 2026-11-08 6, 2026-11-15 5, 2026-11-22 7", line)
                self.assertNotIn("2026-11-01", line)
                for word in ("working", " met", "improv"):
                    self.assertNotIn(word, out.lower())


class Commands(unittest.TestCase):
    def setUp(self):
        self.folder = reviewed(self)

    def test_the_blank_and_its_check(self):
        from test_cli_chain import run
        code, out, err = run("--data", self.folder, "outcome", "new", "T-01")
        self.assertEqual(code, 0, err)
        blank = json.loads(out)
        want = made(self.folder, executor="", run="", date="")
        want["measures"] = [{"id": "hunts-run", "value": None}]
        self.assertEqual(blank, want)
        self.assertFalse((self.folder / "records" / "outcomes").exists())
        path = self.folder.parent / "filled.json"
        path.write_text(dumps(blank), encoding="utf-8")
        code, out, _ = run("--data", self.folder, "outcome", "check", path)
        self.assertEqual(code, 1)
        self.assertIn("executor", out)
        filled = made(self.folder)
        path.write_text(dumps(filled), encoding="utf-8")
        self.assertEqual(run("--data", self.folder, "outcome", "check", path)[:2], (0, "clean\n"))
        filled["task_sha256"] = "0" * 64
        path.write_text(dumps(filled), encoding="utf-8")
        code, out, _ = run("--data", self.folder, "outcome", "check", path)
        self.assertEqual(code, 0)
        self.assertIn("note: the task has changed", out)


if __name__ == "__main__":
    unittest.main()
