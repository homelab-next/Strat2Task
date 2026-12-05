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

    def changed(self, rid, **values):
        data = support.example()
        support.record(data["chain"], rid).update(values)
        return data["chain"]

    def differing(self, chain, base=None):
        before = hashes(Chain(support.folder_in(self, chain=base)))
        after = hashes(Chain(support.folder_in(self, chain=chain)))
        return [rid for rid in before if after[rid] != before[rid]]

    def test_a_statement_changes_its_own_hash_and_no_other(self):
        chain = self.changed("O-01", statement="An intruder's persistence on a workstation is found")
        self.assertEqual(self.differing(chain), ["O-01"])

    def test_locators_links_and_a_models_target_change_no_hash(self):
        data = support.example()
        support.record(data["chain"], "O-01").update(at=["S1:L5-6"], supports=[])
        support.record(data["chain"], "T-01").update(creates=["E-02"], ref=["S1"])
        support.record(data["chain"], "E-02")["measure"][0].update(target="3", target_by="model:x",
                                                                   target_why="a guess")
        self.assertEqual(self.differing(data["chain"]), [])

    def test_a_persons_target_is_in_the_own_hash_and_not_in_the_wording(self):
        data = support.example()
        support.record(data["chain"], "E-01")["measure"][0].update(target="7", target_by="person:m.okafor")
        self.assertEqual(self.differing(data["chain"]), ["E-01"])
        first, second = (Chain(support.folder_in(self, chain=c)) for c in (None, data["chain"]))
        self.assertEqual(first.wording_sha256("E-01"), second.wording_sha256("E-01"))

    def test_a_target_does_not_change_the_order_of_measures(self):
        def two(target):
            data = support.example()
            measures = support.record(data["chain"], "E-01")["measure"]
            measures.append(dict(measures[0], id="another-count", target=target))
            return data["chain"]

        first, second = (Chain(support.folder_in(self, chain=two(t))) for t in ("9", "1"))
        self.assertEqual(first.wording_sha256("E-01"), second.wording_sha256("E-01"))

    def test_a_derived_records_cited_text_is_in_its_hash(self):
        derived = self.changed("O-01", derived=True, statement="Persistence is found within 24 hours.")
        reworded = {support.SOURCE_NAME: support.SOURCE.replace("By the end of 2027,", "By late 2027,")}
        pair = [hashes(Chain(support.folder_in(self, chain=derived, sources=s))) for s in (None, reworded)]
        self.assertNotEqual(pair[0]["O-01"], pair[1]["O-01"])
        self.assertEqual(pair[0]["S-01"], pair[1]["S-01"])
        plain = [hashes(Chain(support.folder_in(self, sources=s))) for s in (None, reworded)]
        self.assertEqual(plain[0], plain[1])

    def test_a_sources_bytes_are_not_in_the_hash(self):
        folder = support.folder_in(self)
        before = hashes(Chain(folder))
        (folder / "sources" / "S1.txt").write_text(support.SOURCE + "more\n", encoding="utf-8")
        chain = Chain(folder)
        self.assertEqual(hashes(chain), before)
        self.assertTrue(chain.problems)                 # the quote check still speaks for itself

    def test_a_cycle_does_not_hang_the_hash(self):
        data = support.example()
        data["chain"]["objective"][0]["supports"] = ["O-01"]
        chain = Chain(support.folder_in(self, chain=data["chain"]))
        self.assertTrue(chain.problems)
        self.assertEqual(len(chain.sha256("T-01")), 64)


if __name__ == "__main__":
    unittest.main()
