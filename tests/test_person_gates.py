"""Only a person passes gates: every command that records a person's decision wants a terminal and a listed person."""

import io
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

import support
from test_cli_chain import at_terminal, run

from strat2task import confirm

REPO = Path(__file__).resolve().parent.parent
SENTENCE = "records a person's decision, so it runs only for a person at a terminal"


def files(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


def decisions(by):
    """Each command that records a person's decision, as that person would type it."""
    dated = ["--by", by, "--date", support.DATE]
    return [["confirm", "T-05", *dated],
            ["confirm", "E-01", "--subtree", *dated],
            ["review", "T-01", *dated, "--verdict", "pass", "--notes", "plausible"],
            ["link", "T-02", "S-01", "--by", by],
            ["gap", "accept", "G-0003", *dated, "--why", "later", "--review-by", "2027-06-01"],
            ["gap", "note", "G-0003", *dated, "--text", "seen"]]


class Gates(unittest.TestCase):
    def setUp(self):
        self.folder = support.confirm_example(support.folder_in(self))

    def test_no_terminal_nothing_recorded(self):
        before = files(self.folder)
        for argv in decisions("a.rivera"):
            with self.subTest(argv=argv), mock.patch.dict(os.environ, {"S2T_BY": "a.rivera"}):
                code, out, err = run("--data", self.folder, *argv)
                self.assertEqual((code, out), (1, ""))
                self.assertIn(SENTENCE, err)
        self.assertEqual(files(self.folder), before)

    def test_a_terminal_at_one_end_only(self):
        before = files(self.folder)
        for end in ("stdin", "stdout"):
            for argv in decisions("a.rivera"):
                with self.subTest(argv=argv, not_a_terminal=end):
                    self.assertEqual(at_terminal("--data", self.folder, *argv, **{end: io.StringIO()})[0], 1)
        self.assertEqual(files(self.folder), before)

    def test_piped_from_a_shell(self):
        before = files(self.folder)
        for argv in decisions("a.rivera"):
            with self.subTest(argv=argv):
                done = subprocess.run([sys.executable, "-m", "strat2task", "--data", str(self.folder), *argv],
                                      cwd=REPO, input="y\n", capture_output=True, text=True, timeout=60,
                                      env={**os.environ, "S2T_BY": "a.rivera", "PYTHONDONTWRITEBYTECODE": "1"})
                self.assertEqual(done.returncode, 1, done.stdout + done.stderr)
                self.assertIn(SENTENCE, done.stderr)
        self.assertEqual(files(self.folder), before)

    def test_at_a_terminal_a_listed_person_records_each(self):
        for argv in decisions("a.rivera"):
            if argv[0] == "review":
                argv[argv.index("a.rivera")] = "m.okafor"
            with self.subTest(argv=argv):
                before = files(self.folder)
                code, _, err = at_terminal("--data", self.folder, *argv)
                self.assertEqual(code, 0, err)
                self.assertNotEqual(files(self.folder), before)

    def test_at_a_terminal_only_a_listed_person(self):
        before = files(self.folder)
        for by in ("nobody", "model:x"):
            for argv in decisions(by):
                if argv[0] == "review" and by.startswith("model:"):
                    continue
                with self.subTest(argv=argv):
                    code, _, err = at_terminal("--data", self.folder, *argv)
                    self.assertEqual(code, 1, err)
                    self.assertIn(by, err)
        self.assertEqual(files(self.folder), before)

    def test_link_asks_who_as_ask_does(self):
        before = files(self.folder)
        code, _, err = at_terminal("--data", self.folder, "link", "T-02", "S-01")       # two people: which one?
        self.assertEqual(code, 1, err)
        self.assertIn("--by", err)
        self.assertEqual(files(self.folder), before)
        with mock.patch.dict(os.environ, {"S2T_BY": "a.rivera"}):
            code, _, err = at_terminal("--data", self.folder, "link", "T-02", "S-01")
        self.assertEqual(code, 0, err)

    def test_a_models_review_is_not_a_persons_decision(self):
        code, _, err = run("--data", self.folder, "review", "T-01", "--by", "model:x", "--date", support.DATE,
                           "--verdict", "pass", "--notes", "plausible")
        self.assertEqual(code, 0, err)
        self.assertEqual([e["by"] for e in confirm.reviews(self.folder)], ["model:x"])

    def test_the_library_takes_the_name_from_its_host(self):
        confirm.add(self.folder, ["T-05"], "a.rivera", support.DATE)
        self.assertIn("T-05", [e["id"] for e in confirm.read(self.folder)])


if __name__ == "__main__":
    unittest.main()
