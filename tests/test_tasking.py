import copy
import json
import re
import unittest

import support

from strat2task import checks, render, tasking
from strat2task.model import Refused, dumps

# the keys whose values are people or the day a snapshot or a person's record was made
EXEMPT = ("taken", "by", "confirmed_by", "target_by", "date", "review_by")
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def walk(value, key=""):
    if isinstance(value, dict):
        for name, item in value.items():
            yield from walk(item, name)
    elif isinstance(value, list):
        for item in value:
            yield from walk(item, key)
    elif isinstance(value, str) and key not in EXEMPT:
        yield key, value


class Build(unittest.TestCase):
    def setUp(self):
        self.folder = support.confirm_example(support.folder_in(self))

    def of(self, task="T-01", folder=None):
        return support.built(folder or self.folder, task)[0]

    def test_the_trace(self):
        found = self.of()
        self.assertEqual((found["schema"], found["id"]), ("s2t-tasking/2", "TK-T-01"))
        self.assertEqual([(e["id"], e["at"]) for e in found["trace"]],
                         [("E-01", []), ("O-01", ["S1:L6"]), ("S-01", ["S1:L3"])])
        self.assertEqual([e["confirmed_by"] for e in found["trace"]], [["a.rivera"]] * 3)

    def test_role_measures_matches_and_for(self):
        found = self.of()
        self.assertEqual(found["role"], {"id": "PD-WRL-006", "title": "Threat Analysis", "skill": "nice-pd-wrl-006"})
        self.assertEqual([m["id"] for m in found["measures"]["mop"]], ["hunts-run"])
        self.assertEqual([(m["record"], m["id"]) for m in found["measures"]["moe"]],
                         [("E-01", "unexplained-scheduled-tasks")])
        self.assertEqual(found["measures"]["mop"][0]["recorded_by"], "case:hunts-run")
        (match,) = found["matches"]
        self.assertEqual(match["pull"]["commands"],
                         [f"hunt get T1053.005 --section {s} --platform windows"
                          for s in ("hypothesis", "steps", "benign")])
        self.assertEqual(match["pull"]["mcp"][0]["tool"], "hunt_get")
        self.assertEqual(found["gaps"], [])
        self.assertEqual((found["for"]["case"], found["for"]["path"]), (None, None))
        self.assertTrue(found["for"]["case_reason"] and found["for"]["path_reason"])
        self.assertEqual(self.of("T-03")["matches"][1]["pull"]["commands"],
                         ["pivot routes --start host --goal account"])
        self.assertEqual([g["type"] for g in self.of("T-04")["gaps"]], ["no-library"])

    def test_the_gate(self):
        self.assertEqual((self.of()["gate"], self.of()["status"]), ("none", "confirmed"))
        self.assertEqual((self.of("T-05")["gate"], self.of("T-05")["status"]), ("confirm-chain", "proposed"))

    def test_the_undesired_effect_is_in_every_tasking_under_its_objective(self):
        for task in ("T-01", "T-02", "T-03", "T-04", "T-05"):
            self.assertEqual([e["id"] for e in self.of(task)["undesired"]], ["E-02"], task)

    def test_only_a_task_has_a_tasking(self):
        for rid in ("E-01", "T-09"):
            with self.subTest(rid=rid), self.assertRaises(Refused):
                self.of(rid)

    def test_the_same_bytes(self):
        data = support.example()
        for entries in data["chain"].values():
            entries.reverse()
        other = support.confirm_example(support.folder_in(self, chain=data["chain"]))
        first = dumps(self.of("T-03"))
        self.assertGreater(len(first), 500)
        self.assertEqual(dumps(self.of("T-03")), first)
        self.assertEqual(dumps(self.of("T-03", other)), first)
        self.assertNotIn(str(self.folder.parent), first)
        self.assertEqual(self.of()["header"]["tasking_sha256"], tasking.sha256(self.of()))

    def test_no_address_host_or_date(self):
        for task in ("T-01", "T-02", "T-03", "T-04", "T-05"):
            found = list(walk(self.of(task)))
            self.assertGreater(len(found), 20)
            for key, text in found:
                with self.subTest(task=task, key=key, text=text):
                    self.assertFalse(DATE.search(text))
                    self.assertFalse([what for what, pattern in checks._SHAPES if pattern.search(text)])


class Linter(unittest.TestCase):
    def setUp(self):
        self.folder = support.confirm_example(support.folder_in(self))

    def refused(self, rule, change, task="T-01"):
        found, chain, catalogues = support.built(self.folder, task)
        self.assertEqual(tasking.problems(found, chain, catalogues), [])
        broken = copy.deepcopy(found)
        change(broken)
        broken["header"]["tasking_sha256"] = tasking.sha256(broken)
        problems = tasking.problems(broken, chain, catalogues)
        self.assertTrue(any(p.startswith(rule + ":") for p in problems), f"{rule}: {problems}")

    def test_a_dropped_trace_entry(self):
        self.refused("trace", lambda t: t["trace"].pop(1))
        self.refused("trace", lambda t: t["trace"].append(dict(t["trace"][0], id="E-02")))

    def test_a_match_not_in_the_snapshot(self):
        self.refused("match", lambda t: t["matches"].append(dict(t["matches"][0], id="T9999")))
        self.refused("match", lambda t: t["matches"][0].update(id="t1053.005"))
        self.refused("match", lambda t: t["matches"][1].update(goals=["planet"]), "T-03")

    def test_a_dropped_gap(self):
        self.refused("gap", lambda t: t["gaps"].clear(), "T-04")

    def test_a_gate_that_lies(self):
        self.refused("gate", lambda t: t.update(gate="none"), "T-05")
        self.refused("gate", lambda t: t.update(gate="confirm-chain"))

    def test_a_changed_statement(self):
        self.refused("statement", lambda t: t["task"].update(statement="Hunt for anything."))
        self.refused("statement", lambda t: t["trace"][2].update(statement="We want everything."))

    def test_any_other_change_and_a_wrong_hash(self):
        self.refused("tasking", lambda t: t["role"].update(title="Director"))
        found, chain, catalogues = support.built(self.folder)
        found["status"] = "reviewed"
        self.assertTrue(any(p.startswith("hash:") for p in tasking.problems(found, chain, catalogues)))
        self.assertTrue(tasking.problems({"schema": "s2t-tasking/2"}, chain, catalogues))


E2_MEASURE = "benign-explained-per-week"


def design(case, kinds=()):
    return support.design_1110(case, confirm=[*support.CONFIRMED, "O-02", "T-06"], kinds=kinds)


class PartialChain(unittest.TestCase):
    def setUp(self):
        self.folder = design(self)

    def of(self, task="T-06"):
        found, chain, catalogues = support.built(self.folder, task)
        self.assertEqual(tasking.problems(found, chain, catalogues), [])
        return found

    def answer(self, kind, what, value=""):
        from strat2task import answers, questions
        (question,) = questions.queue(self.folder, kinds=[kind])["questions"]
        answers.answer(self.folder, question["key"], what, value, "a.rivera", support.DATE)

    def test_a_task_that_stands_alone(self):
        found = self.of()
        self.assertEqual((found["traced_to"], found["status"], found["gate"], found["trace_status"]),
                         ({"level": "task", "through": []}, "confirmed", "none", "confirmed"))
        self.assertIn("no-parent", [g["type"] for g in found["gaps"]])
        self.assertEqual(found["trace"], [])
        (above,) = found["above_not_accepted"]
        self.assertEqual((above["id"], above["label"], above["link"], above["why"]),
                         ("E-03", "inferred by model:local-example, not accepted", "suggested",
                          "inferred, not accepted"))
        self.assertIn("\nWhy: none recorded. This task stands alone, confirmed by a.rivera.\n", found["prompt"])
        self.assertNotIn("Every new service", found["prompt"])
        self.assertEqual(found["header"]["task_sha256"], support.built(self.folder, "T-06")[1].sha256("T-06"))
        self.assertNotIn("chain_sha256", found["header"])

    def test_the_traced_task_and_its_documents(self):
        found = self.of("T-01")
        self.assertEqual(found["traced_to"], {"level": "strategy", "through": ["E-01", "O-01", "S-01"]})
        self.assertEqual([e["link"] for e in found["trace"]], ["confirmed"] * 3)
        self.assertEqual(found["documents"], [{"id": "S1", "title": "", "level": "unstated", "version": "",
                                               "state": "current"}])

    def test_the_conflict_is_carried_with_both_sides(self):
        for task in ("T-01", "T-02", "T-03", "T-04", "T-05"):
            (found,) = self.of(task)["conflicts"]
            self.assertEqual((found["id"], found["label"], found["prevails"]),
                             ("C-01", "suggested by model:local-example", {"id": None, "ground": "undecided"}))
            self.assertEqual([s["statement"] for s in found["sides"]],
                             [support.CHAIN["objective"][0]["statement"], support.O2["statement"]])
        self.answer("conflict", "accept")
        self.assertEqual(self.of("T-01")["conflicts"][0]["prevails"], {"id": "O-01", "ground": "authority"})
        self.assertIsNone(self.of("T-01")["conflicts"][0]["task_side"])
        self.assertEqual(self.of()["conflicts"], [])

    def test_a_task_under_the_side_that_does_not_prevail_is_told(self):
        self.answer("conflict", "edit", "O-02")
        found = self.of("T-01")
        self.assertEqual(found["conflicts"][0]["task_side"], "does not prevail")
        self.assertIn("does not prevail", found["prompt"])
        self.assertIn("does not prevail", render.text(found, "summary"))

    def test_a_level_added_beside_it_changes_only_header_and_conflicts(self):
        plain = support.confirm_example(support.folder_in(self))
        before = support.built(plain)[0]
        self.folder = design(self, kinds=("effect", "link", "conflict"))
        after = self.of("T-01")
        for key in sorted(set(before) | set(after)):
            if key not in ("header", "conflicts"):
                self.assertEqual(dumps({key: after[key]}), dumps({key: before[key]}), key)
        quiet = support.with_documents(self, authority=(5, 5), confirmed=[*support.CONFIRMED, "O-02", "T-06"])
        from strat2task import suggest
        suggest.add(quiet, support.suggestions("effect", "link"))
        added = support.built(quiet)[0]
        self.assertLessEqual({k for k in before if before[k] != added[k]}, {"header", "conflicts"})

    def rendered(self):
        """Every rendering of E-02's measure."""
        from test_cli_chain import run
        found = self.of("T-01")
        return {"list": run("--data", self.folder, "list", "--level", "effect")[1],
                "get": run("--data", self.folder, "get", "E-02", "--section", "measures")[1],
                "json": dumps(found), "markdown": render.markdown(found), "prompt": found["prompt"]}

    def test_a_suggested_target_is_labelled_everywhere_until_answered(self):
        for name, text in self.rendered().items():
            with self.subTest(name=name):
                if name == "json":
                    self.assertIn('"target_state": "suggested"', text)
                    self.assertIn('"suggested_by": "model:local-example"', text)
                else:
                    self.assertIn("model-suggested, not accepted", text)
        self.answer("target", "accept")
        for name, text in self.rendered().items():
            with self.subTest(name=name):
                self.assertNotIn("model-suggested", text)
                self.assertNotIn('"target_state": "suggested"', text)
                self.assertIn("suggested", text)                    # where it came from is not erased

    def test_a_skipped_target_is_gone(self):
        self.answer("target", "skip")
        for name, text in self.rendered().items():
            with self.subTest(name=name):
                self.assertIn('"target_state": "skipped"' if name == "json" else "no target set", text)
                self.assertNotIn("target 5", text)
                self.assertNotIn('"target": "5"', text)

    def refused(self, rule, change, task="T-06"):
        found, chain, catalogues = support.built(self.folder, task)
        self.assertEqual(tasking.problems(found, chain, catalogues), [])
        broken = copy.deepcopy(found)
        change(broken)
        broken["header"]["tasking_sha256"] = tasking.sha256(broken)
        problems = tasking.problems(broken, chain, catalogues)
        self.assertTrue(any(p.startswith(rule + ":") for p in problems), f"{rule}: {problems}")

    def test_the_linter(self):
        self.refused("traced", lambda t: t["traced_to"].update(level="effect"))
        self.refused("traced", lambda t: (t["trace"].append(t["above_not_accepted"].pop()),
                                          t["traced_to"]["through"].append("E-03")))
        self.refused("label", lambda t: t["above_not_accepted"][0].update(label=None))
        self.refused("target", lambda t: t["undesired"][0]["measures"][0].update(target_state="set"), "T-01")
        self.refused("conflict", lambda t: t["conflicts"].clear(), "T-01")
        self.refused("label", lambda t: t["conflicts"][0].update(label=None), "T-01")


if __name__ == "__main__":
    unittest.main()
