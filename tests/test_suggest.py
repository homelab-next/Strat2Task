"""s2t suggest: what an agent may add, all of it labelled, and nothing of a person's rewritten."""

import unittest

import support
from test_cli_chain import run

from strat2task import confirm, links, suggest, targets, tomlout
from strat2task.chain import Chain
from strat2task.model import Refused


def files(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


class Suggest(unittest.TestCase):
    def setUp(self):
        self.folder = support.folder_in(self, chain=support.with_t6())

    def refused(self, data, *words):
        before = files(self.folder)
        with self.assertRaises(Refused) as caught:
            suggest.add(self.folder, data)
        for word in words:
            self.assertIn(word, str(caught.exception))
        self.assertEqual(files(self.folder), before)

    def test_added_and_nothing_else_written(self):
        before = files(self.folder)
        added = suggest.add(self.folder, support.suggestions("effect", "link", "target"))
        self.assertEqual(len(added), 3)
        after = files(self.folder)
        self.assertEqual({n: after[n] for n in before}, before)
        self.assertEqual(sorted(set(after) - set(before)), ["chain/suggested.toml"])
        chain = Chain(self.folder)
        self.assertEqual(chain.problems, [])
        self.assertEqual(chain.parents("T-06"), ["E-03"])
        self.assertEqual(targets.state(chain, [], "E-02", "benign-explained-per-week")["state"], "suggested")
        self.assertEqual(confirm.read(self.folder) + links.read(self.folder), [])

    def test_the_same_again_adds_nothing_and_another_value_replaces(self):
        suggest.add(self.folder, support.suggestions("effect", "link", "target"))
        first = files(self.folder)
        self.assertEqual(suggest.add(self.folder, support.suggestions("effect", "link", "target")), [])
        self.assertEqual(files(self.folder), first)
        other = support.suggestions("target")
        other["target"][0]["target"] = "6"
        self.assertEqual(len(suggest.add(self.folder, other)), 1)
        self.assertEqual([e["target"] for e in Chain(self.folder).data["target"]], ["6"])

    def test_one_bad_entry_adds_nothing(self):
        data = support.suggestions("effect", "link", "target")
        data["target"][0]["by"] = "person:a.rivera"
        self.refused(data, "E-02")

    def test_what_an_agent_may_not_say(self):
        good = support.suggestions("effect", "link")
        self.refused({**good, "effect": [dict(support.E3, basis="asserted", by="person:a.rivera")]}, "E-03")
        self.refused({**good, "effect": [dict(support.E3, author="person:a.rivera")]}, "E-03")
        self.refused({**good, "effect": [dict(support.E3, id="E-01")]}, "E-01")
        self.refused({**good, "effect": [dict(support.E3, was="x", was_author=support.MODEL)]}, "E-03")
        measure = dict(support.E3["measure"][0], target="0", target_by="person:a.rivera")
        self.refused({**good, "effect": [dict(support.E3, measure=[measure])]}, "E-03")
        self.refused({"link": [{"child": "T-06", "parent": "E-01"}]}, "T-06")
        self.refused({"link": [{"child": "T-06", "parent": "E-01", "author": "person:a.rivera"}]}, "T-06")
        self.refused({"task": [support.T6]}, "task")
        self.refused({"confirm": [{"id": "T-06"}]}, "confirm")
        self.refused({"link": [{"child": "T-06", "parent": "E-09", "author": support.MODEL}]}, "E-09")
        self.refused(support.suggestions("effect"), "E-03")
        self.refused({}, "nothing")
        self.refused({"effect": "x"}, "effect")

    def test_the_command(self):
        path = self.folder.parent / "ideas.toml"
        path.write_text(suggest.render(support.suggestions("effect", "link", "target")), encoding="utf-8")
        code, out, err = run("--data", self.folder, "suggest", path)
        self.assertEqual(code, 0, err)
        self.assertIn("E-03", out)
        self.assertEqual(Chain(self.folder).problems, [])
        path.write_text(tomlout.dumps({"effect": [{"id": "E-04"}]}), encoding="utf-8")
        self.assertEqual(run("--data", self.folder, "suggest", path)[0], 1)


if __name__ == "__main__":
    unittest.main()
