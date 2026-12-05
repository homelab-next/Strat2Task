import unittest

import support

from strat2task.chain import Chain
from strat2task.model import Refused


def hashes(chain):
    return {rid: chain.sha256(rid) for rid in ("S-01", "O-01", "E-01", "E-02", "T-01")}


class Links(unittest.TestCase):
    def setUp(self):
        self.chain = Chain(support.folder_in(self))

    def test_the_example_loads_clean(self):
        self.assertEqual(self.chain.problems, [])

    def test_parents_ancestors_children(self):
        self.assertEqual(self.chain.parents("T-01"), ["E-01"])
        self.assertEqual(self.chain.ancestors("T-01"), ["E-01", "O-01", "S-01"])
        self.assertEqual(self.chain.children("O-01"), ["E-01", "E-02"])
        self.assertEqual(self.chain.subtree("E-01"), ["E-01", "T-01", "T-02", "T-03", "T-04", "T-05"])
        self.assertEqual(self.chain.record("T-01")["role"], "PD-WRL-006")

    def test_an_unknown_id_names_the_nearest_and_chooses_none(self):
        with self.assertRaises(Refused) as caught:
            self.chain.record("t-01")
        self.assertIn("T-01", str(caught.exception))


class Hashes(unittest.TestCase):
    def test_shuffling_tables_and_keys_changes_nothing(self):
        data = support.example()
        for entries in data["chain"].values():
            entries.reverse()
            for index, entry in enumerate(entries):
                entries[index] = dict(reversed(list(entry.items())))
                for key in ("measure", "match"):
                    if key in entry:
                        entries[index][key] = list(reversed(entry[key]))
        first = Chain(support.folder_in(self))
        self.assertEqual(len(first.sha256("T-01")), 64)
        self.assertEqual(hashes(Chain(support.folder_in(self, chain=data["chain"]))), hashes(first))

    def test_a_change_above_changes_everything_beneath(self):
        data = support.example()
        data["chain"]["objective"][0]["statement"] = "An intruder's persistence on a workstation is found"
        before = hashes(Chain(support.folder_in(self)))
        after = hashes(Chain(support.folder_in(self, chain=data["chain"])))
        self.assertEqual(after["S-01"], before["S-01"])
        for rid in ("O-01", "E-01", "E-02", "T-01"):
            self.assertNotEqual(after[rid], before[rid], rid)

    def test_a_changed_source_changes_what_cites_it(self):
        folder = support.folder_in(self)
        before = hashes(Chain(folder))
        (folder / "sources" / "S1.txt").write_text(support.SOURCE + "more\n", encoding="utf-8")
        after = hashes(Chain(folder))
        self.assertNotEqual(after["S-01"], before["S-01"])
        self.assertNotEqual(after["T-01"], before["T-01"])

    def test_a_cycle_does_not_hang_the_hash(self):
        data = support.example()
        data["chain"]["objective"][0]["supports"] = ["O-01"]
        chain = Chain(support.folder_in(self, chain=data["chain"]))
        self.assertTrue(chain.problems)
        self.assertEqual(len(chain.sha256("T-01")), 64)


if __name__ == "__main__":
    unittest.main()
