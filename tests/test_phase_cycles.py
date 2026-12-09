"""Cycles (17.5) and the command's own rules (17.2, 17.6): replay, order, no overwrite, exit codes, and `changes` as exactly the
difference."""

import json

import phase_support as s
from phase_support import Case, complete, data, gap_ids, item, proposal, write
from strat2task.spine import phasedoc


class Cycles(Case):
    def setUp(self):
        self.folder = complete(self)
        self.path, self.first = s.document(self, [self.folder])

    def second(self, *args, made_at=s.T2):
        return s.document(self, [self.path, *args], made_at=made_at)

    def test_handed_its_own_document_and_nothing_new_it_changes_nothing_and_says_so(self):
        path, doc = self.second()
        self.assertEqual(doc["revised_from"], {"name": self.path.name, "sha256": self.first["sha256"]})
        self.assertEqual((doc["items"], doc["changes"], doc["proposed"]), (self.first["items"], [], self.first["proposed"]))
        self.assertEqual(gap_ids(doc), ["GAP-recheck"])                       # it could not re-check what it rests on
        self.assertIn("No item changed.", path.read_text(encoding="utf-8"))        # T-05 still waits, so something does not read as nothing
        self.assertEqual(s.lint(path, self.path)[:2], ([], []))

    def test_handed_the_folder_again_unchanged_it_changes_nothing_and_has_no_gap(self):
        path, doc = self.second(self.folder)
        self.assertEqual((doc["items"], doc["changes"], doc["gaps"]), (self.first["items"], [], []))
        self.assertEqual(s.lint_native(path, self.path, self.folder)[:2], ([], []))

    def test_a_changed_record_is_a_changes_row_whose_cause_is_the_record(self):
        extra = self.folder / "chain" / "tasks.toml"
        extra.write_text(extra.read_text(encoding="utf-8").replace("Hunt for scheduled-task persistence on workstations.",
                                                                  "Hunt for scheduled-task persistence on every workstation."), encoding="utf-8")
        from strat2task import confirm
        confirm.add(self.folder, ["T-01"], "a.rivera", "2026-12-12")        # a record a person has not confirmed again is not a change
        path, doc = self.second(self.folder)
        self.assertEqual([(c["item"], c["change"], c["cause"]["kind"], c["cause"]["id"]) for c in doc["changes"]],
                         [("T-01", "changed", "record", "T-01")])
        self.assertEqual(item(doc, "T-01")["text"], "Hunt for scheduled-task persistence on every workstation.")
        self.assertEqual(s.lint_native(path, self.path, self.folder)[:2], ([], []))

    def test_an_edit_no_person_has_confirmed_waits_and_is_no_change(self):
        extra = self.folder / "chain" / "tasks.toml"
        extra.write_text(extra.read_text(encoding="utf-8").replace("Hunt for scheduled-task persistence on workstations.",
                                                                  "Hunt for scheduled-task persistence on every workstation."), encoding="utf-8")
        path, doc = self.second(self.folder)
        self.assertEqual(doc["changes"], [])
        self.assertEqual(item(doc, "T-01"), item(self.first, "T-01"))
        self.assertEqual([(r["item"], r["change"], r["cause"]["kind"]) for r in doc["proposed"] if r["item"]], [("T-01", "changed", "record")])
        self.assertEqual(len(doc["for_a_person"]), 2)                       # T-05, and the edit of T-01
        self.assertEqual(s.lint_native(path, self.path, self.folder)[:2], ([], []))

    def test_confirming_a_record_makes_it_current_and_changes_is_exactly_the_difference(self):
        from strat2task import confirm
        confirm.add(self.folder, ["T-05"], "a.rivera", "2026-12-12")
        path, doc = self.second(self.folder)
        self.assertEqual((item(self.first, "T-05")["state"], item(doc, "T-05")["state"]), ("proposed", "current"))
        self.assertEqual([(c["item"], c["change"]) for c in doc["changes"]], [("T-05", "added")])
        self.assertEqual(doc["proposed"], [])
        self.assertEqual([{k: c[k] for k in ("item", "change")} for c in doc["changes"]], phasedoc.diff(self.first, doc))
        self.assertEqual(phasedoc.verify_changes(self.first, doc, doc["changes"]), [])
        self.assertEqual(s.lint_native(path, self.path, self.folder)[:2], ([], []))

    def test_a_new_record_is_added_and_the_others_keep_their_hash(self):
        extra = self.folder / "chain" / "tasks.toml"
        extra.write_text(extra.read_text(encoding="utf-8") + '''
[[task]]
id = "T-06"
creates = ["E-02"]
statement = "Check the weekly report of reads."
role = "PD-WRL-001"
kind = ["investigate"]
basis = "proposed"
author = "person:a.rivera"
concerns = ["credential store"]

[[task.measure]]
id = "reports-checked"
kind = "mop"
question = "Was the report checked?"
indicator = "reports checked per week"
target = "1"
target_by = "person:a.rivera"
''', encoding="utf-8")
        from strat2task import confirm
        confirm.add(self.folder, ["T-06"], "a.rivera", "2026-12-12")
        path, doc = self.second(self.folder)
        self.assertEqual([(c["item"], c["change"]) for c in doc["changes"]], [("T-06", "added")])
        self.assertEqual({i["id"]: i["sha256"] for i in doc["items"] if i["id"] != "T-06"}, {i["id"]: i["sha256"] for i in self.first["items"]})
        self.assertEqual(s.lint_native(path, self.path, self.folder)[:2], ([], []))

    def test_a_record_gone_from_a_folder_handed_in_again_is_kept_and_a_gap_says_so(self):
        flat = s.exported(self, self.folder)
        (flat / "T-05.json").unlink()
        path, doc = self.second(flat)
        self.assertEqual((item(doc, "T-05")["state"], doc["changes"]), ("proposed", []))
        self.assertIn("GAP-gone-strategy", gap_ids(doc))
        self.assertEqual(next(g for g in doc["gaps"] if g["id"] == "GAP-gone-strategy")["items"], ["T-05"])
        self.assertEqual(s.lint(path, self.path, flat)[:2], ([], []))

    def test_a_line_the_owners_file_no_longer_holds_retires_its_item(self):
        folder = self.tmp()
        text = write(folder, "guidance.txt", "Every service on a server is known to someone.\nLook at servers weekly.\n")
        proposal(folder, "1", "guidance.txt", "Every service on a server is known to someone.", "objective", "Every service is known.", "O-05")
        proposal(folder, "2", "guidance.txt", "Look at servers weekly.", "objective", "Servers are looked at weekly.", "O-06")
        args = [text, folder / "proposal-1.toml", folder / "proposal-2.toml"]
        first_path, first = s.document(self, args)
        shorter = write(self.tmp(), "guidance.txt", "Every service on a server is known to someone.\n")
        path, doc = s.document(self, [first_path, shorter, folder / "proposal-1.toml"], made_at=s.T2)
        self.assertEqual((item(doc, "O-05")["state"], item(doc, "O-06")["state"]), ("current", "retired"))
        self.assertEqual([(c["item"], c["change"], c["cause"]["kind"]) for c in doc["changes"]], [("O-06", "retired", "owner-line")])
        self.assertEqual(s.lint(path, first_path, shorter, folder / "proposal-1.toml")[:2], ([], []))

    def test_an_input_left_out_changes_nothing_and_the_gap_names_what_could_not_be_checked(self):
        folder = self.tmp()
        text = write(folder, "guidance.txt", "Every service on a server is known to someone.\n")
        proposal(folder, "1", "guidance.txt", "Every service on a server is known to someone.", "objective", "Every service is known.", "O-05")
        first_path, first = s.document(self, [text, folder / "proposal-1.toml"])
        path, doc = s.document(self, [first_path], made_at=s.T2)
        self.assertEqual((doc["items"], doc["changes"]), (first["items"], []))
        self.assertIn("GAP-recheck", gap_ids(doc))

    def test_older_documents_are_listed_as_earlier_and_the_newest_is_revised_from(self):
        second_path, second = self.second(self.folder)
        third_path, third = s.document(self, [self.path, second_path, self.folder], made_at=s.T3)
        self.assertEqual(third["revised_from"]["name"], second_path.name)
        self.assertEqual([(r["name"], r["role"], r["fault"]) for r in third["unused"] if r.get("role")], [(self.path.name, "earlier", False)])
        self.assertEqual(s.lint_native(third_path, self.path, second_path, self.folder)[:2], ([], []))

    def test_what_a_decision_or_a_taken_proposal_set_stays_set_in_the_next_cycle(self):
        decision = write(self.tmp(), "decision.toml", self.person_decision("dec-1", self.first, item_id="T-05"))
        second_path, second = s.document(self, [self.path, decision], made_at=s.T2)
        third_path, third = s.document(self, [second_path, self.folder], made_at=s.T3)
        self.assertEqual(item(third, "T-05")["state"], "retired")
        self.assertEqual(third["changes"], [])

    def test_a_hand_edited_text_exits_3_and_its_data_is_used_a_hand_edited_data_is_unusable(self):
        edited = write(self.tmp(), self.path.name, self.path.read_text(encoding="utf-8").replace("## 3. What to do", "## 3. What to do (edited)", 1))
        code, out, _ = s.inproc(edited, "--made-at", s.T2, "--json")
        self.assertEqual(code, 3)
        self.assertEqual(json.loads(out)["revised_from"]["sha256"], self.first["sha256"])
        flipped = write(self.tmp(), self.path.name, self.path.read_text(encoding="utf-8").replace('"library":"s2t"', '"library":"s2x"', 1))
        code, out, _ = s.inproc(flipped, "--made-at", s.T2, "--json")
        self.assertEqual(code, 3)
        self.assertIsNone(json.loads(out)["revised_from"])


class Command(Case):
    def setUp(self):
        self.folder = complete(self)

    def test_replay_the_same_inputs_case_and_time_give_the_same_bytes_in_any_place_and_order(self):
        a = s.cmd("phase", self.folder, "--case", "C-1", "--made-at", s.T1, env={"TZ": "Pacific/Kiritimati", "LC_ALL": "C"})
        b = s.cmd("phase", self.folder, "--case", "C-1", "--made-at", s.T1, env={"TZ": "UTC"})
        self.assertEqual(a, b)
        self.assertEqual(a[0], 0)

    def test_the_order_of_the_inputs_changes_nothing(self):
        other = self.tmp()
        text = write(other, "guidance.txt", "One line.\nAnother line.\n")
        extra = write(other, "junk.bin", b"\xff\xfe\x00")
        three = [self.folder, text, extra]
        base = s.inproc(*three, "--made-at", s.T1, "--json")
        for order in ([2, 1, 0], [1, 2, 0], [1, 0, 2]):
            self.assertEqual(base, s.inproc(*[three[i] for i in order], "--made-at", s.T1, "--json"))
        self.assertEqual(base[0], 3)

    def test_out_needs_made_at_writes_a_named_file_never_overwrites_and_prints_the_name(self):
        out = self.tmp()
        self.assertEqual(s.inproc(self.folder, "--out", out)[0], 2)
        self.assertEqual(list(out.iterdir()), [])
        self.assertEqual(s.inproc(self.folder, "--made-at", s.T1, "--out", out)[:2], (0, "S2T_20261210T090000Z.md\n"))
        before = (out / "S2T_20261210T090000Z.md").read_bytes()
        self.assertEqual(s.inproc(self.folder, "--made-at", s.T1, "--out", out)[0], 1)
        self.assertEqual((out / "S2T_20261210T090000Z.md").read_bytes(), before)
        self.assertEqual(s.inproc(self.folder, "--made-at", s.T1, "--out", out / "nowhere")[0], 2)
        self.assertEqual([p.name for p in out.iterdir()], ["S2T_20261210T090000Z.md"])

    def test_json_with_out_prints_only_the_block_and_writes_the_file(self):
        out = self.tmp()
        code, text, _ = s.inproc(self.folder, "--made-at", s.T1, "--out", out, "--json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(text), phasedoc.parse(out / "S2T_20261210T090000Z.md")[0])

    def test_bad_arguments_are_exit_2_with_nothing_of_the_machine_said(self):
        for argv in ([self.folder / "no-such-input"], [self.folder, "--made-at", "yesterday"], [self.folder, "--made-at", "2026-13-40T00:00:00Z"],
                     [self.folder, "--context", self.folder / "nowhere"], [self.folder, "--case"], [self.folder, "--nothing"],
                     [self.folder, "--catalogue", self.folder / "roles.toml"]):
            with self.subTest(argv=[str(a) for a in argv]):
                code, out, err = s.inproc(*argv)
                self.assertEqual((code, out), (2, ""))
                self.assertNotIn(str(self.folder), err)

    def test_options_may_come_before_between_and_after_the_inputs_and_after_data(self):
        text = write(self.tmp(), "g.txt", "A line.\n")
        a = s.inproc(self.folder, text, "--made-at", s.T1, "--case", "C-1", "--json")
        self.assertEqual(a, s.inproc("--made-at", s.T1, self.folder, "--case", "C-1", text, "--json"))
        from strat2task import cli
        import contextlib
        import io
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.main(["--data", str(self.folder), "phase", str(self.folder), str(text), "--made-at", s.T1, "--case", "C-1", "--json"])
        self.assertEqual(out.getvalue(), a[1])

    def test_a_catalogue_flag_hands_a_snapshot_in(self):
        flat = s.exported(self, self.folder)
        snapshot = flat / "hunt.json"
        loose = write(self.tmp(), "hunt-snapshot.json", snapshot.read_text(encoding="utf-8"))
        doc = data(loose, "--catalogue", loose)                 # the same file twice is one input
        self.assertEqual([r["kind"] for r in doc["built_from"]], ["catalogue"])
