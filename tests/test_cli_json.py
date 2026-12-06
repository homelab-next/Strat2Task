"""--json: every reading command answers a program with one library-answer/1, and the text forms are as they were."""

import json
import unittest

import support
from test_cli_chain import run

from strat2task import cli, questions, render

EXAMPLE = cli.EXAMPLE
KEYS = {"schema", "library", "version", "command", "ok", "private", "trust", "data", "notes", "cut"}


def answer(case, *argv, code=0, folder=EXAMPLE):
    got, out, err = run("--data", folder, *argv, "--json")
    case.assertEqual(got, code, f"{argv}: {out}{err}")
    found = json.loads(out)
    case.assertEqual((found["schema"], found["library"], found["private"]), ("library-answer/1", "s2t", True))
    if found["ok"]:
        case.assertEqual(set(found), KEYS)
    return found


def text(*argv, folder=EXAMPLE):
    return run("--data", folder, *argv)[1]


class Answers(unittest.TestCase):
    def test_get_a_tasking(self):
        found = answer(self, "get", "TK-T-01")
        printed = text("get", "TK-T-01")
        first, _, rest = printed.partition("\n")
        self.assertEqual((found["command"], found["trust"]),
                         ("get", {"status": "confirmed", "scope": None, "line": first}))
        self.assertEqual(found["data"]["text"], rest)
        self.assertEqual({k: found["data"][k] for k in ("id", "section", "platform", "title")},
                         {"id": "TK-T-01", "section": "summary", "platform": None,
                          "title": "Hunt for scheduled-task persistence on workstations."})
        self.assertEqual(found["data"]["rests_on"][0]["library"], "hunt")
        self.assertFalse(found["cut"])

    def test_get_a_record(self):
        found = answer(self, "get", "E-02", "--section", "measures")
        self.assertEqual(found["trust"]["status"], "confirmed")
        self.assertIn("model-suggested, not accepted", found["data"]["text"])
        self.assertEqual(found["data"]["rests_on"], [])

    def test_list_says_every_label(self):
        found = answer(self, "list")
        items = {item["id"]: item for item in found["data"]["items"]}
        self.assertEqual((found["trust"], found["data"]["total"], found["data"]["more"]),
                         (None, len(text("list").splitlines()), 0))
        self.assertEqual(items["E-03"]["label"], "inferred by model:local-example, not accepted")
        self.assertIn("model-suggested, not accepted", " ".join(items["E-02"]["targets"]))
        self.assertEqual((items["T-05"]["status"], items["T-05"]["kind"], items["T-05"]["label"]),
                         ("proposed", "task", None))

    def test_trace(self):
        found = answer(self, "trace", "T-01")
        self.assertEqual([i["id"] for i in found["data"]["items"]], ["T-01", "E-01", "O-01", "S-01"])
        self.assertEqual(found["data"]["items"][2]["basis"], "cited S1:L6")
        self.assertEqual(found["trust"]["status"], "confirmed")

    def test_match_and_gaps(self):
        found = answer(self, "match", "T-01")
        (item,) = found["data"]["items"]
        self.assertEqual((item["task"], item["matches"][0]["id"], item["gaps"]), ("T-01", "T1053.005", []))
        self.assertEqual(found["trust"]["line"], text("match", "T-01").splitlines()[0])
        found = answer(self, "gaps")
        printed = text("gaps")
        self.assertEqual(found["trust"]["line"], printed.splitlines()[0])
        self.assertEqual(found["data"]["total"], len([x for x in printed.splitlines() if x.startswith("G-")]))
        self.assertEqual([g["id"] for g in found["data"]["items"]],
                         [x.split()[0] for x in printed.splitlines() if x.startswith("G-")])
        only = answer(self, "gaps", "--type", "no-library")
        self.assertEqual({g["type"] for g in only["data"]["items"]}, {"no-library"})

    def test_check(self):
        self.assertEqual(answer(self, "check")["data"], {"problems": [], "warnings": []})
        chain = support.example()["chain"]
        chain["effect"][0]["supports"] = ["O-09"]
        folder = support.folder_in(self, chain=chain)
        found = answer(self, "check", code=1, folder=folder)
        self.assertEqual((found["ok"], found["error"]["code"]), (False, "rejected"))
        self.assertTrue(found["error"]["problems"])

    def test_questions(self):
        found = answer(self, "questions")
        self.assertEqual(found["command"], "questions")
        self.assertEqual(found["data"], json.loads(json.dumps(questions.queue(EXAMPLE))))

    def test_tasking_is_the_document_either_way(self):
        self.assertEqual(run("--data", EXAMPLE, "tasking", "T-01", "--json")[1], text("tasking", "T-01"))


class Refusals(unittest.TestCase):
    def test_an_unknown_id(self):
        for argv in (("get", "T-99"), ("get", "TK-T-99"), ("trace", "T-99"), ("tasking", "T-99"), ("match", "T-99")):
            with self.subTest(argv=argv):
                found = answer(self, *argv, code=2)
                self.assertEqual(found["error"]["code"], "unknown-id")
                self.assertEqual(found["error"]["nearest"], ["T-01", "T-02", "T-03"])
                self.assertNotIn("data", found)
                self.assertEqual(run("--data", EXAMPLE, *argv)[0], 2)

    def test_a_section_a_record_has_not(self):
        found = answer(self, "get", "E-01", "--section", "prompt", code=1)
        self.assertEqual(found["error"]["code"], "not-built")

    def test_arguments_nothing_takes(self):
        for argv, command in ((("get", "T-01", "--colour"), "get"), (("get",), "get"),
                              (("frobnicate",), "unknown"), (("list", "--status", "/srv/x/secret"), "list")):
            with self.subTest(argv=argv):
                found = answer(self, *argv, code=2)
                self.assertEqual((found["command"], found["error"]["code"]), (command, "unknown-argument"))
                self.assertNotIn("secret", found["error"]["message"])

    def test_a_fault_is_answered_without_a_traceback(self):
        from unittest import mock
        with mock.patch("strat2task.reply.trace", side_effect=KeyError("secret")):
            found = answer(self, "trace", "T-01", code=1)
        self.assertEqual(found["error"]["code"], "internal")
        self.assertNotIn("secret", json.dumps(found))

    def test_other_refusals(self):
        found = answer(self, "trace", "T-01", code=1, folder="/no/such/folder")
        self.assertEqual(found["ok"], False)
        self.assertNotIn("/no/such", json.dumps(found))
        chain = support.example()["chain"]
        chain["effect"][0]["supports"] = ["O-09"]
        found = answer(self, "match", code=1, folder=support.folder_in(self, chain=chain))
        self.assertEqual(found["error"]["code"], "rejected")


if __name__ == "__main__":
    unittest.main()
