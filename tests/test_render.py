import json
import os
import unittest
from pathlib import Path

import support
from test_cli_chain import run

from strat2task import cli, render, tasking

SECTIONS = ("summary", "trace", "measures", "matches", "gaps", "prompt", "case", "path")


class Render(unittest.TestCase):
    def setUp(self):
        self.folder = support.confirm_example(support.folder_in(self))

    def run_in(self, *argv):
        return run("--data", self.folder, *argv)

    def test_the_designs_example(self):
        wanted = (support.FIXTURES / "get-TK-T-01.txt").read_text(encoding="utf-8")
        self.assertEqual(self.run_in("get", "TK-T-01")[:2], (0, wanted))
        self.assertEqual(run("--data", cli.EXAMPLE, "get", "TK-T-01")[1], wanted)

    def test_every_section_starts_with_what_it_rests_on(self):
        for task, state, count in (("T-01", "confirmed (a.rivera) | traced to: strategy", 0),
                                   ("T-04", "confirmed (a.rivera) | traced to: strategy", 1),
                                   ("T-05", "proposed (not confirmed) | traced to: task, NOT TO A STRATEGY | above, "
                                            "not accepted: E-01 [link proposed], O-01 [beyond], S-01 [beyond]", 1)):
            for section in SECTIONS:
                with self.subTest(task=task, section=section):
                    found = support.built(self.folder, task)[0]
                    first = render.text(found, section).splitlines()[0]
                    self.assertTrue(first.startswith(f"status: {state} | rests on: "), first)
                    self.assertTrue(first.endswith(f"| gaps: {count}"), first)

    def test_sections(self):
        def get(rid, section):
            code, out, err = self.run_in("get", rid, "--section", section)
            self.assertEqual(code, 0, err)
            return out

        self.assertIn("O-01", get("TK-T-01", "trace"))
        self.assertIn("unexplained-scheduled-tasks", get("TK-T-01", "measures"))
        self.assertIn("hunt get T1053.005", get("TK-T-01", "matches"))
        self.assertIn("harden", get("TK-T-04", "gaps"))
        self.assertIn("not available:", get("TK-T-03", "case"))
        self.assertIn("not available:", get("TK-T-03", "path"))
        self.assertIn("NOT CONFIRMED", get("TK-T-05", "summary"))
        self.assertTrue(get("E-02", "summary").startswith("status: confirmed (chain)"))
        self.assertIn("benign-explained-per-week", get("E-02", "gaps"))
        self.assertEqual(self.run_in("get", "TK-T-01", "--section", "nothing")[0], 2)
        self.assertEqual(self.run_in("get", "E-01", "--section", "prompt")[0], 1)
        self.assertEqual(self.run_in("get", "TK-E-01")[0], 1)
        self.assertEqual(self.run_in("get", "../T-01")[0], 1)

    def test_a_long_answer_is_cut_and_says_so(self):
        found = support.built(self.folder)[0]
        found["trace"] = found["trace"] * 2000
        out = render.text(found, "trace")
        self.assertLessEqual(len(out), 60_000)
        self.assertIn("cut", out.splitlines()[-1])

    def test_tasking_prints_json_and_writes_files(self):
        code, out, _ = self.run_in("tasking", "T-01")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out), support.built(self.folder)[0])
        where = self.folder.parent / "out"
        code, out, _ = self.run_in("tasking", "--all", "--out", where)
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("status:"))
        self.assertEqual(sorted(p.name for p in where.iterdir()),
                         [f"TK-T-0{n}.{e}" for n in range(1, 6) for e in ("json", "md")])
        first = (where / "TK-T-01.json").read_bytes()
        self.assertEqual(self.run_in("tasking", "TK-T-01", "--out", where)[0], 0)
        self.assertEqual((where / "TK-T-01.json").read_bytes(), first)
        self.assertEqual(self.run_in("tasking", "--all")[0], 0)
        self.assertTrue((self.folder / "taskings" / "TK-T-05.md").is_file())

    def test_where_nothing_is_written(self):
        target = self.folder.parent / "victim"
        target.write_text("keep", encoding="utf-8")
        where = self.folder.parent / "out"
        where.mkdir()
        os.symlink(target, where / "TK-T-01.json")
        self.assertEqual(self.run_in("tasking", "T-01", "--out", where)[0], 1)
        self.assertEqual(target.read_text(encoding="utf-8"), "keep")
        for out in (self.folder / "chain", self.folder / "records" / "x", self.folder / "catalogues"):
            self.assertEqual(self.run_in("tasking", "T-01", "--out", out)[0], 1, out)
        self.assertEqual(run("--data", cli.EXAMPLE, "tasking", "--all")[0], 1)
        self.assertEqual(self.run_in("tasking")[0], 2)
        self.assertEqual(self.run_in("tasking", "T-01", "--all")[0], 2)


if __name__ == "__main__":
    unittest.main()
