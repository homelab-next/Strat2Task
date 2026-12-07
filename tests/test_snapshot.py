"""s2t snapshot: taking a library's snapshot into the strategy folder, and what a newer one would change."""

import copy
import json
import unittest

import support
from test_cli_chain import run

from strat2task import catalogue, cli, match


def hunt():
    return support.sealed(support.example_catalogues()["hunt"])


def save(case, folder, data, name="new.json"):
    path = folder.parent / name
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


class Take(unittest.TestCase):
    def setUp(self):
        self.folder = support.folder_in(self, catalogues={})

    def take(self, source, library="hunt", date="2026-12-06"):
        return run("--data", self.folder, "snapshot", library, "--from", source, "--date", date)

    def test_what_a_library_wrote_is_checked_and_copied(self):
        data = hunt()
        del data["taken"]
        data["added"] = {"kept": "as written"}
        data = support.sealed(data)
        source = save(self, self.folder, data)
        code, out, err = self.take(source)
        self.assertEqual(code, 0, err)
        written = (self.folder / "catalogues" / "hunt.json").read_bytes()
        self.assertEqual(json.loads(written), {**data, "taken": "2026-12-06"})
        self.assertEqual((catalogue.load(self.folder).problems, sorted(catalogue.load(self.folder))), ([], ["hunt"]))
        self.take(source)
        self.assertEqual((self.folder / "catalogues" / "hunt.json").read_bytes(), written)
        self.assertEqual(sorted(p.name for p in (self.folder / "catalogues").iterdir()), ["hunt.json"])

    def test_path_s_snapshot_is_taken_as_it_is(self):
        source = support.FIXTURES / "path-0.18.0.json"
        code, _, err = self.take(source, "path")
        self.assertEqual(code, 0, err)
        written = json.loads((self.folder / "catalogues" / "path.json").read_text(encoding="utf-8"))
        self.assertEqual(written, {**json.loads(source.read_text(encoding="utf-8")), "taken": "2026-12-06"})
        self.assertEqual(catalogue.load(self.folder).problems, [])

    def test_harden_s_real_catalogue_is_taken_and_a_task_can_name_its_measure(self):
        source = support.FIXTURES / "harden-real.json"
        code, _, err = self.take(source, "harden")
        self.assertEqual(code, 0, err)
        written = json.loads((self.folder / "catalogues" / "harden.json").read_text(encoding="utf-8"))
        self.assertEqual(written, {**json.loads(source.read_text(encoding="utf-8")), "taken": "2026-12-06"})
        found = catalogue.load(self.folder)
        self.assertEqual((sorted(found), found.problems), (["harden"], []))
        hit, failed = match.evaluate({"library": "harden", "id": "M1016", "platform": "containers"}, found)
        self.assertEqual((failed, hit["library"], hit["id"], hit["status"], hit["action_effect"], hit["weak"]),
                         ([], "harden", "M1016", "skeleton", "changes", True))
        self.assertEqual(match.evaluate({"library": "harden", "id": "M1026"}, found)[1][0][0], "no-item")
        self.assertEqual(match.evaluate({"library": "harden", "id": "m1016"}, found)[1][0][0], "no-item")
        self.assertEqual(run("--data", self.folder, "snapshot", "harden", "--from", support.FIXTURES / "path-0.18.0.json",
                             "--date", "2026-12-06")[0], 1)

    def test_a_path_file_with_no_vocab_is_refused(self):
        items = [{"id": "assets", "kind": kind, "title": "Asset list", "sha256": support.sha256(kind),
                  "action_effect": "read-only"} for kind in ("inventory", "source")]
        old = support.sealed({"schema": "library-catalogue/1", "library": "path", "version": "0.17.0", "items": items})
        code, _, err = self.take(save(self, self.folder, old), "path")
        self.assertEqual(code, 1, err)
        self.assertIn("vocab: missing", err)
        self.assertFalse((self.folder / "catalogues" / "path.json").exists())

    def test_refused_and_nothing_written(self):
        broken = hunt()
        broken["items"][0]["status"] = "tested"
        other = support.sealed(support.example_catalogues()["case"])
        for what, source in (("content_sha256", save(self, self.folder, broken, "broken.json")),
                             ("library", save(self, self.folder, other, "other.json")),
                             ("file", self.folder.parent)):
            with self.subTest(what=what):
                code, _, err = self.take(source)
                self.assertEqual(code, 1, err)
                self.assertIn(what, err)
        self.assertEqual(self.take(save(self, self.folder, hunt()), date="today")[0], 1)
        self.assertFalse((self.folder / "catalogues" / "hunt.json").exists())

    def test_not_beside_another_file_of_the_same_library(self):
        (self.folder / "catalogues").mkdir()
        (self.folder / "catalogues" / "mine.json").write_text(json.dumps(hunt()), encoding="utf-8")
        code, _, err = self.take(save(self, self.folder, hunt()))
        self.assertEqual(code, 1)
        self.assertIn("mine.json", err)

    def test_not_into_the_packaged_example(self):
        source = save(self, self.folder, hunt())
        self.assertEqual(run("--data", cli.EXAMPLE, "snapshot", "hunt", "--from", source, "--date", "2026-12-06")[0], 1)


class Diff(unittest.TestCase):
    def setUp(self):
        self.folder = support.folder_in(self)
        self.old = save(self, self.folder, hunt(), "old.json")

    def diff(self, change):
        data = copy.deepcopy(hunt())
        change(next(i for i in data["items"] if i["id"] == "T1053.005"), data)
        new = save(self, self.folder, support.sealed(data))
        before = sorted(p.read_bytes() for p in (self.folder / "catalogues").iterdir())
        found = run("--data", self.folder, "snapshot", "diff", self.old, new)
        self.assertEqual(sorted(p.read_bytes() for p in (self.folder / "catalogues").iterdir()), before)
        return found

    def test_nothing_changed(self):
        self.assertEqual(self.diff(lambda item, data: None)[:2], (0, "hunt: no match of this chain changes\n"))

    def test_a_changed_item(self):
        code, out, err = self.diff(lambda item, data: item.update(sha256="1" * 64, status={"windows": "reviewed"}))
        self.assertEqual(code, 0, err)
        self.assertEqual(out.splitlines(), ["T-01 hunt T1053.005 windows: status drafted -> reviewed",
                                            "T-01 hunt T1053.005 windows: the item changed"])

    def test_a_vanished_item_and_the_gap_it_opens(self):
        code, out, _ = self.diff(lambda item, data: data["items"].remove(item))
        self.assertEqual(code, 1)
        self.assertIn("T-01 hunt T1053.005 windows: vanished", out)
        self.assertIn("gap opens: T-01 no-item hunt (T1053.005)", out)

    def test_a_gap_that_closes(self):
        data = hunt()
        data["items"] = [i for i in data["items"] if i["id"] != "T1053.005"]
        self.old = save(self, self.folder, support.sealed(data), "old.json")
        code, out, _ = self.diff(lambda item, data: None)
        self.assertEqual(code, 0)
        self.assertIn("gap closes: T-01 no-item hunt (T1053.005)", out)

    def test_two_libraries_are_not_compared(self):
        other = save(self, self.folder, support.sealed(support.example_catalogues()["case"]), "case.json")
        code, _, err = run("--data", self.folder, "snapshot", "diff", self.old, other)
        self.assertEqual(code, 1)
        self.assertIn("two libraries", err)


if __name__ == "__main__":
    unittest.main()
