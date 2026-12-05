"""A person's answers, as a host application would give them: plain calls with structured data both ways."""

import json
import unittest
from unittest import mock

import support

from strat2task import answers, conflicts, links, questions, sources, status, targets, tomlout
from strat2task.chain import Chain
from strat2task.model import Refused

TARGET = ("E-02", "benign-explained-per-week")


def files(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


class Base(unittest.TestCase):
    def setUp(self):
        self.folder = support.design_1110(self)

    def open(self, kind=None):
        return [q for q in questions.queue(self.folder)["questions"] if kind in (None, q["kind"])]

    def give(self, kind, what, value="", by="a.rivera"):
        return answers.answer(self.folder, self.open(kind)[0]["key"], what, value, by, support.DATE)

    def look(self):
        chain, records = Chain(self.folder), status.records(self.folder)
        return chain, records

    def states(self):
        chain, records = self.look()
        return {rid: status.of(chain, records, rid) for rid in chain.ids()}


class Answers(Base):
    def test_the_designs_result(self):
        before = self.states()
        for kind, what, value in (("parent", "accept", ""), ("link", "accept", ""), ("target", "edit", "3"),
                                  ("conflict", "accept", "")):
            result = self.give(kind, what, value)
            self.assertEqual((result["kind"], result["answer"], result["by"]), (kind, what, "a.rivera"))
            json.dumps(result)
        chain, records = self.look()
        self.assertEqual(status.label(chain, records, records["answers"], "E-03"),
                         "inferred by model:local-example, accepted by a.rivera")
        self.assertEqual(status.traced(chain, records, "T-06")["level"], "effect")
        self.assertEqual([g["task"] for g in support.resolved(self.folder)[3] if g["type"] == "no-parent"],
                         ["E-03", "O-02"])
        found = targets.state(chain, records["answers"], *TARGET)
        self.assertEqual((found["state"], found["value"], found["by"]), ("set", "3", "a.rivera"))
        self.assertEqual(conflicts.found(chain, records["answers"])[0]["prevails"]["id"], "O-01")
        self.assertEqual({r: s for r, s in self.states().items() if s != before[r]}, {"E-03": "confirmed"})
        self.assertEqual(self.open(), [])
        self.assertEqual((questions.queue(self.folder)["answered"], len(answers.read(self.folder))), (4, 4))

    def test_a_changed_suggestion_is_a_new_question(self):
        self.give("target", "skip")
        self.assertEqual(self.open("target"), [])
        from strat2task import suggest
        other = support.suggestions("target")
        other["target"][0]["target"] = "6"
        suggest.add(self.folder, other)
        self.assertEqual([q["suggested"] for q in self.open("target")], ["6"])

    def test_skip_on_a_parent_and_on_a_link(self):
        self.give("parent", "skip")
        self.assertEqual(self.open("parent"), [])
        chain, records = self.look()
        self.assertEqual(status.label(chain, records, records["answers"], "E-03"),
                         "inferred by model:local-example, not accepted")
        self.give("link", "skip")
        chain, records = self.look()
        self.assertEqual(links.state(chain, records, "T-06", "E-03"), "declined")
        self.assertEqual((status.traced(chain, records, "T-06")["through"], self.open("link")), ([], []))

    def test_edit_on_a_parent_keeps_what_the_model_wrote(self):
        words = "Every service on a server has a named owner."
        self.give("parent", "edit", words)
        chain, records = self.look()
        record = chain.record("E-03")
        self.assertEqual((record["statement"], record["basis"], record["by"], record["was"], record["was_author"]),
                         (words, "asserted", "person:a.rivera", support.E3["statement"], support.MODEL))
        self.assertEqual((chain.problems, status.of(chain, records, "E-03")), ([], "confirmed"))
        self.assertEqual(status.label(chain, records, [], "E-03"),
                         "asserted by a.rivera (was inferred by model:local-example)")

    def test_undo_restores_the_files_byte_for_byte(self):
        for kind, what, value in (("parent", "edit", "Every service has an owner."), ("parent", "accept", ""),
                                  ("link", "accept", ""), ("link", "skip", ""), ("target", "edit", "3"),
                                  ("conflict", "edit", "both")):
            with self.subTest(kind=kind, what=what):
                before = files(self.folder)
                self.give(kind, what, value)
                self.assertNotEqual(files(self.folder), before)
                self.assertTrue(answers.undo(self.folder, "a.rivera"))
                self.assertEqual(files(self.folder), before)
        with self.assertRaises(Refused):
            answers.undo(self.folder, "a.rivera")

    def test_undo_takes_only_that_persons_latest(self):
        self.give("parent", "accept")
        with self.assertRaises(Refused):
            answers.undo(self.folder, "m.okafor")
        with self.assertRaises(Refused):
            answers.undo(self.folder, "model:x")

    def test_refusals_write_nothing(self):
        before = files(self.folder)
        key = {q["kind"]: q["key"] for q in self.open()}
        for kind, what, value, by, date in (
                ("parent", "accept", "", "model:x", support.DATE), ("parent", "accept", "", "nobody", support.DATE),
                ("conflict", "accept", "", "m.okafor", support.DATE), ("parent", "edit", "", "a.rivera", support.DATE),
                ("parent", "edit", "see files.example.com", "a.rivera", support.DATE),
                ("parent", "edit", "two\nlines", "a.rivera", support.DATE),
                ("link", "edit", "x", "a.rivera", support.DATE), ("target", "edit", "9" * 201, "a.rivera", support.DATE),
                ("conflict", "edit", "O-09", "a.rivera", support.DATE),
                ("parent", "yes", "", "a.rivera", support.DATE), ("parent", "accept", "", "a.rivera", "today")):
            with self.subTest(kind=kind, what=what, by=by, value=value[:20]), self.assertRaises(Refused):
                answers.answer(self.folder, key[kind], what, value, by, date)
        with self.assertRaises(Refused):
            answers.answer(self.folder, "0" * 16, "accept", "", "a.rivera", support.DATE)
        forged = dict(self.open("parent")[0], key="0" * 16)
        for question in (forged, {}):
            with self.assertRaises(Refused):
                answers.record(self.folder, question, "accept", "", "a.rivera", support.DATE)
        self.assertEqual(files(self.folder), before)

    def test_a_question_is_answered_from_the_folder_not_from_what_the_caller_passes(self):
        question = dict(self.open("target")[0], suggested="999", subjects=["T-01", "hunts-run"])
        answers.record(self.folder, question, "accept", "", "a.rivera", support.DATE)
        found = targets.state(Chain(self.folder), status.records(self.folder)["answers"], *TARGET)
        self.assertEqual(found["value"], "5")


class WholeOrNothing(Base):
    def kept(self, count, added):
        entry = {"key": "0" * 16, "kind": "parent", "answer": "edit", "value": "words", "by": "a.rivera",
                 "date": support.DATE, "subjects": ["E-03"], "added": added}
        (self.folder / "records").mkdir(exist_ok=True)
        path = self.folder / "records" / "answers.toml"
        path.write_text(tomlout.dumps({"answer": [entry] * count}), encoding="utf-8")
        return path

    def test_undo_refuses_a_record_that_was_never_retyped(self):
        self.kept(1, ["retyped:E-03"])
        before = files(self.folder)
        with self.assertRaises(Exception) as caught:
            answers.undo(self.folder, "a.rivera")
        self.assertIsInstance(caught.exception, Refused, repr(caught.exception))
        self.assertEqual(files(self.folder), before)

    def test_an_answer_that_cannot_be_recorded_is_not_carried_out(self):
        path = self.kept(80, [])
        before = files(self.folder)
        with mock.patch.object(sources, "MAX_RECORDS", len(path.read_bytes()) + 20), self.assertRaises(Refused):
            self.give("link", "accept")
        self.assertEqual(files(self.folder), before)


class Batch(Base):
    def test_a_group_of_confirmations_in_one_call(self):
        folder = support.confirm_example(support.folder_in(self), ["S-01", "O-01", "E-01", "E-02"])
        keys = [q["key"] for q in questions.queue(folder, kinds=["confirm"])["questions"] if q["group"] == "E-01"]
        self.assertEqual(len(keys), 5)
        done = answers.batch(folder, keys, "a.rivera", support.DATE)
        self.assertEqual([r["answer"] for r in done], ["accept"] * 5)
        self.assertEqual(questions.queue(folder, kinds=["confirm"])["left"], 0)

    def test_never_a_parent_or_a_conflict_and_never_two_groups(self):
        before = files(self.folder)
        for kind in ("parent", "conflict"):
            with self.assertRaises(Refused) as caught:
                answers.batch(self.folder, [self.open(kind)[0]["key"]], "a.rivera", support.DATE)
            self.assertIn("one at a time", str(caught.exception))
        keys = [self.open(kind)[0]["key"] for kind in ("link", "target")]
        with self.assertRaises(Refused):
            answers.batch(self.folder, keys, "a.rivera", support.DATE)
        with self.assertRaises(Refused):
            answers.batch(self.folder, [], "a.rivera", support.DATE)
        self.assertEqual(files(self.folder), before)


class Sheet(Base):
    def entries(self):
        keys = {q["kind"]: q["key"] for q in self.open()}
        return [{"key": keys["parent"], "answer": "a"}, {"key": keys["link"], "answer": "a"},
                {"key": keys["target"], "answer": "3"}, {"key": keys["conflict"], "answer": "s"},
                {"key": "0" * 16, "answer": "a"}, {"key": keys["conflict"], "answer": ""}]

    def test_reviewed_without_writing_then_applied(self):
        entries, before = self.entries(), files(self.folder)
        found = answers.review_sheet(self.folder, entries, "a.rivera")
        self.assertEqual(found["counts"], {"accept": 2, "edit": 1, "skip": 1})
        self.assertEqual((found["not_open"], found["refused"]), (["0" * 16], []))
        self.assertEqual(files(self.folder), before)
        done = answers.apply_sheet(self.folder, entries, "a.rivera", support.DATE)
        self.assertEqual((len(done["applied"]), done["not_open"], done["refused"]), (4, ["0" * 16], []))
        self.assertEqual(self.open(), [])

    def test_a_model_applies_no_sheet(self):
        before = files(self.folder)
        for by in ("model:x", "nobody"):
            with self.assertRaises(Refused):
                answers.apply_sheet(self.folder, self.entries(), by, support.DATE)
        self.assertEqual(files(self.folder), before)


if __name__ == "__main__":
    unittest.main()
