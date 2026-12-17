from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from shipdoc import UnsupportedDocument, parse
from shipdoc.cli import main
from shipdoc.markdown import escape, render
from shipdoc.model import Block, Word
from shipdoc.sourcemap import lookup, verify

DEV = Path(__file__).parents[1] / "eval" / "dev"
DOCS = sorted([*DEV.glob("*/doc.pdf"), *DEV.glob("*/doc.docx")])


def name(path: Path) -> str:
    return f"{path.parent.name}{path.suffix}"


@pytest.mark.parametrize("path", DOCS, ids=name)
def test_every_word_matches_the_original_file(path: Path) -> None:
    result = parse(path)
    assert len(result.source_map["segments"]) > 40
    assert verify(result.source_map, path) == []


@pytest.mark.parametrize("path", DOCS, ids=name)
def test_segments_point_at_their_own_markdown(path: Path) -> None:
    result = parse(path)
    end = 0
    for s in result.source_map["segments"]:
        a, b = s["md"]
        assert a >= end, "segments are ordered and never overlap"
        assert result.markdown[a:b].replace("\\", "") == s["text"].replace("\\", "")
        end = b


@pytest.mark.parametrize("path", DOCS, ids=name)
def test_chunks_are_exact_slices_and_cover_everything(path: Path) -> None:
    result = parse(path, max_chunk_chars=400)
    covered: set[int] = set()
    for c in result.chunks:
        for a, b in c["md"]:
            assert result.markdown[a:b] in c["text"]
            covered |= set(range(a, b))
        assert c["sources"]
    for s in result.source_map["segments"]:
        assert set(range(*s["md"])) <= covered


def test_verify_notices_a_wrong_position() -> None:
    path = DEV / "dev-noon" / "doc.pdf"
    tampered = copy.deepcopy(parse(path).source_map)
    tampered["segments"][5]["source"]["bbox"][1] += 40
    tampered["segments"][5]["source"]["bbox"][3] += 40
    assert len(verify(tampered, path)) == 1


def test_lookup_finds_the_source_of_a_markdown_range() -> None:
    result = parse(DEV / "dev-noon" / "doc.pdf")
    start = result.markdown.index("612.7")
    hits = lookup(result.source_map, start, start + 5)
    assert [h["text"] for h in hits] == ["612.7"]
    assert hits[0]["source"]["page"] == 1


def test_a_long_table_is_split_by_row_and_repeats_its_header() -> None:
    chunks = parse(DEV / "dev-sof" / "doc.docx", max_chunk_chars=500).chunks
    parts = [c for c in chunks if "| Pilot on board |" in c["text"] or "| NOR tendered |" in c["text"]]
    assert len(parts) > 1
    assert all("| Date | Time | Event | Remarks |\n| --- |" in c["text"] for c in parts)


def test_table_that_crosses_a_page_is_one_table() -> None:
    markdown = parse(DEV / "dev-sof" / "doc.pdf").markdown
    assert markdown.count("| --- | --- | --- | --- |") == 1
    assert markdown.count("Vessel sailed") == 2


def test_merged_cells_keep_the_grid() -> None:
    for suffix in ("pdf", "docx"):
        lines = parse(DEV / "dev-merged" / f"doc.{suffix}").markdown.splitlines()
        assert "| Grade | Quantity (MT) | | Remarks |" in lines
        assert "| | Consumed | ROB | |" in lines


def test_two_columns_are_read_one_after_the_other() -> None:
    markdown = parse(DEV / "dev-recap" / "doc.pdf").markdown
    order = [markdown.index(h) for h in ("Vessel and cargo", "Laytime and demurrage", "Law and arbitration")]
    assert order == sorted(order)
    assert "stowing about 28 cubic feet per tonne" in markdown


def test_page_furniture_is_removed() -> None:
    markdown = parse(DEV / "dev-sof" / "doc.pdf").markdown
    assert "Brannick" not in markdown
    assert "Page 1" not in markdown


def test_emphasis_and_escaping_round_trip() -> None:
    words = [
        Word("2*3", {}),
        Word("bold", {}, bold=True),
        Word("both", {}, bold=True, italic=True),
        Word(",", {}, space_before=False),
        Word("a|b", {}),
    ]
    assert render([Block("paragraph", words)]).markdown == "2\\*3 **bold** ***both***, a\\|b\n"


def test_text_that_looks_like_markdown_stays_text() -> None:
    assert render([Block("paragraph", [Word("1.", {}), Word("May", {})])]).markdown == "1\\. May\n"
    assert render([Block("paragraph", [Word("#", {}), Word("7", {})])]).markdown == "\\# 7\n"
    assert escape("a_b") == "a\\_b"


def test_row_ruled_table_keeps_wrapped_cells_together(tmp_path: Path) -> None:
    path = tmp_path / "t.pdf"
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setFont("Helvetica", 10)
    c.setStrokeColor(colors.black)
    y = 700
    for lines in ([("Hold", "Cargo")], [("1", "Steel coils, oiled,"), ("", "lashed")], [("2", "Paper")]):
        for left, right in lines:
            c.drawString(60, y, left)
            c.drawString(200, y, right)
            y -= 12
        c.line(55, y + 8, 400, y + 8)
        y -= 6
    c.save()
    assert parse(path).markdown == (
        "| Hold | Cargo |\n| --- | --- |\n| 1 | Steel coils, oiled, lashed |\n| 2 | Paper |\n"
    )


def test_empty_pdf_is_an_empty_document_not_a_crash(tmp_path: Path) -> None:
    pytest.importorskip("rapidocr")
    path = tmp_path / "empty.pdf"
    c = canvas.Canvas(str(path), pagesize=A4)
    c.showPage()
    c.save()
    result = parse(path)
    assert result.markdown.strip() == ""
    assert result.chunks == []


def test_unsupported_type_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "x.txt"
    path.write_text("hi")
    with pytest.raises(UnsupportedDocument):
        parse(path)


def test_cli_parse_then_verify(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = str(DEV / "dev-nor" / "doc.pdf")
    assert main(["parse", source, "-o", str(tmp_path)]) == 0
    assert main(["verify", source, str(tmp_path / "source-map.json")]) == 0
    assert "match the original" in capsys.readouterr().out
    saved = json.loads((tmp_path / "source-map.json").read_text(encoding="utf-8"))
    assert saved["segments"][0]["md"][0] == 2  # after "# "
    assert main(["parse", str(tmp_path / "missing.pdf")]) == 2


def draw(path: Path, texts: list[tuple[float, float, str]], font: str = "Helvetica") -> None:
    """Put text at exact positions (x, distance from the top)."""
    c = canvas.Canvas(str(path), pagesize=A4)
    c.setFont(font, 10)
    for x, y, text in texts:
        c.drawString(x, A4[1] - y, text)
    c.save()


def test_a_number_in_the_last_table_row_is_not_a_page_number(tmp_path: Path) -> None:
    rows = [("Hold", "Units"), ("One", "120"), ("Two", "310"), ("Three", "400")]
    draw(
        tmp_path / "t.pdf",
        [(x, 730 + 17 * i, r[k]) for i, r in enumerate(rows) for k, x in ((0, 60), (1, 200))],
    )
    assert "| Three | 400 |" in parse(tmp_path / "t.pdf").markdown


def test_shaded_header_belongs_to_its_table(tmp_path: Path) -> None:
    c = canvas.Canvas(str(tmp_path / "t.pdf"), pagesize=A4)
    c.setFillGray(0.85)
    c.rect(55, 690, 140, 18, stroke=0, fill=1)
    c.rect(195, 690, 140, 18, stroke=0, fill=1)
    c.setFillGray(0)
    c.setFont("Helvetica", 10)
    for i, (a, b) in enumerate([("Grade", "ROB"), ("VLSFO", "612.7"), ("LSMGO", "84.0")]):
        c.drawString(60, 696 - 18 * i, a)
        c.drawString(200, 696 - 18 * i, b)
    c.save()
    expected = "| Grade | ROB |\n| --- | --- |\n| VLSFO | 612.7 |\n| LSMGO | 84.0 |\n"
    assert parse(tmp_path / "t.pdf").markdown == expected


def test_a_section_title_stays_inside_its_table(tmp_path: Path) -> None:
    rows = [
        ("Pilot on board", "0426"),
        ("First line", "0713"),
        ("Formalities", ""),
        ("All fast", "0917"),
        ("Gangway", "1052"),
    ]
    draw(
        tmp_path / "t.pdf",
        [(x, 200 + 16 * i, r[k]) for i, r in enumerate(rows) for k, x in ((0, 60), (1, 230))],
    )
    assert (
        "| First line | 0713 |\n| Formalities | |\n| All fast | 0917 |" in parse(tmp_path / "t.pdf").markdown
    )
