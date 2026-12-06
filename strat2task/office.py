"""The text of a .docx, .pptx or .pdf, with the headings and slide or page numbers a citation is found by.

A package is data from outside. It is bounded before it is read, never unpacked to disk, and refused when it holds a
path that could leave it, a DTD (so no entity is ever expanded) or a reference to something outside it; a web link in
the text is neither refused nor followed. The text that comes out is as untrusted as the file.
"""

import io
import posixpath
import re
import unicodedata
import zipfile
import zlib
from xml.etree import ElementTree
from xml.parsers import expat

from . import pdf
from .model import Refused

FORMATS = ("docx", "pptx", "pdf")
MAX_ORIGINAL = 25_000_000           # bytes of the file itself
MAX_ENTRIES = 2000
MAX_PART = 10_000_000               # bytes, uncompressed, of a part that is read
MAX_UNPACKED = 100_000_000          # bytes, uncompressed, of all parts as the package declares them
MAX_DEPTH = 200                     # of elements inside elements
_METHODS = (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
_HEADING = re.compile(r"(?i)heading ?([1-9])")
# what holds no text of the document as it reads: deleted and moved-away words, a second copy for older programs
_SKIPPED = ("pPr", "del", "moveFrom", "Fallback")


def _local(tag):
    return tag.rpartition("}")[2]


def _plain(text):
    """One line: controls, format characters and line breaks as spaces; runs of space as one."""
    text = "".join(" " if unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp", "Cs") else c
                   for c in text.replace("­", ""))
    return " ".join(text.split())


def _package(data):
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except (zipfile.BadZipFile, ValueError, NotImplementedError):
        raise Refused("not a package of that kind (not a zip)") from None
    entries = archive.infolist()
    if len(entries) > MAX_ENTRIES:
        raise Refused(f"over {MAX_ENTRIES} entries")
    names = set()
    for entry in entries:
        name = entry.orig_filename
        parts = name.removesuffix("/").split("/")
        if "\\" in name or ":" in name or "\0" in name or any(p in ("", ".", "..") for p in parts) or name in names:
            raise Refused("holds an entry whose name is not a plain path inside it, or one given twice")
        names.add(name)
        if entry.flag_bits & 1:
            raise Refused("holds an encrypted entry")
        if entry.compress_type not in _METHODS:
            raise Refused("holds an entry of a compression that is not read")
    if sum(entry.file_size for entry in entries) > MAX_UNPACKED:
        raise Refused(f"over {MAX_UNPACKED} bytes uncompressed")
    return archive, names


def _no_dtd(*_):
    raise Refused("holds a DTD, so it is not read")


def _xml(archive, names, name):
    """The root element of one part."""
    if name not in names:
        raise Refused(f"has no {name}")
    try:
        with archive.open(name) as part:
            data = part.read(MAX_PART + 1)
        if len(data) > MAX_PART:
            raise Refused(f"a part is over {MAX_PART} bytes uncompressed")
        depth = [0]

        def start(*_):
            depth[0] += 1
            if depth[0] > MAX_DEPTH:
                raise Refused(f"elements are nested over {MAX_DEPTH} deep")

        def end(*_):
            depth[0] -= 1

        parser = expat.ParserCreate()          # looked at first: it tells of a DTD in any encoding
        parser.StartDoctypeDeclHandler = _no_dtd
        parser.StartElementHandler, parser.EndElementHandler = start, end
        parser.Parse(data, True)
        return ElementTree.fromstring(data)
    except (expat.ExpatError, ElementTree.ParseError, LookupError, ValueError):
        raise Refused("a part is not XML that can be read") from None
    except (zipfile.BadZipFile, zlib.error, EOFError, OSError):
        raise Refused("a part cannot be unpacked") from None


def _target(rels_name, target):
    """The part a relationship names; refused when it leaves the package."""
    base = posixpath.dirname(posixpath.dirname(rels_name))
    found = posixpath.normpath(target[1:] if target.startswith("/") else posixpath.join(base, target))
    if found == ".." or found.startswith(("../", "/")):
        raise Refused("refers to a path outside the package")
    return found


def _relations(archive, names):
    """{(the rels part, ID): (type's last word, the part)}; every one in the package is looked at."""
    out = {}
    for name in sorted(n for n in names if n.endswith(".rels")):
        for one in _xml(archive, names, name):
            kind = one.get("Type", "").rpartition("/")[2]
            if one.get("TargetMode") == "External":
                if kind != "hyperlink":
                    raise Refused(f"refers to something outside the file ({_plain(kind)[:40]!r}); save a copy "
                                  "without it, or convert it to text yourself")
                continue
            out[name, one.get("Id")] = (kind, _target(name, one.get("Target", "").partition("#")[0] or "."))
    return out


def _paragraphs(root):
    """(paragraph element, its own text) in the order of the document."""
    found, stack = [], [(root, None)]
    while stack:
        element, words = stack.pop()
        name = _local(element.tag)
        if name in _SKIPPED or (name == "fld" and element.get("type", "").startswith(("slidenum", "datetime"))):
            continue
        if name == "p":
            words = []
            found.append((element, words))
        elif words is not None:
            if name == "t" and element.text:
                words.append(element.text)
            elif name in ("tab", "br", "cr"):
                words.append(" ")
            elif name == "noBreakHyphen":
                words.append("-")
        stack += [(child, words) for child in reversed(element)]
    return [(element, _plain("".join(words))) for element, words in found]


def _level(paragraph):
    """The heading level of a Word paragraph, or 0."""
    for settings in (c for c in paragraph if _local(c.tag) == "pPr"):
        for one in settings:
            value = next((v for k, v in one.attrib.items() if _local(k) == "val"), "")
            if _local(one.tag) == "pStyle":
                heading = _HEADING.fullmatch(value)
                if heading or value == "Title":
                    return min(int(heading[1]), 6) if heading else 1
            if _local(one.tag) == "outlineLvl" and value in ("0", "1", "2", "3", "4", "5"):
                return int(value) + 1
    return 0


def _docx(archive, names):
    _relations(archive, names)
    out = []
    for paragraph, text in _paragraphs(_xml(archive, names, "word/document.xml")):
        if not text:
            continue
        level = _level(paragraph)
        if level and out:
            out.append("")
        out.append(f"{'#' * level} {text}" if level else text)
    return out


def _slide(archive, names, part):
    return [text for _, text in _paragraphs(_xml(archive, names, part)) if text]


def _pptx(archive, names):
    relations = _relations(archive, names)
    order = [value for element in _xml(archive, names, "ppt/presentation.xml").iter() if _local(element.tag) == "sldId"
             for key, value in element.attrib.items() if key.startswith("{") and _local(key) == "id"]
    if len(order) > MAX_ENTRIES:
        raise Refused(f"over {MAX_ENTRIES} entries in the list of slides")
    out, words = [], 0
    for number, rid in enumerate(order, 1):
        kind, part = relations.get(("ppt/_rels/presentation.xml.rels", rid), ("", ""))
        if kind != "slide":
            raise Refused(f"slide {number} is listed and not there")
        found = _slide(archive, names, part)
        out += ([""] if out else []) + [f"## Slide {number}", *found]
        words += len(found)
        rels = f"{posixpath.dirname(part)}/_rels/{posixpath.basename(part)}.rels"
        for (name, _), (kind, notes) in sorted(relations.items(), key=str):
            if name == rels and kind == "notesSlide":
                said = [line for line in _slide(archive, names, notes) if not line.isdigit()]
                out += [f"### Notes of slide {number}", *said] if said else []
                words += len(said)
        if sum(len(line) for line in out) > MAX_PART:
            raise Refused(f"the text is over {MAX_PART} bytes")
    return out if words else []


def _pdf(data, cap):
    pages = pdf.text(data, cap).split("\f")
    if pages and not pages[-1].strip():
        pages.pop()
    out, words = [], False
    for number, page in enumerate(pages, 1):
        lines = []
        for line in map(_plain, page.split("\n")):
            if line or (lines and lines[-1]):
                lines.append(line)
        while lines and not lines[-1]:
            lines.pop()
        words = words or bool(lines)
        out += ([""] if out else []) + [f"## Page {number}", *lines]
    return out if words else []


def text_of(kind, data, cap):
    """The text of a file of one of FORMATS; cap: the most bytes a PDF's program may write."""
    if kind == "pdf":
        lines = _pdf(data, cap)
    else:
        archive, names = _package(data)
        with archive:
            lines = (_docx if kind == "docx" else _pptx)(archive, names)
    if not lines:
        raise Refused("no text found in it (a scanned page or a picture is not read)")
    return "".join(f"{line}\n" for line in lines)
