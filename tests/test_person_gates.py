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

from strat2task import confirm, conflicts, sources
from strat2task.chain import Chain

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


class Authority(unittest.TestCase):
    """Which document's word carries is a person's to set; a document nobody ranked out-ranks nothing."""

    def setUp(self):
        self.folder = support.with_documents(self)
        self.original = self.folder.parent / "plan.txt"
        self.original.write_text("A plan.\n", encoding="utf-8")

    def ranked(self, by):
        return [["intake", self.original, "--authority", "8", "--by", by],
                ["document", "S2", "--authority", "8", "--by", by],
                ["document", "add", "--link", "the shelf", "--level", "tactical", "--title", "Watch", "--authority",
                 "8", "--by", by]]

    def test_no_terminal_no_authority(self):
        before = files(self.folder)
        for argv in self.ranked("a.rivera"):
            for end in (None, "stdin", "stdout"):
                with self.subTest(argv=argv, not_a_terminal=end or "both"):
                    found = run("--data", self.folder, *argv) if end is None else \
                        at_terminal("--data", self.folder, *argv, **{end: io.StringIO()})
                    self.assertEqual(found[0], 1)
                    self.assertIn(SENTENCE, found[2])
        self.assertEqual(files(self.folder), before)

    def test_at_a_terminal_only_a_listed_person(self):
        before = files(self.folder)
        for by in ("nobody", "model:x"):
            for argv in self.ranked(by):
                with self.subTest(argv=argv):
                    code, _, err = at_terminal("--data", self.folder, *argv)
                    self.assertEqual(code, 1, err)
                    self.assertIn(by, err)
        self.assertEqual(files(self.folder), before)
        for argv in self.ranked("a.rivera")[:2]:
            code, _, err = at_terminal("--data", self.folder, *argv)
            self.assertEqual(code, 0, err)
        self.assertEqual([e.get("authority") for e in sources.load_manifest(self.folder)["sources"]], [7, 8, 8])

    def test_a_date_or_a_replacement_is_a_persons_too(self):
        before = files(self.folder)
        deciding = [["document", "S2", "--issued", "2099-01-01"], ["document", "S2", "--replaces", "S1"],
                    ["intake", self.original, "--replaces", "S1"], ["intake", self.original, "--issued", "2099-01-01"]]
        for argv in deciding:
            for end in (None, "stdin", "stdout"):
                with self.subTest(argv=argv, not_a_terminal=end or "both"):
                    argv_ = [*argv, "--by", "a.rivera"]
                    found = run("--data", self.folder, *argv_) if end is None else \
                        at_terminal("--data", self.folder, *argv_, **{end: io.StringIO()})
                    self.assertEqual(found[0], 1)
                    self.assertIn(SENTENCE, found[2])
            for by in ("nobody", "model:x"):
                with self.subTest(argv=argv, by=by):
                    code, _, err = at_terminal("--data", self.folder, *argv, "--by", by)
                    self.assertEqual(code, 1, err)
                    self.assertIn(by, err)
        self.assertEqual(files(self.folder), before)
        code, _, err = at_terminal("--data", self.folder, "document", "S2", "--issued", "2027-01-01", "--by",
                                   "a.rivera")
        self.assertEqual(code, 0, err)

    def test_a_title_a_level_and_a_version_stay_free(self):
        for argv in (["document", "S2", "--title", "Plan", "--version", "2", "--level", "task"],
                     ["intake", self.original, "--title", "Plan"]):
            code, _, err = run("--data", self.folder, *argv)
            self.assertEqual(code, 0, err)

    def test_without_authority_the_commands_stay_free_and_set_none(self):
        folder = self.folder.parent / "fresh"
        for argv in (["intake", self.original, "--level", "task"], ["document", "S1", "--title", "Plan"],
                     ["document", "add", "--link", "the shelf", "--level", "tactical", "--title", "Watch"]):
            code, _, err = run("--data", folder, *argv)
            self.assertEqual(code, 0, err)
        self.assertEqual([e.get("authority") for e in sources.load_manifest(folder)["sources"]], [None, None])
        self.assertNotIn("authority", (folder / "manifest.json").read_text(encoding="utf-8"))
        self.assertIn("authority not set", run("--data", folder, "documents")[1])


class Unranked(unittest.TestCase):
    def prevails(self, authority, issued=(None, None), chain=None):
        from test_conflicts import chain_with
        folder = support.with_documents(self, chain=chain or chain_with(), authority=authority, issued=issued)
        found = Chain(folder)
        (one,) = conflicts.found(found, [])
        return one["prevails"]["id"], folder

    def test_an_unranked_document_never_out_ranks_a_ranked_one(self):
        for rank in range(1, 10):
            with self.subTest(rank=rank):
                self.assertEqual(self.prevails((None, rank), issued=("2027-01-01", "2026-01-01"))[0], "O-02")
                self.assertEqual(self.prevails((rank, None), issued=("2026-01-01", "2027-01-01"))[0], "O-01")

    def test_nor_another_unranked_one_by_its_date(self):
        self.assertIsNone(self.prevails((None, None), issued=("2026-01-01", "2027-01-01"))[0])

    def test_nor_an_assertion(self):
        from test_conflicts import chain_with
        chain = chain_with(O_01={"basis": "asserted", "by": "person:a.rivera", "at": None})
        self.assertIsNone(self.prevails((None, None), chain=chain)[0])

    def test_the_tasking_says_it_is_not_set(self):
        _, folder = self.prevails((None, None))
        support.confirm_example(folder, [*support.CONFIRMED, "O-02"])
        found, _, _ = support.built(folder, "T-01")
        self.assertIn("authority not set", found["prompt"])
        self.assertNotIn("authority None", found["prompt"])


if __name__ == "__main__":
    unittest.main()
