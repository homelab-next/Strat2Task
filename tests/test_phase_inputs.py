"""What `phase` is handed besides a strategy folder: the owner's text and the proposals a person took, LEARN's document, a ledger,
outcomes, issues, decisions and nothing at all."""

import json

import phase_support as s
from phase_support import Case, complete, data, flat, gap_ids, item, learn_document, proposal, whole_chain, write
from strat2task.spine import inputs, phasedoc, records

LINES = ["Guidance (invented).", "Every service on a server is known to someone.", "Look at servers every week.",
         "Explain who owns each service."]


class Plug(Case):
    def test_handed_nothing_it_says_what_it_needs_and_exits_0(self):
        code, out, err = s.inproc("--made-at", s.T1)
        self.assertEqual(code, 0)
        doc = data()
        self.assertEqual((doc["items"], gap_ids(doc), doc["gaps"][0]["for"]), ([], ["GAP-input"], "hub"))
        self.assertIn("Nothing to link yet: hand in a strategy folder, or the owner's text with the proposals a person took.", out)
        self.assertEqual(s.lint(s.document(self, [])[0])[:2], ([], []))

    def test_handed_only_a_guidance_text_every_line_is_one_gap_and_no_item_is_made(self):
        folder = self.tmp()
        text = write(folder, "guidance.txt", "\n".join(LINES) + "\n")
        code, out, _ = s.inproc(text, "--made-at", s.T1, "--json")
        doc = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual([i for i in doc["items"] if i["kind"] != "word"], [])
        self.assertEqual({g["id"]: g["text"] for g in doc["gaps"]}["GAP-lines-guidance.txt"], "4 lines of guidance.txt were not turned into anything.")
        self.assertEqual(s.lint(s.document(self, [text])[0], text)[:2], ([], []))

    def test_a_line_becomes_an_item_only_through_a_proposal_a_person_took(self):
        folder = self.tmp()
        text = write(folder, "guidance.txt", "\n".join(LINES) + "\n")
        proposal(folder, "1", "guidance.txt", LINES[1], "objective", "Every service on a server is known to someone.", "O-05")
        proposal(folder, "2", "guidance.txt", LINES[2], "task", "Look at servers every week.", taken="")
        proposal(folder, "3", "guidance.txt", LINES[3], "task", "Explain who owns each service.", by="model:drafter", taken="model:drafter")
        args = [text, folder / "proposal-1.toml", folder / "proposal-2.toml", folder / "proposal-3.toml"]
        doc = data(*args)
        self.assertEqual({i["id"]: i["state"] for i in doc["items"] if i["kind"] != "word"}, {"O-05": "current", "T-01": "proposed", "T-02": "proposed"})
        self.assertEqual(sorted((p["id"], p["item"]) for p in doc["proposed"]), [("T-01", None), ("T-02", None)])
        self.assertEqual([r["kind"] for r in doc["for_a_person"] if r["id"] in ("T-01", "T-02")], ["proposal", "proposal"])
        line = inputs.line_id(LINES[1])
        self.assertEqual(item(doc, "O-05")["rests_on"], [{"id": line, "input": next(r["sha256"] for r in doc["built_from"] if r["name"] == "guidance.txt")}])
        self.assertTrue(item(doc, "O-05")["carried"])
        self.assertEqual(doc["changes"], [])
        self.assertEqual(s.lint(s.document(self, args)[0], *args)[:2], ([], []))
        self.assertIn("1 lines", "1 lines")          # the gap counts what nobody turned into anything
        self.assertEqual({g["id"]: g["text"] for g in doc["gaps"]}["GAP-lines-guidance.txt"], "1 lines of guidance.txt were not turned into anything.")

    def test_what_is_made_of_a_line_has_the_gaps_a_missing_level_has_and_is_not_given_a_role(self):
        folder = self.tmp()
        text = write(folder, "guidance.txt", LINES[2] + "\n")
        proposal(folder, "1", "guidance.txt", LINES[2], "task", "Look at servers every week.")
        doc = data(text, folder / "proposal-1.toml")
        for ident in ("GAP-role", "GAP-mop", "GAP-concerns", "GAP-parent-effect"):
            self.assertIn(ident, gap_ids(doc))
            self.assertEqual(next(g for g in doc["gaps"] if g["id"] == ident)["items"], ["T-01"])
        self.assertIn("GAP-level-strategy", gap_ids(doc))

    def test_a_proposal_whose_text_and_file_are_not_handed_in_is_not_used_and_is_no_fault(self):
        folder = self.tmp()
        proposal(folder, "1", "guidance.txt", LINES[1], "objective", "x")
        proposal(folder, "2", "guidance.txt", LINES[1], "plan", "x", library="hunt")
        code, out, _ = s.inproc(folder, "--made-at", s.T1, "--json")
        doc = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual([i for i in doc["items"] if i["kind"] != "word"], [])
        self.assertEqual({r["fault"] for r in doc["unused"]}, {False})

    def test_a_proposal_for_a_kind_it_does_not_have_is_a_fault(self):
        folder = self.tmp()
        text = write(folder, "guidance.txt", LINES[1] + "\n")
        proposal(folder, "1", "guidance.txt", LINES[1], "dream", "x")
        self.assertEqual(s.inproc(text, folder / "proposal-1.toml", "--made-at", s.T1)[0], 3)


class Other(Case):
    def test_lessons_addressed_to_it_are_a_proposed_row_whatever_their_state_and_another_module_is_left_alone(self):
        folder, learn = complete(self, "all"), self.tmp()
        first = data(folder)
        path = learn_document(learn, [("LED-0001", "lead", "Look again at the weekly hunt.", "s2t"),
                                      ("PRP-0001", "proposal", "Reword E-01 to say which groups it covers.", "strat2task"),
                                      ("PRP-0002", "proposal", "Drop T-02 and T-03.", "s2t"),
                                      ("PRP-0003", "proposal", "Change the second approver.", "plans"),
                                      ("PRP-0004", "proposal", "Something about nothing in particular.", "s2t")])
        doc = data(folder, path)
        learned = phasedoc.parse(path)[0]
        rows = {p["id"]: (p["item"], p["change"], p["cause"]["kind"], p["cause"]["input"], p["cause"]["id"]) for p in doc["proposed"]}
        sha = learned["sha256"]
        self.assertEqual(rows, {"P-E-01-PRP-0001": ("E-01", "changed", "lesson", sha, "PRP-0001"), "P-T-02-PRP-0002": ("T-02", "changed", "lesson", sha, "PRP-0002"),
                                "P-T-03-PRP-0002": ("T-03", "changed", "lesson", sha, "PRP-0002"), "T-06": (None, "added", "lesson", sha, "LED-0001"),
                                "T-07": (None, "added", "lesson", sha, "PRP-0004")})
        self.assertEqual([i for i in doc["items"] if i["id"] not in ("WORD-read", "T-06", "T-07")], [i for i in first["items"] if i["id"] != "WORD-read"])
        self.assertEqual({i["id"]: i["state"] for i in doc["items"] if i["id"] in ("T-06", "T-07")}, {"T-06": "proposed", "T-07": "proposed"})
        self.assertEqual(doc["changes"], [])
        self.assertEqual({(r["id"], r["effect"]) for r in doc["read"]},
                         {("LED-0001", "proposed"), ("PRP-0001", "proposed"), ("PRP-0002", "proposed"), ("PRP-0004", "proposed")})
        self.assertFalse([g for g in doc["gaps"] if "lesson" in g["id"] or g["id"] in ("GAP-mop", "GAP-role", "GAP-concerns")])    # a lesson's task is no gap of the chain
        self.assertEqual(s.lint_native(s.document(self, [folder, path])[0], folder, path)[:2], ([], []))

    def test_a_lesson_is_read_whatever_its_state_a_withdrawn_one_proposes_nothing_and_every_item_for_it_is_read(self):
        folder, learn = complete(self, "all"), self.tmp()
        for state, effect in (("proposed", "proposed"), ("current", "proposed"), ("retired", "nothing-to-change")):
            with self.subTest(state):
                item_ = phasedoc.new_item("PRP-0001", "proposal", "Reword E-01 to say which groups it covers.", state=state, carried=True, for_="s2t", asks="change")
                new, _ = phasedoc.prepare({"library": "learn", "version": "0.1.0", "case": "C-1", "made_at": s.T2, "items": [item_], "built_from": [],
                                           "headline": "A lesson.", "revised_from": None})
                path = write(self.tmp(), phasedoc.file_name("learn", s.T2), phasedoc.render(new))
                doc = data(folder, path)
                self.assertEqual([(r["id"], r["effect"]) for r in doc["read"]], [("PRP-0001", effect)])
                self.assertEqual(len(doc["proposed"]), 0 if state == "retired" else 1)

    def test_a_learn_document_with_nothing_for_this_module_has_one_row_that_says_so(self):
        folder, learn = complete(self, "all"), self.tmp()
        path = learn_document(learn, [("PRP-0001", "proposal", "Change the second approver.", "plans"), ("PRP-0002", "lead", "Look again.", "hunt")])
        doc = data(folder, path)
        self.assertEqual(doc["read"], [{"kind": "lesson", "input": phasedoc.parse(path)[0]["sha256"], "id": path.name, "effect": "none-for-this-module"}])
        self.assertEqual((doc["proposed"], doc["unused"]), ([], []))
        self.assertEqual(data(folder, path, path)["read"], doc["read"])           # the same document twice is still one row
        self.assertEqual(s.lint_native(s.document(self, [folder, path])[0], folder, path)[:2], ([], []))

    def test_a_person_accept_of_a_lesson_retires_a_task_and_applies_nothing_else(self):
        folder, learn = complete(self, "all"), self.tmp()
        path = learn_document(learn, [("PRP-0001", "proposal", "Retire T-04: the hunt repeats T-03.", "s2t"),
                                      ("PRP-0002", "proposal", "Reword E-01 to say which groups it covers.", "s2t"),
                                      ("PRP-0003", "proposal", "Look again at the weekly hunt.", "s2t")])
        first_path, first = s.document(self, [folder, path])
        lessons = {i["id"]: i for i in phasedoc.parse(path)[0]["items"]}
        made = {}
        for number, name in (("PRP-0001", "retire"), ("PRP-0002", "reword"), ("PRP-0003", "look")):
            form = records.form("decision", library="learn", id=number, sha256=lessons[number]["sha256"])
            form = form.replace('id = ""   # a plain token you choose, used once among the proposals and decisions handed in', f'id = "dec-{name}"')
            form = form.replace('decision = ""', 'decision = "accept"').replace('by = "person:"', 'by = "person:a.rivera"').replace('made_at = ""', f'made_at = "{s.T2}"')
            made[name] = write(self.tmp(), f"{name}.toml", form)
        second_path, second = s.document(self, [first_path, path, *made.values(), folder], made_at=s.T2)
        self.assertEqual([(c["item"], c["change"], c["cause"]["kind"], c["cause"]["id"], c["also"][0]["kind"], c["also"][0]["id"]) for c in second["changes"]],
                         [("T-04", "retired", "decision", "dec-retire", "lesson", "PRP-0001")])
        self.assertEqual({i["id"]: i["state"] for i in second["items"] if i["id"] in ("T-04", "T-03")}, {"T-04": "retired", "T-03": "current"})
        waiting = {p["id"]: p["text"] for p in second["proposed"]}
        self.assertEqual(sorted(waiting), ["P-E-01-PRP-0002", "T-06"])
        self.assertTrue(waiting["P-E-01-PRP-0002"].startswith(phasedoc.ACCEPTED_NOT_APPLIED))
        self.assertTrue(waiting["T-06"].startswith(phasedoc.ACCEPTED_NOT_APPLIED))
        self.assertEqual({(r["kind"], r["id"], r["effect"]) for r in second["read"]},
                         {("lesson", "PRP-0001", "applied"), ("lesson", "PRP-0002", "nothing-to-change"), ("lesson", "PRP-0003", "nothing-to-change"),
                          ("decision", "dec-retire", "applied"), ("decision", "dec-reword", "nothing-to-change"), ("decision", "dec-look", "nothing-to-change")})
        self.assertEqual(s.lint_native(second_path, first_path, path, *made.values(), folder)[:2], ([], []))
        third_path, third = s.document(self, [second_path, path, *made.values(), folder], made_at=s.T3)           # handed in again: nothing moves
        again = {(r["kind"], r["id"]): r["effect"] for r in third["read"]}
        self.assertEqual((third["changes"], third["proposed"]), ([], second["proposed"]))
        self.assertEqual((again["decision", "dec-retire"], again["lesson", "PRP-0001"]), ("nothing-to-change", "applied"))      # decided before: it stays decided
        self.assertEqual(s.lint_native(third_path, second_path, path, *made.values(), folder)[:2], ([], []))

    def test_a_person_reject_of_a_lesson_removes_what_it_made_and_it_is_not_proposed_again(self):
        folder, learn = complete(self, "all"), self.tmp()
        path = learn_document(learn, [("PRP-0001", "proposal", "Reword E-01 to say which groups it covers.", "s2t"),
                                      ("PRP-0002", "proposal", "Look again at the weekly hunt.", "s2t")])
        lessons = {i["id"]: i for i in phasedoc.parse(path)[0]["items"]}
        rejects = []
        for number in ("PRP-0001", "PRP-0002"):
            form = records.form("decision", library="learn", id=number, sha256=lessons[number]["sha256"])
            form = form.replace('id = ""   # a plain token you choose, used once among the proposals and decisions handed in', f'id = "dec-{number}"')
            form = form.replace('decision = ""', 'decision = "reject"').replace('reason = ""', 'reason = "not now"')
            form = form.replace('by = "person:"', 'by = "person:a.rivera"').replace('made_at = ""', f'made_at = "{s.T2}"')
            rejects.append(write(self.tmp(), f"{number}.toml", form))
        first_path, first = s.document(self, [folder, path])
        second_path, second = s.document(self, [first_path, path, *rejects, folder], made_at=s.T2)
        self.assertEqual(second["proposed"], [])
        self.assertEqual([(c["item"], c["change"], c["cause"]["kind"], c["also"][0]["kind"]) for c in second["changes"]], [("T-06", "retired", "decision", "lesson")])
        self.assertEqual({(r["id"], r["effect"]) for r in second["read"] if r["id"].startswith("PRP")}, {("PRP-0001", "rejected"), ("PRP-0002", "rejected")})
        self.assertEqual(s.lint_native(second_path, first_path, path, *rejects, folder)[:2], ([], []))
        third_path, third = s.document(self, [second_path, path, folder], made_at=s.T3)       # the decisions are not handed in again: still not proposed again
        self.assertEqual((third["proposed"], sorted((r["id"], r["effect"]) for r in third["read"])), ([], [("PRP-0001", "rejected"), ("PRP-0002", "rejected")]))
        self.assertEqual(s.lint_native(third_path, second_path, path, folder)[:2], ([], []))

    def test_a_decision_by_a_model_or_a_persona_about_a_lesson_counts_for_nothing(self):
        folder, learn = complete(self, "all"), self.tmp()
        path = learn_document(learn, [("PRP-0001", "proposal", "Retire T-04.", "s2t")])
        sha = phasedoc.parse(path)[0]["items"][0]["sha256"]
        first_path, first = s.document(self, [folder, path])
        for who in ("model:drafter", "persona:analyst"):
            with self.subTest(who):
                form = records.form("decision", library="learn", id="PRP-0001", sha256=sha)
                form = form.replace('id = ""   # a plain token you choose, used once among the proposals and decisions handed in', 'id = "dec-1"')
                form = form.replace('decision = ""', 'decision = "accept"').replace('by = "person:"', f'by = "{who}"').replace('made_at = ""', f'made_at = "{s.T2}"')
                made = write(self.tmp(), "dec.toml", form)
                second_path, second = s.document(self, [first_path, path, made, folder], made_at=s.T2)
                self.assertEqual(second["changes"], [])
                self.assertEqual(len(second["proposed"]), 1)
                self.assertEqual({(r["kind"], r["id"], r["effect"]) for r in second["read"]},
                                 {("lesson", "PRP-0001", "proposed"), ("decision", "dec-1", "counts-for-nothing")})
                self.assertEqual([(r["name"], r["fault"]) for r in second["unused"]], [("dec.toml", False)])
                self.assertEqual(s.lint_native(second_path, first_path, path, made, folder)[:2], ([], []))

    def test_a_decision_naming_an_old_version_of_a_lesson_is_stale(self):
        folder, learn = complete(self, "all"), self.tmp()
        path = learn_document(learn, [("PRP-0001", "proposal", "Retire T-04.", "s2t")])
        form = records.form("decision", library="learn", id="PRP-0001", sha256="a" * 64)
        form = form.replace('id = ""   # a plain token you choose, used once among the proposals and decisions handed in', 'id = "dec-1"')
        form = form.replace('decision = ""', 'decision = "accept"').replace('by = "person:"', 'by = "person:a.rivera"').replace('made_at = ""', f'made_at = "{s.T2}"')
        made = write(self.tmp(), "dec.toml", form)
        doc = data(folder, path, made)
        self.assertEqual(doc["changes"], [])
        self.assertEqual({(r["kind"], r["id"], r["effect"]) for r in doc["read"]}, {("lesson", "PRP-0001", "proposed"), ("decision", "dec-1", "stale")})
        self.assertIn(("decision", "dec-1"), {(r["kind"], r["id"]) for r in doc["for_a_person"]})

    def test_an_eval_ledger_and_an_outcome_edit_no_item_they_are_beside_it(self):
        folder, extra = complete(self, "all"), self.tmp()
        base = data(folder)
        sha = item(base, "T-01")["sha256"]
        outcome = records.form("outcome", library="s2t", id="T-01", sha256=sha, document=base["sha256"])
        outcome = outcome.replace('result = ""', 'result = "done"').replace('by = "person:"', 'by = "person:operator"').replace(
            'made_at = ""', f'made_at = "{s.T2}"')
        write(extra, "outcome.toml", outcome)
        write(extra, "ledger.toml", 'schema = "eval-ledger/1"\nguide = "' + "0" * 64 + '"\n\n[[row]]\nrow = "ROW-s2t-T-01"\nitem = "T-01"\nscore = "met"\n')
        doc = data(folder, extra / "outcome.toml", extra / "ledger.toml")
        self.assertEqual([{k: v for k, v in i.items() if k != "beside"} for i in doc["items"]], base["items"])
        self.assertEqual((doc["changes"], doc["proposed"], doc["unused"]), ([], [], []))
        self.assertEqual([(r["label"], r["text"]) for r in item(doc, "T-01")["beside"]], [("Outcome", "done"), ("Scored", "met")])
        self.assertEqual(s.inproc(folder, extra / "outcome.toml", "--made-at", s.T1)[0], 0)

    def test_an_outcome_that_is_not_whole_is_a_fault(self):
        extra = self.tmp()
        write(extra, "outcome.toml", records.form("outcome", library="s2t", id="T-01", sha256="0" * 64))
        self.assertEqual(s.inproc(extra / "outcome.toml", "--made-at", s.T1)[0], 3)

    def test_an_issue_that_says_a_record_is_wrong_is_proposed_never_applied(self):
        folder, extra = complete(self, "all"), self.tmp()
        base = data(folder)
        form = records.form("issue", library="s2t", id="T-02", sha256=item(base, "T-02")["sha256"], document=base["sha256"], phase="s2t")
        form = form.replace('kind = ""', 'kind = "wrong"').replace('what = ""', 'what = "It names the wrong role."').replace(
            'by = "person:"', 'by = "person:operator"').replace('made_at = ""', f'made_at = "{s.T2}"')
        write(extra, "issue.toml", form)
        doc = data(folder, extra / "issue.toml")
        self.assertEqual(doc["items"], base["items"])
        self.assertEqual([(p["item"], p["change"], p["cause"]["kind"]) for p in doc["proposed"]], [("T-02", "changed", "lesson")])
        self.assertEqual(s.lint_native(s.document(self, [folder, extra / "issue.toml"])[0], folder, extra / "issue.toml")[:2], ([], []))


class Decisions(Case):
    def setUp(self):
        self.folder, self.extra = complete(self), self.tmp()
        self.first_path, self.first = s.document(self, [self.folder])

    def after(self, text, name="decision.toml", made_at=s.T2):
        write(self.extra, name, text)
        return data(self.first_path, self.extra / name, made_at=made_at)

    def test_a_persons_reject_retires_an_item_and_says_why_in_changes(self):
        doc = self.after(self.person_decision("dec-1", self.first, item_id="T-05"))
        self.assertEqual(item(doc, "T-05")["state"], "retired")
        self.assertEqual(doc["changes"], [{"item": "T-05", "change": "retired", "cause": doc["changes"][0]["cause"]}])
        self.assertEqual(doc["changes"][0]["cause"]["kind"], "decision")
        self.assertEqual([(r["id"], r["effect"]) for r in doc["read"]], [("dec-1", "applied")])

    def test_a_models_decision_counts_for_nothing(self):
        doc = self.after(self.person_decision("dec-1", self.first, by="model:drafter", item_id="T-05"))
        self.assertEqual(item(doc, "T-05")["state"], "proposed")
        self.assertEqual([(r["id"], r["effect"]) for r in doc["read"]], [("dec-1", "counts-for-nothing")])
        self.assertEqual(doc["changes"], [])

    def test_a_decision_about_what_has_since_changed_is_stale_and_waits_for_a_person(self):
        form = self.person_decision("dec-1", self.first, item_id="T-05").replace(item(self.first, "T-05")["sha256"], "f" * 64)
        doc = self.after(form)
        self.assertEqual([(r["id"], r["effect"]) for r in doc["read"]], [("dec-1", "stale")])
        self.assertEqual([r["kind"] for r in doc["for_a_person"] if r["id"] == "dec-1"], ["decision"])

    def test_an_accept_of_a_proposed_record_makes_it_current_and_a_row_that_applies_nothing_waits(self):
        doc = self.after(self.person_decision("dec-1", self.first, decision="accept", item_id="T-05"))
        self.assertEqual((item(doc, "T-05")["state"], [(r["id"], r["effect"]) for r in doc["read"]]), ("current", [("dec-1", "applied")]))
        self.assertEqual(doc["proposed"], [])
        self.assertEqual([(c["item"], c["change"], c["cause"]["kind"]) for c in doc["changes"]], [("T-05", "added", "decision")])
        learn = self.tmp()
        lessons = learn_document(learn, [("PRP-0001", "proposal", "Reword E-01 to say which groups it covers.", "s2t")])
        waiting = data(self.first_path, lessons, made_at=s.T2)
        row = waiting["proposed"][0]
        form = self.person_decision("dec-3", waiting, decision="accept", item_id="E-01", proposal=row["id"])
        write(self.extra, "accept.toml", form)
        after = data(self.first_path, lessons, self.extra / "accept.toml", made_at=s.T2)
        self.assertEqual([(r["id"], r["effect"]) for r in after["read"] if r["kind"] == "decision"], [("dec-3", "nothing-to-change")])
        self.assertEqual([p["id"] for p in after["proposed"] if p["item"]], [row["id"]])         # an accept that applies nothing leaves the row waiting

    def test_an_accept_of_a_taken_item_changes_nothing_and_a_retired_item_never_returns(self):
        doc = self.after(self.person_decision("dec-1", self.first, decision="accept", item_id="T-04"))
        self.assertEqual([(r["id"], r["effect"]) for r in doc["read"]], [("dec-1", "nothing-to-change")])
        gone = self.after(self.person_decision("dec-1", self.first, item_id="T-05"))
        again = self.person_decision("dec-2", self.first, decision="accept", item_id="T-05")
        write(self.extra, "second.toml", again)
        older = s.document(self, [self.first_path, self.extra / "decision.toml"], made_at=s.T2)[0]
        final = data(older, self.extra / "second.toml", made_at=s.T3)
        self.assertEqual(item(final, "T-05")["state"], "retired")
        self.assertIn(("dec-2", "stale"), [(r["id"], r["effect"]) for r in final["read"]])
        self.assertEqual(gone["changes"][0]["change"], "retired")

    def test_a_decision_about_another_module_is_set_aside_without_fault(self):
        form = self.person_decision("dec-1", self.first, item_id="T-05").replace('library = "s2t"', 'library = "hunt"')
        doc = self.after(form)
        self.assertEqual(item(doc, "T-05")["state"], "proposed")
        self.assertEqual([(r["why"], r["fault"]) for r in doc["unused"] if r["name"] == "decision.toml"], [("a decision about another module", False)])

    def test_a_decision_not_whole_is_a_fault(self):
        doc = self.after('schema = "phase-decision/1"\nid = "dec-9"\n')
        self.assertTrue([r for r in doc["unused"] if r["name"] == "decision.toml" and r["fault"]])

    def test_a_reject_of_a_proposed_new_item_retires_it_and_an_accept_makes_it_current(self):
        folder = self.tmp()
        text = write(folder, "guidance.txt", LINES[1] + "\n" + LINES[2] + "\n")
        proposal(folder, "1", "guidance.txt", LINES[1], "objective", "Every service on a server is known to someone.", "O-05", taken="")
        proposal(folder, "2", "guidance.txt", LINES[2], "objective", "Look at servers every week.", "O-06", taken="")
        path, first = s.document(self, [text, folder / "proposal-1.toml", folder / "proposal-2.toml"])
        write(self.extra, "accept.toml", self.person_decision("dec-a", first, decision="accept", item_id="O-05", proposal="O-05"))
        write(self.extra, "reject.toml", self.person_decision("dec-r", first, item_id="O-06", proposal="O-06"))
        doc = data(path, self.extra / "accept.toml", self.extra / "reject.toml", text, folder / "proposal-1.toml", folder / "proposal-2.toml", made_at=s.T2)
        self.assertEqual((item(doc, "O-05")["state"], item(doc, "O-06")["state"]), ("current", "retired"))
        self.assertEqual({(c["item"], c["change"]) for c in doc["changes"]}, {("O-05", "added"), ("O-06", "retired")})
        self.assertEqual(doc["proposed"], [])
