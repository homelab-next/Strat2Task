"""A person's or a source line's target is part of what a confirmation names; a model's suggestion is not."""

import io
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import support
from test_cli_chain import at_terminal, run

from strat2task import answers, confirm, links, migrate, questions, status, tomlout
from strat2task.chain import Chain
from strat2task.model import Refused

# written by the code of scheme 2 (the packaged example as it was): a confirmation's hash held no target
V2 = support.FIXTURES / "v2-folder"
COVERED = ("E-01", "T-01", "T-02", "T-03", "T-04", "T-06")    # confirmed records that carry a person's target
PLAIN = ("S-01", "O-01", "E-02")                              # no target: the same hash under both schemes


def files(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()}


def statuses(folder, ids):
    chain, records = Chain(folder), status.records(folder)
    return {rid: status.of(chain, records, rid) for rid in ids}


def reason(folder, rid):
    return status.reason(Chain(folder), status.records(folder), rid)


def link_states(folder):
    chain, records = Chain(folder), status.records(folder)
    return {(e["child"], e["parent"]): links.state(chain, records, e["child"], e["parent"]) for e in links.read(folder)}


class Covered(unittest.TestCase):
    def setUp(self):
        self.folder = support.confirm_example(support.folder_in(self))

    def edit(self, **values):
        data = support.example()
        support.record(data["chain"], "E-01")["measure"][0].update(values)
        support.rewrite(self.folder, data["chain"])
        self.assertEqual(Chain(self.folder).problems, [])
        return statuses(self.folder, ["E-01", "O-01"])

    def test_changing_a_persons_target_makes_the_record_stale_and_nothing_else(self):
        for values in ({"target": "500"}, {"target_by": "person:m.okafor"}, {"target_why": "a reason"},
                       {"target": "24", "target_by": "S1:L6"}, {"target": "5", "target_by": "model:x"}):
            with self.subTest(values=values):
                self.assertEqual(self.edit(**values), {"E-01": "stale", "O-01": "confirmed"})
        self.assertEqual(set(link_states(self.folder).values()), {"confirmed"})     # the words of a link stand

    def test_a_target_taken_away_makes_it_stale(self):
        data = support.example()
        measure = support.record(data["chain"], "E-01")["measure"][0]
        del measure["target"], measure["target_by"]
        support.rewrite(self.folder, data["chain"])
        self.assertEqual(statuses(self.folder, ["E-01"]), {"E-01": "stale"})

    def test_a_models_suggestion_and_its_answer_leave_the_record_confirmed(self):
        data = support.example()
        support.record(data["chain"], "E-02")["measure"][0].update(target="3", target_by="model:x",
                                                                   target_why="a guess")
        del support.record(data["chain"], "E-02")["by"]
        support.record(data["chain"], "E-02").update(basis="proposed", author="person:a.rivera")
        support.rewrite(self.folder, data["chain"])
        confirm.add(self.folder, ["E-02"], "a.rivera", support.DATE)
        before = Chain(self.folder).sha256("E-02")
        key = next(q["key"] for q in questions.queue(self.folder)["questions"] if q["kind"] == "target")
        answers.answer(self.folder, key, "edit", "4", "a.rivera", support.DATE)
        self.assertEqual(Chain(self.folder).sha256("E-02"), before)
        self.assertEqual(statuses(self.folder, ["E-02"]), {"E-02": "confirmed"})

    def test_a_person_of_a_target_is_a_person_of_roles(self):
        data = support.example()
        support.record(data["chain"], "E-01")["measure"][0].update(target="500", target_by="person:ghost")
        support.rewrite(self.folder, data["chain"])
        self.assertTrue(any(p.startswith("E-01: measure") and "target_by" in p for p in Chain(self.folder).problems),
                        Chain(self.folder).problems)

    def test_a_person_sees_the_target_they_confirm(self):
        folder = support.folder_in(self)
        code, out, err = at_terminal("--data", folder, "confirm", "E-01", "--by", "a.rivera", "--date", support.DATE)
        self.assertEqual(code, 0, err)
        self.assertIn("E-01 target unexplained-scheduled-tasks: 0 (person:a.rivera)", out)
        asked = [q for q in questions.queue(folder)["questions"] if q["kind"] == "confirm" and q["subjects"] == ["T-01"]]
        self.assertIn("target hunts-run: 1 (person:a.rivera)", asked[0]["context"])


class FromSchemeTwo(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "v2"
        shutil.copytree(V2, self.folder)

    def test_the_old_hash_is_the_wording_hash_exactly(self):
        chain = Chain(self.folder)
        self.assertEqual(chain.problems, [])
        old = {e["id"]: e["sha256"] for e in confirm.read(self.folder)}
        self.assertEqual({rid: chain.wording_sha256(rid) for rid in old}, old)
        for rid in COVERED:
            self.assertNotEqual(chain.sha256(rid), old[rid])
        for rid in PLAIN:
            self.assertEqual(chain.sha256(rid), old[rid])

    def test_only_a_record_with_a_target_waits_for_the_person(self):
        self.assertEqual(statuses(self.folder, COVERED), dict.fromkeys(COVERED, "stale"))
        self.assertEqual(statuses(self.folder, PLAIN), dict.fromkeys(PLAIN, "confirmed"))
        self.assertEqual(set(link_states(self.folder).values()), {"confirmed"})
        self.assertIn("s2t migrate --carry", reason(self.folder, "E-01"))

    def test_migrate_alone_writes_none_of_them_and_names_them(self):
        before = files(self.folder)
        code, out, err = run("--data", self.folder, "migrate")
        self.assertEqual(code, 0, err)
        for rid in COVERED:
            self.assertIn(f"confirmation of {rid} by a.rivera", out)
        self.assertIn("unexplained-scheduled-tasks: 0", out)
        self.assertEqual(files(self.folder), before)

    def test_carrying_is_a_persons(self):
        before = files(self.folder)
        argv = ["--data", self.folder, "migrate", "--carry", "--by", "a.rivera"]
        with mock.patch("builtins.input", lambda *a: "y"):
            self.assertEqual(run(*argv)[0], 1)
            self.assertEqual(at_terminal(*argv, stdin=io.StringIO("y\n"))[0], 1)
            for by in ("model:x", "nobody"):
                self.assertEqual(at_terminal(*argv[:-1], by)[0], 1)
        with mock.patch("builtins.input", lambda *a: "n"):
            self.assertEqual(at_terminal(*argv)[0], 0)
        self.assertEqual(files(self.folder), before)
        for by in ("model:x", "nobody"):
            with self.assertRaises(Refused):
                migrate.carry(self.folder, by)

    def test_carried_confirmations_count_and_a_later_change_still_shows(self):
        with mock.patch("builtins.input", lambda *a: "y"):
            code, out, err = at_terminal("--data", self.folder, "migrate", "--carry", "--by", "a.rivera")
        self.assertEqual(code, 0, err)
        self.assertEqual(statuses(self.folder, COVERED), dict.fromkeys(COVERED, "confirmed"))
        carried = [e for e in confirm.entries(self.folder) if "carried_from" in e]
        self.assertEqual(sorted(e["id"] for e in carried), sorted(COVERED))
        self.assertEqual({(e["scheme"], e["by"], e["date"]) for e in carried}, {(3, "a.rivera", "2026-12-05")})
        self.assertEqual(migrate.carry(self.folder, "a.rivera"), [])
        path = self.folder / "chain" / "effects.toml"
        path.write_text(path.read_text(encoding="utf-8").replace('target = "0"', 'target = "500"'), encoding="utf-8")
        self.assertEqual(statuses(self.folder, ["E-01"]), {"E-01": "stale"})
        self.assertEqual(migrate.pending(self.folder), [])              # a changed target is confirmed, not carried

    def test_a_person_carries_only_their_own(self):
        chain = Chain(self.folder)
        reviews = [{"id": "T-01", "sha256": chain.wording_sha256("T-01"), "by": "m.okafor", "date": support.DATE,
                    "verdict": "pass", "notes": "read"}]
        (self.folder / "records" / "review.toml").write_text(tomlout.dumps({"review": reviews}), encoding="utf-8")
        self.assertEqual([e["id"] for e in migrate.carry(self.folder, "a.rivera")], sorted(COVERED))
        self.assertEqual(statuses(self.folder, ["T-01"]), {"T-01": "confirmed"})
        self.assertEqual([(e["what"], e["id"]) for e in migrate.carry(self.folder, "m.okafor")], [("review", "T-01")])
        self.assertEqual(statuses(self.folder, ["T-01"]), {"T-01": "reviewed"})

    def test_undo_takes_a_carried_confirmation_with_the_answer_that_made_it(self):
        entries = [e for e in confirm.entries(self.folder) if e["id"] != "T-01"]
        old = {"id": "T-01", "sha256": Chain(self.folder).wording_sha256("T-01"), "by": "a.rivera",
               "date": support.DATE, "scheme": 2}
        confirm.write_records(self.folder, "confirm", entries + [old])
        answer = {"key": "0" * 16, "kind": "confirm", "answer": "accept", "value": "", "by": "a.rivera",
                  "date": support.DATE, "subjects": ["T-01"], "added": [f"confirm:T-01:{old['sha256']}"]}
        (self.folder / "records" / "answers.toml").write_text(tomlout.dumps({"answer": [answer]}), encoding="utf-8")
        migrate.carry(self.folder, "a.rivera")
        answers.undo(self.folder, "a.rivera")
        self.assertEqual(statuses(self.folder, ["T-01"]), {"T-01": "proposed"})


if __name__ == "__main__":
    unittest.main()
