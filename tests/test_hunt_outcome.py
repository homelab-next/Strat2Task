"""A hunt's result (hunt-outcome/1) is joined to the taskings that asked for that plan, by its plan_sha256."""

import unittest

import support
from test_cli_chain import run
from test_plan_sha256 import PLAN, with_plan

from strat2task import outcome
from strat2task.model import Refused

RECORD = {"schema": "hunt-outcome/1", "technique": "T1053.005", "platform": "Windows", "disposition": "refute",
          "plan_sha256": PLAN}


def toml(record, host="ws-example-01"):
    lines = [f'{key} = "{value}"' for key, value in record.items()]
    return "\n".join([*lines, "", "[carry]", f'host = "{host}"', 'time = ""', ""])


class Join(unittest.TestCase):
    def setUp(self):
        self.folder = support.confirm_example(support.folder_in(self, catalogues=with_plan()))
        self.taskings = [support.built(self.folder, t)[0] for t in ("T-01", "T-02", "T-05")]

    def test_the_tasking_that_pointed_at_the_plan(self):
        self.assertEqual(outcome.hunt_join(RECORD, self.taskings), [{"tasking": "TK-T-01", "same_plan": True}])

    def test_another_version_of_the_plan_is_told_apart(self):
        found = outcome.hunt_join(dict(RECORD, plan_sha256="cd" * 32), self.taskings)
        self.assertEqual(found, [{"tasking": "TK-T-01", "same_plan": False}])

    def test_another_technique_or_platform_joins_nothing(self):
        for change in ({"technique": "T1003.001"}, {"platform": "Linux"}):
            with self.subTest(change=change):
                self.assertEqual(outcome.hunt_join(dict(RECORD, **change), self.taskings), [])

    def test_what_is_not_a_hunt_outcome(self):
        for change in ({"schema": "hunt-outcome/2"}, {"plan_sha256": "abc"}, {"disposition": "met"},
                       {"technique": "T1\n"}, {"platform": 7}):
            with self.subTest(change=change), self.assertRaises(Refused):
                outcome.hunt_join(dict(RECORD, **change), self.taskings)

    def test_on_the_command_line_nothing_of_the_host_is_said_or_kept(self):
        path = self.folder.parent / "hunt.toml"
        path.write_text(toml(RECORD), encoding="utf-8")
        before = sorted((p, p.stat().st_mtime_ns) for p in self.folder.rglob("*"))
        code, out, err = run("--data", self.folder, "outcome", "hunt", path)
        self.assertEqual(code, 0, err)
        self.assertIn("TK-T-01: asked for this plan; disposition refute", out)
        self.assertNotIn("ws-example-01", out + err)
        self.assertEqual(sorted((p, p.stat().st_mtime_ns) for p in self.folder.rglob("*")), before)
        path.write_text(toml(dict(RECORD, technique="T1003.001")), encoding="utf-8")
        self.assertEqual(run("--data", self.folder, "outcome", "hunt", path)[:2],
                         (1, "no tasking of this chain asked for a hunt of T1003.001 on windows\n"))
        path.write_text("not = [toml", encoding="utf-8")
        code, out, err = run("--data", self.folder, "outcome", "hunt", path)
        self.assertEqual(code, 1)
        self.assertIn("refused:", err)


if __name__ == "__main__":
    unittest.main()
