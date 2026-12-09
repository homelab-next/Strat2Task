"""The family's conformance kit run against `s2t phase` where HUB is beside the repository, and the same rules re-stated here so the
suite means something alone: the independent checker and the module's own check agree, and say there is no problem."""

import json
import re
import sys
import unittest

import phase_support as s
from phase_support import HUB, HUB_THERE, REGISTRY, REPO, Case, complete, data, item, learn_document, write
from strat2task.spine import phasedoc, registry as spine_registry

RULES = ("same-bytes", "text-from-data", "input-order", "missing-input-is-a-gap", "bad-path-is-exit-2", "out-needs-made-at", "never-overwrites",
         "exit-codes", "document-passes-check", "second-call-changes-nothing", "changes-are-exact", "every-change-has-a-cause",
         "outcome-never-edits-an-item", "beside-does-not-edit-an-item", "describe-says-17-7", "legend-after-the-work", "no-wording-workaround", "a-view-is-not-a-case-document",
         "supersede-lists-what-it-left-out", "a-saved-answer-replays-exactly", "a-lesson-for-this-module-is-proposed-and-a-persons-accept-applies-it",
         "a-models-decision-about-a-lesson-counts-for-nothing", "an-item-for-attention-is-not-a-decision", "a-catalogue-is-an-input", "phase-help-works", "checkers-agree",
         "no-path-machine-or-account",
         "a-delegates-decision-counts-under-an-entry-at-the-level-in-force", "a-delegates-decision-below-the-level-counts-for-nothing",
         "a-restraint-overrides-an-action", "a-list-no-person-issued-counts-for-nothing", "a-persons-decision-counts-whatever-the-list-says",
         "rows-about-the-same-item-are-named-beside-each-other")


@unittest.skipUnless(HUB_THERE, "HUB is not beside the repository")
class HubKit(Case):
    def test_every_rule_of_the_kit_holds(self):
        sys.path.insert(0, str(HUB))
        from hublib import conformance, registry as hub_registry
        first = s.exported(self, complete(self))                     # T-05 is proposed: a proposed child ends its parent's line (5.2 H3)
        changed_folder = complete(self)
        tasks = changed_folder / "chain" / "tasks.toml"
        tasks.write_text(tasks.read_text(encoding="utf-8").replace("Explain who created a given scheduled task.",
                                                                  "Explain who created, and why, a given scheduled task."), encoding="utf-8")
        changed = s.exported(self, changed_folder)
        mine = hub_registry.load(REGISTRY)
        results = conformance.run([sys.executable, "-B", "-m", "strat2task"], [first], s.tmp(self), changed=[changed],
                                  registry=mine, env={"PYTHONPATH": str(REPO)})
        self.assertEqual([r.name for r in results], list(conformance.RULES))
        self.assertEqual([repr(r) for r in results if not r.ok], [])
        self.assertEqual(set(RULES), set(conformance.RULES))

    def test_describe_holds_the_keys_17_7_asks_for(self):
        sys.path.insert(0, str(HUB))
        from hublib import describe
        said = json.loads(s.cmd("describe", "--json")[1])
        self.assertEqual(describe.phase_problems(said), [])
        self.assertEqual((said["part17_revision"], said["part17_patch"]), (6, 1))


class Rules(Case):
    """The rules of the kit, in this module's own words, against its own check (`phasedoc.check`) and HUB's checker where it is there."""

    def setUp(self):
        self.folder = complete(self)
        self.flat = s.exported(self, self.folder)
        self.registry = spine_registry.default()

    def judged(self, path, *inputs):
        own = phasedoc.check(path, list(inputs), registry=self.registry)
        self.assertEqual((own[0], s.opaque(own[1])), ([], []))
        self.assertEqual(phasedoc.check(path, registry=self.registry), ([], []))
        if HUB_THERE:
            self.assertEqual(s.lint_native(path, *inputs)[:2], ([], []))
            self.assertEqual(s.lint(path)[:2], ([], []))

    def test_every_document_passes_both_checkers_alone_and_with_its_inputs(self):
        path, _ = s.document(self, [self.folder])
        self.judged(path, self.folder)
        text = write(self.tmp(), "guidance.txt", "One line.\nAnother line.\n")
        path, _ = s.document(self, [text])
        self.judged(path, text)
        path, _ = s.document(self, [])
        self.judged(path)
        learn = learn_document(self.tmp(), [("LED-0001", "lead", "Look again.", "s2t"), ("PRP-0001", "proposal", "Reword E-01.", "s2t")])
        path, _ = s.document(self, [self.folder, learn])
        self.judged(path, self.folder, learn)

    def test_text_from_data(self):
        code, out, _ = s.inproc(self.folder, "--made-at", s.T1, "--json")
        block = json.loads(out)
        self.assertEqual(out, phasedoc.canonical(block).decode("utf-8") + "\n")
        text = s.inproc(self.folder, "--made-at", s.T1)[1]
        self.assertEqual(phasedoc.text_hash(phasedoc.text_above(text)), block["text_sha256"])
        self.assertEqual(block["sha256"], phasedoc.data_hash(block))

    def test_the_legend_is_after_the_work_and_is_not_counted_in_the_screens(self):
        path, _ = s.document(self, [self.folder])
        text = path.read_text(encoding="utf-8")
        self.assertEqual(text.count(phasedoc.LEGEND_HEADING), 1)
        self.assertGreater(text.index(phasedoc.LEGEND_HEADING), text.index("E-01: Proposals: T-05"))          # a proposed child ends its parent's line
        self.assertGreater(phasedoc.legend_lines(text), 0)

    def test_a_proposal_whose_words_are_done_applied_and_accepted_is_shown_as_given(self):
        from phase_support import proposal
        folder = self.tmp()
        line = "Applied and accepted: the work is done."
        text = write(folder, "guidance.txt", line + "\n")
        proposal(folder, "1", "guidance.txt", line, "task", line, taken="")
        path, doc = s.document(self, [text, folder / "proposal-1.toml"])
        self.assertEqual(item(doc, "T-01")["text"], line)
        self.assertIn(line, path.read_text(encoding="utf-8"))
        self.judged(path, text, folder / "proposal-1.toml")

    def test_nothing_printed_names_a_path_the_machine_an_account_or_a_clock_time_but_made_at(self):
        text = s.inproc(self.folder, "--made-at", s.T1, "--case", "C-1")[1]
        self.assertIsNone(re.search(r"(?<![\w.])/[\w.@+-]+/|~/|[A-Za-z]:[\\/]|file://", text))
        stripped = text.replace(s.T1, "")
        self.assertIsNone(re.search(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}|[0-9]{1,2}:[0-9]{2}:[0-9]{2}", stripped))
        for name in phasedoc.machine_names():
            self.assertIsNone(re.search(rf"\b{re.escape(name)}\b", text, re.IGNORECASE), "the machine or account")

    def test_the_item_hash_is_content_only_and_recomputes(self):
        doc = data(self.folder)
        for one in doc["items"]:
            self.assertEqual(one["sha256"], phasedoc.item_sha256(one))
            self.assertNotIn("state", json.dumps({k: v for k, v in one.items() if k in ("id", "kind", "text")}))
        before = item(doc, "T-05")["sha256"]
        from strat2task import confirm
        confirm.add(self.folder, ["T-05"], "a.rivera", "2026-12-12")
        now = item(data(self.folder), "T-05")
        self.assertEqual((now["sha256"], now["state"], item(doc, "T-05")["state"]), (before, "current", "proposed"))   # confirming moves the state, not the hash

    def test_a_view_of_its_own_document_is_read_and_is_never_the_earlier_document(self):
        path, first = s.document(self, [self.folder])
        view = {k: v for k, v in first.items() if k not in ("sha256", "text_sha256", "for_a_person")}
        view["items"] = [i for i in first["items"] if i["kind"] == "task"]
        view["view_of"], view["view_for"] = first["sha256"], "learn"
        made = phasedoc.prepare(view)[0]
        shown = write(self.tmp(), "view.md", phasedoc.render(made))
        doc = data(shown, made_at=s.T2)
        self.assertIsNone(doc["revised_from"])
        self.assertEqual([(r["name"], r.get("view_of")) for r in doc["built_from"]], [("view.md", first["sha256"])])


if __name__ == "__main__":
    unittest.main()
