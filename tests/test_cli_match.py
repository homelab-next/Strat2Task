import unittest

import support
from test_cli_chain import at_terminal, run

from strat2task import cli, gaps


class Commands(unittest.TestCase):
    def setUp(self):
        self.folder = support.confirm_example(support.folder_in(self))

    def run_in(self, *argv):
        return (at_terminal if argv[0] == "gap" else run)("--data", self.folder, *argv)

    def lines(self, *argv):
        code, out, _ = self.run_in(*argv)
        self.assertEqual(code, 0, out)
        return out.splitlines()

    def test_every_first_line_starts_status(self):
        for argv in (["match"], ["match", "T-01"], ["gaps"], ["gaps", "--type", "no-match"], ["coverage"],
                     ["gap", "note", "G-0003", "--by", "a.rivera", "--date", support.DATE, "--text", "seen"],
                     ["gap", "accept", "G-0003", "--by", "a.rivera", "--date", support.DATE, "--why", "later",
                      "--review-by", "2027-06-01"]):
            with self.subTest(argv=argv):
                self.assertTrue(self.lines(*argv)[0].startswith("status:"))

    def test_gaps_in_order(self):
        for folder, wanted in ((self.folder, ["T-04 no-library", "T-05 no-match", "E-02 no-target"]),
                               (cli.EXAMPLE, ["T-04 no-library", "T-05 no-match", "O-01 conflict", "O-02 no-parent",
                                              "T-06 no-parent", "T-06 not-recorded", "E-02 suggested-target", "E-03 no-target",
                                              "E-03 not-recorded"])):
            code, out, _ = run("--data", folder, "gaps")
            self.assertEqual(code, 0)
            found = [" ".join(line.split()[1:3]) for line in out.splitlines() if line.startswith("G-")]
            self.assertEqual(sorted(found), sorted(wanted))
            self.assertEqual(found[:2], wanted[:2])
            self.assertIn("T-04 no-library harden (M1026) — under E-01, O-01, S-01", out)

    def test_an_unserved_objective_a_model_wrote_keeps_its_label(self):
        data = support.example()
        data["chain"]["objective"].append({"id": "O-09", "statement": "Servers are known.", "basis": "proposed",
                                           "author": "model:x"})
        folder = support.confirm_example(support.folder_in(self, chain=data["chain"]))
        self.assertIn("unserved: O-09 Servers are known. (written by model:x, not accepted)",
                      run("--data", folder, "gaps")[1])

    def test_untraced_work_has_its_own_heading_and_line(self):
        data = support.with_t6()
        support.record({"task": data["task"]}, "T-06")["match"] = [{"library": "hunt", "id": "T9999"}]
        folder = support.confirm_example(support.folder_in(self, chain=data), [*support.CONFIRMED, "T-05", "T-06"])
        out = run("--data", folder, "gaps")[1]
        before, _, after = out.partition("not traced to a strategy:\n")
        self.assertIn("T-06 no-item", after)
        self.assertNotIn("T-06 no-item", before)
        self.assertIn("T-04 no-library", before)
        out = run("--data", folder, "coverage")[1].splitlines()
        self.assertIn("not traced to a strategy: 1 task (T-06)", out)
        self.assertIn("rooted in a confirmed strategy: objective 1 of 1; effect 2 of 2; task 5 of 6", out)
        self.assertIn("levels with no document: strategic, operational, tactical, task", out)

    def test_gaps_of_one_type(self):
        found = [line for line in self.lines("gaps", "--type", "no-match") if line.startswith("G-")]
        self.assertEqual([line.split()[1] for line in found], ["T-05"])
        self.assertEqual(self.run_in("gaps", "--type", "nonsense")[0], 2)

    def test_coverage(self):
        out = self.lines("coverage")
        self.assertIn("O-01: 5 tasks, 3 matched, 2 gaps", out)
        self.assertIn("S-01: 5 tasks, 3 matched, 2 gaps", out)

    def test_match(self):
        out = "\n".join(self.lines("match"))
        self.assertIn("hunt T1053.005 windows: drafted (snapshot 2026-12-05)", out)
        self.assertIn("T-05  no match", out)
        self.assertNotIn("T-02", "\n".join(self.lines("match", "T-01")))
        self.assertEqual(self.run_in("match", "E-01")[0], 1)

    def test_accept_and_note_are_shown_and_the_gap_stays(self):
        self.lines("gap", "accept", "G-0003", "--by", "a.rivera", "--date", support.DATE, "--why", "next year",
                   "--review-by", "2027-06-01")
        self.lines("gap", "note", "G-0003", "--by", "a.rivera", "--date", support.DATE, "--text", "asked the team")
        out = "\n".join(self.lines("gaps"))
        self.assertIn("accepted by a.rivera, review by 2027-06-01", out)
        self.assertIn("asked the team", out)
        self.assertEqual(len(gaps.read(self.folder)["accept"]), 1)
        self.assertEqual(self.run_in("gap", "note", "G-0099", "--by", "a.rivera", "--date", support.DATE,
                                     "--text", "x")[0], 1)

    def test_an_invalid_chain_and_a_broken_snapshot(self):
        (self.folder / "catalogues" / "hunt.json").write_text("{}", encoding="utf-8")
        code, out, _ = self.run_in("gaps")
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("status:"))
        self.assertIn("no-catalogue", out)
        data = support.example()
        support.record(data["chain"], "T-01")["role"] = "nobody"
        support.rewrite(self.folder, data["chain"])
        code, out, _ = self.run_in("coverage")
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("status: invalid"))
        self.assertNotIn("matched", out)


if __name__ == "__main__":
    unittest.main()
