"""Revision 5 patch 2, H1: an item for this module is a proposed row only where it asks for a change; where it asks for attention, or
says nothing of what it asks, it is read once as `noted` and listed under "For your attention"."""

import phase_support as s
from phase_support import Case, complete, data, item, learn_document, write
from strat2task.spine import phasedoc

LEAD = "Look again at the weekly hunt."
CHANGE = "Reword E-01 to say which groups it covers."


class Attention(Case):
    def setUp(self):
        self.folder = complete(self, "all")
        self.first = data(self.folder)

    def made(self, *rows):
        path = learn_document(self.tmp(), list(rows))
        return path, data(self.folder, path)

    def test_an_item_that_asks_for_attention_is_one_noted_row_and_makes_no_task_and_no_change(self):
        path, doc = self.made(("LED-0001", "lead", LEAD, "s2t", "attention"), ("PRP-0001", "proposal", CHANGE, "s2t", "change"))
        self.assertEqual([p["id"] for p in doc["proposed"] if p["cause"]["id"] == "LED-0001"], [])
        self.assertEqual([p["id"] for p in doc["proposed"] if p["cause"]["kind"] == "lesson"], ["P-E-01-PRP-0001"])
        self.assertEqual(doc["changes"], [])
        self.assertEqual([i["id"] for i in doc["items"]], [i["id"] for i in self.first["items"]])           # no T-nn from the lead
        row = next(r for r in doc["read"] if r["id"] == "LED-0001")
        self.assertEqual({k: row[k] for k in ("effect", "from", "text")}, {"effect": "noted", "from": "learn", "text": LEAD})
        self.assertEqual(next(r for r in doc["read"] if r["id"] == "PRP-0001")["effect"], "proposed")
        self.assertEqual([r for r in doc["for_a_person"] if r["id"] == "LED-0001"], [{"kind": "attention", "id": "LED-0001", "from": "learn", "text": LEAD}])
        self.assertEqual([a for a in doc["assumptions"] if a["stands_for"] == phasedoc.NO_ASKS], [])
        out = s.document(self, [self.folder, path])[0].read_text(encoding="utf-8")
        above = out.split("## 3. What to do")[0]
        self.assertTrue(above.rstrip().endswith(f"### For your attention\n\nlearn LED-0001: {LEAD}"))
        made, _ = s.document(self, [self.folder, path])
        self.assertEqual(s.lint_native(made, self.folder, path)[:2], ([], []))

    def test_an_item_with_no_asks_is_read_as_attention_with_one_assumption(self):
        path, doc = self.made(("LED-0001", "lead", LEAD, "s2t", None), ("LED-0002", "lead", "Look at the second one.", "strat2task", None))
        self.assertEqual(sorted((r["id"], r["effect"]) for r in doc["read"]), [("LED-0001", "noted"), ("LED-0002", "noted")])
        self.assertEqual(doc["proposed"], [])
        self.assertEqual([a["stands_for"] for a in doc["assumptions"] if a["stands_for"] == phasedoc.NO_ASKS], [phasedoc.NO_ASKS])
        made, _ = s.document(self, [self.folder, path])
        self.assertEqual(s.lint_native(made, self.folder, path)[:2], ([], []))

    def test_a_decision_about_an_item_that_asks_for_attention_changes_nothing(self):
        path, _ = self.made(("LED-0001", "lead", LEAD, "s2t", "attention"))
        lead = next(i for i in phasedoc.parse(path)[0]["items"] if i["id"] == "LED-0001")
        from strat2task.spine import records
        form = records.form("decision", library="learn", id="LED-0001", sha256=lead["sha256"])
        form = form.replace('id = ""   # a plain token you choose, used once among the proposals and decisions handed in', 'id = "dec-1"')
        form = form.replace('decision = ""', 'decision = "accept"').replace('by = "person:"', 'by = "person:a.rivera"').replace('made_at = ""', f'made_at = "{s.T2}"')
        made = write(self.tmp(), "dec.toml", form)
        doc = data(self.folder, path, made)
        self.assertEqual((doc["proposed"], doc["changes"]), ([], []))
        self.assertEqual(sorted((r["kind"], r["id"], r["effect"]) for r in doc["read"]), [("decision", "dec-1", "nothing-to-change"), ("lesson", "LED-0001", "noted")])
