import unittest

import support
from test_cli_chain import run

from strat2task import cli, gaps


class Commands(unittest.TestCase):
    def setUp(self):
        self.folder = support.confirm_example(support.folder_in(self))

    def run_in(self, *argv):
        return run("--data", self.folder, *argv)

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
        for folder in (self.folder, cli.EXAMPLE):
            code, out, _ = run("--data", folder, "gaps")
            self.assertEqual(code, 0)
            self.assertEqual([line.split()[1] for line in out.splitlines() if line.startswith("G-")],
                             ["T-04", "T-05", "E-02"])
            self.assertIn("T-04 no-library harden (M1026) — under E-01, O-01, S-01", out)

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
