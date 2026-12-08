"""The examples are made BY RUNNING the library (examples/make.py) and compared, byte for byte, with the committed ones; every document
passes the independent checker; the first fits two screens; the second cycle changes almost nothing."""

import json
import subprocess
import sys
import unittest

import phase_support as s
from phase_support import HUB_THERE, REPO, Case, HUB
from strat2task.spine import phasedoc, registry

EXAMPLES = REPO / "examples"
DOCS = {"cycle1": "S2T_20261210T090000Z.md", "guidance": "S2T_20261212T090000Z.md", "cycle2": "S2T_20261217T090000Z.md"}


def files(root):
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())


class Made(Case):
    def test_the_examples_made_again_are_the_committed_ones_byte_for_byte(self):
        work = self.tmp()
        done = subprocess.run([sys.executable, "-B", str(EXAMPLES / "make.py"), str(work)], capture_output=True, cwd=REPO, timeout=300)
        self.assertEqual(done.returncode, 0, done.stderr.decode("utf-8"))
        for part in DOCS:
            with self.subTest(part):
                self.assertEqual(files(work / part), files(EXAMPLES / part))
                for name in files(work / part):
                    self.assertEqual((work / part / name).read_bytes(), (EXAMPLES / part / name).read_bytes(), name)

    def test_make_refuses_a_folder_that_holds_examples_already(self):
        done = subprocess.run([sys.executable, "-B", str(EXAMPLES / "make.py"), str(EXAMPLES)], capture_output=True, cwd=REPO, timeout=300)
        self.assertNotEqual(done.returncode, 0)


class Documents(Case):
    def doc(self, part):
        return phasedoc.parse(EXAMPLES / part / DOCS[part])[0]

    def test_cycle_1_is_whole_and_fits_two_screens(self):
        doc = self.doc("cycle1")
        text = (EXAMPLES / "cycle1" / DOCS["cycle1"]).read_text(encoding="utf-8")
        self.assertEqual((doc["gaps"], doc["changes"], doc["proposed"], doc["unused"]), ([], [], [], []))
        self.assertEqual(len([i for i in doc["items"] if i["kind"] != "word"]), 10)
        self.assertLessEqual(phasedoc.screens(text), 2)
        self.assertEqual(phasedoc.check(EXAMPLES / "cycle1" / DOCS["cycle1"], registry=registry.default()), ([], []))

    def test_the_concerns_name_items_the_real_catalogues_hold_and_one_that_cannot_be_checked(self):
        doc = self.doc("cycle1")
        said = {i["id"]: i["detail"] for i in doc["items"] if i.get("detail")}
        self.assertIn("hunt:T1053.005", said["T-01"])
        self.assertIn("harden:M1018", said["T-03"])
        self.assertEqual([a["id"] for a in doc["assumptions"]], ["ASM-concerns-clear"])        # no clear catalogue was handed in

    @unittest.skipUnless((REPO.parent / "HUNT").is_dir() and (REPO.parent / "HARDEN").is_dir(), "HUNT and HARDEN are not beside the repository")
    def test_those_ids_are_ones_the_real_siblings_hold(self):
        for folder, module, ids in (("HUNT", "attackhunt", {"T1053.005", "T1003.001"}), ("HARDEN", "attackharden", {"M1018"})):
            done = subprocess.run([sys.executable, "-B", "-m", module, "catalogue", "--json"], capture_output=True, cwd=REPO.parent / folder,
                                  timeout=300, env={"PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(REPO.parent / folder)})
            held = {i["id"] for i in json.loads(done.stdout)["items"]}
            self.assertLessEqual(ids, held, module)

    def test_the_guidance_example_shows_the_degraded_path_with_its_gaps_and_what_waits_for_a_person(self):
        doc = self.doc("guidance")
        self.assertEqual({i["id"]: i["state"] for i in doc["items"] if i["kind"] != "word"},
                         {"S-01": "current", "O-01": "current", "E-01": "proposed", "T-02": "current", "T-03": "proposed"})
        self.assertEqual({"GAP-lines-guidance.txt", "GAP-role-T-02", "GAP-mop-T-02", "GAP-concerns-T-02", "GAP-level-effect"} - {g["id"] for g in doc["gaps"]}, set())
        self.assertEqual([(r["kind"], r["id"]) for r in doc["for_a_person"] if r["kind"] == "proposal"], [("proposal", "E-01"), ("proposal", "T-03")])
        self.assertEqual(doc["changes"], [])

    def test_cycle_2_changes_almost_nothing(self):
        first, second = self.doc("cycle1"), self.doc("cycle2")
        same = [i["id"] for i in second["items"] if i["id"] in {j["id"]: j for j in first["items"]} and i["sha256"] == {j["id"]: j for j in first["items"]}[i["id"]]["sha256"]]
        self.assertEqual(len(same), len(first["items"]))             # every item keeps its hash: one is retired, which the hash does not cover
        self.assertEqual({i["id"] for i in second["items"] if i["state"] != "current"}, {"T-05"})
        self.assertEqual([(c["item"], c["change"], c["cause"]["kind"]) for c in second["changes"]], [("T-05", "retired", "decision")])
        self.assertEqual([(p["id"], p["item"]) for p in second["proposed"]], [("P-E-01-PRP-0001", "E-01")])
        self.assertEqual(second["revised_from"]["sha256"], first["sha256"])
        self.assertEqual([r["name"] for r in second["unused"]], [])

    @unittest.skipUnless(HUB_THERE, "HUB is not beside the repository")
    def test_every_example_passes_the_independent_checker_alone_and_with_its_inputs(self):
        cycle1, guidance, cycle2 = (EXAMPLES / n for n in ("cycle1", "guidance", "cycle2"))
        flat = s.exported(self, cycle1 / "strategy")
        checks = [(cycle1 / DOCS["cycle1"], [flat]), (guidance / DOCS["guidance"], [guidance / "guidance.txt", guidance / "proposals"]),
                  (cycle2 / DOCS["cycle2"], [cycle1 / DOCS["cycle1"], cycle2 / "LEARN_20261216T090000Z.md", cycle2 / "decision.toml"])]
        for path, inputs in checks:
            with self.subTest(path.name):
                for found in (s.lint(path), s.lint(path, *inputs)):
                    self.assertEqual(found[0], [], found[2])
                    self.assertEqual([n for n in found[1] if "screen lines" not in n], [], found[2])      # the degraded one is long: a note
                    self.assertEqual(len(found[1]), 1 if path.parent.name == "guidance" else 0)

    def test_the_line_counts_of_the_documents(self):
        counts = {part: len((EXAMPLES / part / DOCS[part]).read_text(encoding="utf-8").splitlines()) for part in DOCS}
        self.assertEqual(counts, {"cycle1": 67, "guidance": 114, "cycle2": 93})


if __name__ == "__main__":
    unittest.main()
