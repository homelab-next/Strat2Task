"""describe: what a program that has never seen this library reads first. It reads no folder."""

import json
import unittest

from test_cli_chain import run

from strat2task import __version__, cli, model


class Describe(unittest.TestCase):
    def said(self):
        code, out, err = run("describe", "--json")
        self.assertEqual(code, 0, err)
        return json.loads(out)

    def test_the_head_and_no_folder_read(self):
        found = self.said()
        self.assertEqual((found["schema"], found["contract"], found["library"], found["version"]),
                         ("library-describe/1", 1, "s2t", __version__))
        self.assertEqual(run("--data", "/no/such/folder", "describe", "--json"), run("describe", "--json"))
        self.assertEqual(run("describe")[0], 2)

    def test_the_libraries_a_snapshot_is_taken_of(self):
        self.assertEqual(self.said()["snapshots"]["libraries"], ["hunt", "clear", "case", "path", "harden"])

    def test_the_words(self):
        vocab = self.said()["vocab"]
        self.assertEqual([e["word"] for e in vocab["status"]], list(model.CHAIN_STATUS))
        self.assertEqual({e["word"]: e["tier"] for e in vocab["status"]},
                         {"invalid": "none", "proposed": "draft", "stale": "draft", "confirmed": "checked",
                          "reviewed": "checked", "exercised": "proven"})
        self.assertEqual((vocab["gates"], vocab["gap_types"], vocab["kinds"]),
                         (["none", "confirm-chain"], list(model.GAP_TYPES), list(model.KINDS)))
        self.assertEqual(vocab["action_effect"], list(model.ACTION_EFFECTS))

    def test_the_schemas(self):
        schemas = self.said()["schemas"]
        self.assertEqual(schemas["s2t-tasking/2"],
                         {"private": True, "maps": ["header.snapshots"],
                          "hash": {"field": "header.tasking_sha256", "without": ["header.tasking_sha256"]}})
        self.assertEqual(schemas["s2t-outcome/1"]["private"], True)

    def test_every_command_s_example_runs(self):
        found = self.said()
        for command in found["commands"]:
            with self.subTest(command=command["name"]):
                self.assertIn(command["emits"], found["schemas"])
                example = [str(cli.EXAMPLE) if word == "strat2task/data/example" else word
                           for word in command["example"]]
                self.assertEqual(run(*example)[0], 0)


if __name__ == "__main__":
    unittest.main()
