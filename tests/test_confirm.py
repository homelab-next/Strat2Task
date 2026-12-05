import os
import unittest
from pathlib import Path

import support

from strat2task import confirm
from strat2task.chain import Chain
from strat2task.model import Refused


class Confirm(unittest.TestCase):
    def setUp(self):
        self.folder = support.folder_in(self)

    def refused(self, words, ids=("S-01",), by="a.rivera", date=support.DATE, folder=None):
        folder = folder or self.folder
        with self.assertRaises(Refused) as caught:
            confirm.add(folder, list(ids), by, date)
        for word in words:
            self.assertIn(word, str(caught.exception))
        self.assertEqual(confirm.read(folder), [])

    def test_a_confirmation_names_the_hash(self):
        confirm.add(self.folder, ["S-01"], "a.rivera", support.DATE)
        self.assertEqual(confirm.read(self.folder),
                         [{"id": "S-01", "sha256": Chain(self.folder).sha256("S-01"), "by": "a.rivera",
                           "date": support.DATE}])

    def test_refusals(self):
        self.refused(["nobody"], by="nobody")
        self.refused(["m.okafor", "strategy"], by="m.okafor")
        self.refused(["m.okafor", "objective"], ids=["O-01"], by="m.okafor")
        self.refused(["model"], by="model:local-example")
        self.refused(["T-09"], ids=["T-09"])
        self.refused(["date"], date="2026-13-01")
        self.refused(["date"], date="today")
        self.refused(["date"], date="20261205")

    def test_one_refusal_writes_nothing(self):
        self.refused(["strategy"], ids=["T-01", "S-01"], by="m.okafor")

    def test_any_role_confirms_an_effect(self):
        self.assertEqual(confirm.add(self.folder, ["E-01"], "m.okafor", support.DATE), ["E-01"])

    def test_a_failing_record_or_one_above_it(self):
        data = support.example()
        data["chain"]["objective"][0]["statement"] = "Persistence is found quickly."
        folder = support.folder_in(self, chain=data["chain"])
        self.refused(["O-01"], ids=["O-01"], folder=folder)
        self.refused(["O-01"], ids=["T-01"], folder=folder)
        self.assertEqual(confirm.add(folder, ["S-01"], "a.rivera", support.DATE), ["S-01"])

    def test_a_subtree_writes_one_entry_per_record_and_nothing_twice(self):
        ids = Chain(self.folder).subtree("O-01")
        confirm.add(self.folder, ids, "a.rivera", support.DATE)
        self.assertEqual(sorted(e["id"] for e in confirm.read(self.folder)), sorted(ids))
        path = self.folder / "records" / "confirm.toml"
        before = path.read_bytes()
        self.assertEqual(confirm.add(self.folder, ids, "a.rivera", "2027-01-01"), [])
        self.assertEqual(path.read_bytes(), before)

    def test_records_are_not_read_or_written_through_a_link(self):
        outside = Path(self.folder).parent / "outside"
        outside.mkdir()
        os.symlink(outside, self.folder / "records")
        with self.assertRaises(Refused):
            confirm.add(self.folder, ["S-01"], "a.rivera", support.DATE)
        self.assertEqual(list(outside.iterdir()), [])

    def test_a_broken_records_file_is_refused(self):
        (self.folder / "records").mkdir()
        for text in ("[[confirm", "[[confirm]]\nid = 1\n", "other = 1\n"):
            (self.folder / "records" / "confirm.toml").write_text(text, encoding="utf-8")
            with self.subTest(text=text), self.assertRaises(Refused):
                confirm.read(self.folder)


if __name__ == "__main__":
    unittest.main()
