"""The one private folder: --context DIR or FAMILY_PRIVATE_DIR. A pack adds caution and never changes a result."""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import support
from test_cli_chain import run

from strat2task import context, context_cli, llm

REPO = Path(__file__).resolve().parent.parent
FIXTURES = REPO / "tests" / "fixtures" / "context"
GOOD = FIXTURES / "good"
PRIVATE = ("S2T_DATA", "FAMILY_PRIVATE_DIR")


def fresh():
    return tempfile.mkdtemp(dir="/dev/shm" if os.path.isdir("/dev/shm") else None)


class Unchanged(unittest.TestCase):
    """Without --context every command prints what it printed before the pack existed."""

    def test_the_outputs_are_those_of_the_commit_before(self):
        held = json.loads((FIXTURES / "baseline.json").read_text(encoding="utf-8"))
        env = {k: v for k, v in os.environ.items() if k not in PRIVATE}
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        for name, was in held.items():
            with self.subTest(command=name):
                done = subprocess.run([sys.executable, "-m", "strat2task", *was["argv"]], capture_output=True, env=env,
                                      cwd=REPO)
                self.assertEqual(done.returncode, was["code"])
                self.assertEqual(hashlib.sha256(done.stdout).hexdigest(), was["stdout_sha256"])
                self.assertEqual(hashlib.sha256(done.stderr).hexdigest(), was["stderr_sha256"])

    def test_a_pack_changes_no_answer_of_the_chain(self):
        held = json.loads((FIXTURES / "baseline.json").read_text(encoding="utf-8"))
        for name, was in held.items():
            with self.subTest(command=name):
                for how in (["--context", str(GOOD)], ["--context", "/no/such/folder"]):
                    code, out, err = run(*how, *was["argv"])
                    self.assertEqual(code, was["code"])
                    self.assertEqual(hashlib.sha256(out.encode()).hexdigest(), was["stdout_sha256"])
                    self.assertEqual(hashlib.sha256(err.encode()).hexdigest(), was["stderr_sha256"])
                with mock.patch.dict(os.environ, {"FAMILY_PRIVATE_DIR": str(GOOD)}):
                    code, out, _ = run(*was["argv"])
                self.assertEqual(hashlib.sha256(out.encode()).hexdigest(), was["stdout_sha256"])


class Folder(unittest.TestCase):
    def test_the_flag_wins_over_the_variable_and_neither_is_needed(self):
        with mock.patch.dict(os.environ, {"FAMILY_PRIVATE_DIR": "/from/env"}):
            self.assertEqual(context_cli.family_dir("/given"), "/given")
            self.assertEqual(context_cli.family_dir(None), "/from/env")
        with mock.patch.dict(os.environ, {k: v for k, v in os.environ.items() if k != "FAMILY_PRIVATE_DIR"}, clear=True):
            self.assertIsNone(context_cli.family_dir(None))

    def test_the_own_subfolder_is_strat2task_and_nothing_else_is_read(self):
        folder = fresh()
        try:
            Path(folder, "strat2task").mkdir()
            Path(folder, "strat2task", "draft.toml").write_text('base_url = "http://127.0.0.1:9/v1"\n', encoding="utf-8")
            Path(folder, "hunt").mkdir()
            Path(folder, "hunt", "draft.toml").write_text('base_url = "http://127.0.0.1:1/v1"\n', encoding="utf-8")
            self.assertEqual(context_cli.draft_defaults(folder)["base_url"], "http://127.0.0.1:9/v1")
            self.assertEqual(context_cli.draft_defaults(None), {})
            self.assertEqual(context_cli.draft_defaults("/no/such/folder"), {})
        finally:
            shutil.rmtree(folder)

    def test_a_default_it_cannot_read_is_none_and_a_secret_is_never_a_value(self):
        folder = fresh()
        try:
            Path(folder, "strat2task").mkdir()
            Path(folder, "strat2task", "draft.toml").write_text('base_url = 3\ntoken = "sk-abc"\ntoken_env = "X Y"\n',
                                                                encoding="utf-8")
            self.assertEqual(context_cli.draft_defaults(folder), {})
        finally:
            shutil.rmtree(folder)


class Remote(unittest.TestCase):
    """A model on another machine is refused when a private folder is named, unless its pack says otherwise."""

    def setUp(self):
        self.folder = support.with_documents(self, confirmed=[*support.CONFIRMED, "T-05", "O-02", "T-06"])
        self.out = self.folder.parent / "drafts"
        self.pack = Path(fresh())
        self.addCleanup(shutil.rmtree, self.pack)

    def draft(self, *more, url="https://192.0.2.1/v1"):
        return run("--data", self.folder, *more, "draft", "below", "O-01", "--model", "m", "--out", self.out,
                   "--base-url", url)

    def pack_says(self, text):
        (self.pack / "context.toml").write_text('schema = "library-context/1"\n' + text, encoding="utf-8")

    def test_without_a_pack_nothing_changes(self):
        with mock.patch.object(llm, "chat", side_effect=llm.ModelError("no answer")) as chat:
            self.draft()
        self.assertEqual(chat.call_count, 1)

    def test_a_named_folder_forbids_remote_models_unless_its_pack_says_false(self):
        for text in ("", "forbid_remote_models = true\n"):
            self.pack_says(text)
            with mock.patch.object(llm, "chat") as chat:
                code, _, err = self.draft("--context", self.pack)
            self.assertEqual((code, chat.call_count), (1, 0), err)
            self.assertIn("forbid_remote_models", err)
        with mock.patch.object(llm, "chat") as chat, mock.patch.dict(os.environ, {"FAMILY_PRIVATE_DIR": str(self.pack)}):
            self.assertEqual(self.draft()[0], 1)
        self.assertEqual(chat.call_count, 0)
        with mock.patch.object(llm, "chat") as chat:
            self.assertEqual(run("--data", self.folder, "--context", "/no/such/folder", "draft", "below", "O-01",
                                 "--model", "m", "--out", self.out, "--base-url", "https://192.0.2.1/v1")[0], 1)
        self.assertEqual(chat.call_count, 0)

    def test_a_pack_that_says_false_allows_it_but_never_beats_roles_toml(self):
        self.pack_says("forbid_remote_models = false\n")
        with mock.patch.object(llm, "chat", side_effect=llm.ModelError("no answer")) as chat:
            self.draft("--context", self.pack)
        self.assertEqual(chat.call_count, 1)
        path = self.folder / "roles.toml"
        path.write_text("forbid_remote_models = true\n" + path.read_text(encoding="utf-8"), encoding="utf-8")
        with mock.patch.object(llm, "chat") as chat:
            code, _, err = self.draft("--context", self.pack)
        self.assertEqual((code, chat.call_count), (1, 0))
        self.assertIn("forbid_remote_models", err)

    def test_this_machine_is_not_asked_about(self):
        self.pack_says("")
        with mock.patch.object(llm, "chat", side_effect=llm.ModelError("no answer")) as chat:
            self.draft("--context", self.pack, url="http://127.0.0.1:9/v1")
        self.assertEqual(chat.call_count, 1)

    def test_the_folder_can_name_the_endpoint_and_a_flag_wins(self):
        self.pack_says("forbid_remote_models = false\n")
        Path(self.pack, "strat2task").mkdir()
        Path(self.pack, "strat2task", "draft.toml").write_text('base_url = "http://127.0.0.1:9/v1"\n', encoding="utf-8")
        said = []
        with mock.patch.object(llm, "chat", side_effect=llm.ModelError("no answer")), \
                mock.patch("builtins.print", side_effect=lambda *a, **k: said.append(" ".join(map(str, a)))):
            run("--data", self.folder, "--context", self.pack, "draft", "below", "O-01", "--model", "m",
                "--out", self.out)
            run("--data", self.folder, "--context", self.pack, "draft", "below", "O-01", "--model", "m",
                "--out", self.out, "--base-url", "http://127.0.0.1:7/v1")
        sending = [line for line in said if line.startswith("sending")]
        self.assertIn("127.0.0.1:9/v1", sending[0])
        self.assertIn("127.0.0.1:7/v1", sending[1])


if __name__ == "__main__":
    unittest.main()
