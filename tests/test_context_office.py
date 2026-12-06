"""s2t context intake takes .docx, .pptx and .pdf with the library's own readers, and refuses what intake refuses."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import office_files as made
from test_cli_chain import run

from strat2task import context, pdf

REPO = Path(__file__).resolve().parent.parent
SIBLING = REPO.parent / "HUNT"
PARAGRAPHS = [("Resilience plan 2028 (invented example)", "Title"), ("Aims", "Heading1"),
              "Backups of the records system are restored in a test every quarter.", ("Detail", "Heading2"),
              ["A restore is timed.", "The time is written down."]]
SLIDES = [["Offsite review (invented example)"], ["Every restore test has an owner.", "Owners are named yearly."]]


class Taken(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir="/dev/shm" if os.path.isdir("/dev/shm") else None)
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.pack = self.tmp / "pack"
        self.notes = self.tmp / "notes"
        self.notes.mkdir()

    def file(self, name, data):
        path = self.notes / name
        path.write_bytes(data)
        return path

    def intake(self, *files):
        return run("context", "intake", self.pack, *files, "--json")

    def test_a_docx_and_a_pptx_are_read_into_sources(self):
        code, out, err = self.intake(self.file("plan.docx", made.docx(PARAGRAPHS)),
                                     self.file("deck.pptx", made.pptx(SLIDES)))
        self.assertEqual(code, 0, err)
        found = json.loads(out)["data"]
        self.assertEqual([row["id"] for row in found["taken"]], ["S1", "S2"])
        self.assertEqual(found["skipped"], [])
        pack = context.load(self.pack)
        self.assertEqual(pack.problems[0][:25], "the folder has no context")
        self.assertIn("Backups of the records system are restored in a test every quarter.", pack.sources["S1"]["lines"])
        self.assertIn("## Slide 2", pack.sources["S2"]["lines"])
        self.assertEqual(len(pack.sources["S1"]["lines"]), found["taken"][0]["lines"])

    def test_the_same_file_again_adds_nothing(self):
        path = self.file("plan.docx", made.docx(PARAGRAPHS))
        self.intake(path)
        code, out, _ = self.intake(path)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["data"]["taken"], [])
        self.assertIn("already taken in", json.loads(out)["data"]["skipped"][0]["why"])
        self.assertEqual(list(context.load(self.pack).sources), ["S1"])

    def test_pdf_pages_are_numbered_and_a_missing_program_is_said(self):
        where = self.tmp / "bin"
        where.mkdir()
        tool = where / "pdftotext"
        tool.write_text("#!/bin/sh\ncat >/dev/null; printf 'First page.\\n\\fSecond page.\\n\\f'\n", encoding="utf-8")
        tool.chmod(0o755)
        path = self.file("a.pdf", b"%PDF-1.4 invented")
        with mock.patch.dict(os.environ, {"PATH": f"{where}{os.pathsep}/usr/bin{os.pathsep}/bin"}):
            code, out, err = self.intake(path)
        self.assertEqual(code, 0, err)
        self.assertEqual(context.load(self.pack).sources["S1"]["lines"],
                         ["## Page 1", "First page.", "", "## Page 2", "Second page."])
        other = self.tmp / "other"
        with mock.patch.object(shutil, "which", return_value=None):
            code, out, _ = run("context", "intake", other, self.file("b.pdf", b"%PDF-1.4 x"), "--json")
        self.assertEqual(code, 0)
        self.assertIn("pdftotext is not on this machine", json.loads(out)["data"]["skipped"][0]["why"])
        self.assertFalse((other / "sources").exists())

    def test_what_intake_refuses_is_refused_in_its_words(self):
        bomb = '<!DOCTYPE w [<!ENTITY a "aaaaaaaaaa">]>'
        hostile = [("d.docx", made.docx(["x"], head=bomb)),
                   ("p.docx", made.docx(["x"], {"../evil.xml": "<x/>"})),
                   ("e.docx", made.docx(["x"], {"word/_rels/document.xml.rels":
                                                 made.rels(("rId1", "oleObject", "http://192.0.2.1/x", True))})),
                   ("z.docx", b"not a zip"), ("n.docx", made.zipped({"other.xml": "<x/>"})),
                   ("b.docx", made.zipped({"word/document.xml": "<unclosed>"})),
                   ("m.docx", made.zipped({"word/document.xml": "<x/>"}, zipfile.ZIP_LZMA)),
                   ("empty.docx", made.docx([]))]
        strategy = self.tmp / "strategy"
        for name, data in hostile:
            with self.subTest(name=name):
                path = self.file(name, data)
                code, _, said = run("--data", strategy, "intake", path)
                self.assertEqual(code, 1)
                code, out, _ = run("context", "intake", self.pack, path, "--json")
                self.assertEqual(code, 0)
                row = json.loads(out)["data"]["skipped"][0]
                self.assertEqual(f"refused: {row['why']}", said.strip())
        self.assertFalse((self.pack / "sources").exists())

    def test_a_refused_file_does_not_stop_the_others(self):
        code, out, _ = self.intake(self.file("bad.docx", b"not a zip"), self.file("plan.docx", made.docx(PARAGRAPHS)))
        found = json.loads(out)["data"]
        self.assertEqual((code, [r["id"] for r in found["taken"]], len(found["skipped"])), (0, ["S1"], 1))

    @unittest.skipUnless(SIBLING.is_dir(), "the sibling HUNT folder is not here")
    def test_hunt_reads_what_was_taken_in_with_the_same_hash_and_lines(self):
        self.intake(self.file("plan.docx", made.docx(PARAGRAPHS)))
        ours = context.load(self.pack).sources["S1"]
        script = ("import json,sys; sys.path.insert(0, sys.argv[1]); from attackhunt import context;"
                  "s = context.load(sys.argv[2]).sources['S1']; print(json.dumps([s['sha256'], len(s['lines'])]))")
        done = subprocess.run([sys.executable, "-I", "-c", script, str(SIBLING), str(self.pack)], capture_output=True,
                              text=True, env={"PYTHONDONTWRITEBYTECODE": "1"})
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout), [ours["sha256"], len(ours["lines"])])


if __name__ == "__main__":
    unittest.main()
