"""intake of .docx, .pptx and .pdf: the text is taken out, bounded, kept beside the original's hash and untrusted."""

import hashlib
import os
import shutil
import stat
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import office_files as made
from test_cli_chain import run

from strat2task import office, pdf, sources
from strat2task.model import Refused

PARAGRAPHS = [("Resilience plan 2028 (invented example)", "Title"), ("Aims", "Heading1"),
              "Backups of the records system are restored in a test every quarter.", ("Detail", "Heading2"),
              ["A restore is timed.", "The time is written down."]]
DOCX_TEXT = """# Resilience plan 2028 (invented example)

# Aims
Backups of the records system are restored in a test every quarter.

## Detail
A restore is timed.
The time is written down.
"""
SLIDES = [["Offsite review (invented example)"], ["Every restore test has an owner.", "Owners are named yearly."]]


class Intake(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.folder = self.tmp / "strategy"

    def file(self, name, data):
        path = self.tmp / name
        path.write_bytes(data)
        return path

    def intake(self, name, data, *more):
        return run("--data", self.folder, "intake", self.file(name, data), *more)

    def stored(self, source_id):
        return (self.folder / "sources" / f"{source_id}.txt").read_text(encoding="utf-8")

    def refused(self, name, data, *words):
        code, _, err = self.intake(name, data)
        self.assertEqual(code, 1, err)
        for word in words:
            self.assertIn(word, err)
        self.assertEqual(sources.load_manifest(self.folder)["sources"], [])
        self.assertFalse((self.folder / "sources").exists() and list((self.folder / "sources").iterdir()))

    def test_docx_keeps_headings_and_the_original_s_hash(self):
        data = made.docx(PARAGRAPHS)
        code, _, err = self.intake("plan.docx", data)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.stored("S1"), DOCX_TEXT)
        entry = sources.load_manifest(self.folder)["sources"][0]
        self.assertEqual((entry["name"], entry["format"], entry["original_sha256"], entry["original_bytes"]),
                         ("plan.docx", "docx", hashlib.sha256(data).hexdigest(), len(data)))
        self.assertEqual(entry["sha256"], hashlib.sha256(DOCX_TEXT.encode()).hexdigest())
        self.assertEqual(sources.span(self.folder, sources.load_manifest(self.folder), "S1:L4"),
                         "Backups of the records system are restored in a test every quarter.")

    def test_pptx_numbers_the_slides_in_the_order_shown(self):
        code, _, err = self.intake("review.pptx", made.pptx(SLIDES, notes={2: ["Said by the chair."]}))
        self.assertEqual(code, 0, err)
        self.assertEqual(self.stored("S1"), "## Slide 1\nOffsite review (invented example)\n\n## Slide 2\n"
                         "Every restore test has an owner.\nOwners are named yearly.\n### Notes of slide 2\n"
                         "Said by the chair.\n")

    def test_the_same_again_adds_nothing_and_a_changed_original_is_a_new_source(self):
        first = made.docx(PARAGRAPHS)
        self.assertEqual(self.intake("plan.docx", first)[0], 0)
        self.assertEqual(self.intake("plan.docx", first)[0], 0)
        self.assertEqual(len(sources.load_manifest(self.folder)["sources"]), 1)
        # the same words in another file: the citations are the same, so nothing is added
        self.assertEqual(self.intake("plan.docx", made.docx(PARAGRAPHS, {"docProps/x.xml": "<x/>"}))[0], 0)
        self.assertEqual(len(sources.load_manifest(self.folder)["sources"]), 1)
        code, out, _ = self.intake("plan.docx", made.docx([*PARAGRAPHS, "A new line."]))
        self.assertEqual(code, 0)
        self.assertEqual(len(sources.load_manifest(self.folder)["sources"]), 2)
        self.assertIn("S2 has the name of S1 and other content", out)
        self.assertEqual(self.stored("S1"), DOCX_TEXT)

    def test_what_a_hostile_package_may_not_hold(self):
        bomb = '<!DOCTYPE w [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;">]>'
        self.refused("d.docx", made.docx(["x"], head=bomb), "DTD")
        utf16 = made.document_xml(["x"], bomb).replace("UTF-8", "UTF-16").encode("utf-16")
        self.refused("u.docx", made.zipped({"word/document.xml": utf16}), "DTD")
        for name in ("../evil.xml", "/evil.xml", "word\\..\\evil.xml", "c:/evil.xml", "word/./x.xml"):
            with self.subTest(name=name):
                self.refused("p.docx", made.docx(["x"], {name: "<x/>"}), "path")
        for kind in ("attachedTemplate", "oleObject", "image"):
            with self.subTest(kind=kind):
                outside = made.rels(("rId1", kind, "http://192.0.2.1/x", True))
                self.refused("e.docx", made.docx(["x"], {"word/_rels/document.xml.rels": outside}), "outside")
        escaping = made.rels(("rId1", "slide", "../../../etc/passwd", False))
        self.refused("s.pptx", made.pptx([["x"]], extra={"ppt/_rels/presentation.xml.rels": escaping}), "outside")
        self.refused("z.docx", b"not a zip", "not a")
        self.refused("n.docx", made.zipped({"other.xml": "<x/>"}), "word/document.xml")
        self.refused("b.docx", made.zipped({"word/document.xml": "<unclosed>"}), "XML")
        self.refused("m.docx", made.zipped({"word/document.xml": "<x/>"}, zipfile.ZIP_LZMA), "compression")

    def test_a_web_link_in_the_text_is_not_followed_and_not_refused(self):
        link = made.rels(("rId1", "hyperlink", "https://example.org/", True))
        code, _, err = self.intake("h.docx", made.docx(["A line."], {"word/_rels/document.xml.rels": link}))
        self.assertEqual(code, 0, err)

    def test_the_bounds(self):
        data = made.docx(["x" * 1000])
        for name, value, word in (("MAX_ORIGINAL", 100, "over 100 bytes"), ("MAX_ENTRIES", 0, "entries"),
                                  ("MAX_PART", 500, "uncompressed"), ("MAX_UNPACKED", 500, "uncompressed"),
                                  ("MAX_DEPTH", 2, "nested")):
            with self.subTest(name=name), mock.patch.object(office, name, value):
                self.refused("big.docx", data, word)
        with mock.patch.object(sources, "MAX_SOURCE", 100):
            self.refused("long.docx", data, "text")
        self.refused("empty.docx", made.docx([]), "no text")

    def test_control_characters_of_the_text_do_not_pass(self):
        code, _, err = self.intake("c.docx", made.docx(["one\u202etwo\u2028three"]))
        self.assertEqual(code, 0, err)
        self.assertEqual(self.stored("S1"), "one two three\n")

    # -- PDF, with the program of the machine or none ---------------------------------------------------------------

    def tool(self, script):
        where = self.tmp / "bin"
        where.mkdir(exist_ok=True)
        path = where / "pdftotext"
        path.write_text(f"#!/bin/sh\n{script}\n", encoding="utf-8")
        path.chmod(path.stat().st_mode | stat.S_IXUSR)
        return mock.patch.dict(os.environ, {"PATH": f"{where}{os.pathsep}/usr/bin{os.pathsep}/bin"})

    def test_pdf_pages_are_numbered(self):
        with self.tool("cat >/dev/null; printf 'First page.\\n\\fSecond page.\\n\\f'"):
            code, _, err = self.intake("a.pdf", b"%PDF-1.4 invented")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.stored("S1"), "## Page 1\nFirst page.\n\n## Page 2\nSecond page.\n")
        self.assertEqual(sources.load_manifest(self.folder)["sources"][0]["format"], "pdf")

    def test_pdf_without_the_program_says_what_to_do(self):
        with mock.patch.object(shutil, "which", return_value=None):
            self.refused("a.pdf", b"%PDF-1.4", "pdftotext is not on this machine")

    def test_pdf_limits_and_failures(self):
        with self.tool("cat >/dev/null; exec sleep 30"), mock.patch.object(pdf, "TIMEOUT", 0.3):
            self.refused("a.pdf", b"%PDF", "took over")
        with self.tool("cat >/dev/null; exec yes invented"), mock.patch.object(sources, "MAX_SOURCE", 10_000):
            self.refused("a.pdf", b"%PDF", "over 10000 bytes")
        with self.tool("exit 1"):
            self.refused("a.pdf", b"%PDF", "could not read")
        with self.tool("cat >/dev/null"):
            self.refused("a.pdf", b"%PDF", "no text")

    @unittest.skipIf(shutil.which("pdftotext") is None, "no pdftotext on this machine")
    def test_pdf_with_the_real_program(self):
        code, _, err = self.intake("a.pdf", made.pdf(["Restore tests are run each quarter."]))
        self.assertEqual(code, 0, err)
        self.assertIn("Restore tests are run each quarter.", self.stored("S1"))


if __name__ == "__main__":
    unittest.main()
