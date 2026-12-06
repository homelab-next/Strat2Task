"""The export for CASE: an objective manifest and the arguments of a case, as files a person carries over."""

import json
import unittest
from pathlib import Path

import support

from strat2task import export_case, render, tasking
from strat2task.model import Refused

E2 = "benign-explained-per-week"


def of(folder, task="T-03"):
    return support.built(folder, task)[0]


def with_investigate(chain, task):
    support.record(chain, task)["kind"] = [*support.record(chain, task)["kind"], "investigate"]
    support.record(chain, task).setdefault("match", []).append({"library": "case", "id": "investigation"})
    return chain


class Emit(unittest.TestCase):
    def test_the_fixture_comes_back_byte_for_byte(self):
        text = (support.FIXTURES / "case-objective.yaml").read_text(encoding="utf-8")
        self.assertEqual(export_case.emit(support.read_objective(text)), text)

    def test_a_strict_reader_gets_each_string_back(self):
        for value in ("a: b", "# not a comment", "- a leading dash", 'he said "no"', "'quoted'", "café ou thé",
                      "true", "null", "007", "1.5", "a, b {c}", "ends with: ", "x # y", "back\\slash", "yes"):
            with self.subTest(value=value):
                manifest = {"kind": "objective", "id": "x", "title": value,
                            "chain": {k: value for k in ("strategic", "operational", "tactical", "task")},
                            "measures": [{"id": "m", "kind": "mop", "title": value, "target": 1}]}
                self.assertEqual(support.read_objective(export_case.emit(manifest)), manifest)


class Objective(unittest.TestCase):
    def setUp(self):
        self.folder = support.confirm_example(support.folder_in(self))

    def test_the_four_levels_and_the_recorded_measures(self):
        found = support.read_objective(export_case.objective(of(self.folder)))
        chain = support.CHAIN
        self.assertEqual((found["kind"], found["id"]), ("objective", "s2t-t-03"))
        self.assertEqual(found["chain"], {"strategic": chain["strategy"][0]["statement"],
                                          "operational": chain["objective"][0]["statement"],
                                          "tactical": chain["effect"][0]["statement"],
                                          "task": support.record(chain, "T-03")["statement"]})
        self.assertEqual([(m["id"], m["kind"], m["target"]) for m in found["measures"]],
                         [("creator-explained", "mop", 100), ("unexplained-scheduled-tasks", "moe", 0)])
        self.assertEqual(found["measures"][0]["title"], "Was the creating account named?")

    def test_a_measure_that_cannot_be_written_is_reported(self):
        report = "\n".join(export_case.report(of(self.folder)))
        self.assertIn(f"E-02 {E2}", report)
        self.assertNotIn(E2, export_case.objective(of(self.folder)))
        catalogues = support.example_catalogues()
        catalogues["case"]["vocab"]["measures"].remove("creator-explained")
        folder = support.confirm_example(support.folder_in(self, catalogues=catalogues))
        self.assertNotIn("creator-explained", export_case.objective(of(folder)))
        self.assertIn("T-03 creator-explained: not written: CASE records no such measure",
                      export_case.report(of(folder)))

    def test_refusals(self):
        with self.assertRaisesRegex(Refused, "confirm"):
            export_case.objective(of(support.folder_in(self)))
        with self.assertRaisesRegex(Refused, "built"):
            export_case.objective(of(self.folder, "T-01"))
        catalogues = support.example_catalogues()
        next(i for i in catalogues["case"]["items"] if i["id"] == "investigation")["status"] = "planned"
        folder = support.confirm_example(support.folder_in(self, catalogues=catalogues))
        with self.assertRaisesRegex(Refused, "built"):
            export_case.start(of(folder))

    def test_the_start_has_no_scope(self):
        found = export_case.start(of(self.folder))
        self.assertEqual((found["loop"], found["objective"], found["asked"]),
                         ("investigation", "s2t-t-03", "Who created this scheduled task?"))
        self.assertEqual((found["start_types"], found["skills"]), (["host"], ["nice-pd-wrl-001"]))
        self.assertEqual(sorted(found), ["asked", "loop", "objective", "skills", "start_types", "title", "why"])
        self.assertFalse({"start", "from", "to", "marking"} & set(found))
        self.assertIn("E-01", found["why"])


class Partial(unittest.TestCase):
    def setUp(self):
        chain = with_investigate(support.with_t6(), "T-06")
        self.folder = support.with_documents(self, chain=chain, confirmed=[*support.CONFIRMED, "O-02", "T-06"])
        from strat2task import suggest
        suggest.add(self.folder, support.suggestions())

    def test_a_level_not_traced_is_not_stated(self):
        text = export_case.objective(of(self.folder, "T-06"))
        found = support.read_objective(text)["chain"]
        self.assertEqual([found[k] for k in ("strategic", "operational", "tactical")], ["not stated"] * 3)
        self.assertNotIn(support.E3["statement"], json.dumps(of(self.folder, "T-06")["for"]["case"]))

    def test_a_suggested_target_is_not_written_and_is_named(self):
        found = of(self.folder)
        self.assertNotIn(E2, export_case.objective(found))
        self.assertIn(f"E-02 {E2}: not written: its target is suggested, not set", export_case.report(found))


class Write(unittest.TestCase):
    def setUp(self):
        self.folder = support.confirm_example(support.folder_in(self))
        self.out = support.outside_a_repository(self) / "out"

    def test_two_files(self):
        written = export_case.write(of(self.folder), self.out)
        self.assertEqual([p.name for p in written], ["objective-T-03.yaml", "start-T-03.json"])
        self.assertEqual(written[0].read_text(encoding="utf-8"), export_case.objective(of(self.folder)))
        self.assertEqual(json.loads(written[1].read_text(encoding="utf-8")), export_case.start(of(self.folder)))

    def test_not_into_a_repository_and_nothing_when_refused(self):
        (self.out.parent / ".git").mkdir()
        with self.assertRaisesRegex(Refused, "repository"):
            export_case.write(of(self.folder), self.out / "deep")
        self.assertFalse(self.out.exists())
        self.assertEqual(len(export_case.write(of(self.folder), self.out, allow_repo=True)), 2)
        with self.assertRaises(Refused):
            export_case.write(of(self.folder, "T-01"), self.out.parent / "other", allow_repo=True)
        self.assertFalse((self.out.parent / "other").exists())

    def test_not_through_a_link(self):
        self.out.mkdir()
        (self.out / "start-T-03.json").symlink_to(self.out.parent / "elsewhere")
        with self.assertRaisesRegex(Refused, "link"):
            export_case.write(of(self.folder), self.out)
        self.assertEqual([p.name for p in self.out.iterdir()], ["start-T-03.json"])


class InTheTasking(unittest.TestCase):
    def setUp(self):
        self.folder = support.confirm_example(support.folder_in(self))

    def test_for_case(self):
        found, chain, catalogues = support.built(self.folder, "T-03")
        self.assertEqual(found["for"]["case"], {"objective": export_case.objective(found),
                                                "start": export_case.start(found),
                                                "not_written": export_case.report(found)})
        self.assertIsNone(found["for"]["case_reason"])
        self.assertEqual(tasking.problems(found, chain, catalogues), [])
        self.assertIn("kind: objective", render.text(found, "case"))
        other = of(self.folder, "T-01")
        self.assertIn("built", other["for"]["case_reason"])
        self.assertIn(other["for"]["case_reason"], render.text(other, "case"))

    def test_the_command(self):
        from test_cli_chain import run
        tmp = support.outside_a_repository(self)
        code, out, err = run("--data", self.folder, "export", "case", "TK-T-03", "--out", tmp / "x")
        self.assertEqual(code, 0, err)
        self.assertIn("objective-T-03.yaml", out)
        self.assertIn(f"E-02 {E2}: not written", out)
        code, out, err = run("--data", self.folder, "export", "case", "T-01", "--out", tmp / "y")
        self.assertEqual(code, 1)
        self.assertIn("built", err)
        self.assertFalse((tmp / "y").exists())


if __name__ == "__main__":
    unittest.main()
