"""A parent a model infers is labelled, roots nothing and closes no gap until a person takes it."""

import unittest

import support
from test_cli_chain import at_terminal, run

from strat2task import confirm, links, status, suggest
from strat2task.chain import Chain


class Inferred(unittest.TestCase):
    def setUp(self):
        self.folder = support.confirm_example(support.folder_in(self, chain=support.with_t6()),
                                              [*support.CONFIRMED, "T-06"])
        suggest.add(self.folder, support.suggestions("effect", "link"))

    def look(self):
        return Chain(self.folder), status.records(self.folder)

    def no_parent(self):
        return [g["task"] for g in support.resolved(self.folder)[3] if g["type"] == "no-parent"]

    def test_unaccepted(self):
        chain, records = self.look()
        self.assertEqual(chain.problems, [])
        self.assertEqual(status.of(chain, records, "E-03"), "proposed")
        self.assertEqual(status.label(chain, records, [], "E-03"), "inferred by model:local-example, not accepted")
        self.assertIsNone(status.label(chain, records, [], "E-01"))
        self.assertEqual(links.state(chain, records, "T-06", "E-03"), "suggested")
        found = status.traced(chain, records, "T-06")
        self.assertEqual((found["level"], found["through"], found["above"]),
                         ("task", [], [{"id": "E-03", "why": "inferred, not accepted"}]))
        self.assertEqual(self.no_parent(), ["T-06"])
        self.assertEqual(support.resolved(self.folder)[3][-1]["serves"], [])

    def test_accepted(self):
        confirm.add(self.folder, ["E-03"], "a.rivera", support.DATE)
        chain, records = self.look()
        self.assertEqual(status.traced(chain, records, "T-06")["above"], [{"id": "E-03", "why": "link suggested"}])
        links.add(self.folder, [("T-06", "E-03")], "a.rivera", support.DATE)
        chain, records = self.look()
        self.assertEqual(status.traced(chain, records, "T-06")["level"], "effect")
        self.assertEqual(status.label(chain, records, [], "E-03"),
                         "inferred by model:local-example, accepted by a.rivera")
        self.assertEqual(self.no_parent(), ["E-03"])

    def test_a_subtree_confirmation_never_sweeps_in_what_a_model_suggested(self):
        data = support.suggestions("effect")
        data["effect"][0]["id"] = "E-04"
        data["link"] = [{"child": "T-01", "parent": "E-04", "author": support.MODEL},
                        {"child": "E-04", "parent": "O-01", "author": support.MODEL}]
        suggest.add(self.folder, data)
        code, out, err = at_terminal("--data", self.folder, "confirm", "O-01", "--subtree", "--by", "a.rivera", "--date",
                             "2027-01-01")
        self.assertEqual(code, 0, err)
        chain, records = self.look()
        self.assertEqual([status.of(chain, records, r) for r in ("E-03", "E-04")], ["proposed", "proposed"])
        self.assertEqual([links.state(chain, records, c, p) for c, p in (("E-04", "O-01"), ("T-01", "E-04"))],
                         ["suggested", "suggested"])

    def test_a_suggested_link_blocks_nothing(self):
        data = {"effect": [dict(support.E3, id="E-04")],
                "link": [{"child": "T-01", "parent": "E-04", "author": support.MODEL}]}
        suggest.add(self.folder, data)
        path = self.folder / "chain" / "suggested.toml"
        path.write_text(path.read_text(encoding="utf-8").replace('"E-04"\nkind = "desired"',
                                                                 '"E-04"\nkind = "wanted"'), encoding="utf-8")
        chain, records = self.look()
        self.assertTrue(chain.problems)
        self.assertEqual(status.of(chain, records, "T-01"), "confirmed")


class Rules(unittest.TestCase):
    def problems(self, record=None, link=True, where="suggested.toml", kind="effect"):
        folder = support.folder_in(self, chain=support.with_t6())
        record = record or support.E3
        text = support.chain_toml(kind, [record])
        if link:
            text += support.chain_toml("link", [{"child": "T-06", "parent": record["id"], "author": support.MODEL}]
                                       ).partition("\n")[2]
        (folder / "chain" / where).write_text(text, encoding="utf-8")
        return Chain(folder).problems

    def refused(self, words, **kwargs):
        found = self.problems(**kwargs)
        self.assertTrue(any(all(w in p for w in words) for p in found), f"{words}: {found}")

    def test_the_rules(self):
        self.assertEqual(self.problems(), [])
        self.refused(["E-03", "link"], link=False)
        self.refused(["E-03", "suggested.toml"], where="mine.toml")
        self.refused(["E-03", "author"], record=dict(support.E3, author="person:a.rivera"))
        self.refused(["E-03", "at"], record=dict(support.E3, at=["S1:L3"]))
        self.refused(["E-03", "by"], record=dict(support.E3, by="person:a.rivera"))
        self.refused(["E-03", "basis"], record=dict(support.E3, basis="asserted", by="person:a.rivera"))
        self.refused(["E-03", "suggested.toml"], record=dict(support.E3, basis="proposed"))
        task = dict(support.T6, id="T-07", basis="inferred", author=support.MODEL)
        del task["match"]
        task["measure"] = [{k: v for k, v in task["measure"][0].items() if not k.startswith("target")}]
        self.refused(["T-07", "link"], record=task, kind="task", link=False)
        # downward: an inferred record may hang from what is above it, a task too
        self.assertEqual(self.problems(record=dict(task, creates=["E-01"]), kind="task", link=False), [])
        self.assertEqual(self.problems(record=dict(support.E3, supports=["O-01"]), link=False), [])

    def test_an_inferred_strategy_and_never_a_proposed_one(self):
        strategy = {"id": "S-02", "statement": "Servers are kept in a known state.", "basis": "inferred",
                    "author": support.MODEL}
        self.assertEqual(self.problems(record=strategy, kind="strategy"), [])
        self.refused(["S-02", "basis"], record=dict(strategy, basis="proposed"), kind="strategy")

    def test_a_link_in_the_suggested_file_is_a_models(self):
        folder = support.folder_in(self)
        (folder / "chain" / "suggested.toml").write_text(
            support.chain_toml("link", [{"child": "T-01", "parent": "O-01"}]), encoding="utf-8")
        self.assertTrue(any("model" in p for p in Chain(folder).problems))


if __name__ == "__main__":
    unittest.main()
