"""`s2t catalogue --json` (a library-catalogue/1 of the chain's records), `s2t issue new` (the family's form) and the check of a
phase-outcome/1 beside s2t-outcome/1."""

import contextlib
import io
import json
import unittest

import phase_support as s
import support
from phase_support import Case, complete, item, write
from strat2task import catalogue, cli, confirm, outcome
from strat2task.model import sha256
from strat2task.spine import phasedoc, records


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main([str(a) for a in argv])
    return code, out.getvalue(), err.getvalue()


class Catalogue(Case):
    def setUp(self):
        self.folder = complete(self)

    def doc(self):
        code, out, err = run("--data", self.folder, "catalogue", "--json")
        self.assertEqual((code, err), (0, ""))
        return json.loads(out)

    def test_it_is_a_library_catalogue_of_the_chains_records_that_the_snapshot_reading_accepts(self):
        doc = self.doc()
        self.assertEqual((doc["schema"], doc["library"], sorted(doc)), ("library-catalogue/1", "s2t", ["content_sha256", "items", "library", "schema", "version", "vocab"]))
        self.assertEqual([i["id"] for i in doc["items"]], ["S-01", "O-01", "O-02", "E-01", "E-02", "T-01", "T-02", "T-03", "T-04", "T-05"])
        for one in doc["items"]:
            self.assertEqual(sorted(one), ["id", "kind", "sections", "sha256", "state", "status", "title"])
            self.assertEqual(one["kind"], {"S": "strategy", "O": "objective", "E": "effect", "T": "task"}[one["id"][0]])
            self.assertRegex(one["sha256"], "[0-9a-f]{64}")
        self.assertEqual({i["id"]: (i["state"], i["status"]) for i in doc["items"]}["T-05"], ("suggested", "proposed"))
        self.assertEqual({i["id"]: (i["state"], i["status"]) for i in doc["items"]}["T-01"], ("confirmed", "confirmed"))
        named = {k: v for k, v in doc.items() if k != "content_sha256"}
        named["library"] = "hunt"                  # the one thing the reader that takes a sibling's snapshot refuses: its own name
        self.assertEqual(catalogue.problems({**named, "content_sha256": sha256(named)}), [])
        self.assertEqual(doc["content_sha256"], sha256({k: v for k, v in doc.items() if k not in ("content_sha256", "taken")}))

    def test_the_item_hash_is_content_only_so_confirming_makes_no_pointer_stale(self):
        before = self.doc()
        confirm.add(self.folder, ["T-05"], "a.rivera", "2026-12-12")
        after = self.doc()
        one = lambda doc, ident: next(i for i in doc["items"] if i["id"] == ident)
        self.assertEqual(one(before, "T-05")["sha256"], one(after, "T-05")["sha256"])
        self.assertEqual([one(before, "T-05")["state"], one(after, "T-05")["state"]], ["suggested", "confirmed"])
        self.assertEqual({i["id"]: i["sha256"] for i in before["items"]}, {i["id"]: i["sha256"] for i in after["items"]})
        tasks = self.folder / "chain" / "tasks.toml"
        tasks.write_text(tasks.read_text(encoding="utf-8").replace("Explain who created", "Explain who first created"), encoding="utf-8")
        changed = self.doc()
        self.assertNotEqual(one(after, "T-05")["sha256"], one(changed, "T-05")["sha256"])
        self.assertEqual(one(after, "T-01")["sha256"], one(changed, "T-01")["sha256"])

    def test_the_same_chain_gives_the_same_bytes_and_a_chain_that_fails_is_not_served(self):
        self.assertEqual(run("--data", self.folder, "catalogue"), run("--data", self.folder, "catalogue", "--json"))
        (self.folder / "chain" / "tasks.toml").write_text("not = [toml", encoding="utf-8")
        code, out, _ = run("--data", self.folder, "catalogue", "--json")
        self.assertEqual(code, 1)
        self.assertFalse(json.loads(out)["ok"])


class Issue(Case):
    def test_the_blank_form_is_the_familys_phase_issue(self):
        code, out, _ = run("issue", "new")
        self.assertEqual(code, 0)
        self.assertEqual(out, records.form("issue"))
        self.assertIn('schema = "phase-issue/1"', out)

    def test_it_is_filled_with_what_is_known_of_the_document_and_the_item(self):
        path, doc = s.document(self, [complete(self)])
        code, out, _ = run("issue", "new", path, "T-02")
        self.assertEqual(code, 0)
        record = records.read(out)[0]
        self.assertEqual(record["item"], {"library": "s2t", "id": "T-02", "sha256": item(doc, "T-02")["sha256"]})
        self.assertEqual(record["phase"], "s2t")
        self.assertIn("kind = \"\"", out)
        self.assertEqual(record["id"], records.ready_id("iss-", "s2t", "T-02", item(doc, "T-02")["sha256"]))        # E9: the form fills in its own ID
        self.assertRegex(record["id"], r"iss-[0-9a-f]{8}")
        self.assertEqual(record["item"]["sha256"], item(doc, "T-02")["sha256"])
        got = json.loads(run("issue", "new", path, "T-02", "--json")[1])
        self.assertEqual((got["schema"], got["ok"], got["data"]["schema"]), ("library-answer/1", True, "phase-issue/1"))
        self.assertEqual(got["data"]["text"], out)

    def test_a_filled_issue_is_checked_by_the_familys_form(self):
        path, doc = s.document(self, [complete(self)])
        form = run("issue", "new", path, "T-02")[1].replace('kind = ""', 'kind = "unclear"').replace('what = ""', 'what = "Which groups?"').replace(
            'by = "person:"', 'by = "person:operator"').replace('made_at = ""', f'made_at = "{s.T2}"')
        self.assertEqual(records.problems(records.read(form)[0]), [])

    def test_an_item_the_document_does_not_have_is_exit_2_with_the_nearest(self):
        path, _ = s.document(self, [complete(self)])
        code, out, err = run("issue", "new", path, "T-99")
        self.assertEqual(code, 2)
        self.assertIn("nearest", err)
        self.assertEqual(run("issue", "new", path, "T-99", "--json")[0], 2)
        self.assertEqual(run("issue", "new", "no-such-file.md")[0], 1)
        self.assertEqual(run("issue", "new", path.parent / "x" / "y.md")[0], 1)
        self.assertEqual(run("issue", "new", "--json")[0], 0)

    def test_an_item_needs_its_document(self):
        self.assertEqual(run("issue", "new", "no-such-file.md", "T-01")[0], 1)


class Outcome(Case):
    def setUp(self):
        self.folder = support.folder_in(self)
        self.path, self.doc = s.document(self, [self.folder])

    def phase_outcome(self, library="s2t", result="done"):
        form = records.form("outcome", library=library, id="T-01", sha256=item(self.doc, "T-01")["sha256"], document=self.doc["sha256"])
        return form.replace('result = ""', f'result = "{result}"').replace('by = "person:"', 'by = "person:operator"').replace(
            'made_at = ""', f'made_at = "{s.T2}"')

    def test_a_phase_outcome_is_read_beside_an_s2t_outcome(self):
        file = write(self.tmp(), "outcome.toml", self.phase_outcome())
        self.assertEqual(run("--data", self.folder, "outcome", "check", file), (0, "clean\n", ""))
        self.assertEqual(run("--data", self.folder, "outcome", "check", write(self.tmp(), "o.toml", self.phase_outcome(result="maybe")))[0], 1)
        self.assertEqual(run("--data", self.folder, "outcome", "check", write(self.tmp(), "o.toml", self.phase_outcome(library="hunt")))[0], 1)

    def test_an_s2t_outcome_is_checked_as_it_was(self):
        code, blank, _ = run("--data", self.folder, "outcome", "new", "T-01")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(blank)["schema"], "s2t-outcome/1")

    def test_a_phase_outcome_in_the_outcomes_folder_is_not_a_run_and_breaks_nothing(self):
        where = self.folder / "records" / "outcomes"
        where.mkdir(parents=True)
        (where / "family.json").write_text(json.dumps(records.read(self.phase_outcome())[0]), encoding="utf-8")
        self.assertEqual(run("--data", self.folder, "check")[:2], (0, "clean\n"))
        self.assertEqual(outcome.read(self.folder), ([], []))
        (where / "family.json").write_text(json.dumps({**records.read(self.phase_outcome())[0], "result": "maybe"}), encoding="utf-8")
        found, wrong = outcome.read(self.folder)
        self.assertEqual((found, len(wrong)), ([], 1))


class Help(Case):
    def test_phase_help_prints_usage_exits_0_and_makes_nothing(self):
        here = self.tmp()
        for words in (["--help"], ["-h"], ["--help", "--out", here], [here, "--help", "--made-at", s.T1]):
            with self.subTest(words):
                code, out, err = run("phase", *words)
                self.assertEqual((code, err), (0, ""))
                self.assertTrue(out.startswith("usage: s2t phase [INPUT ...]"))
                self.assertIn("--catalogue F", out)
                self.assertEqual(list(here.iterdir()), [])
        self.assertEqual(s.cmd("phase", "--help")[:2], (0, out))

    def test_a_catalogue_handed_in_by_its_path_is_an_input_and_the_older_spelling_gives_the_same_bytes(self):
        folder = complete(self, "all")
        snap = folder / "catalogues" / "hunt.json"
        loose = write(self.tmp(), "hunt.json", snap.read_text(encoding="utf-8"))
        base = s.inproc(folder, "--made-at", s.T1)
        by_path, by_flag = s.inproc(folder, loose, "--made-at", s.T1), s.inproc(folder, "--made-at", s.T1, "--catalogue", loose)
        self.assertEqual(by_path, by_flag)
        self.assertEqual((by_path[0], base[0]), (0, 0))
        doc = json.loads(s.inproc(folder, loose, "--made-at", s.T1, "--json")[1])
        self.assertIn(("hunt.json", "catalogue"), {(r["name"], r["kind"]) for r in doc["built_from"]})
        self.assertEqual([r for r in doc["unused"] if r["fault"]], [])


class Describe(Case):
    def test_describe_says_the_revision_the_phase_the_new_commands_and_the_schemas(self):
        said = json.loads(run("describe", "--json")[1])
        self.assertEqual((said["part17_revision"], said["part17_patch"]), (6, 1))
        self.assertEqual((phasedoc.REVISION, phasedoc.PATCH), (6, 1))
        self.assertEqual({"phase", "catalogue", "issue new"} - {c["name"] for c in said["commands"]}, set())
        for schema in ("phase-document/1", "library-catalogue/1", "s2t-record/1", "phase-outcome/1", "phase-issue/1", "phase-proposal/1", "phase-decision/1"):
            self.assertIn(schema, said["schemas"])
        self.assertEqual(said["schemas"]["library-catalogue/1"]["hash"], {"field": "content_sha256", "without": ["content_sha256", "taken"]})
        self.assertEqual(set(said["phase"]), {"inputs", "item_kinds", "id_shape", "same_thing", "catalogues", "siblings", "reference_content", "case_work",
                                              "complete_input", "also_takes", "registry_kinds", "measure", "concerns", "kinds", "decisions"})
        self.assertEqual(said["phase"]["kinds"], [{"kind": "strategy", "acts": False}, {"kind": "objective", "acts": False},
                                                  {"kind": "effect", "acts": False}, {"kind": "task", "acts": True}, {"kind": "word", "acts": False}])
        self.assertEqual(said["phase"]["siblings"], [])
        self.assertEqual(said["snapshots"]["libraries"], ["hunt", "clear", "case", "path", "harden"])
        self.assertIn("learn", said["snapshots"]["readable"])


if __name__ == "__main__":
    unittest.main()
