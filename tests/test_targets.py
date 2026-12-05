"""A target is set, suggested, skipped or absent; only a person's file or a person's answer sets one."""

import unittest

import support

from strat2task import status, targets
from strat2task.chain import Chain

E2 = ("E-02", "benign-explained-per-week")
E1 = ("E-01", "unexplained-scheduled-tasks")


def suggested(folder, value="5", record=E2[0], measure=E2[1], by="model:local-example", why="one a working day"):
    entry = {"record": record, "measure": measure, "target": value, "by": by, "why": why}
    (folder / "chain" / "suggested.toml").write_text(support.chain_toml("target", [entry]), encoding="utf-8")


def answer(key, what, value="", by="a.rivera"):
    return {"key": key, "answer": what, "value": value, "by": by}


class States(unittest.TestCase):
    def setUp(self):
        self.folder = support.confirm_example(support.folder_in(self))

    def of(self, answers=(), where=E2):
        return targets.state(Chain(self.folder), list(answers), *where)

    def gap(self):
        return [g["type"] for g in support.resolved(self.folder)[3]
                if g["task"] == "E-02" and g["type"] in ("no-target", "suggested-target")]

    def test_none_and_set(self):
        self.assertEqual(self.of(), {"state": "none", "value": None, "by": None, "suggested_by": None, "why": None})
        self.assertEqual(self.of(where=E1), {"state": "set", "value": "0", "by": "a.rivera", "suggested_by": None,
                                             "why": None})
        self.assertEqual(self.gap(), ["no-target"])

    def test_suggested_then_answered(self):
        suggested(self.folder)
        self.assertEqual(Chain(self.folder).problems, [])
        self.assertEqual(self.of(), {"state": "suggested", "value": "5", "by": None,
                                     "suggested_by": "model:local-example", "why": "one a working day"})
        self.assertEqual(self.gap(), ["suggested-target"])
        key = targets.key(*E2, "5", "model:local-example")
        accepted = self.of([answer(key, "accept", "5")])
        self.assertEqual((accepted["state"], accepted["value"], accepted["by"], accepted["suggested_by"]),
                         ("set", "5", "a.rivera", "model:local-example"))
        edited = self.of([answer(key, "edit", "3")])
        self.assertEqual((edited["state"], edited["value"], edited["suggested_by"]),
                         ("set", "3", "model:local-example"))
        skipped = self.of([answer(key, "skip")])
        self.assertEqual((skipped["state"], skipped["value"]), ("skipped", None))
        for by in ("model:x", "nobody"):
            self.assertEqual(self.of([answer(key, "accept", "5", by)])["state"], "suggested")

    def test_another_value_is_another_question(self):
        suggested(self.folder)
        old = answer(targets.key(*E2, "5", "model:local-example"), "skip")
        suggested(self.folder, value="6")
        self.assertNotEqual(old["key"], targets.key(*E2, "6", "model:local-example"))
        self.assertEqual(self.of([old])["state"], "suggested")

    def test_a_models_target_in_a_chain_file_is_a_suggestion(self):
        data = support.example()
        measure = support.record(data["chain"], "E-02")["measure"][0]
        measure.update(target="2", target_by="model:local-example", target_why="a guess")
        support.record(data["chain"], "E-02").update(basis="proposed", author="model:local-example")
        del support.record(data["chain"], "E-02")["by"]
        support.rewrite(self.folder, data["chain"])
        self.assertEqual(Chain(self.folder).problems, [])
        self.assertEqual((self.of()["state"], self.of()["why"]), ("suggested", "a guess"))
        measure["target_by"] = "person:a.rivera"
        support.rewrite(self.folder, data["chain"])
        self.assertTrue(any("target_by" in p for p in Chain(self.folder).problems))

    def test_a_suggestion_for_a_measure_with_a_target_is_not_used(self):
        suggested(self.folder, "9", *E1)
        self.assertEqual(self.of(where=E1)["value"], "0")
        self.assertEqual([(e["record"], e["measure"]) for e in targets.unused(Chain(self.folder))], [E1])

    def test_refused_entries(self):
        for change in ({"by": "person:a.rivera"}, {"by": "a.rivera"}, {"record": "E-09"}, {"measure": "nothing"},
                       {"value": "9" * 201}, {"why": "w" * 201}, {"value": "files.example.com"}):
            with self.subTest(change=change):
                suggested(self.folder, **change)
                self.assertTrue(Chain(self.folder).problems)
        (self.folder / "chain" / "suggested.toml").unlink()
        entry = {"record": E2[0], "measure": E2[1], "target": "5", "by": "model:x", "why": "w"}
        (self.folder / "chain" / "mine.toml").write_text(support.chain_toml("target", [entry]), encoding="utf-8")
        self.assertTrue(any("suggested.toml" in p for p in Chain(self.folder).problems))

    def test_no_hash_and_no_status_moves(self):
        def look():
            chain, records = Chain(self.folder), status.records(self.folder)
            return {rid: (chain.sha256(rid), status.of(chain, records, rid)) for rid in chain.ids()}

        before = look()
        suggested(self.folder)
        self.assertEqual(self.gap(), ["suggested-target"])
        self.assertEqual(look(), before)
        key = targets.key(*E2, "5", "model:local-example")
        for what in ("accept", "skip"):
            entry = {"key": key, "kind": "target", "subjects": list(E2), "answer": what, "value": "5",
                     "by": "a.rivera", "date": support.DATE, "added": []}
            (self.folder / "records").mkdir(exist_ok=True)
            from strat2task import tomlout
            (self.folder / "records" / "answers.toml").write_text(
                tomlout.dumps({"answer": [entry]}), encoding="utf-8")
            self.assertEqual(look(), before)
            self.assertEqual(self.gap(), [] if what == "accept" else ["no-target"])


if __name__ == "__main__":
    unittest.main()
