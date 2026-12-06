"""The export for PATH: the body of its explore request, types only, and the command line that asks the same."""

import json
import unittest

import support

from strat2task import export_path, render, tasking
from strat2task.model import Refused


def folder_with(case, key, catalogues=None, confirmed=True):
    data = support.example()
    support.record(data["chain"], "T-03")["match"][1] = {"library": "path", **key}
    folder = support.folder_in(case, chain=data["chain"], catalogues=catalogues)
    return support.confirm_example(folder) if confirmed else folder


def of(folder, task="T-03"):
    return support.built(folder, task)[0]


class Path_(unittest.TestCase):
    def setUp(self):
        self.folder = support.confirm_example(support.folder_in(self))

    def test_host_to_account(self):
        found = of(self.folder)
        self.assertEqual(export_path.body(found), {"starts": [{"type": "host"}],
                                                   "goals": [{"kind": "type", "type": "account"}]})
        self.assertEqual(export_path.command(found), "pivot routes --start host --goal account")

    def test_an_inventory_goal_and_the_order_of_the_match(self):
        found = of(folder_with(self, {"starts": ["host", "address"], "goals": ["inventory:assets", "account"]}))
        self.assertEqual(export_path.body(found),
                         {"starts": [{"type": "host"}, {"type": "address"}],
                          "goals": [{"kind": "inventory", "inventory": "assets"},
                                    {"kind": "type", "type": "account"}]})
        self.assertEqual(export_path.command(found),
                         "pivot routes --start host --start address --goal inventory:assets --goal account")

    def test_a_type_that_is_not_in_the_snapshot_never_reaches_the_body(self):
        found = of(folder_with(self, {"starts": ["host"], "goals": ["planet"]}))
        self.assertIn("no-type", [g["type"] for g in found["gaps"]])
        with self.assertRaisesRegex(Refused, "gaps"):
            export_path.body(found)
        self.assertIsNone(found["for"]["path"])
        self.assertIn("gaps", found["for"]["path_reason"])
        self.assertNotIn("planet", json.dumps(found["for"]))

    def test_only_one_match_is_asked_and_the_others_are_named(self):
        data = support.example()
        support.record(data["chain"], "T-03")["match"].append(
            {"library": "path", "starts": ["address"], "goals": ["inventory:assets"]})
        found = of(support.confirm_example(support.folder_in(self, chain=data["chain"])))
        self.assertEqual(export_path.body(found)["starts"], [{"type": "address"}])
        self.assertEqual(export_path.report(found), ["not written: path host->account"])

    def test_refused_when_unconfirmed_or_without_a_path_match(self):
        with self.assertRaisesRegex(Refused, "confirm"):
            export_path.body(of(support.folder_in(self)))
        with self.assertRaisesRegex(Refused, "no match for PATH"):
            export_path.command(of(self.folder, "T-01"))

    def test_in_the_tasking_and_on_the_command_line(self):
        from test_cli_chain import run
        found, chain, catalogues = support.built(self.folder, "T-03")
        self.assertEqual(found["for"]["path"], {"body": export_path.body(found),
                                                "command": export_path.command(found), "not_written": []})
        self.assertIsNone(found["for"]["path_reason"])
        self.assertEqual(tasking.problems(found, chain, catalogues), [])
        self.assertIn("pivot routes --start host --goal account", render.text(found, "path"))
        code, out, err = run("--data", self.folder, "export", "path", "T-03")
        self.assertEqual(code, 0, err)
        lines = out.rstrip("\n").split("\n")
        self.assertEqual(json.loads("\n".join(lines[:-1])), export_path.body(found))
        self.assertEqual(lines[-1], "pivot routes --start host --goal account")
        self.assertEqual(run("--data", self.folder, "export", "path", "T-01")[0], 1)


if __name__ == "__main__":
    unittest.main()
