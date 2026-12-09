"""A strategy folder is every file under it (revision 5.1), named and hashed as the family's reader does; a person's decision is a confirmation;
`phase --help` and a catalogue handed in as an input. The HUB checkers cannot see the IDs inside chain/*.toml: what they say of that is held here."""

import hashlib
import json
import os
import sys
import unittest

import phase_support as s
from phase_support import HUB, HUB_THERE, Case, complete, data, item, write
from strat2task import confirm, phase_input
from strat2task.spine import inputs, phasedoc, records, registry
from strat2task.spine.canon import sha256 as canon_sha256


def files_under(folder):
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file() and not p.name.startswith("."))


class WholeTree(Case):
    def setUp(self):
        self.folder = complete(self, "all")
        self.doc = data(self.folder)
        self.row = next(r for r in self.doc["built_from"] if r["name"] == "strategy")

    def test_the_folder_is_named_and_hashed_as_the_reader_does_with_a_member_for_every_file(self):
        theirs = inputs.read_folder(self.folder, registry.default())
        self.assertEqual((self.row["kind"], self.row["sha256"], self.row["members"]), ("folder", theirs.sha256, len(theirs.files)))
        self.assertEqual([name for name, _ in theirs.files], files_under(self.folder))
        self.assertEqual(self.row["members"], 8)                    # roles.toml, 4 chain files, records/confirm.toml and 2 snapshots

    def test_a_file_is_hashed_by_its_bytes_unless_it_is_a_family_record(self):
        hashes = dict(inputs.read_folder(self.folder, registry.default()).files)
        for name in ("roles.toml", "chain/tasks.toml", "records/confirm.toml"):
            self.assertEqual(hashes[name], hashlib.sha256((self.folder / name).read_bytes()).hexdigest(), name)
        snapshot = json.loads((self.folder / "catalogues" / "hunt.json").read_text(encoding="utf-8"))
        self.assertEqual(hashes["catalogues/hunt.json"], canon_sha256(snapshot))

    def test_the_hash_of_the_folder_is_that_of_the_sorted_names_and_file_hashes(self):
        listing = sorted([name, hashlib.sha256((self.folder / name).read_bytes()).hexdigest()] for name in files_under(self.folder)
                         if not name.startswith("catalogues/"))
        listing += [[f"catalogues/{n}.json", canon_sha256(json.loads((self.folder / "catalogues" / f"{n}.json").read_text(encoding="utf-8")))]
                    for n in ("harden", "hunt")]
        self.assertEqual(self.row["sha256"], canon_sha256(sorted(listing)))

    def test_an_item_rests_on_the_folder_and_on_the_hash_of_the_file_its_record_lives_in(self):
        hashes = dict(inputs.read_folder(self.folder, registry.default()).files)
        for ident, name in (("S-01", "strategy.toml"), ("O-02", "objectives.toml"), ("E-01", "effects.toml"), ("T-03", "tasks.toml")):
            self.assertEqual(item(self.doc, ident)["rests_on"], [{"id": ident, "input": self.row["sha256"], "member": hashes[f"chain/{name}"]}], ident)

    def test_a_change_to_one_chain_file_moves_the_folder_and_that_files_members_and_no_other(self):
        before = {i["id"]: i["rests_on"][0]["member"] for i in self.doc["items"] if i.get("rests_on")}
        path = self.folder / "chain" / "tasks.toml"
        path.write_text(path.read_text(encoding="utf-8").replace("Explain who created", "Explain who first created"), encoding="utf-8")
        confirm.add(self.folder, ["T-05"], "a.rivera", "2026-12-12")
        after = data(self.folder)
        moved = {i["id"] for i in after["items"] if i.get("rests_on") and i["rests_on"][0]["member"] != before[i["id"]]}
        self.assertEqual(moved, {"T-01", "T-02", "T-03", "T-04", "T-05"})              # the five tasks live in the one file
        self.assertNotEqual(next(r for r in after["built_from"] if r["name"] == "strategy")["sha256"], self.row["sha256"])

    def test_names_that_start_with_a_dot_and_a_pycache_folder_are_skipped_and_not_counted(self):
        write(self.folder, ".hidden", "x")
        write(self.folder / "__pycache__", "x.pyc", "x")
        write(self.folder / ".git", "config", "x")
        again = next(r for r in data(self.folder)["built_from"] if r["name"] == "strategy")
        self.assertEqual((again["sha256"], again["members"]), (self.row["sha256"], self.row["members"]))

    def test_a_file_that_is_no_record_of_the_family_is_no_fault(self):
        write(self.folder, "notes.txt", "A note that is not a record.\n")
        doc = data(self.folder)
        self.assertEqual((doc["unused"], next(r for r in doc["built_from"] if r["name"] == "strategy")["members"]), ([], self.row["members"] + 1))

    @unittest.skipUnless(HUB_THERE, "HUB is not beside the repository")
    def test_hubs_own_reader_gives_the_same_row(self):
        sys.path.insert(0, str(HUB))
        from hublib import inputs as hub_inputs, registry as hub_registry
        theirs = hub_inputs.read_folder(self.folder, hub_registry.load(s.REGISTRY))
        self.assertEqual((theirs.sha256, theirs.members), (self.row["sha256"], self.row["members"]))

    @unittest.skipUnless(HUB_THERE, "HUB is not beside the repository")
    def test_the_checkers_find_the_built_from_row_and_say_one_thing_only_of_what_the_records_rest_on(self):
        path, _ = s.document(self, [self.folder])
        found = s.lint(path, self.folder)[0]
        self.assertTrue(found)
        self.assertEqual(s.without_known_limit(found), [])
        self.assertEqual(len([p for p in found if "does not hold" in p]), 20)             # ten records, each: its input, and the member it names
        own = phasedoc.check(path, [self.folder], registry=registry.default())
        self.assertEqual(s.without_known_limit(own[0]), [])

    @unittest.skipUnless(HUB_THERE, "HUB is not beside the repository")
    @unittest.expectedFailure
    def test_hubs_check_with_the_inputs_finds_nothing_to_say_of_the_strategy_folder(self):
        """EXPECTED FAILURE, and HUB's to settle: its checker reads a file as a record only where the registry lists its schema, so it cannot
        find S-01 inside chain/strategy.toml and says that the member the item names does not hold it. Revision 5.1 says `rests_on.member` may
        name any file's hash; the checker asks the file to hold the ID."""
        path, _ = s.document(self, [self.folder])
        self.assertEqual(s.lint(path, self.folder)[:2], ([], []))


class Confirming(Case):
    """A hub cannot put a person at a terminal: a person's decision that accepts a record of the chain makes it current in the document."""

    def setUp(self):
        self.folder = complete(self)
        self.path, self.first = s.document(self, [self.folder])

    def decide(self, by, decision="accept", sha=None, name="dec.toml"):
        form = self.person_decision("dec-1", self.first, decision=decision, by=by, item_id="T-05")
        if sha:
            form = form.replace(item(self.first, "T-05")["sha256"], sha)
        return write(self.tmp(), name, form)

    def test_the_command_that_confirms_still_refuses_where_no_person_is_at_a_terminal(self):
        held = (self.folder / "records" / "confirm.toml").read_bytes()
        code, out, err = s.cmd("--data", self.folder, "confirm", "T-05", "--by", "a.rivera", "--date", "2026-12-12")
        self.assertNotEqual(code, 0)
        self.assertIn("terminal", err)
        self.assertEqual((self.folder / "records" / "confirm.toml").read_bytes(), held)

    def test_a_persons_accept_about_a_chain_record_makes_it_current_with_the_decision_as_its_cause(self):
        self.assertEqual((item(self.first, "T-05")["state"], [p["id"] for p in self.first["proposed"]]), ("proposed", ["T-05"]))
        made = self.decide("person:a.rivera")
        path, doc = s.document(self, [self.folder, made, self.path], made_at=s.T2)
        self.assertEqual((item(doc, "T-05")["state"], item(doc, "T-05")["sha256"]), ("current", item(self.first, "T-05")["sha256"]))
        self.assertEqual([(c["item"], c["change"], c["cause"]["kind"], c["cause"]["id"]) for c in doc["changes"]], [("T-05", "added", "decision", "dec-1")])
        self.assertEqual(doc["proposed"], [])
        self.assertEqual([(r["kind"], r["id"], r["effect"]) for r in doc["read"]], [("decision", "dec-1", "applied")])
        self.assertEqual(s.lint_native(path, self.folder, made, self.path)[:2], ([], []))

    def test_a_decision_by_a_model_or_a_persona_counts_for_nothing(self):
        for who in ("model:drafter", "persona:analyst"):
            with self.subTest(who):
                made = self.decide(who)
                path, doc = s.document(self, [self.folder, made, self.path], made_at=s.T2)
                self.assertEqual((item(doc, "T-05")["state"], doc["changes"], [p["id"] for p in doc["proposed"]]), ("proposed", [], ["T-05"]))
                self.assertEqual([(r["id"], r["effect"]) for r in doc["read"]], [("dec-1", "counts-for-nothing")])
                self.assertEqual([(r["name"], r["fault"]) for r in doc["unused"]], [("dec.toml", False)])
                self.assertEqual(s.lint_native(path, self.folder, made, self.path)[:2], ([], []))

    def test_an_accept_of_another_wording_is_stale_and_changes_nothing(self):
        made = self.decide("person:a.rivera", sha="a" * 64)
        path, doc = s.document(self, [self.folder, made, self.path], made_at=s.T2)
        self.assertEqual((item(doc, "T-05")["state"], doc["changes"], [r["effect"] for r in doc["read"]]), ("proposed", [], ["stale"]))

