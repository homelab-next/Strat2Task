"""Many documents per level: described, replaced by new versions, or only linked."""

import json
import tempfile
import unittest
from pathlib import Path

import support
from test_cli_chain import at_terminal, run

from strat2task import documents, sources, status
from strat2task.chain import Chain
from strat2task.model import Refused

MOVED = "Security strategy 2028\n\nA new first paragraph.\n\n" + "".join(support.SOURCE.splitlines(True)[2:])
REWORDED = MOVED.replace("found within 24 hours", "found within one day")


class Base(unittest.TestCase):
    def setUp(self):
        self.folder = support.confirm_example(support.folder_in(self))

    def intake(self, text, **fields):
        path = self.folder.parent / "originals" / f"new-{len(text)}.txt"
        path.write_text(text, encoding="utf-8")
        sources.intake(self.folder, [path], **fields)
        return sources.load_manifest(self.folder)["sources"][-1]["id"]

    def state(self, rid):
        chain = Chain(self.folder)
        return status.of(chain, status.records(self.folder), rid), chain.sha256(rid)

    def every_state(self):
        return {rid: self.state(rid) for rid in Chain(self.folder).ids()}

    def stale(self):
        return [(g["task"], g["wanted"]) for g in support.resolved(self.folder)[3] if g["type"] == "stale-source"]


class Manifest(Base):
    def test_a_version_one_manifest(self):
        path = self.folder / "manifest.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["schema"] = "s2t-sources/1"
        data["sources"] = [{k: e[k] for k in ("id", "name", "sha256", "bytes", "lines")} for e in data["sources"]]
        path.write_text(json.dumps(data), encoding="utf-8")
        before = path.read_bytes()
        (entry,) = sources.load_manifest(self.folder)["sources"]
        self.assertEqual((entry["level"], entry.get("authority"), entry["text"]), ("unstated", None, True))
        self.assertEqual(Chain(self.folder).problems, [])
        self.assertEqual(path.read_bytes(), before)
        documents.set(self.folder, "S1", authority=7)
        written = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual((written["schema"], written["sources"][0]["authority"]), ("s2t-sources/2", 7))

    def test_metadata_changes_no_hash_and_no_status(self):
        before = self.every_state()
        documents.set(self.folder, "S1", level="strategic", title="Security strategy", version="2", authority=9,
                      issued="2026-11-01")
        self.assertEqual(sources.load_manifest(self.folder)["sources"][0]["title"], "Security strategy")
        self.assertEqual(self.every_state(), before)

    def test_refused(self):
        self.intake(MOVED)
        documents.set(self.folder, "S2", replaces="S1")
        for sid, fields in (("S1", {"replaces": "S9"}), ("S1", {"replaces": "S1"}), ("S1", {"replaces": "S2"}),
                            ("S9", {"authority": 5}), ("S1", {"authority": 10}), ("S1", {"authority": 0}),
                            ("S1", {"level": "global"}), ("S1", {"issued": "soon"}), ("S1", {"title": "t" * 121}),
                            ("S1", {"title": "see files.example.com"}), ("S1", {"sha256": "0" * 64})):
            before = (self.folder / "manifest.json").read_bytes()
            with self.subTest(sid=sid, fields=fields):
                with self.assertRaises(Refused):
                    documents.set(self.folder, sid, **fields)
                self.assertEqual((self.folder / "manifest.json").read_bytes(), before)

    def test_a_linked_document(self):
        sid = documents.add_link(self.folder, "a shelf in the planning room", "tactical", "Watch plan")
        self.assertEqual(documents.state(sources.load_manifest(self.folder), sid), "not brought in")
        self.assertEqual(Chain(self.folder).problems, [])
        data = support.example()
        support.record(data["chain"], "E-02")["ref"] = [sid]
        support.rewrite(self.folder, data["chain"])
        self.assertEqual(Chain(self.folder).problems, [])
        wanted = f"referring to {sid} (not brought in, not checked)"
        self.assertIn(wanted, documents.notes(Chain(self.folder), "E-02"))
        for argv in (["trace", "E-02"], ["get", "E-02"]):
            self.assertIn(wanted, run("--data", self.folder, *argv)[1])
        support.record(data["chain"], "O-01")["at"] = [f"{sid}:L1"]
        support.record(data["chain"], "E-02")["ref"] = ["S9"]
        support.rewrite(self.folder, data["chain"])
        found = Chain(self.folder).problems
        self.assertTrue(any("O-01" in p and sid in p and "not brought in" in p for p in found), found)
        self.assertTrue(any("E-02" in p and "ref" in p for p in found), found)

    def test_levels_and_the_commands(self):
        code, out, _ = run("--data", self.folder, "documents")
        self.assertEqual(code, 0)
        self.assertIn("operational: no document", out)
        self.assertIn("S1", out)
        original = self.folder.parent / "originals" / "plan.txt"
        original.write_text("A plan.\n", encoding="utf-8")
        self.assertEqual(at_terminal("--data", self.folder, "intake", original, "--level", "operational", "--title",
                                     "Plan", "--authority", "4", "--by", "a.rivera")[0], 0)
        self.assertEqual(at_terminal("--data", self.folder, "document", "S2", "--authority", "6", "--by",
                                     "a.rivera")[0], 0)
        self.assertEqual(run("--data", self.folder, "document", "add", "--link", "the shared shelf", "--level",
                             "tactical", "--title", "Watch plan")[0], 0)
        found = {row["level"]: [d["id"] for d in row["documents"]] for row in documents.listing(Chain(self.folder))}
        self.assertEqual((found["operational"], found["tactical"], found["strategic"]), (["S2"], ["S3"], []))
        self.assertEqual(sources.load_manifest(self.folder)["sources"][1]["authority"], 6)
        json.dumps(documents.listing(Chain(self.folder)))

    def test_a_strategy_cited_from_a_tactical_document_is_a_warning(self):
        documents.set(self.folder, "S1", level="tactical")
        chain = Chain(self.folder)
        self.assertEqual(chain.problems, [])
        self.assertTrue(any(w.startswith("S-01:") and "level-mismatch" in w for w in chain.warnings), chain.warnings)

    def test_thirty_documents_at_one_level(self):
        for number in range(30):
            self.intake(f"Document {number}.\n" + "x\n" * number, level="tactical")
        self.assertEqual(Chain(self.folder).problems, [])
        found = {row["level"]: len(row["documents"]) for row in documents.listing(Chain(self.folder))}
        self.assertEqual(found["tactical"], 30)


class Versions(Base):
    def test_words_that_moved_are_carried(self):
        before = self.every_state()
        old = (self.folder / "sources" / "S1.txt").read_bytes()
        self.intake(MOVED, replaces="S1")
        self.assertEqual(self.stale(),
                         [("O-01", "S1"), ("S-01", "S1")])
        found = documents.recite(Chain(self.folder))
        self.assertEqual([(f["id"], f["from"], f["to"]) for f in found],
                         [("S-01", "S1:L3", "S2:L5"), ("O-01", "S1:L6", "S2:L8")])
        documents.recite_write(self.folder, found)
        chain = Chain(self.folder)
        self.assertEqual((chain.problems, chain.record("S-01")["at"]), ([], ["S2:L5"]))
        self.assertEqual(self.every_state(), before)
        self.assertEqual(self.stale(), [])
        self.assertEqual(documents.state(chain.manifest, "S1"), "superseded by S2")
        self.assertEqual((self.folder / "sources" / "S1.txt").read_bytes(), old)

    def test_reworded_words_are_not_carried(self):
        before = self.every_state()
        self.intake(REWORDED, replaces="S1")
        found = documents.recite(Chain(self.folder))
        self.assertEqual([f["to"] for f in found if f["id"] == "O-01"], [None])
        documents.recite_write(self.folder, found)
        self.assertEqual(Chain(self.folder).problems, [])
        self.assertEqual(self.every_state(), before)
        self.assertEqual(self.stale(), [("O-01", "S1")])
        self.assertIn("cites a superseded version", documents.notes(Chain(self.folder), "O-01"))

    def test_a_hand_edited_recite_record_cannot_move_a_quote_to_other_words(self):
        self.intake(MOVED, replaces="S1")
        (self.folder / "records").mkdir(exist_ok=True)
        (self.folder / "records" / "recite.toml").write_text(
            '[[recite]]\nid = "O-01"\nfrom = "S1:L6"\nto = "S2:L3"\n', encoding="utf-8")
        chain = Chain(self.folder)
        self.assertEqual((chain.problems, chain.record("O-01")["at"]), ([], ["S1:L6"]))


if __name__ == "__main__":
    unittest.main()
