"""The phase spec (docs/phase-spec.md), row by row: items, groups, measures, shown rows, gaps with their wording, the chain a folder
gives and the chain it is read as."""

import json
import unittest

import phase_support as s
from phase_support import Case, complete, data, flat, gap_ids, item, rec, whole_chain
from strat2task import phase
from strat2task.spine import phasedoc


class Complete(Case):
    def setUp(self):
        self.folder = complete(self)
        self.doc = data(self.folder)

    def test_schema_first_a_complete_folder_has_no_gap_and_nothing_waits(self):
        self.assertEqual(self.doc["gaps"], [])
        # T-05 is the one record no person confirmed: it is `proposed`, awaits a person and is no change (revision 3)
        self.assertEqual([r["id"] for r in self.doc["for_a_person"]], ["T-05"])
        self.assertEqual([r["id"] for r in self.doc["proposed"]], ["T-05"])
        self.assertEqual((self.doc["unused"], self.doc["changes"]), ([], []))
        self.assertIsNone(self.doc["revised_from"])
        self.assertEqual(s.inproc(self.folder, "--made-at", s.T1)[0], 0)

    def test_the_items_are_the_records_with_their_own_ids_and_a_legend(self):
        kinds = {i["id"]: i["kind"] for i in self.doc["items"]}
        self.assertEqual(kinds, {"S-01": "strategy", "O-01": "objective", "O-02": "objective", "E-01": "effect", "E-02": "effect",
                                 "T-01": "task", "T-02": "task", "T-03": "task", "T-04": "task", "T-05": "task", "WORD-read": "word"})
        self.assertTrue(item(self.doc, "WORD-read")["legend"])
        self.assertEqual({i["id"] for i in self.doc["items"] if i["state"] == "proposed"}, {"T-05"})

    def test_effects_sit_under_their_objective_and_tasks_under_their_effect(self):
        self.assertEqual({i["id"]: i.get("group") for i in self.doc["items"] if i["kind"] in ("effect", "task")},
                         {"E-01": "O-01", "E-02": "O-02", "T-01": "E-01", "T-02": "E-01", "T-03": "E-02", "T-04": "E-02", "T-05": "E-01"})
        text = phasedoc.render(self.doc)
        self.assertIn("| ↳ ↳ E-01 |", text)
        self.assertIn("| ↳ ↳ ↳ T-01 |", text)
        self.assertLess(text.index("| ↳ O-01 |"), text.index("| ↳ ↳ E-01 |"))
        self.assertLess(text.index("| ↳ ↳ E-01 |"), text.index("| ↳ O-02 |"))

    def test_an_effect_carries_its_moe_and_a_task_its_mop_in_revision_2s_shape(self):
        self.assertEqual(item(self.doc, "E-01")["measure"], {"id": "unexplained-scheduled-tasks", "kind": "moe",
                                                             "indicator": "count at the weekly check", "target": 0, "target_in_words": None})
        self.assertEqual(item(self.doc, "T-02")["measure"], {"id": "removals-planned", "kind": "mop", "target": 100,
                                                             "indicator": "share of confirmed cases with a plan", "target_in_words": None})
        self.assertNotIn("measure", item(self.doc, "O-01"))
        self.assertNotIn("measure", item(self.doc, "S-01"))

    def test_the_shown_rows_are_role_and_the_success_that_is_stated_and_the_rest_are_keys(self):
        shown = {r["label"]: r["text"] for r in item(self.doc, "T-01")["shown"]}
        self.assertEqual(shown, {"Role": "Threat Analysis", "Success": "hunt runs per week: 1"})
        self.assertEqual(item(self.doc, "T-01")["concerns"], ["hunt:T1053.005"])
        self.assertNotIn("shown", item(self.doc, "O-01"))
        self.assertEqual([r for one in self.doc["items"] for r in one.get("shown", []) if r["label"] in ("Status", "Serves", "Concerns")], [])
        for one in self.doc["items"]:
            labels = [r["label"] for r in one.get("shown", [])]
            self.assertEqual(len(labels), len(set(labels)))

    def test_parents_and_concerns_are_item_keys_and_detail_is_not_used(self):
        self.assertEqual(item(self.doc, "T-03")["under"], ["E-02", "O-02", "S-01"])
        self.assertEqual(item(self.doc, "T-03")["group"], "E-02")
        self.assertEqual(item(self.doc, "E-02")["under"], ["O-02", "S-01"])
        self.assertEqual((item(self.doc, "O-02")["under"], item(self.doc, "O-02")["group"]), (["S-01"], "S-01"))
        self.assertEqual(item(self.doc, "T-03")["concerns"], ["harden:M1018", "hunt:T1003.001"])
        self.assertEqual([i["id"] for i in self.doc["items"] if "detail" in i], [])
        for one in self.doc["items"]:
            if one.get("group"):
                self.assertIn(one["group"], one["under"])

    def test_it_reads_a_strategy_folder_and_its_records_the_same(self):
        """The items, the gaps and the headline are the same; the inputs are not: a strategy folder is every file under it."""
        flat_folder = s.exported(self, self.folder)
        mine, theirs = data(self.folder), data(flat_folder)
        bare = lambda doc: [{k: v for k, v in i.items() if k != "rests_on"} for i in doc["items"]]
        self.assertEqual((bare(mine), mine["gaps"], mine["headline"]), (bare(theirs), theirs["gaps"], theirs["headline"]))
        self.assertNotEqual(mine["built_from"], theirs["built_from"])

    def test_the_chain_of_about_ten_records_fits_two_screens(self):
        path, made = s.document(self, [self.folder])
        text = path.read_text(encoding="utf-8")
        self.assertLessEqual(phasedoc.screens(text), 2)
        self.assertEqual(s.lint_native(path, self.folder)[:2], ([], []))

    def test_a_longer_chain_is_a_note_not_a_problem(self):
        recs = [rec("S-01", "strategy", "Keep the lights on.")]
        for n in range(1, 61):
            recs.append(rec(f"O-{n:02d}", "objective", f"Room {n} is lit.", ["S-01"]))
        path, made = s.document(self, [flat(self, recs)])
        self.assertGreater(phasedoc.screens(path.read_text(encoding="utf-8")), 2)
        problems, notes, _ = s.lint(path, flat(self, recs))
        self.assertEqual(problems, [])


class Targets(unittest.TestCase):
    def test_a_target_as_a_whole_number_a_boolean_an_operator_and_a_value_or_words(self):
        for said, want in (("1", (1, None)), ("0", (0, None)), ("100", (100, None)), ("true", (True, None)), ("False", (False, None)),
                           ("at least 90", ({"op": "at-least", "value": 90}, None)), (">= 3", ({"op": "at-least", "value": 3}, None)),
                           ("at most 2", ({"op": "at-most", "value": 2}, None)), ("= 5", ({"op": "equals", "value": 5}, None)),
                           ("99.5", (None, "99.5")), ("100%", (None, "100%")), ("every week", (None, "every week"))):
            with self.subTest(said):
                self.assertEqual(phase.target_of(said), want)

    def test_a_decimal_is_null_with_words_and_the_document_holds_no_float(self):
        recs = whole_chain()
        recs[2]["measure"] = [s.moe(target="99.5")]
        doc = data(flat(self, recs))
        self.assertEqual(item(doc, "E-01")["measure"]["target"], None)
        self.assertEqual(item(doc, "E-01")["measure"]["target_in_words"], "99.5")
        self.assertNotIn("target-E-01", " ".join(gap_ids(doc)))


class Gaps(Case):
    def one(self, recs, **keep):
        return data(flat(self, recs))

    def test_a_whole_chain_of_four_has_only_the_gaps_it_has(self):
        self.assertEqual(self.one(whole_chain())["gaps"], [])

    def test_a_level_with_nothing_in_it(self):
        doc = self.one([whole_chain()[0]])
        self.assertEqual(gap_ids(doc), ["GAP-level-effect", "GAP-level-objective", "GAP-level-task"])
        text = {g["id"]: g["text"] for g in doc["gaps"]}["GAP-level-task"]
        self.assertEqual(text, "There is no task in the chain: nothing of that level was handed in or taken.")

    def test_an_effect_with_no_measure_of_effectiveness(self):
        recs = whole_chain()
        recs[2]["measure"] = []
        doc = self.one(recs)
        self.assertEqual(gap_ids(doc), ["GAP-moe"])
        self.assertEqual((doc["gaps"][0]["text"], doc["gaps"][0]["items"]), ("Effects with no measure of effectiveness", ["E-01"]))
        self.assertEqual(doc["gaps"][0]["for"], "person")

    def test_a_task_with_no_measure_of_performance_and_a_task_with_no_role(self):
        recs = whole_chain()
        recs[3]["measure"] = []
        del recs[3]["role"], recs[3]["role_title"]
        doc = self.one(recs)
        self.assertEqual(gap_ids(doc), ["GAP-mop", "GAP-role"])
        self.assertEqual({g["id"]: (g["text"], g["items"]) for g in doc["gaps"]}["GAP-role"], ("Tasks with no role (none is given)", ["T-01"]))
        self.assertFalse([r for r in item(doc, "T-01").get("shown", []) if r["label"] == "Role"])

    def test_a_measure_with_no_target(self):
        recs = whole_chain()
        recs[3]["measure"] = [s.mop()]
        doc = self.one(recs)
        self.assertEqual(gap_ids(doc), ["GAP-target"])
        self.assertEqual((doc["gaps"][0]["text"], doc["gaps"][0]["items"]), ("Records whose measure has no target", ["T-01"]))
        self.assertIsNone(item(doc, "T-01")["measure"]["target"])
        self.assertFalse([r for r in item(doc, "T-01")["shown"] if r["label"] == "Success"])

    def test_a_target_a_model_suggested_is_no_target(self):
        recs = whole_chain()
        recs[3]["measure"] = [{**s.mop(target="3"), "target_by": "model:drafter"}]
        self.assertEqual(gap_ids(self.one(recs)), ["GAP-target"])

    def test_a_task_or_effect_that_says_nothing_about_what_it_concerns(self):
        recs = whole_chain()
        del recs[2]["concerns"], recs[3]["concerns"]
        doc = self.one(recs)
        self.assertEqual(gap_ids(doc), ["GAP-concerns"])           # the same words about two records: one gap that lists both
        self.assertEqual(doc["gaps"][0]["items"], ["E-01", "T-01"])
        self.assertIn("say nothing about what they concern: a later plan cannot match them to a library item", doc["gaps"][0]["text"])

    def test_an_objective_no_task_serves(self):
        recs = [*whole_chain(), rec("O-02", "objective", "A second result.", ["S-01"])]
        doc = self.one(recs)
        self.assertEqual((gap_ids(doc), doc["gaps"][0]["items"]), (["GAP-serve"], ["O-02"]))

    def test_a_record_with_nothing_above_it(self):
        recs = whole_chain()
        recs[3]["up"] = []
        doc = self.one(recs)
        self.assertEqual(gap_ids(doc), ["GAP-parent-effect", "GAP-serve"])           # and no task serves the objective now
        self.assertEqual((doc["gaps"][0]["text"], doc["gaps"][0]["items"]), ("Records with no effect above them: nothing says what they serve", ["T-01"]))
        self.assertEqual(doc["gaps"][0]["closes"], "link each to an effect")

    def test_a_gap_a_person_could_close_is_under_needs_a_person_and_a_hub_gap_is_not(self):
        recs = whole_chain()
        recs[3]["measure"] = []
        doc = self.one(recs)
        self.assertEqual([(r["id"], r["items"]) for r in doc["for_a_person"]], [("GAP-mop", ["T-01"])])
        nothing = data()
        self.assertEqual((gap_ids(nothing), nothing["gaps"][0]["for"], nothing["for_a_person"]), (["GAP-input"], "hub", []))

    def test_a_missing_level_is_never_filled(self):
        doc = self.one([whole_chain()[0], whole_chain()[3]])
        self.assertEqual({i["id"] for i in doc["items"] if i["kind"] != "word"}, {"S-01", "T-01"})
        self.assertIn("GAP-level-effect", gap_ids(doc))
        self.assertNotIn("group", item(doc, "T-01"))


class Suggestions(Case):
    def test_a_record_a_model_wrote_is_proposed_until_a_person_confirms_it(self):
        recs = whole_chain()
        recs[3]["suggested"] = True
        recs[3]["status"] = "proposed"
        doc = data(flat(self, recs))
        self.assertEqual(item(doc, "T-01")["state"], "proposed")
        self.assertEqual([(p["id"], p["item"], p["change"]) for p in doc["proposed"]], [("T-01", None, "added")])
        self.assertEqual([(r["kind"], r["id"]) for r in doc["for_a_person"]], [("gap", "GAP-level-task"), ("proposal", "T-01")])
        self.assertIn("Only proposed ones exist.", doc["gaps"][0]["text"])
        self.assertEqual(doc["changes"], [])
        self.assertEqual(s.lint(s.document(self, [flat(self, recs)])[0], flat(self, recs))[:2], ([], []))
        self.assertIn("proposed", s.inproc(flat(self, recs), "--made-at", s.T1)[1])
        self.assertIn("| T-01 |", s.inproc(flat(self, recs))[1])

    def test_a_strategy_folder_that_fails_its_checks_is_not_used(self):
        folder = complete(self)
        (folder / "chain" / "tasks.toml").write_text("not = [toml", encoding="utf-8")
        code, out, err = s.inproc(folder, "--made-at", s.T1, "--json")
        doc = json.loads(out)
        self.assertEqual(code, 3)
        self.assertEqual([(r["name"], r["fault"]) for r in doc["unused"]], [("strategy", True)])
        self.assertEqual(gap_ids(doc), ["GAP-input"])


if __name__ == "__main__":
    unittest.main()
