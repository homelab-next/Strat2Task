"""How far a record is traced, and the gaps of a chain that is only partly there."""

import unittest

import support

from strat2task import confirm, gaps, status, tomlout
from strat2task.chain import Chain


def chain_of(*changes, add=None):
    data = support.example()
    for rid, values in changes:
        record = support.record(data["chain"], rid)
        for key, value in values.items():
            if value is None:
                record.pop(key, None)
            else:
                record[key] = value
    for kind, entry in (add or []):
        data["chain"][kind].append(entry)
    return data["chain"]


BARE_TASK = ("T-01", {"creates": None})


class Traced(unittest.TestCase):
    def folder(self, chain=None, ids=None):
        folder = support.folder_in(self, chain=chain)
        return support.confirm_example(folder, support.CONFIRMED if ids is None else ids)

    def traced(self, folder, rid="T-01"):
        return status.traced(Chain(folder), status.records(folder), rid)

    def chain_gaps(self, folder, kind):
        return [(g["task"], g["wanted"]) for g in support.resolved(folder)[3] if g["type"] == kind]

    def test_the_whole_chain(self):
        self.assertEqual(self.traced(self.folder()),
                         {"level": "strategy", "through": ["E-01", "O-01", "S-01"], "above": []})
        self.assertEqual(self.chain_gaps(self.folder(), "no-parent"), [])
        self.assertEqual(self.chain_gaps(self.folder(), "skipped-level"), [])

    def test_a_stale_link_ends_the_trace_and_changes_no_status(self):
        folder = self.folder()
        path = folder / "records" / "links.toml"
        found = confirm.read_records(folder, "links", ("child", "parent", "child_sha256", "parent_sha256", "by",
                                                       "date"), table="link")
        for entry in found:
            if entry["child"] == "E-01":
                entry["parent_sha256"] = "0" * 64
        path.write_text(tomlout.dumps({"link": found}), encoding="utf-8")
        self.assertEqual(self.traced(folder), {"level": "effect", "through": ["E-01"], "above": [
            {"id": "O-01", "why": "link stale"}, {"id": "S-01", "why": "beyond a link that does not count"}]})
        chain, records = Chain(folder), status.records(folder)
        self.assertEqual({status.of(chain, records, r) for r in support.CONFIRMED}, {"confirmed"})
        self.assertEqual(self.chain_gaps(folder, "no-parent"), [("E-01", "objective")])

    def test_a_link_nobody_confirmed(self):
        folder = support.folder_in(self)
        confirm.add(folder, support.CONFIRMED, "a.rivera", support.DATE)
        self.assertEqual(self.traced(folder)["above"][0], {"id": "E-01", "why": "link proposed"})
        self.assertEqual(self.traced(folder)["level"], "task")

    def test_the_trace_status_is_the_weakest_along_it(self):
        folder = self.folder()
        chain = Chain(folder)
        self.assertEqual(status.trace_status(chain, status.records(folder), "T-01"), "confirmed")
        confirm.review(folder, "T-01", "m.okafor", support.DATE, "pass", "read")
        records = status.records(folder)
        self.assertEqual((status.of(chain, records, "T-01"), status.trace_status(chain, records, "T-01")),
                         ("reviewed", "confirmed"))

    def test_a_bare_task_wants_an_effect(self):
        folder = self.folder(chain_of(BARE_TASK))
        self.assertEqual(Chain(folder).problems, [])
        self.assertEqual(self.chain_gaps(folder, "no-parent"), [("T-01", "effect")])
        self.assertEqual(self.traced(folder), {"level": "task", "through": [], "above": []})
        unconfirmed = support.folder_in(self, chain=chain_of(BARE_TASK))
        self.assertEqual(self.chain_gaps(unconfirmed, "no-parent"), [("T-01", "effect")])

    def test_an_objective_with_no_strategy_and_nothing_beneath_it_repeats_the_gap(self):
        folder = self.folder(chain_of(("O-01", {"supports": None})))
        self.assertEqual(Chain(folder).problems, [])
        self.assertEqual(self.chain_gaps(folder, "no-parent"), [("O-01", "strategy")])
        self.assertEqual(self.traced(folder)["level"], "objective")

    def test_two_levels_stepped_over(self):
        folder = self.folder(chain_of(("T-01", {"creates": ["S-01"]})))
        self.assertEqual(Chain(folder).problems, [])
        self.assertEqual(self.chain_gaps(folder, "skipped-level"), [("T-01", "effect"), ("T-01", "objective")])
        self.assertEqual(self.traced(folder), {"level": "strategy", "through": ["S-01"], "above": []})


class Rank(unittest.TestCase):
    def test_traced_work_then_untraced_work_then_the_chain_then_measures(self):
        missing = {"library": "hunt", "id": "T9999"}
        chain = chain_of(("T-02", {"kind": ["hunt"], "match": [missing]}),
                         ("T-01", {"creates": None, "match": [missing]}))
        folder = support.confirm_example(support.folder_in(self, chain=chain))
        loaded, _, _, found = support.resolved(folder)
        ranked = [(g["task"], g["type"]) for g in gaps.rank(found, loaded)]
        self.assertLess(ranked.index(("T-02", "no-item")), ranked.index(("T-01", "no-item")))
        self.assertLess(ranked.index(("T-04", "no-library")), ranked.index(("T-01", "no-item")))
        self.assertLess(ranked.index(("T-01", "no-item")), ranked.index(("T-01", "no-parent")))
        self.assertLess(ranked.index(("T-01", "no-parent")), ranked.index(("E-02", "no-target")))


if __name__ == "__main__":
    unittest.main()
