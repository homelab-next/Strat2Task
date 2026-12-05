import hashlib
import os
import tempfile
import unittest
from pathlib import Path

from strat2task import sources
from strat2task.model import Refused

TEXT = "one\ntwo\nthree\nfour\n"


class Sources(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.folder = self.tmp / "strategy"

    def file(self, name, text=TEXT):
        path = self.tmp / name
        path.write_bytes(text if isinstance(text, bytes) else text.encode("utf-8"))
        return path

    def test_ids_in_argument_order_with_hash_and_size(self):
        manifest = sources.intake(self.folder, [self.file("b.txt", "bee\n"), self.file("a.md")])
        entries = manifest["sources"]
        self.assertEqual([(e["id"], e["name"]) for e in entries], [("S1", "b.txt"), ("S2", "a.md")])
        self.assertEqual(entries[0]["sha256"], hashlib.sha256(b"bee\n").hexdigest())
        self.assertEqual(entries[1]["bytes"], len(TEXT))

    def test_the_same_file_twice_is_one_source(self):
        path = self.file("a.txt")
        self.assertEqual(len(sources.intake(self.folder, [path, path])["sources"]), 1)
        self.assertEqual(len(sources.intake(self.folder, [path])["sources"]), 1)

    def test_a_changed_file_is_a_new_source(self):
        sources.intake(self.folder, [self.file("a.txt")])
        manifest = sources.intake(self.folder, [self.file("a.txt", "other\n")])
        self.assertEqual([e["id"] for e in manifest["sources"]], ["S1", "S2"])

    def test_a_file_that_is_not_utf8_text_is_refused(self):
        for data in (b"\xff\xfe\x00a", b"a\x00b"):
            with self.subTest(data=data), self.assertRaises(Refused):
                sources.intake(self.folder, [self.file("x.txt", data)])

    def test_size_cap_and_links(self):
        sources.intake(self.folder, [self.file("big.txt", "a" * 2_000_000)])
        with self.assertRaises(Refused):
            sources.intake(self.folder, [self.file("over.txt", "a" * 2_000_001)])
        link = self.tmp / "link.txt"
        os.symlink(self.file("real.txt"), link)
        with self.assertRaises(Refused):
            sources.intake(self.folder, [link])

    def test_nothing_is_written_when_one_file_is_refused(self):
        with self.assertRaises(Refused):
            sources.intake(self.folder, [self.file("a.txt"), self.file("x.txt", b"\xff")])
        self.assertFalse((self.folder / "manifest.json").exists())

    def test_a_linked_sources_folder_is_refused(self):
        self.folder.mkdir()
        (self.tmp / "elsewhere").mkdir()
        os.symlink(self.tmp / "elsewhere", self.folder / "sources")
        with self.assertRaises(Refused):
            sources.intake(self.folder, [self.file("a.txt")])
        self.assertEqual(list((self.tmp / "elsewhere").iterdir()), [])

    def test_span(self):
        manifest = sources.intake(self.folder, [self.file("a.txt")])
        self.assertEqual(sources.span(self.folder, manifest, "S1:L3-4"), "three\nfour")
        self.assertEqual(sources.span(self.folder, manifest, "S1:L1"), "one")

    def test_bad_locators(self):
        manifest = sources.intake(self.folder, [self.file("a.txt")])
        for locator in ("S1:L5", "S1:L4-5", "S1:L3-1", "S2:L1", "S1:L0", "S1:R1", "../x:L1", "S1:L1\n", ""):
            with self.subTest(locator=locator), self.assertRaises(Refused):
                sources.span(self.folder, manifest, locator)

    def test_the_stored_copy_is_never_rewritten(self):
        path = self.file("a.txt")
        sources.intake(self.folder, [path])
        stored = list((self.folder / "sources").iterdir())
        self.assertEqual(len(stored), 1)
        stored[0].write_text("tampered\n", encoding="utf-8")
        sources.intake(self.folder, [path])
        self.assertEqual(stored[0].read_text(encoding="utf-8"), "tampered\n")
        with self.assertRaises(Refused):
            sources.span(self.folder, sources.intake(self.folder, [path]), "S1:L1")

    def test_a_manifest_cannot_name_a_path(self):
        manifest = sources.intake(self.folder, [self.file("a.txt")])
        manifest["sources"][0]["id"] = "../../a"
        with self.assertRaises(Refused):
            sources.span(self.folder, manifest, "S1:L1")


if __name__ == "__main__":
    unittest.main()
