import json
import os
import unittest
from pathlib import Path

import support

from strat2task import catalogue, cli, model, prompt

# the shipped snapshots' hashes before the reader began to ignore keys it does not know
HASHES = {"case": "f5b1981718f37dc5d669e2b788d1ed21da916b5b3de5056e6e1a304de04de682",
          "clear": "8c16b0c0fe6610d01b73972d90573af9279e44832f63b1e19a72eda015c0f965",
          "hunt": "211911bba730d3dbb5ca7b3c60943c06a35f1417b4683586b5e1dff3c567b666",
          "path": "0e82f7c749da18262ceaf6e2d4b20bc83a8f17aa4de46b5d458760403a6b4600"}


class Catalogues(unittest.TestCase):
    def refused(self, library, change, *words):
        data = support.example_catalogues()[library]
        change(data)
        problems = catalogue.problems(data)
        self.assertTrue(any(all(w in p for w in words) for p in problems), f"no problem names {words}: {problems}")

    def test_the_four_fixtures_load(self):
        found = catalogue.load(support.folder_in(self))
        self.assertEqual((sorted(found), found.problems), (["case", "clear", "hunt", "path"], []))
        self.assertEqual(found["hunt"].item("T1053.005")["title"], "Scheduled Task")
        self.assertEqual(len(found["hunt"].sha256), 64)

    def test_the_packaged_example_has_the_same(self):
        shipped = catalogue.load(cli.EXAMPLE)
        built = catalogue.load(support.folder_in(self))
        self.assertEqual({k: v.sha256 for k, v in shipped.items()}, {k: v.sha256 for k, v in built.items()})
        self.assertEqual(len(shipped), 4)

    def test_refusals(self):
        self.refused("hunt", lambda d: d["items"].append(dict(d["items"][0])), "T1053", "twice")
        self.refused("hunt", lambda d: d.update(library="other"), "library")
        self.refused("hunt", lambda d: d.update(schema="x/1"), "schema")
        self.refused("hunt", lambda d: d["items"][0].update(action_effect="harmless"), "action_effect")
        self.refused("hunt", lambda d: d["items"][0].update(id="x; reboot"), "id")
        self.refused("hunt", lambda d: d["items"][0].update(sections=["a b$(x)"]), "sections")
        self.refused("hunt", lambda d: d["items"][0].update(status={"windows": "ok\nstatus: tested"}), "status")
        self.refused("hunt", lambda d: d["items"][0].update(status={}), "status")
        self.refused("hunt", lambda d: d["items"][0].update(title="a\nb"), "title")
        self.refused("hunt", lambda d: d["items"][0].update(sha256="abc"), "sha256")
        self.refused("hunt", lambda d: d.update(taken="yesterday"), "taken")
        self.refused("path", lambda d: d["vocab"].update(types="host"), "types")
        self.refused("path", lambda d: d["vocab"].update(reach={"host": "account"}), "reach")
        self.assertTrue(catalogue.problems([]))

    def test_an_item_may_state_no_status(self):
        data = support.example_catalogues()["hunt"]
        data["items"][0]["status"] = None
        data = support.sealed(data)
        self.assertEqual(catalogue.problems(data), [])
        found = catalogue.load(support.folder_in(self, catalogues={"hunt": data}))
        self.assertEqual(found.problems, [])
        self.assertIsNone(found["hunt"].item(data["items"][0]["id"])["status"])
        for value in ([], 0, ""):
            with self.subTest(value=value):
                name = data["items"][0]["id"]
                self.refused("hunt", lambda d: d["items"][0].update(status=value), f"item '{name}': status: not allowed")

    def test_a_snapshot_that_is_not_whole_is_not_loaded(self):
        folder = support.folder_in(self)
        path = folder / "catalogues" / "hunt.json"
        text = path.read_text(encoding="utf-8")
        self.assertIn('"drafted"', text)
        path.write_text(text.replace('"drafted"', '"tested"', 1), encoding="utf-8")
        found = catalogue.load(folder)
        self.assertNotIn("hunt", found)
        self.assertTrue(any("content_sha256: not allowed" in p for p in found.problems), found.problems)

    def test_every_shipped_snapshot_is_whole(self):
        root = Path(__file__).resolve().parent.parent
        paths = [*root.glob("tests/fixtures/**/catalogues/*.json"), *root.glob("strat2task/data/**/catalogues/*.json")]
        self.assertGreaterEqual(len(paths), 12)
        for path in paths:
            with self.subTest(path=path.relative_to(root).as_posix()):
                data = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(data, support.sealed(data))

    def test_a_date_is_not_required(self):
        data = support.example_catalogues()["hunt"]
        del data["taken"]
        self.assertEqual(catalogue.problems(data), [])
        folder = support.folder_in(self, catalogues={"hunt": data})
        self.assertEqual(catalogue.load(folder)["hunt"].taken, "undated")

    def test_an_id_only_in_its_exact_spelling(self):
        hunt = catalogue.load(support.folder_in(self))["hunt"]
        self.assertIsNone(hunt.item("t1053.005"))
        self.assertEqual(hunt.nearest("t1053.005")[0], "T1053.005")

    def test_two_files_for_one_library(self):
        data = support.example_catalogues()
        folder = support.folder_in(self, catalogues={"hunt": data["hunt"], "hunt-old": data["hunt"],
                                                      "case": data["case"]})
        found = catalogue.load(folder)
        self.assertEqual(sorted(found), ["case"])
        self.assertTrue(any("hunt" in p and "two" in p for p in found.problems), found.problems)

    def test_broken_and_linked_files_are_not_loaded(self):
        folder = support.folder_in(self)
        where = folder / "catalogues"
        (where / "hunt.json").write_text("[" * 100_000, encoding="utf-8")
        (where / "clear.json").write_text('{"schema": 1, "schema": 2}', encoding="utf-8")
        outside = Path(folder).parent / "outside.json"
        outside.write_text((where / "case.json").read_text(encoding="utf-8"), encoding="utf-8")
        (where / "case.json").unlink()
        os.symlink(outside, where / "case.json")
        found = catalogue.load(folder)
        self.assertEqual(sorted(found), ["path"])
        self.assertEqual(len(found.problems), 3)


class WithHunt(unittest.TestCase):
    """hunt-real.json: three items of what `hunt catalogue --json` wrote (one reviewed, one external, one with its plan
    broken on purpose), with the content_sha256 HUNT's own code gives those three."""

    def setUp(self):
        self.text = (support.FIXTURES / "hunt-real.json").read_text(encoding="utf-8")
        self.folder = support.folder_in(self, catalogues={})
        (self.folder / "catalogues").mkdir()
        (self.folder / "catalogues" / "hunt.json").write_text(self.text, encoding="utf-8")

    def test_it_loads_as_hunt_hashed_it(self):
        found = catalogue.load(self.folder)
        self.assertEqual((sorted(found), found.problems), (["hunt"], []))

    def test_every_status_word_of_it_is_one_this_reader_places(self):
        words = {w for item in json.loads(self.text)["items"] for w in item["status"].values()}
        self.assertEqual(words, {"reviewed", "external", "rejected"})
        for word in words:
            self.assertTrue(word in model.WEAK or word in prompt.SEEN or word == "drafted", word)


def grown(data, value="$(id)"):
    """A snapshot with a key this reader does not know at the top, in every item and in vocab."""
    data["added"] = value
    data["vocab"].update(status=value, added=value)
    for item in data["items"]:
        item.update(item_note=value, added={"nested": [value]})
    return support.sealed(data)


class AddedKeys(unittest.TestCase):
    """library-catalogue/1 may gain keys; a reader ignores what it does not know and checks all it uses."""

    def test_added_keys_are_ignored_and_dropped(self):
        data = {name: grown(one) for name, one in support.example_catalogues().items()}
        for name, one in data.items():
            with self.subTest(name=name):
                self.assertEqual(catalogue.problems(one), [])
        found = catalogue.load(support.folder_in(self, catalogues=data))
        self.assertEqual((sorted(found), found.problems), (sorted(data), []))
        for name, one in found.items():
            self.assertNotIn("$(id)", repr((one.vocab, [one.item(i["id"]) for i in data[name]["items"]])))
            self.assertNotEqual(one.sha256, HASHES[name])                # the hash is of the whole file

    def test_the_shipped_snapshots_hash_as_before(self):
        self.assertEqual({k: v.sha256 for k, v in catalogue.load(cli.EXAMPLE).items()}, HASHES)

    def test_an_added_value_reaches_no_tasking(self):
        data = {name: grown(one) for name, one in support.example_catalogues().items()}
        folder = support.confirm_example(support.folder_in(self, catalogues=data))
        _, _, _, gaps = support.resolved(folder)
        self.assertNotIn("$(id)", repr(gaps))
        for task in ("T-01", "T-02", "T-03", "T-04", "T-05"):
            with self.subTest(task=task):
                found, _, _ = support.built(folder, task)
                self.assertTrue(found["header"]["snapshots"])
                self.assertNotIn("$(id)", repr(found))
                self.assertNotIn("$(id)", found["prompt"])

    def test_a_required_key_removed_is_refused(self):
        for where, keys in (("top", ("schema", "library", "version", "content_sha256", "items", "vocab")),
                            ("item", ("id", "kind", "title", "sections", "status", "sha256"))):
            for key in keys:
                with self.subTest(where=where, key=key):
                    data = grown(support.example_catalogues()["hunt"])
                    del (data if where == "top" else data["items"][0])[key]
                    self.assertTrue(any(p.endswith(f"{key}: missing") for p in catalogue.problems(data)))

    def test_a_required_key_retyped_is_refused(self):
        for key in ("schema", "library", "version", "content_sha256", "items", "vocab"):
            for value in (1, ["x"], {"a": 1}, None):
                if (key, type(value)) in (("vocab", dict), ("items", list)):
                    continue
                with self.subTest(key=key, value=value):
                    data = grown(support.example_catalogues()["hunt"])
                    data[key] = value
                    self.assertEqual(catalogue.problems(data), [f"{key}: not allowed"])
        for key in ("id", "kind", "title", "sections", "status", "sha256", "action_effect"):
            with self.subTest(key=key):
                data = grown(support.example_catalogues()["hunt"])
                data["items"][0][key] = 7
                self.assertTrue(any(p.endswith(f"{key}: not allowed") for p in catalogue.problems(data)))

    def test_a_newer_schema_is_refused_before_anything_else_is_read(self):
        self.assertEqual(catalogue.problems({"schema": "library-catalogue/2", "added": 1}), ["schema: not allowed"])

    def test_bounds_hold_beside_added_keys(self):
        data = grown(support.example_catalogues()["hunt"])
        data["items"][0]["sections"] = ["s"] * (catalogue.MAX_SECTIONS + 1)
        self.assertTrue(any("sections" in p for p in catalogue.problems(data)))
        data = grown(support.example_catalogues()["hunt"])
        data["items"] = data["items"][:1] * (catalogue.MAX_ITEMS + 1)
        self.assertEqual(catalogue.problems(data), ["items: not allowed"])

    def test_an_added_value_that_cannot_be_hashed_or_is_given_twice_is_reported(self):
        folder = support.folder_in(self)
        where = folder / "catalogues"
        for name, extra in (("hunt", '"added": "\\ud800"'), ("clear", '"added": 1, "added": 2'),
                            ("case", '"added": ' + "[" * 100_000 + "]" * 100_000)):
            path = where / f"{name}.json"
            path.write_text("{" + extra + ", " + path.read_text(encoding="utf-8").lstrip()[1:], encoding="utf-8")
        found = catalogue.load(folder)
        self.assertEqual(sorted(found), ["path"])
        self.assertEqual(len(found.problems), 3, found.problems)


if __name__ == "__main__":
    unittest.main()
