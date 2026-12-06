"""s2t context export: the objectives part, derived from what is confirmed, and nothing else."""
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

import support
from test_cli_chain import run

from strat2task import context, context_export, status
from strat2task.chain import Chain

REPO = Path(__file__).resolve().parent.parent
SIBLING = REPO.parent / "HUNT"
DATE = "2026-12-06"
SHAPES = (re.compile(r"(?<![\d.])\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}(?![\d])"), re.compile(r"\S+@\S+\.\S+"),
          re.compile(r"\b[A-Za-z0-9-]{2,}(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b"), re.compile(r"person:|rivera"))


def exported(*more, folder=None):
    argv = ["--data", folder] if folder else []
    code, out, err = run(*argv, "context", "export", "--date", DATE, *more)
    return code, out, err


class Derived(unittest.TestCase):
    def setUp(self):
        self.code, self.out, self.err = exported()
        self.data = tomllib.loads(self.out)
        self.chain = Chain(Path(REPO / "strat2task" / "data" / "example"))
        from strat2task import cli
        self.records = status.records(cli.EXAMPLE)

    def test_every_ref_is_a_confirmed_objective_or_task_and_a_proposed_task_is_counted(self):
        self.assertEqual(self.code, 0, self.err)
        refs = [i["ref"] for i in self.data["objectives"]]
        self.assertEqual(refs, ["O-01", "O-02", "T-01", "T-02", "T-03", "T-04", "T-06"])
        for ref in refs:
            self.assertTrue(status.holds(self.chain, self.records, ref), ref)
        self.assertNotIn("T-05", refs)
        self.assertIn("T-05", self.err)
        self.assertIn("1 left out", self.err)

    def test_each_item_says_where_it_came_from_and_who_made_it(self):
        for number, item in enumerate(self.data["objectives"], 1):
            self.assertEqual((item["origin"], item["by"], item["priority"]), ("derived", "s2t:chain", number))
            self.assertEqual(item["from"], {"library": "s2t", "id": item["ref"],
                                            "item_sha256": self.chain.sha256(item["ref"])})
            self.assertEqual(item["statement"], self.chain.record(item["ref"])["statement"])
        first = self.data["objectives"][0]
        self.assertEqual(first["attack"], ["T1053.005"])
        self.assertEqual(self.data["schema"], "library-context/1")
        self.assertEqual(self.data["as_of"], DATE)

    def test_two_runs_give_the_same_bytes_and_the_date_is_given(self):
        self.assertEqual(exported()[1], self.out)
        self.assertEqual(run("context", "export")[0], 2)
        self.assertEqual(run("context", "export", "--date", "yesterday")[0], 1)

    def test_the_library_s_own_reader_keeps_every_item_as_proposed(self):
        folder = tempfile.mkdtemp(dir="/dev/shm" if os.path.isdir("/dev/shm") else None)
        try:
            Path(folder, "context.toml").write_text(self.out, encoding="utf-8")
            pack = context.load(folder)
            self.assertEqual((pack.problems, pack.dropped), ([], []))
            self.assertEqual({i["state"] for i in pack.items("objectives")}, {"proposed"})
            self.assertEqual(len(pack.items("objectives")), len(self.data["objectives"]))
        finally:
            for name in os.listdir(folder):
                os.remove(Path(folder, name))
            os.rmdir(folder)

    def test_no_host_address_e_mail_account_or_person(self):
        for pattern in SHAPES:
            self.assertEqual(pattern.findall(self.out), [], pattern.pattern)

    def test_a_statement_that_holds_such_a_shape_is_left_out(self):
        """The chain's own checks refuse most of these first; this is the export's own second look."""
        class Chain_:
            def __init__(self, record):
                self.found = record

            def record(self, rid):
                return self.found

        for text in ("Find it on 192.0.2.7 today.", "Hunt on build.example.org.", "Ask x@example.org to look.",
                     "Ask a.rivera to look.", "Ask person:b.chen to look.", "Seen at 2001:db8::1 on the edge."):
            with self.subTest(text=text), mock.patch.object(status, "holds", return_value=True):
                why = context_export._why_not(Chain_({"statement": text, "basis": "asserted"}), None, "T-01")
                self.assertTrue(why and "statement" in why, why)
        with mock.patch.object(status, "holds", return_value=True):
            self.assertEqual(context_export._why_not(Chain_({"statement": "Hunt for T1053.005 on day 2. Done.",
                                                             "basis": "proposed"}), None, "T-01"), None)
            self.assertEqual(context_export._why_not(Chain_({"statement": "Fine.", "basis": "inferred"}), None, "T-01"),
                             "inferred")

    def test_nothing_unconfirmed_a_stale_or_a_failed_chain_is_exported(self):
        data = support.example()
        support.record(data["chain"], "T-02")["statement"] = "Plan the removal of persistence, edited after confirming."
        folder = support.folder_in(self, chain=data["chain"])
        from strat2task import confirm
        confirm.add(folder, ["S-01", "O-01", "E-01", "T-01"], "a.rivera", support.DATE, subtree=False)
        code, out, err = exported(folder=folder)
        refs = [i["ref"] for i in tomllib.loads(out)["objectives"]] if out.strip() else []
        self.assertTrue(set(refs) <= {"O-01", "T-01"}, refs)
        self.assertNotIn("T-02", refs)
        bad = support.example()
        support.record(bad["chain"], "T-01")["role"] = "nobody"
        code, out, err = exported(folder=support.folder_in(self, chain=bad["chain"]))
        self.assertEqual((code, out), (1, ""))
        self.assertIn("fails its checks", err)

    def test_json_answers_with_the_text_and_the_counts(self):
        code, out, _ = exported("--json")
        found = json.loads(out)
        self.assertEqual((code, found["ok"], found["private"]), (0, True, True))
        self.assertEqual(found["data"]["text"], self.out)
        self.assertEqual((found["data"]["exported"], found["data"]["left_out"]), (7, 1))


class Writing(unittest.TestCase):
    def setUp(self):
        self.where = support.outside_a_repository(self)

    def test_out_writes_one_file_and_nothing_else(self):
        out = self.where / "objectives.toml"
        code, said, err = exported("--out", out)
        self.assertEqual(code, 0, err)
        self.assertEqual(out.read_text(encoding="utf-8"), exported()[1])
        self.assertEqual([p.name for p in self.where.iterdir()], ["objectives.toml"])
        self.assertNotIn(str(self.where), said + err)

    def test_not_into_a_repository_and_not_through_a_link(self):
        (self.where / ".git").mkdir()
        code, _, err = exported("--out", self.where / "objectives.toml")
        self.assertEqual(code, 1)
        self.assertIn("repository", err)
        self.assertFalse((self.where / "objectives.toml").exists())
        clean = support.outside_a_repository(self)
        (clean / "real.toml").write_text("x", encoding="utf-8")
        (clean / "link.toml").symlink_to(clean / "real.toml")
        self.assertEqual(exported("--out", clean / "link.toml")[0], 1)
        self.assertEqual((clean / "real.toml").read_text(encoding="utf-8"), "x")

    def test_it_never_writes_into_the_packaged_example(self):
        code, _, err = exported("--out", REPO / "strat2task" / "data" / "example" / "objectives.toml")
        self.assertEqual(code, 1)
        self.assertFalse((REPO / "strat2task" / "data" / "example" / "objectives.toml").exists())


@unittest.skipUnless(SIBLING.is_dir(), "the sibling HUNT folder is not here")
class HuntReadsIt(unittest.TestCase):
    def hunt(self, *argv):
        script = "import sys; sys.path.insert(0, sys.argv[1]); from attackhunt import cli; sys.exit(cli.main(sys.argv[2:]))"
        done = subprocess.run([sys.executable, "-I", "-c", script, str(SIBLING), *argv], capture_output=True, text=True,
                              env={"PYTHONDONTWRITEBYTECODE": "1"})
        self.assertEqual(done.returncode, 0, done.stderr[-300:])
        return json.loads(done.stdout)

    def test_hunt_keeps_every_item_and_lists_them_as_suggested_until_accepted(self):
        text = exported()[1]
        folder = tempfile.mkdtemp(dir="/dev/shm" if os.path.isdir("/dev/shm") else None)
        try:
            Path(folder, "context.toml").write_text(text, encoding="utf-8")
            checked = self.hunt("context", "check", folder, "--json")["data"]
            self.assertEqual((len(checked["kept"]), checked["dropped"]), (7, []))
            listed = self.hunt("list", "--context", folder, "--json")["context"]
            self.assertEqual(listed["used"], [])
            self.assertIn("s2t-o-01", {row["item"] for row in listed["suggested"]})
        finally:
            for name in os.listdir(folder):
                os.remove(Path(folder, name))
            os.rmdir(folder)


if __name__ == "__main__":
    unittest.main()
