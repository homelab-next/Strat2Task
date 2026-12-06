import unittest

import support
from test_cli_chain import at_terminal

from strat2task import confirm, links, status
from strat2task.chain import Chain
from strat2task.model import Refused


class Links(unittest.TestCase):
    def setUp(self):
        self.folder = support.confirm_example(support.folder_in(self))

    def state(self, child, parent):
        return links.state(Chain(self.folder), status.records(self.folder), child, parent)

    def edit(self, rid, **values):
        data = support.example()
        support.record(data["chain"], rid).update(values)
        support.rewrite(self.folder, data["chain"])

    def test_declared(self):
        found = links.declared(Chain(self.folder))
        self.assertIn(("E-01", "O-01", "person:a.rivera"), found)
        self.assertIn(("E-02", "O-01", "person:a.rivera"), found)
        self.assertEqual(len(found), 8)

    def test_a_subtree_confirmation_confirms_the_links_inside_it(self):
        folder = support.folder_in(self)
        confirm.add(folder, Chain(folder).subtree("E-01"), "a.rivera", support.DATE, subtree=True)
        self.assertEqual(sorted((e["child"], e["parent"]) for e in links.read(folder)),
                         [(f"T-0{n}", "E-01") for n in range(1, 6)])
        folder = support.folder_in(self)
        confirm.add(folder, ["E-01", "T-01"], "a.rivera", support.DATE)
        self.assertEqual(links.read(folder), [])

    def test_a_change_above_makes_the_link_stale_and_nothing_below(self):
        self.assertEqual(links.add(self.folder, [("E-01", "O-01")], "a.rivera", support.DATE), [])
        self.assertEqual(self.state("E-01", "O-01"), "confirmed")
        self.edit("O-01", statement="An intruder's persistence on a workstation is found")
        self.assertEqual(self.state("E-01", "O-01"), "stale")
        chain = Chain(self.folder)
        self.assertIn(chain.sha256("E-01"), [e["sha256"] for e in confirm.read(self.folder) if e["id"] == "E-01"])

    def test_who_counts_and_what_is_refused(self):
        folder = support.folder_in(self)
        self.assertEqual(links.add(folder, [("O-01", "S-01")], "m.okafor", support.DATE), ["O-01 -> S-01"])
        self.assertEqual(links.state(Chain(folder), status.records(folder), "O-01", "S-01"), "proposed")
        links.add(folder, [("O-01", "S-01")], "a.rivera", support.DATE)
        self.assertEqual(links.state(Chain(folder), status.records(folder), "O-01", "S-01"), "confirmed")
        before = links.read(folder)
        for pairs, by in (([("O-01", "S-01")], "model:x"), ([("T-01", "O-01")], "a.rivera"),
                          ([("E-01", "O-01")], "nobody")):
            with self.subTest(pairs=pairs, by=by), self.assertRaises(Refused):
                links.add(folder, pairs, by, support.DATE)
        self.assertEqual(links.read(folder), before)

    def files(self, folder):
        return {p.name: p.read_bytes() for p in (folder / "chain").iterdir()}

    def test_a_pair_declared_twice_is_one_link(self):
        data = support.example()
        data["chain"]["link"] = [{"child": "E-01", "parent": "O-01"}, {"child": "T-01", "parent": "O-01"}]
        chain = Chain(support.folder_in(self, chain=data["chain"]))
        self.assertEqual(chain.problems, [])
        self.assertEqual(chain.parents("E-01"), ["O-01"])
        self.assertEqual(chain.parents("T-01"), ["E-01", "O-01"])
        self.assertIn("T-01", chain.children("O-01"))
        self.assertEqual(chain.parents_v1("T-01"), ["E-01"])
        self.assertEqual(len(links.declared(chain)), 9)

    def test_the_link_command(self):
        def link(child, parent):
            return at_terminal("--data", self.folder, "link", child, parent, "--by", "a.rivera")

        before = self.files(self.folder)
        code, out, err = link("T-01", "O-01")
        self.assertEqual(code, 0, err)
        self.assertEqual(Chain(self.folder).parents("T-01"), ["E-01", "O-01"])
        self.assertEqual(Chain(self.folder).problems, [])
        after = self.files(self.folder)
        self.assertEqual({n: after[n] for n in before}, before)
        self.assertEqual(sorted(set(after) - set(before)), ["links.toml"])
        self.assertEqual(self.state("T-01", "O-01"), "proposed")
        self.assertEqual(link("T-02", "S-01")[0], 0)
        self.assertEqual(link("T-02", "S-01")[0], 0)
        written = (self.folder / "chain" / "links.toml").read_bytes()
        for child, parent in (("T-09", "E-01"), ("T-01", "E-09"), ("O-01", "E-01"), ("E-01", "E-02"),
                              ("S-01", "S-01"), ("O-01", "O-01")):
            with self.subTest(child=child, parent=parent):
                # an ID there is not is unknown input; the rest is refused
                self.assertEqual(link(child, parent)[0], 2 if "09" in child + parent else 1)
        self.assertEqual((self.folder / "chain" / "links.toml").read_bytes(), written)


if __name__ == "__main__":
    unittest.main()
