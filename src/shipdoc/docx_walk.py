"""Open a Word file so that the parser and the verifier see the same paragraphs and runs.

Word wraps text in many containers: hyperlinks, tracked changes, content controls, text
boxes, nested tables. They are unwrapped here, so no reader has to know about them. Tracked
changes are read as accepted: insertions stay and deletions go.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import docx
from docx.document import Document
from docx.oxml import parse_xml
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

_MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
_UNWRAP = {qn(f"w:{t}") for t in ("hyperlink", "ins", "moveTo", "smartTag", "fldSimple", "customXml", "sdt")}
_UNWRAP |= {qn("w:sdtContent")}
# `Fallback` repeats a text box for old versions of Word.
_REMOVE = {qn(f"w:{t}") for t in ("del", "moveFrom", "sdtPr", "sdtEndPr", "smartTagPr", "customXmlPr")}
_REMOVE |= {f"{_MC}Fallback"}


def open_docx(path: str | Path) -> Document:
    return open_with_notes(path)[0]


def open_with_notes(path: str | Path) -> tuple[Document, list[dict[str, Any]]]:
    """The document, and the text that will not be part of its body."""
    doc = docx.Document(str(path))
    omitted = [{"text": t, "reason": "page header or footer"} for t in page_furniture(doc)]
    omitted += _notes(doc)
    body = doc.element.body
    for el in [e for e in body.iter() if e.tag in _REMOVE]:
        el.getparent().remove(el)
    for el in [e for e in body.iter() if e.tag in _UNWRAP]:
        parent = el.getparent()
        if parent.tag == qn("w:rPr"):
            continue  # an `ins` mark on a paragraph end holds no text
        at = parent.index(el)
        for child in reversed(list(el)):
            parent.insert(at, child)
        parent.remove(el)
    return doc, omitted


def _notes(doc: Document) -> list[dict[str, Any]]:
    """Tracked deletions, footnotes, endnotes and comments."""
    found = [("deleted text", el) for el in doc.element.body.iter(qn("w:del"), qn("w:moveFrom"))]
    for part in doc.part.package.iter_parts():
        name = str(part.partname).rsplit("/", 1)[-1]
        if reason := {"footnotes.xml": "footnote", "endnotes.xml": "endnote"}.get(name):
            found += [(reason, el) for el in parse_xml(part.blob).iter(qn(f"w:{reason}"))]
        elif name == "comments.xml":
            found += [("comment", el) for el in parse_xml(part.blob).iter(qn("w:comment"))]
    out = []
    for reason, el in found:
        text = "".join(t.text or "" for t in el.iter(qn("w:t"), qn("w:delText"))).strip()
        if text:
            out.append({"text": text, "reason": reason})
    return out


def body_items(doc: Document) -> list[Paragraph | Table]:
    """Paragraphs and tables in order. The text of a text box follows its anchor."""
    out: list[Paragraph | Table] = []
    for el in doc.element.body.iterchildren():
        if el.tag in (qn("w:p"), qn("w:tbl")):
            out.append(Paragraph(el, doc) if el.tag == qn("w:p") else Table(el, doc))
            for box in el.iter(qn("w:txbxContent")):
                out += [Paragraph(p, doc) for p in box.iter(qn("w:p"))]
    return out


def cell_paragraphs(cell: Any) -> list[Paragraph]:
    """Every paragraph of a cell, with those of nested tables in reading order."""
    boxes = {p for box in cell._tc.iter(qn("w:txbxContent")) for p in box.iter(qn("w:p"))}
    return [Paragraph(p, cell) for p in cell._tc.iter(qn("w:p")) if p not in boxes]


def page_furniture(doc: Document) -> list[str]:
    """Text of the page headers and footers, which is left out of the Markdown."""
    out: list[str] = []
    for section in doc.sections:
        for part in (
            section.header,
            section.footer,
            section.first_page_header,
            section.first_page_footer,
            section.even_page_header,
            section.even_page_footer,
        ):
            if part.is_linked_to_previous:
                continue
            texts = ["".join(t.text or "" for t in p.iter(qn("w:t"))) for p in part._element.iter(qn("w:p"))]
            text = " ".join(" ".join(texts).split())
            if text and text not in out:
                out.append(text)
    return out
