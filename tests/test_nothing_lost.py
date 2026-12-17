"""Every word of the original is in the Markdown, or listed in `omitted` with a reason."""

from __future__ import annotations

import json
import re
import zipfile
from collections import Counter
from pathlib import Path

import docx
import numpy as np
import pdfplumber
import pytest
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from shipdoc import parse
from shipdoc.cli import main
from shipdoc.sourcemap import verify

EVAL = Path(__file__).parents[1] / "eval"
PDFS = sorted(p for s in ("dev", "heldout", "test2") for p in (EVAL / s).glob("*/doc.pdf"))
WORDS = sorted(p for s in ("dev", "heldout", "test2") for p in (EVAL / s).glob("*/doc.docx"))


def characters(text: str) -> Counter[str]:
    return Counter(re.sub(r"\(cid:\d+\)|[\s•\uf0b7]", "", text))


def kept_or_listed(path: Path) -> Counter[str]:
    source_map = parse(path).source_map
    pieces = [s["text"] for s in source_map["segments"]] + [o["text"] for o in source_map["omitted"]]
    return characters("".join(pieces))


@pytest.mark.parametrize("path", PDFS, ids=lambda p: p.parent.name)
def test_every_character_of_a_pdf_is_accounted_for(path: Path) -> None:
    with pdfplumber.open(path) as pdf:
        text = "".join(c["text"] for p in pdf.pages for c in p.dedupe_chars(tolerance=1).chars)
    lost = characters(text) - kept_or_listed(path)
    assert not {c: n for c, n in lost.items() if c not in "0123456789.()-–oO"}  # list markers
    markers = sum(lost.values())
    assert markers <= 0.02 * len(text) + 12


@pytest.mark.parametrize("path", WORDS, ids=lambda p: p.parent.name)
def test_every_character_of_a_word_file_is_accounted_for(path: Path) -> None:
    xml = zipfile.ZipFile(path).read("word/document.xml").decode("utf-8")
    text = "".join(t.text or "" for t in parse_xml(xml.encode()).iter(qn("w:t")))
    assert not characters(text) - kept_or_listed(path)


def wrapped(tag: str, text: str) -> OxmlElement:
    return parse_xml(f"<w:{tag} {nsdecls('w')}><w:r><w:t>{text}</w:t></w:r></w:{tag}>")


def test_word_containers_keep_their_text(tmp_path: Path) -> None:
    d = docx.Document()
    p = d.add_paragraph("See ")
    p._p.append(wrapped("hyperlink", "portal "))
    p._p.append(wrapped("ins", "inserted "))
    p._p.append(
        parse_xml(f"<w:del {nsdecls('w')}><w:r><w:delText>deleted</w:delText></w:r></w:del>"),
    )
    box = f"<w:txbxContent {nsdecls('w')}><w:p><w:r><w:t>Boxed note</w:t></w:r></w:p></w:txbxContent>"
    p.add_run("end")._r.append(parse_xml(box))
    control = "<w:p><w:r><w:t>Chosen value</w:t></w:r></w:p>"
    d.element.body.insert(
        1, parse_xml(f"<w:sdt {nsdecls('w')}><w:sdtPr/><w:sdtContent>{control}</w:sdtContent></w:sdt>")
    )
    cell = d.add_table(1, 2).cell(0, 1)
    cell.paragraphs[0].add_run("Outer")
    cell.add_table(1, 1).cell(0, 0).text = "Nested"
    d.sections[0].header.paragraphs[0].text = "Form 12"
    d.save(tmp_path / "a.docx")

    result = parse(tmp_path / "a.docx")
    assert result.markdown.startswith("See portal inserted end\n\nBoxed note\n\nChosen value\n")
    assert "Outer Nested" in result.markdown
    assert "deleted" not in result.markdown
    assert result.source_map["omitted"] == [
        {"text": "Form 12", "reason": "page header or footer"},
        {"text": "deleted", "reason": "deleted text"},
    ]
    assert verify(result.source_map, tmp_path / "a.docx") == []


def scan_with_text_page(path: Path) -> None:
    c = canvas.Canvas(str(path), pagesize=A4)
    for i in range(10):
        c.drawString(60, 760 - 14 * i, f"Cargo line {i} of the typed page")
    c.saveState()
    c.translate(30, 300)
    c.rotate(90)
    c.drawString(0, 0, "Copy 3 of 5")
    c.restoreState()
    c.translate(300, 300)
    c.rotate(30)
    c.drawString(0, 0, "ORIGINAL")
    c.showPage()
    image = Image.new("L", (1240, 1754), 255)
    font = ImageFont.load_default(40)
    ImageDraw.Draw(image).text((150, 300), "Discrepancy: twelve pallets short", fill=0, font=font)
    c.drawImage(ImageReader(Image.fromarray(np.asarray(image))), 0, 0, *A4)
    c.save()


def test_a_scanned_page_between_typed_pages_is_read(tmp_path: Path) -> None:
    path = tmp_path / "mixed.pdf"
    scan_with_text_page(path)
    result = parse(path)
    assert result.source_map["method"] == "mixed"
    assert "Discrepancy: twelve pallets short" in result.markdown
    assert verify(result.source_map, path) == []
    rotated = [o["text"] for o in result.source_map["omitted"] if o["reason"] == "rotated text"]
    assert rotated == ["Copy 3 of 5", "ORIGINAL"]


def test_a_table_under_two_columns_keeps_its_header_row(tmp_path: Path) -> None:
    c = canvas.Canvas(str(tmp_path / "t.pdf"), pagesize=A4)
    c.setFont("Helvetica", 9)
    for i in range(6):
        c.drawString(40, 760 - 12 * i, "the vessel met heavy weather on day")
        c.drawString(310, 760 - 12 * i, "speed was reduced for the crew and")
    rows = [
        ("Hold", "Grade", "Qty MT", "Draft"),
        ("1", "Soybeans", "12,050", "10.2"),
        ("2", "Meal", "9", "9.9"),
    ]
    for r, row in enumerate(rows):
        for x, text in zip((40, 110, 265, 400), row, strict=True):
            c.drawString(x, 620 - 14 * r, text)
    c.save()
    assert "| Hold | Grade | Qty MT | Draft |" in parse(tmp_path / "t.pdf").markdown


@pytest.mark.parametrize("content", [b"", b"%PDF-1.7 broken", b"hello"], ids=["empty", "cut", "text"])
@pytest.mark.parametrize("suffix", [".pdf", ".docx"])
def test_damaged_files_give_one_clear_error(
    tmp_path: Path, content: bytes, suffix: str, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / f"bad{suffix}"
    path.write_bytes(content)
    assert main(["parse", str(path), "-o", str(tmp_path / "out")]) == 2
    assert capsys.readouterr().err.startswith("error: could not read")


def test_a_password_is_named_as_the_reason(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    c = canvas.Canvas(str(tmp_path / "e.pdf"), encrypt="secret")
    c.drawString(60, 700, "hidden")
    c.save()
    assert main(["parse", str(tmp_path / "e.pdf"), "-o", str(tmp_path / "out")]) == 2
    assert "needs a password" in capsys.readouterr().err


@pytest.mark.parametrize("degrees", [90, 180, 270])
def test_a_page_stored_sideways_is_turned_first(tmp_path: Path, degrees: int) -> None:
    path = tmp_path / "side.pdf"
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setPageRotation(degrees)
    c.drawString(60, 700, "Vessel: Corrin Bay")
    c.drawString(60, 680, "Voyage No: 12W")
    c.save()
    result = parse(path)
    assert {f["name"]: f["value"] for f in result.fields} == {
        "vessel_name": "Corrin Bay",
        "voyage_number": "12W",
    }
    assert result.source_map["turned_pages"] == {"1": 360 - degrees}
    assert verify(result.source_map, path) == []


def test_filled_form_fields_are_read_and_ticks_are_listed(tmp_path: Path) -> None:
    path = tmp_path / "form.pdf"
    c = canvas.Canvas(str(path), pagesize=A4)
    for i in range(6):
        c.drawString(60, 600 - 14 * i, "Printed line of the form")
    c.drawString(60, 705, "Vessel:")
    c.acroForm.textfield(name="ship", value="Corrin Bay", x=110, y=700, width=200, height=18, fontSize=10)
    c.acroForm.checkbox(name="loaded", checked=True, x=60, y=660)
    c.save()
    result = parse(path)
    assert "Vessel: Corrin Bay" in result.markdown
    assert {f["name"]: f["value"] for f in result.fields} == {"vessel_name": "Corrin Bay"}
    assert [o["reason"] for o in result.source_map["omitted"]] == ["ticked box or button"]
    assert verify(result.source_map, path) == []
    broken = json.loads(json.dumps(result.source_map).replace("Corrin", "Carrin"))
    assert len(verify(broken, path)) == 1
