"""PATH writes its own catalogue in a shape of its own: no vocab, no sections or status, types as items, and an ID
unique only within its kind. The adapter checks that file and states it as this reader takes one."""

import json
import unittest

import support
from test_cli_chain import run

from strat2task import catalogue


def item(item_id, kind, title):
    return {"id": item_id, "kind": kind, "title": title, "sha256": support.sha256([item_id, kind]),
            "action_effect": "read-only"}


def theirs(**more):
    items = [item("account", "type", "Account"), item("assets", "inventory", "Asset list"),
             item("assets", "source", "Asset list"), item("host", "type", "Host"),
             item("host-accounts", "pivot", "Accounts seen on a host"), item("triage", "playbook", "Triage a host")]
    return support.sealed({"schema": "library-catalogue/1", "library": "path", "version": "0.17.0",
                           "items": items, **more})


class Path_(unittest.TestCase):
    def setUp(self):
        self.folder = support.confirm_example(support.folder_in(self, catalogues={
            k: v for k, v in support.example_catalogues().items() if k != "path"}))

    def take(self, data):
        source = self.folder.parent / "path.json"
        source.write_text(json.dumps(data), encoding="utf-8")
        return run("--data", self.folder, "snapshot", "path", "--from", source, "--date", "2026-12-06")

    def test_it_becomes_a_snapshot_a_match_can_use(self):
        given = theirs()
        code, out, err = self.take(given)
        self.assertEqual(code, 0, err)
        found = catalogue.load(self.folder)
        self.assertEqual(found.problems, [])
        self.assertEqual(found["path"].vocab, {"types": ["account", "host"]})
        self.assertEqual((found["path"].item("assets")["kind"], found["path"].item("host-accounts")["status"]),
                         ("inventory", "listed"))
        self.assertIsNone(found["path"].item("account"))
        written = json.loads((self.folder / "catalogues" / "path.json").read_text(encoding="utf-8"))
        self.assertEqual((written["taken"], written["source_content_sha256"]),
                         ("2026-12-06", given["content_sha256"]))
        tasking = support.built(self.folder, "T-03")[0]
        self.assertEqual([m["route"] for m in tasking["matches"] if m["library"] == "path"], ["unknown"])
        first = (self.folder / "catalogues" / "path.json").read_bytes()
        self.take(given)
        self.assertEqual((self.folder / "catalogues" / "path.json").read_bytes(), first)

    def test_a_changed_or_unknown_file_is_refused(self):
        changed = theirs()
        changed["items"][0]["title"] = "Other"
        twice = theirs()
        twice = support.sealed({**twice, "items": [*twice["items"], item("assets", "pivot", "Another")]})
        kindless = support.sealed({**theirs(), "items": [{"id": "x"}]})
        for word, data in (("content_sha256", changed), ("twice", twice), ("item", kindless),
                           ("schema", support.sealed({**theirs(), "schema": "library-catalogue/2"})),
                           ("types", support.sealed({**theirs(), "items": [item("assets", "inventory", "A")]}))):
            with self.subTest(word=word):
                code, _, err = self.take(data)
                self.assertEqual(code, 1, err)
                self.assertIn(word, err)
                self.assertFalse((self.folder / "catalogues" / "path.json").exists())

    def test_the_other_libraries_are_checked_and_copied(self):
        for library in ("clear", "case"):
            source = self.folder.parent / f"{library}.json"
            source.write_text(json.dumps(support.sealed(support.example_catalogues()[library])), encoding="utf-8")
            with self.subTest(library=library):
                code, _, err = run("--data", self.folder, "snapshot", library, "--from", source, "--date",
                                   "2026-12-06")
                self.assertEqual(code, 0, err)


if __name__ == "__main__":
    unittest.main()
