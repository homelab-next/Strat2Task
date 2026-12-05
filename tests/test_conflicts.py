"""Two records that disagree are both kept; which prevails is computed and printed with its ground."""

import json
import unittest

import support

from strat2task import conflicts, documents, suggest
from strat2task.chain import Chain

DECLARED = dict(support.CONFLICT, author="person:a.rivera")


def chain_with(entry=DECLARED, **changes):
    chain = support.with_t6()
    chain["objective"].append(dict(support.O2))
    chain["conflict"] = [entry] if entry else []
    for rid, values in changes.items():
        record = support.record({k: v for k, v in chain.items() if k != "conflict"}, rid.replace("_", "-"))
        for key, value in values.items():
            if value is None:
                record.pop(key, None)
            else:
                record[key] = value
    return chain


def answer(key, what, value="", by="a.rivera"):
    return {"key": key, "answer": what, "value": value, "by": by}


class Conflicts(unittest.TestCase):
    def folder(self, **kwargs):
        chain = kwargs.pop("chain", None)
        return support.with_documents(self, chain=chain or chain_with(), **kwargs)

    def one(self, folder, answers=()):
        chain = Chain(folder)
        self.assertEqual(chain.problems, [])
        (found,) = conflicts.found(chain, list(answers))
        return found

    def gaps(self, folder):
        return [(g["task"], g["wanted"]) for g in support.resolved(folder)[3] if g["type"] == "conflict"]

    def test_authority(self):
        folder = self.folder()
        found = self.one(folder)
        self.assertEqual((found["id"], found["between"], found["label"]), ("C-01", ["O-01", "O-02"], None))
        self.assertEqual(found["prevails"], {"id": "O-01", "ground": "authority"})
        self.assertEqual([(s["id"], s["documents"], s["authority"]) for s in found["sides"]],
                         [("O-01", ["S1"], 7), ("O-02", ["S2"], 5)])
        self.assertEqual(self.gaps(folder), [])
        json.dumps(found)

    def test_then_the_later_date_then_nobody(self):
        self.assertEqual(self.one(self.folder(authority=(5, 5), issued=("2026-01-01", "2026-06-01")))["prevails"],
                         {"id": "O-02", "ground": "issued"})
        for issued in ((None, None), ("2026-01-01", "2026-01-01"), ("2026-01-01", None)):
            with self.subTest(issued=issued):
                folder = self.folder(authority=(5, 5), issued=issued)
                self.assertEqual(self.one(folder)["prevails"], {"id": None, "ground": "undecided"})
                self.assertEqual(self.gaps(folder), [("O-01", "C-01")])

    def test_an_assertion_with_no_document_never_wins_by_computation(self):
        asserted = {"basis": "asserted", "by": "person:a.rivera", "at": None}
        folder = self.folder(chain=chain_with(O_01=dict(asserted)), authority=(1, 1))
        found = self.one(folder)
        self.assertEqual(found["prevails"], {"id": "O-02", "ground": "authority"})
        self.assertEqual(found["sides"][0]["authority"], None)
        folder = self.folder(chain=chain_with(O_01=dict(asserted), O_02=dict(asserted)))
        self.assertEqual(self.one(folder)["prevails"], {"id": None, "ground": "undecided"})

    def test_a_models_conflict_gives_no_precedence_until_a_person_answers(self):
        folder = self.folder(chain=chain_with(entry=None))
        suggest.add(folder, support.suggestions("conflict"))
        found = self.one(folder)
        self.assertEqual((found["label"], found["prevails"]),
                         ("suggested by model:local-example", {"id": None, "ground": "undecided"}))
        self.assertEqual(self.gaps(folder), [])                    # a question, not a gap
        key = conflicts.key(Chain(folder), found)
        accepted = self.one(folder, [answer(key, "accept")])
        self.assertEqual((accepted["label"], accepted["prevails"]), (None, {"id": "O-01", "ground": "authority"}))
        both = self.one(folder, [answer(key, "edit", "both")])
        self.assertEqual(both["prevails"], {"id": "both", "ground": "person:a.rivera"})
        skipped = self.one(folder, [answer(key, "skip")])
        self.assertEqual((skipped["label"], skipped["prevails"]["id"]), (found["label"], None))
        for by in ("m.okafor", "model:x"):
            self.assertEqual(self.one(folder, [answer(key, "accept", by=by)]), found)

    def test_a_models_unanswered_conflict_changes_no_gap_and_no_prompt(self):
        from strat2task import questions
        folder = self.folder(chain=chain_with(entry=None), authority=(5, 5))
        support.confirm_example(folder, [*support.CONFIRMED, "O-02"])

        def seen():
            return (support.resolved(folder)[3],
                    {task: support.built(folder, task)[0]["prompt"] for task in ("T-01", "T-02", "T-06")})

        before = seen()
        suggest.add(folder, {"conflict": [dict(support.CONFLICT, id="C-09", between=["T-01", "T-02"])]})
        self.assertEqual(seen(), before)
        self.assertIn("conflict", [q["kind"] for q in questions.queue(folder)["questions"]])

    def test_both_sides_are_kept_after_any_outcome(self):
        folder = self.folder(authority=(5, 5))
        key = conflicts.key(Chain(folder), self.one(folder))
        before = (Chain(folder).ids(), {g["task"] for g in support.resolved(folder)[3] if g["type"] != "conflict"})
        for value in ("O-01", "O-02", "both"):
            chain = Chain(folder)
            self.assertEqual(self.one(folder, [answer(key, "edit", value)])["prevails"]["id"], value)
            self.assertEqual((chain.ids(), {g["task"] for g in support.resolved(folder)[3]
                                            if g["type"] != "conflict"}), before)
            for task in chain.ids("task"):
                self.assertEqual(support.built(folder, task)[0]["id"], f"TK-{task}")

    def test_two_targets_for_one_measure(self):
        def folder(value):
            data = support.example()
            extra = dict(data["chain"]["effect"][0], id="E-04")
            extra["measure"] = [dict(extra["measure"][0], target=value)]
            data["chain"]["effect"].append(extra)
            return support.folder_in(self, chain=data["chain"])

        found = self.one(folder("3"))
        self.assertEqual((found["id"], found["between"], found["author"]),
                         ("C-auto-unexplained-scheduled-tasks", ["E-01", "E-04"], "code"))
        self.assertIsNone(found["prevails"]["id"])
        self.assertEqual(conflicts.found(Chain(folder("0")), []), [])

    def test_touching(self):
        folder = self.folder()
        chain = Chain(folder)
        found = conflicts.found(chain, [])
        for rid in ("O-01", "O-02", "S-01", "T-01", "T-05"):
            self.assertEqual([c["id"] for c in conflicts.touching(chain, found, rid)], ["C-01"], rid)
        self.assertEqual(conflicts.touching(chain, found, "T-06"), [])

    def test_refused(self):
        for change, word in (({"between": ["O-01", "O-09"]}, "O-09"), ({"between": ["O-01"]}, "between"),
                             ({"between": ["O-01", "O-01"]}, "between"), ({"id": "X-1"}, "id"),
                             ({"author": "somebody"}, "author"), ({"about": "a" * 201}, "about"),
                             ({"prevails": "O-01"}, "prevails")):
            with self.subTest(change=change):
                found = Chain(self.folder(chain=chain_with(dict(DECLARED, **change)))).problems
                self.assertTrue(any(word in p for p in found), found)

    def test_a_models_side_keeps_its_label_in_a_tasking(self):
        from strat2task import render
        data = {"effect": [dict(support.E3, id="E-04")],
                "link": [{"child": "T-01", "parent": "E-04", "author": support.MODEL}],
                "conflict": [dict(support.CONFLICT, between=["E-01", "E-04"])]}
        folder = support.confirm_example(support.folder_in(self))
        suggest.add(folder, data)
        found = support.built(folder)[0]
        self.assertEqual([s["label"] for s in found["conflicts"][0]["sides"]],
                         [None, "inferred by model:local-example, not accepted"])
        for line in render.text(found, "conflicts").splitlines():
            if "Every new service" in line:
                self.assertIn("not accepted", line)


if __name__ == "__main__":
    unittest.main()
