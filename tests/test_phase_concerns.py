"""`concerns` (docs/phase-spec.md): an optional list on an effect and a task, each entry <library>:<id> or a plain word, kept as written,
checked against a snapshot where one is handed in and noted, never refused, where it cannot be."""

import json
import unittest

import phase_support as s
import support
from phase_support import Case, data, flat, gap_ids, item, rec, whole_chain, write
from strat2task import catalogue, checks
from strat2task.chain import Chain
from strat2task.model import sha256


def snapshot(library, items, **more):
    doc = {"schema": "library-catalogue/1", "library": library, "version": "0.0.0-invented", "vocab": {},
           "items": [{"id": i, "kind": "thing", "title": f"The thing {i}", "sections": ["summary"], "status": None, "sha256": sha256(i)} for i in items],
           **more}
    doc["content_sha256"] = sha256({k: v for k, v in doc.items() if k not in ("content_sha256", "taken")})
    return doc


class Record(Case):
    def problems(self, **changes):
        data_ = support.example()
        for kind, which in (("effect", 0), ("task", 0)):
            data_["chain"][kind][which] = {**data_["chain"][kind][which], **changes.get(kind, {})}
        chain = Chain(support.folder_in(self, chain=data_["chain"]))
        return [p for p in chain.problems if "concerns" in p]

    def test_entries_of_the_shapes_the_family_really_has_are_kept(self):
        good = ["hunt:T1053.005", "clear:T1053.005", "harden:M1018", "assess:state:M1013", "assess:detect:T1003.001", "attackhunt:T1003.001",
                "detect:det.lsass-reads@3", "loadout:loop.weekly@1", "learn:LRN-0001", "goals:OBJ-0001", "eval:ROW-s2t-T-01", "path:pivot",
                "case:objective", "scheduled tasks", "credential store", "x"]
        self.assertEqual(self.problems(effect={"concerns": good}, task={"concerns": good}), [])

    def test_an_entry_that_is_neither_is_a_problem_and_a_list_may_not_repeat_itself(self):
        for bad in ("foo:bar", "hunt:", "hunt:a b", "bad/word", ":x", "a" * 70, "hunt:T1053.005 "):
            with self.subTest(bad):
                self.assertTrue(self.problems(task={"concerns": [bad]}), bad)
        self.assertTrue(self.problems(task={"concerns": ["a", "a"]}))
        self.assertTrue(self.problems(effect={"concerns": "hunt:T1053.005"}))

    def test_only_an_effect_and_a_task_have_concerns(self):
        data_ = support.example()
        data_["chain"]["objective"][0]["concerns"] = ["x"]
        self.assertTrue([p for p in Chain(support.folder_in(self, chain=data_["chain"])).problems if "concerns" in p])

    def test_concerns_are_part_of_what_a_record_says_so_a_confirmation_goes_stale_when_they_change(self):
        a, b = support.example(), support.example()
        b["chain"]["task"][0]["concerns"] = ["hunt:T1053.005"]
        ca, cb = Chain(support.folder_in(self, chain=a["chain"])), Chain(support.folder_in(self, chain=b["chain"]))
        self.assertNotEqual(ca.sha256("T-01"), cb.sha256("T-01"))
        self.assertEqual(ca.sha256("T-02"), cb.sha256("T-02"))

    def test_the_chain_schema_stays_one_and_a_folder_without_concerns_is_as_it_was(self):
        self.assertEqual(Chain(support.folder_in(self)).problems, [])
        from strat2task.model import SCHEMAS
        self.assertEqual(SCHEMAS["chain"], "s2t-chain/1")


class Snapshots(Case):
    def test_a_snapshot_may_be_of_any_library_of_the_family_or_its_alias_and_an_id_may_hold_an_at_sign(self):
        for library in ("hunt", "clear", "harden", "assess", "learn", "asq", "goals", "loadout", "detect", "publish", "plans", "dissect", "eval",
                        "path", "case", "attackhunt", "pivot", "workbench", "research-workbench"):
            with self.subTest(library):
                self.assertEqual(catalogue.problems(snapshot(library, ["det.some-slug@3", "T1053.005", "state:M1013", "ROW-notes-NOTE-001"])), [])
        self.assertTrue(catalogue.problems(snapshot("nothing", ["a"])))
        self.assertTrue(catalogue.problems(snapshot("hunt", ["a b"])))
        self.assertTrue(catalogue.problems(snapshot("hunt", ["a@" + "b" * 120])))

    def test_the_old_libraries_are_taken_as_before(self):
        self.assertEqual(catalogue.problems(snapshot("hunt", ["T1053.005"])), [])
        self.assertEqual(catalogue.problems({**snapshot("hunt", ["T1"]), "content_sha256": "0" * 64}), ["content_sha256: not allowed (it is not the hash of this snapshot)"])


class Checked(Case):
    def chain(self, concerns):
        recs = whole_chain()
        recs[2]["concerns"] = concerns
        recs[3]["concerns"] = concerns
        return flat(self, recs)

    def test_an_entry_a_snapshot_holds_is_checked_and_nothing_is_said(self):
        folder = self.chain(["hunt:T1053.005", "plain word"])
        snap = write(self.tmp(), "hunt.json", snapshot("hunt", ["T1053.005", "T1003.001"]))
        doc = data(folder, snap)
        self.assertEqual((doc["gaps"], doc["assumptions"], doc["unused"]), ([], [], []))

    def test_an_entry_a_snapshot_does_not_hold_is_a_gap_for_a_person(self):
        folder = self.chain(["hunt:T9999"])
        snap = write(self.tmp(), "hunt.json", snapshot("hunt", ["T1053.005"]))
        doc = data(folder, snap)
        self.assertEqual(gap_ids(doc), ["GAP-concern-hunt-T9999"])             # the same words about two records: one gap that lists both
        self.assertEqual(doc["gaps"][0]["items"], ["E-01", "T-01"])
        self.assertEqual(doc["gaps"][0]["text"], "Records that concern hunt:T9999, which the hunt catalogue handed in does not hold")
        self.assertEqual(doc["gaps"][0]["for"], "person")
        self.assertEqual(item(doc, "E-01")["concerns"], ["hunt:T9999"])       # kept as written

    def test_an_entry_that_cannot_be_checked_is_kept_and_noted_never_refused(self):
        doc = data(self.chain(["hunt:T1053.005", "assess:state:M1013", "hunt:T1003.001"]))
        self.assertEqual(doc["gaps"], [])
        self.assertEqual({a["id"]: a["text"] for a in doc["assumptions"]},
                         {"ASM-concerns-assess": "1 entry that names assess was kept as written: no assess catalogue was handed in.",
                          "ASM-concerns-hunt": "2 entries that name hunt were kept as written: no hunt catalogue was handed in."})
        self.assertEqual(item(doc, "T-01")["concerns"], ["assess:state:M1013", "hunt:T1003.001", "hunt:T1053.005"])      # sorted: it is in the hash

    def test_a_snapshot_of_an_alias_checks_the_entries_of_the_library(self):
        folder = self.chain(["hunt:T1053.005"])
        snap = write(self.tmp(), "snap.json", snapshot("attackhunt", ["T1053.005"]))
        self.assertEqual(data(folder, snap)["assumptions"], [])
        self.assertEqual(data(self.chain(["attackhunt:T1053.005"]), snap)["assumptions"], [])

    def test_an_entry_of_a_shape_a_catalogue_really_has_is_checked(self):
        folder = self.chain(["detect:det.lsass-reads@3", "loadout:loop.weekly@1"])
        snaps = [write(self.tmp(), "a.json", snapshot("detect", ["det.lsass-reads@3"])),
                 write(self.tmp(), "b.json", snapshot("loadout", ["loop.other@1"]))]
        doc = data(folder, *snaps)
        self.assertEqual(gap_ids(doc), ["GAP-concern-loadout-loop.weekly@1"])
        self.assertEqual(doc["gaps"][0]["items"], ["E-01", "T-01"])

    def test_a_snapshot_that_fails_the_check_is_not_used_and_is_a_fault(self):
        snap = write(self.tmp(), "hunt.json", {**snapshot("hunt", ["T1"]), "content_sha256": "0" * 64})
        code, out, _ = s.inproc(self.chain(["hunt:T1"]), snap, "--made-at", s.T1, "--json")
        doc = json.loads(out)
        self.assertEqual(code, 3)
        self.assertEqual([(r["name"], r["fault"]) for r in doc["unused"]], [("hunt.json", True)])
        self.assertEqual([a["id"] for a in doc["assumptions"]], ["ASM-concerns-hunt"])

    def test_the_documents_with_these_checks_pass_the_independent_checker(self):
        folder = self.chain(["hunt:T9999", "hunt:T1053.005", "assess:state:M1013"])
        snap = write(self.tmp(), "hunt.json", snapshot("hunt", ["T1053.005"]))
        path, _ = s.document(self, [folder, snap])
        self.assertEqual(s.lint(path, folder, snap)[:2], ([], []))


if __name__ == "__main__":
    unittest.main()
