import unittest

import support

from strat2task import confirm, links, status
from strat2task.chain import Chain
from strat2task.model import Refused


class Status(unittest.TestCase):
    def setUp(self):
        self.folder = support.confirm_example(support.folder_in(self))

    def of(self, rid):
        return status.of(Chain(self.folder), status.records(self.folder), rid)

    def reason(self, rid):
        return status.reason(Chain(self.folder), status.records(self.folder), rid)

    def review(self, rid, by, verdict="pass"):
        confirm.review(self.folder, rid, by, support.DATE, verdict, "read it")

    def edit(self, rid, **values):
        data = support.example()
        support.record(data["chain"], rid).update(values)
        support.rewrite(self.folder, data["chain"])

    def test_confirmed_and_proposed(self):
        self.assertEqual(self.of("T-01"), "confirmed")
        self.assertEqual(self.of("S-01"), "confirmed")
        self.assertEqual(self.of("T-05"), "proposed")

    def test_invalid(self):
        self.edit("E-01", statement="Another thing 192.0.2.1.")
        self.assertEqual(self.of("E-01"), "invalid")
        self.assertEqual(self.of("T-01"), "invalid")
        self.assertEqual(self.of("O-01"), "confirmed")

    def test_confirmed_below_an_unconfirmed_record_is_still_confirmed(self):
        folder = support.confirm_example(support.folder_in(self), ["S-01", "O-01", "T-01"])
        chain, records = Chain(folder), status.records(folder)
        self.assertEqual(status.of(chain, records, "T-01"), "confirmed")
        found = status.traced(chain, records, "T-01")
        self.assertEqual((found["level"], found["through"]), ("task", []))
        self.assertIn({"id": "E-01", "why": "E-01 is proposed"}, found["above"])

    def test_a_change_above_makes_only_the_changed_record_stale(self):
        self.edit("O-01", statement="An intruder's persistence on a workstation is found")
        self.assertEqual([self.of(r) for r in ("S-01", "O-01", "E-01", "T-01", "T-05")],
                         ["confirmed", "stale", "confirmed", "confirmed", "proposed"])
        self.assertIn("O-01", self.reason("O-01"))
        chain, records = Chain(self.folder), status.records(self.folder)
        self.assertEqual([links.state(chain, records, c, p) for c, p in (("E-01", "O-01"), ("O-01", "S-01"))],
                         ["stale", "stale"])
        self.assertEqual(status.traced(chain, records, "T-01")["level"], "effect")

    def test_a_confirmation_by_someone_not_allowed_does_not_count(self):
        path = self.folder / "records" / "confirm.toml"
        path.write_text(path.read_text(encoding="utf-8").replace('"a.rivera"', '"model:x"'), encoding="utf-8")
        self.assertEqual(self.of("T-01"), "proposed")

    def test_only_a_persons_review_gives_the_word_reviewed(self):
        self.review("T-01", "m.okafor")
        self.assertEqual(self.of("T-01"), "reviewed")
        self.assertIn("reviewed (person)", self.reason("T-01"))
        self.review("T-02", "model:second")
        self.assertEqual(self.of("T-02"), "confirmed")
        self.assertIn("model review passed: model:second", self.reason("T-02"))

    def test_a_models_failed_review_does_not_outrank_a_persons_pass(self):
        self.review("T-01", "m.okafor")
        self.review("T-01", "model:second", "fail")
        self.assertEqual(self.of("T-01"), "reviewed")
        self.assertIn("model review failed: model:second", self.reason("T-01"))

    def test_a_models_review_reaches_no_output_as_reviewed(self):
        from test_cli_chain import run
        for rid in ("S-01", "T-01"):
            self.review(rid, "model:anything")
        found, _, _ = support.built(self.folder, "T-01")
        self.assertEqual((found["status"], found["reviewed_by"]), ("confirmed", None))
        self.assertEqual({e["status"] for e in found["trace"]}, {"confirmed"})
        self.assertNotIn("reviewed", found["prompt"])
        self.assertEqual(run("--data", self.folder, "list", "--status", "reviewed")[:2], (0, ""))

    def test_the_confirmer_and_the_author_do_not_count(self):
        self.review("T-02", "a.rivera")                      # confirmer, and author
        self.assertEqual(self.of("T-02"), "confirmed")
        self.edit("T-02", author="person:m.okafor")
        confirm.add(self.folder, ["T-02"], "a.rivera", support.DATE)
        self.review("T-02", "m.okafor")
        self.assertEqual(self.of("T-02"), "confirmed")
        untargeted = {k: v for k, v in support.CHAIN["task"][1]["measure"][0].items() if not k.startswith("target")}
        self.edit("T-02", author="model:writer", measure=[untargeted])     # a model has no person's target
        confirm.add(self.folder, ["T-02"], "a.rivera", support.DATE)
        self.review("T-02", "model:writer")
        self.assertEqual(self.of("T-02"), "confirmed")

    def test_a_review_of_an_older_version_does_not_count(self):
        self.review("T-01", "m.okafor")
        self.edit("T-01", statement="Hunt for scheduled-task persistence.")
        confirm.add(self.folder, ["T-01"], "a.rivera", support.DATE)
        self.assertEqual(self.of("T-01"), "confirmed")

    def test_a_failed_review(self):
        self.review("T-01", "m.okafor", "fail")
        self.assertEqual(self.of("T-01"), "confirmed")
        self.assertIn("failed", self.reason("T-01"))
        self.review("T-01", "m.okafor", "pass")
        self.assertEqual(self.of("T-01"), "reviewed")

    def test_review_refusals(self):
        for by, verdict, notes in (("nobody", "pass", "x"), ("m.okafor", "maybe", "x"), ("m.okafor", "pass", "a\nb"),
                                   ("model:", "pass", "x"), ("m.okafor", "pass", "x" * 501)):
            with self.subTest(by=by, verdict=verdict), self.assertRaises(Refused):
                confirm.review(self.folder, "T-01", by, support.DATE, verdict, notes)


if __name__ == "__main__":
    unittest.main()
