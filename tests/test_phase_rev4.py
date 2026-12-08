"""Revision 4 of part 17 in this module (docs/notes.md, "Following revision 4"): `member` on a record's `rests_on` row, `concerns` as one token each,
at most four `shown` columns, and a run of an earlier wording says so beside the task."""

import json
import re

import phase_support as s
import support
from phase_support import Case, complete, flat, gap_ids, item, rec, whole_chain, write
from strat2task import phase_input
from strat2task.spine import phasedoc, registry
from test_phase_beside import run_of


def members(case, folder):
    loaded = phase_input.read_all([folder], registry.default())
    return {c.name: c.sha256 for f in loaded.items for c in f.children}


class Member(Case):
    def test_a_row_made_from_a_folders_record_names_that_record_and_only_that_one_changes(self):
        folder = flat(self, whole_chain())
        _, first = s.document(self, [folder])
        held = members(self, folder)
        for rid in ("S-01", "O-01", "E-01", "T-01"):
            row, = item(first, rid)["rests_on"]
            self.assertEqual((row["input"], row["member"]), (first["built_from"][0]["sha256"], held[f"{rid}.json"]))
        again = flat(self, [dict(r, statement="Check every room.") if r["id"] == "T-01" else r for r in whole_chain()], name="records2")
        _, second = s.document(self, [again])
        before = {i["id"]: i["rests_on"][0]["member"] for i in first["items"] if i["kind"] != "word"}
        after = {i["id"]: i["rests_on"][0]["member"] for i in second["items"] if i["kind"] != "word"}
        self.assertEqual({k for k in before if before[k] != after[k]}, {"T-01"})

    def test_the_member_is_not_in_the_items_hash_and_both_checkers_pass(self):
        folder = flat(self, whole_chain())
        path, doc = s.document(self, [folder])
        for i in doc["items"]:
            self.assertEqual(i["sha256"], phasedoc.item_sha256(i))
        self.assertEqual(s.lint(path, folder)[:2], ([], []))
        self.assertEqual(s.lint(path)[:2], ([], []))

    def test_a_record_handed_in_alone_has_no_member(self):
        folder = flat(self, whole_chain())
        path, doc = s.document(self, [folder / "T-01.json"])
        self.assertTrue(all("member" not in r for i in doc["items"] for r in i["rests_on"]))


class Tokens(Case):
    def concerns(self, entries):
        recs = whole_chain()
        recs[3] = dict(recs[3], concerns=entries)
        path, doc = s.document(self, [flat(self, recs)])
        return path, doc

    def test_a_reference_and_a_hyphenated_word_are_kept_and_a_word_with_spaces_is_hyphenated(self):
        path, doc = self.concerns(["scheduled tasks", "hunt:T1053.005", "credential-store", "assess:state:M1013"])
        self.assertEqual(item(doc, "T-01")["concerns"], ["assess:state:M1013", "credential-store", "hunt:T1053.005", "scheduled-tasks"])
        self.assertNotIn("ASM-concerns-dropped", {a["id"] for a in doc["assumptions"]})
        self.assertEqual(s.lint(path)[:2], ([], []))

    def test_an_entry_that_is_not_a_token_is_dropped_with_a_stated_assumption(self):
        path, doc = self.concerns(["hunt:T1053.005", "a.b", "x_y", "attack-hunt-tool:T1"])
        self.assertEqual(item(doc, "T-01")["concerns"], ["hunt:T1053.005"])
        said, = [a for a in doc["assumptions"] if a["id"] == "ASM-concerns-dropped"]
        self.assertIn("3 `concerns` entries are neither", said["text"])
        self.assertEqual(s.lint(path)[:2], ([], []))

    def test_every_concern_of_every_example_is_one_token(self):
        for part, name in (("cycle1", "S2T_20261210T090000Z.md"), ("cycle2", "S2T_20261217T090000Z.md")):
            doc = phasedoc.parse(s.REPO / "examples" / part / name)[0]
            for i in doc["items"]:
                for entry in i.get("concerns", []):
                    self.assertTrue(phasedoc.CONCERN_REF.fullmatch(entry) or phasedoc.CONCERN_WORD.fullmatch(entry), entry)


class Columns(Case):
    def test_no_item_shows_more_than_four_labels_and_the_example_chain_reads_in_two_screens(self):
        for part, name in (("cycle1", "S2T_20261210T090000Z.md"), ("cycle2", "S2T_20261217T090000Z.md")):
            path = s.REPO / "examples" / part / name
            doc = phasedoc.parse(path)[0]
            self.assertLessEqual(len({r["label"] for i in doc["items"] for r in i.get("shown", [])}), 4)
            self.assertLessEqual(phasedoc.screens(path.read_text(encoding="utf-8")), 2)

    def test_the_labels_this_module_writes_are_three(self):
        recs = whole_chain()
        recs[3] = dict(recs[3], measure=[support_mop("m1", "1"), support_mop("m3", "2")])
        _, doc = s.document(self, [flat(self, recs)])
        self.assertEqual({r["label"] for i in doc["items"] for r in i.get("shown", [])}, {"Role", "Success", "More measures"})


def support_mop(ident, target):
    return {"id": ident, "kind": "mop", "indicator": "things done " + ident, "target": target}


class Wording(Case):
    def test_a_run_of_an_earlier_wording_keeps_its_row_and_says_so(self):
        folder = complete(self, "all")
        path, first = s.document(self, [folder])
        now = support.built(folder, "T-01")[1].sha256("T-01")
        extra = self.tmp()
        same = write(extra, "same.json", run_of(task_sha256=now))
        old = write(extra, "old.json", run_of(task_sha256="2" * 64))
        for outcome, said in ((same, False), (old, True)):
            _, doc = s.document(self, [path, folder, outcome], made_at=s.T2)
            row, = item(doc, "T-01")["beside"]
            self.assertEqual("written against an earlier wording" in row["text"], said)
            self.assertEqual(row["label"], "Outcome")
            self.assertEqual(doc["unused"], [])
