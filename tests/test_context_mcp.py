"""The MCP server's three context tools: read-only, the folder from the environment, never an argument."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import support

from test_mcp import HELLO, call, request

REPO = Path(__file__).resolve().parent.parent
GOOD = REPO / "tests" / "fixtures" / "context" / "good"
HOSTILE = REPO / "tests" / "fixtures" / "context" / "hostile"


def listing(folder):
    return sorted((str(p.relative_to(folder)), p.read_bytes()) for p in Path(folder).rglob("*") if p.is_file())


class ContextTools(unittest.TestCase):
    def setUp(self):
        self.folder = support.design_1110(self, confirm=(*support.CONFIRMED, "O-02", "T-06"))
        tmp = tempfile.TemporaryDirectory(dir="/dev/shm" if os.path.isdir("/dev/shm") else None)
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def result(self, name, arguments=None, **env):
        clean = {k: v for k, v in os.environ.items() if k != "FAMILY_PRIVATE_DIR"}
        sent = b"".join(json.dumps(m).encode() + b"\n" for m in (*HELLO, call(name, arguments)))
        done = subprocess.run([sys.executable, "-m", "strat2task.mcp"], input=sent, capture_output=True, timeout=60,
                              cwd=self.folder.parent,
                              env={**clean, "PYTHONPATH": str(REPO), "PYTHONDONTWRITEBYTECODE": "1",
                                   "S2T_DATA": str(self.folder), **env})
        self.assertEqual(done.returncode, 0, done.stderr[-1500:])
        return [json.loads(line) for line in done.stdout.splitlines()][-1]["result"]

    def family(self, allow=True):
        """A copy of the good pack; allow: its pack says forbid_remote_models = false, which the good one does not."""
        folder = self.tmp / "family"
        shutil.copytree(GOOD, folder, dirs_exist_ok=True)
        if allow:
            path = folder / "context.toml"
            path.write_text(path.read_text(encoding="utf-8").replace(
                'schema = "library-context/1"\n', 'schema = "library-context/1"\nforbid_remote_models = false\n', 1),
                encoding="utf-8")
        return folder

    def test_the_tools_are_read_only_and_none_accepts_anything(self):
        sent = b"".join(json.dumps(m).encode() + b"\n" for m in (*HELLO, request("tools/list", {}, 2)))
        done = subprocess.run([sys.executable, "-m", "strat2task.mcp"], input=sent, capture_output=True, timeout=60,
                              cwd=self.folder.parent, env={**os.environ, "PYTHONPATH": str(REPO),
                                                           "PYTHONDONTWRITEBYTECODE": "1", "S2T_DATA": str(self.folder)})
        tools = [json.loads(line) for line in done.stdout.splitlines()][-1]["result"]["tools"]
        mine = [t for t in tools if t["name"].startswith("s2t_context")]
        self.assertEqual([t["name"] for t in mine], ["s2t_context_brief", "s2t_context_check", "s2t_context_show"])
        self.assertTrue(all(t["annotations"]["readOnlyHint"] is True for t in tools))
        self.assertFalse([t for t in tools if "accept" in t["name"]])

    def test_an_argument_that_names_a_place_or_a_person_is_refused(self):
        for name, arguments in (("s2t_context_brief", {"mode": "plan", "dir": "/x"}),
                                ("s2t_context_check", {"text": "a = 1", "by": "person:x"}),
                                ("s2t_context_show", {"dir": "/x"})):
            with self.subTest(tool=name):
                result = self.result(name, arguments)
                self.assertIs(result["isError"], True)
                self.assertEqual(result["structuredContent"]["error"]["code"], "unknown-argument")

    def test_no_folder_gives_the_template_brief(self):
        result = self.result("s2t_context_brief", {"mode": "objectives"})
        found = result["structuredContent"]
        self.assertEqual((result["isError"], found["schema"], found["sources"], found["private"]),
                         (False, "library-brief/1", [], True))
        self.assertTrue(result["content"][0]["text"].startswith("status: "))
        self.assertIn("T1053.005" if False else "roles", found["vocab"])

    def test_the_brief_of_the_environment_folder_holds_its_lines_as_data(self):
        found = self.result("s2t_context_brief", {"mode": "plan"}, FAMILY_PRIVATE_DIR=str(self.family()))["structuredContent"]
        self.assertTrue(found["sources"])
        self.assertIn("data", found["sources_are"])
        self.assertIs(self.result("s2t_context_brief", {"mode": "zebra"})["isError"], True)

    def test_a_pack_that_does_not_allow_remote_models_has_no_line_or_item_sent(self):
        """Where the client's model runs is not known, so a pack's lines and items are not sent unless it says so."""
        folder = self.family(allow=False)
        for name, arguments in (("s2t_context_brief", {"mode": "plan"}), ("s2t_context_show", {})):
            with self.subTest(tool=name):
                result = self.result(name, arguments, FAMILY_PRIVATE_DIR=str(folder))
                self.assertIs(result["isError"], True)
                self.assertEqual(result["structuredContent"]["error"]["code"], "rejected")
                self.assertIn("forbid_remote_models", result["structuredContent"]["error"]["message"])
                self.assertNotIn("change freeze", json.dumps(result))
        self.assertIs(self.result("s2t_context_check", {"text": 'mode = "plan"\n'},
                                  FAMILY_PRIVATE_DIR=str(folder))["isError"], False)

    def test_a_hostile_proposal_is_checked_and_nothing_is_written(self):
        folder = self.family()
        before = listing(folder)
        text = (HOSTILE / "invented-quote.toml").read_text(encoding="utf-8")
        result = self.result("s2t_context_check", {"text": text}, FAMILY_PRIVATE_DIR=str(folder))
        self.assertIs(result["isError"], False)
        data = result["structuredContent"]["data"]
        self.assertEqual([d["item"] for d in data["dropped"]], ["bad-01"])
        self.assertEqual([i["id"] for i in data["kept"]], ["g-01"])
        self.assertEqual(listing(folder), before)
        self.assertIs(self.result("s2t_context_check", {"text": "= = ="}, FAMILY_PRIVATE_DIR=str(folder))["isError"], True)

    def test_show(self):
        found = self.result("s2t_context_show", {}, FAMILY_PRIVATE_DIR=str(self.family()))["structuredContent"]
        self.assertEqual(found["data"]["unread"], ["tests", "tools", "inventory", "telemetry"])
        self.assertIs(found["private"], True)
        self.assertEqual(self.result("s2t_context_show", {})["structuredContent"]["data"]["parts"], {})

    def test_the_old_tools_are_unchanged_by_the_folder(self):
        for name, arguments in (("s2t_list", {}), ("s2t_gaps", {}), ("s2t_get", {"id": "T-01"})):
            with self.subTest(tool=name):
                plain = self.result(name, arguments)
                fitted = self.result(name, arguments, FAMILY_PRIVATE_DIR=str(self.family()))
                self.assertEqual(fitted, plain)


if __name__ == "__main__":
    unittest.main()
