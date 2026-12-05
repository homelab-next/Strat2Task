import os
import unittest
from pathlib import Path

import support

from strat2task import catalogue, cli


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
        self.refused("hunt", lambda d: d.update(extra=1), "extra")
        self.refused("hunt", lambda d: d["items"][0].update(extra=1), "extra")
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


if __name__ == "__main__":
    unittest.main()
