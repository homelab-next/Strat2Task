"""Revision 3 in this module: what is handed in about a task goes beside it and edits no item; a link and a concern are keys; a record
no person confirmed is `proposed`; a change with more than one cause says so; a measure that does not say what it measures has no kind."""

import json

import phase_support as s
import support
from phase_support import Case, complete, data, flat, gap_ids, item, learn_document, mop, moe, rec, whole_chain, write
from strat2task import __version__
from strat2task.spine import phasedoc


def run_of(task="T-01", measure="hunts-run", value=1, task_sha256="2" * 64):
    return {"schema": "s2t-outcome/1", "library": "s2t", "version": __version__, "tasking": f"TK-{task}", "tasking_sha256": "1" * 64,
            "task_sha256": task_sha256, "executor": "runner", "run": "run-1", "date": "2026-12-14", "measures": [{"id": measure, "value": value}]}


class Beside(Case):
    def setUp(self):
        self.folder = complete(self, "all")
        self.path, self.first = s.document(self, [self.folder])
        self.extra = self.tmp()

    def second(self, *inputs, first=None):
        return s.document(self, [first or self.path, *inputs], made_at=s.T2)

    def test_handing_in_a_run_changes_no_item_hash_and_the_measures_value_is_beside_the_task(self):
        # the run carries the task's real content hash (revision 4: a run of an earlier wording says so, in test_phase_rev4)
        outcome = write(self.extra, "outcome.json", run_of(measure="hunts-run", value=1, task_sha256=support.built(self.folder, "T-01")[1].sha256("T-01")))
        path, doc = self.second(self.folder, outcome)
        self.assertEqual({i["id"]: i["sha256"] for i in doc["items"]}, {i["id"]: i["sha256"] for i in self.first["items"]})
        self.assertEqual({i["id"]: i["state"] for i in doc["items"]}, {i["id"]: i["state"] for i in self.first["items"]})
        self.assertEqual((doc["changes"], doc["proposed"], doc["unused"]), ([], [], []))
        row, = item(doc, "T-01")["beside"]
        self.assertEqual(row["label"], "Outcome")
        self.assertEqual(row["text"], "run run-1 on 2026-12-14: hunt runs per week = 1")      # the measure's indicator and its recorded value
        self.assertEqual(row["input"], next(b["sha256"] for b in doc["built_from"] if b["name"] == "outcome.json"))
        self.assertNotIn("id", row)                                   # an s2t-outcome/1 has no ID of its own
        self.assertIn("T-01: Outcome: run run-1 on 2026-12-14: hunt runs per week = 1", path.read_text(encoding="utf-8"))
        self.assertEqual(s.lint_native(path, self.path, self.folder, outcome)[:2], ([], []))

    def test_an_outcome_of_the_family_and_an_eval_ledger_row_are_beside_with_their_ids(self):
        sha = item(self.first, "T-02")["sha256"]
        form = s.records.form("outcome", library="s2t", id="T-02", sha256=sha, document=self.first["sha256"])
        form = form.replace('id = ""   # a plain token you choose, used once among the proposals and decisions handed in', 'id = "out-1"') \
            if 'id = ""   # a plain token' in form else form
        form = form.replace('result = ""', 'result = "done"').replace('by = "person:"', 'by = "person:operator"').replace('made_at = ""', f'made_at = "{s.T2}"')
        outcome = write(self.extra, "outcome.toml", form)
        ledger = write(self.extra, "ledger.toml", 'schema = "eval-ledger/1"\nguide = "' + "0" * 64 + '"\n\n[[row]]\nrow = "ROW-s2t-T-02"\nkey = "k2"\n'
                       'item = "T-02"\nscore = "partly"\n')
        path, doc = self.second(outcome, ledger)
        rows = {r["label"]: r for r in item(doc, "T-02")["beside"]}
        self.assertEqual((rows["Outcome"]["text"], rows["Scored"]["text"], rows["Scored"]["id"]), ("done", "partly", "ROW-s2t-T-02#k2"))
        self.assertEqual((doc["changes"], doc["unused"]), ([], []))
        self.assertEqual(s.lint(path, self.path, outcome, ledger)[:2], ([], []))

    def test_what_is_beside_is_carried_to_the_next_cycle_and_is_never_a_change(self):
        outcome = write(self.extra, "outcome.json", run_of())
        path, doc = self.second(outcome)
        again = s.document(self, [path], made_at=s.T3)[1]
        self.assertEqual(item(again, "T-01")["beside"], item(doc, "T-01")["beside"])
        self.assertEqual(again["changes"], [])

    def test_a_run_of_a_task_the_document_does_not_hold_goes_to_eval(self):
        outcome = write(self.extra, "outcome.json", run_of(task="T-77"))
        _, doc = self.second(outcome)
        self.assertEqual([(r["name"], r["fault"]) for r in doc["unused"]], [("outcome.json", False)])
        self.assertEqual([i for i in doc["items"] if "beside" in i], [])


class Keys(Case):
    def test_an_item_that_two_causes_changed_has_the_first_in_cause_and_the_other_in_also(self):
        folder = complete(self)                                      # T-05 is proposed
        path, first = s.document(self, [folder])
        extra = self.tmp()
        accept = write(extra, "a.toml", self.person_decision("dec-1", first, decision="accept", item_id="T-05"))
        reject = write(extra, "b.toml", self.person_decision("dec-2", first, item_id="T-05").replace(s.T2, s.T3))
        # a person takes the record and another retires it, in one cycle: two causes of the one change
        out, doc = s.document(self, [path, accept, reject], made_at=s.T3)
        row, = [c for c in doc["changes"] if c["item"] == "T-05"]
        self.assertEqual(row["change"], "retired")
        self.assertEqual((row["cause"]["id"], [c["id"] for c in row["also"]]), ("dec-1", ["dec-2"]))
        self.assertEqual(s.lint(out, path, accept, reject)[:2], ([], []))

    def test_a_lesson_retired_upstream_withdraws_the_change_it_proposed(self):
        folder = complete(self, "all")
        path, first = s.document(self, [folder])
        learn = self.tmp()
        lessons = learn_document(learn, [("PRP-0001", "proposal", "Reword E-01 to say which groups it covers.", "s2t")])
        mid_path, mid = s.document(self, [path, lessons], made_at=s.T2)
        self.assertEqual([p["id"] for p in mid["proposed"]], ["P-E-01-PRP-0001"])
        gone = phasedoc.parse(lessons)[0]
        gone["items"] = [{**i, "state": "retired"} for i in gone["items"]]
        new, _ = phasedoc.prepare({k: v for k, v in gone.items() if k not in ("sha256", "text_sha256", "for_a_person")})
        written = write(self.tmp(), lessons.name, phasedoc.render(new))
        later_path, later = s.document(self, [mid_path, written], made_at=s.T3)
        self.assertEqual(later["proposed"], [])
        self.assertEqual(s.lint(later_path, mid_path, written)[:2], ([], []))

    def test_an_unconfirmed_record_is_proposed_not_current_and_not_a_change(self):
        folder = complete(self)                                      # T-05 is the one no person confirmed
        doc = data(folder)
        self.assertEqual(item(doc, "T-05")["state"], "proposed")
        self.assertEqual([r["id"] for r in doc["proposed"]], ["T-05"])
        self.assertEqual([r["id"] for r in doc["for_a_person"]], ["T-05"])
        self.assertEqual(doc["changes"], [])
        self.assertEqual([r for one in doc["items"] for r in one.get("shown", []) if r["label"] == "Status"], [])

    def test_a_measure_that_does_not_say_what_it_measures_has_no_kind_and_a_gap_says_so(self):
        recs = whole_chain()
        recs[3]["measure"] = [{"id": "m1", "indicator": "things done per week", "target": "1"}]
        folder = flat(self, recs)
        doc = data(folder)
        self.assertIsNone(item(doc, "T-01")["measure"]["kind"])
        gap = next(g for g in doc["gaps"] if g["id"] == "GAP-kind-m1")
        self.assertEqual((gap["text"], gap["items"]), ("measure m1 does not say whether it measures performance or effectiveness", ["T-01"]))
        self.assertEqual(s.lint(s.document(self, [folder])[0], folder)[:2], ([], []))

    def test_an_effects_measure_is_moe_and_a_tasks_is_mop_where_the_record_says_so(self):
        doc = data(flat(self, whole_chain()))
        self.assertEqual((item(doc, "E-01")["measure"]["kind"], item(doc, "T-01")["measure"]["kind"]), ("moe", "mop"))
        self.assertFalse([g for g in gap_ids(doc) if g.startswith("GAP-kind")])

    def person_decision(self, ident, doc, decision="reject", item_id=None):
        got = item(doc, item_id or ident)
        form = s.records.form("decision", library="s2t", id=item_id or ident, sha256=got["sha256"])
        form = form.replace('id = ""   # a plain token you choose, used once among the proposals and decisions handed in', f'id = "{ident}"')
        form = form.replace('decision = ""', f'decision = "{decision}"').replace('reason = ""', 'reason = "Not needed."')
        return form.replace('by = "person:"', 'by = "person:a.rivera"').replace('made_at = ""', f'made_at = "{s.T2}"')


if __name__ == "__main__":
    import unittest
    unittest.main()
