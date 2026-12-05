import unittest

import support

from strat2task import gaps
from strat2task.model import Refused


def keys(found):
    return {(g["task"], g["type"], g["library"], g["wanted"]) for g in found}


class Gaps(unittest.TestCase):
    def of(self, chain=None, catalogues=None):
        return support.resolved(support.folder_in(self, chain=chain, catalogues=catalogues))[3]

    def changed(self, rid, **values):
        data = support.example()
        support.record(data["chain"], rid).update(values)
        return data["chain"]

    def test_the_example(self):
        found = self.of()
        self.assertEqual([(g["id"], g["task"], g["type"], g["library"], g["wanted"]) for g in found],
                         [("G-0001", "E-02", "no-target", "", "benign-explained-per-week"),
                          ("G-0002", "T-04", "no-library", "harden", "M1026"),
                          ("G-0003", "T-05", "no-match", "", "")])
        self.assertEqual(found[1]["serves"], ["E-01", "O-01", "S-01"])
        self.assertIsNone(found[1]["accepted"])
        self.assertTrue(all(g["why"] for g in found))

    def test_no_catalogue(self):
        data = support.example_catalogues()
        del data["hunt"]
        self.assertIn(("T-01", "no-catalogue", "hunt", "T1053.005"), keys(self.of(catalogues=data)))

    def one_gap(self, match_, kind, wanted, rid="T-01", library="hunt", catalogues=None, kept=False):
        folder = support.folder_in(self, chain=self.changed(rid, match=[match_]), catalogues=catalogues)
        _, _, matches, found = support.resolved(folder)
        mine = [g for g in found if g["task"] == rid]
        self.assertIn((rid, kind, library, wanted), keys(mine))
        self.assertEqual(bool(matches[rid]), kept, matches[rid])
        return mine

    def test_no_item_names_the_nearest_and_matches_nothing(self):
        (gap,) = self.one_gap({"library": "hunt", "id": "t1053.005"}, "no-item", "t1053.005")
        self.assertIn("T1053.005", gap["why"])

    def test_no_section_and_no_platform(self):
        self.one_gap({"library": "hunt", "id": "T1053.005", "section": ["rules"]}, "no-section", "T1053.005#rules")
        self.one_gap({"library": "hunt", "id": "T1053.005", "platform": "linux"}, "no-platform", "T1053.005 linux")

    def test_no_type_and_no_route(self):
        key = {"library": "path", "starts": ["host"], "goals": ["planet"]}
        self.one_gap(key, "no-type", "planet", "T-03", "path")
        self.one_gap({**key, "goals": ["address"]}, "no-route", "host->address", "T-03", "path")
        self.one_gap({**key, "goals": ["inventory:nothing"]}, "no-item", "inventory:nothing", "T-03", "path")

    def test_a_weak_item_is_kept_and_is_a_gap(self):
        self.one_gap({"library": "hunt", "id": "T1053.003"}, "weak-item", "T1053.003", kept=True)
        self.one_gap({"library": "hunt", "id": "T1053"}, "weak-item", "T1053", kept=True)
        found = self.of(chain=self.changed("T-01", match=[{"library": "hunt", "id": "T1053", "platform": "windows"}]))
        self.assertFalse(any(g["task"] == "T-01" for g in found))

    def test_kinds_with_no_library(self):
        found = keys(self.of(chain=self.changed("T-05", kind=["other"])))
        self.assertLessEqual({("T-05", "no-match", "", ""), ("T-05", "no-library", "", "")}, found)
        found = keys(self.of(chain=self.changed("T-05", kind=["assess", "hunt"])))
        self.assertIn(("T-05", "no-library", "assess", ""), found)

    def test_measures(self):
        data = support.example()
        measure = support.record(data["chain"], "T-01")["measure"][0]
        measure["recorded_by"] = "case:not-a-measure"
        del support.record(data["chain"], "T-02")["measure"][0]["recorded_by"]
        found = keys(self.of(chain=data["chain"]))
        self.assertIn(("T-01", "not-recorded", "case", "hunts-run"), found)
        self.assertIn(("T-02", "not-recorded", "case", "removals-planned"), found)
        data = support.example_catalogues()
        del data["case"]
        self.assertIn(("E-01", "not-recorded", "case", "unexplained-scheduled-tasks"), keys(self.of(catalogues=data)))

    def test_shuffled_tables_keep_the_numbers(self):
        data = support.example()
        for entries in data["chain"].values():
            entries.reverse()
        self.assertEqual(self.of(chain=data["chain"]), self.of())


class Rank(unittest.TestCase):
    def without(self, *ids):
        data = support.example()
        for rid in ids:
            support.record(data["chain"], rid).pop("match")
        # a second objective with one task that is a gap, which sorts before O-01's by ID
        data["chain"]["objective"].append(dict(data["chain"]["objective"][0], id="O-00", basis="proposed"))
        data["chain"]["effect"].append(dict(data["chain"]["effect"][0], id="E-00", supports=["O-00"]))
        served = dict(data["chain"]["task"][0], id="T-00", creates=["E-00"], match=[{"library": "hunt",
                                                                                     "id": "T1053.005"}])
        unmatched = dict(data["chain"]["task"][4], id="T-06", creates=["E-00"])
        data["chain"]["task"] += [served, unmatched]
        chain, _, _, found = support.resolved(support.folder_in(self, chain=data["chain"]))
        return chain, found

    def test_an_objective_with_one_task_served_is_not_unserved(self):
        chain, found = self.without("T-01")
        self.assertEqual(gaps.unserved(chain, found), [])
        self.assertEqual([g["task"] for g in gaps.rank(found, chain)], ["T-01", "T-04", "T-05", "T-06", "E-02"])

    def test_unserved_first(self):
        chain, found = self.without("T-01", "T-02", "T-03")
        self.assertEqual(gaps.unserved(chain, found), ["O-01"])
        ranked = gaps.rank(found, chain)
        self.assertEqual([g["task"] for g in ranked], ["T-01", "T-02", "T-03", "T-04", "T-05", "E-02", "T-06"])

    def test_the_example_order(self):
        chain, _, _, found = support.resolved(support.folder_in(self))
        self.assertEqual([g["task"] for g in gaps.rank(found, chain)], ["T-04", "T-05", "E-02"])


class Accept(unittest.TestCase):
    def setUp(self):
        self.folder = support.folder_in(self)
        self.key = ("T-05", "no-match", "", "")

    def accept(self, key=None, by="a.rivera", review_by="2027-06-01", why="known, planned for next year"):
        gaps.accept(self.folder, key or self.key, by, support.DATE, why, review_by)

    def test_an_accepted_gap_is_still_listed_and_marked(self):
        self.accept()
        found = support.resolved(self.folder)[3]
        self.assertEqual(len(found), 3)
        (mine,) = [g for g in found if g["task"] == "T-05"]
        self.assertEqual((mine["accepted"]["by"], mine["accepted"]["review_by"]), ("a.rivera", "2027-06-01"))
        self.assertEqual(sum(g["accepted"] is not None for g in found), 1)

    def test_a_record_for_a_gap_that_is_gone_is_unused(self):
        self.accept()
        data = support.example()
        support.record(data["chain"], "T-05")["match"] = [{"library": "hunt", "id": "T1053.005"}]
        support.rewrite(self.folder, data["chain"])
        found = support.resolved(self.folder)[3]
        self.assertTrue(all(g["accepted"] is None for g in found))
        self.assertEqual([e["task"] for e in gaps.unused(found, gaps.read(self.folder)["accept"])], ["T-05"])

    def test_refusals(self):
        for change in ({"key": ("T-01", "no-match", "", "")}, {"by": "model:x"}, {"by": "nobody"},
                       {"review_by": "soon"}, {"why": "a\nb"}):
            with self.subTest(change=change), self.assertRaises(Refused):
                self.accept(**change)
        self.assertEqual(gaps.read(self.folder)["accept"], [])

    def test_a_note(self):
        gaps.note(self.folder, self.key, "a.rivera", support.DATE, "PATH: no route from the start type")
        self.assertEqual(gaps.read(self.folder)["note"][0]["text"], "PATH: no route from the start type")
        with self.assertRaises(Refused):
            gaps.note(self.folder, self.key, "model:x", support.DATE, "x")


if __name__ == "__main__":
    unittest.main()
