"""Invented .docx, .pptx and .pdf files for tests, written here from their parts."""

import io
import zipfile
from xml.sax.saxutils import escape

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
_HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'


def zipped(parts, compression=zipfile.ZIP_DEFLATED):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compression) as archive:
        for name, text in parts.items():
            archive.writestr(name, text)
    return out.getvalue()


def rels(*entries):
    """entries: (id, type's last word, target, external)."""
    inner = "".join(f'<Relationship Id="{i}" Type="{R}/{kind}" Target="{target}"'
                    + (' TargetMode="External"' if external else "") + "/>"
                    for i, kind, target, external in entries)
    return f'{_HEAD}<Relationships xmlns="{PKG}">{inner}</Relationships>'


def _paragraph(text, style=None):
    styled = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f'<w:p>{styled}<w:r><w:t xml:space="preserve">{escape(text)}</w:t></w:r></w:p>'


def document_xml(paragraphs, head=""):
    """paragraphs: texts, or (text, style); a list of them in a list is a table of one column."""
    body = ""
    for one in paragraphs:
        if isinstance(one, list):
            cells = "".join(f"<w:tr><w:tc>{_paragraph(t)}</w:tc></w:tr>" for t in one)
            body += f"<w:tbl>{cells}</w:tbl>"
        else:
            body += _paragraph(*one) if isinstance(one, tuple) else _paragraph(one)
    return f'{_HEAD}{head}<w:document xmlns:w="{W}"><w:body>{body}</w:body></w:document>'


def docx(paragraphs, extra=None, head=""):
    return zipped({"word/document.xml": document_xml(paragraphs, head), **(extra or {})})


def _shape(texts):
    paragraphs = "".join(f"<a:p><a:r><a:t>{escape(t)}</a:t></a:r></a:p>" for t in texts)
    return f"<p:sp><p:txBody>{paragraphs}</p:txBody></p:sp>"


def _slide(texts, root="sld"):
    return (f'{_HEAD}<p:{root} xmlns:p="{P}" xmlns:a="{A}"><p:cSld><p:spTree>{_shape(texts)}</p:spTree></p:cSld>'
            f"</p:{root}>")


def pptx(slides, notes=None, extra=None):
    """slides: [[line, ...]] in the order shown; the part names run backwards, so only the order list gives it."""
    count = len(slides)
    ids = "".join(f'<p:sldId id="{256 + n}" r:id="rId{n}"/>' for n in range(1, count + 1))
    parts = {"ppt/presentation.xml": f'{_HEAD}<p:presentation xmlns:p="{P}" xmlns:r="{R}"><p:sldIdLst>{ids}'
                                     "</p:sldIdLst></p:presentation>"}
    listed = []
    for number, lines in enumerate(slides, 1):
        part = count - number + 1
        listed.append((f"rId{number}", "slide", f"slides/slide{part}.xml", False))
        parts[f"ppt/slides/slide{part}.xml"] = _slide(lines)
        if notes and number in notes:
            parts[f"ppt/slides/_rels/slide{part}.xml.rels"] = rels(
                ("rId1", "notesSlide", f"../notesSlides/notesSlide{part}.xml", False))
            parts[f"ppt/notesSlides/notesSlide{part}.xml"] = _slide(notes[number], "notes")
    parts["ppt/_rels/presentation.xml.rels"] = rels(*listed)
    return zipped({**parts, **(extra or {})})


def pdf(lines):
    """A one-page PDF with these lines of plain ASCII."""
    shown = " ".join(f"({line}) Tj 0 -16 Td" for line in lines)
    stream = f"BT /F1 11 Tf 40 760 Td {shown} ET"
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
               "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
               "/Resources << /Font << /F1 5 0 R >> >> >>",
               f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n".encode("ascii")
    table = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{offset:010d} 00000 n \n" for offset in offsets).encode()
    return out + f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{table}\n%%EOF\n".encode()
