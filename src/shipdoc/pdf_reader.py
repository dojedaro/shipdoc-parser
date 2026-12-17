"""Read words and ruling lines from a born-digital PDF (pdfplumber / pdfminer, both MIT)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path
from typing import Any

import pdfplumber

from .model import Word
from .pdf_pages import field_words, form_and_notes, is_level, turned

_BOLD = re.compile(r"bold|black|heavy|demi", re.I)
_ITALIC = re.compile(r"italic|oblique", re.I)


@dataclass(slots=True)
class Rule:
    """A horizontal or vertical ruling line. `pos` is y for horizontal, x for vertical."""

    horizontal: bool
    pos: float
    start: float
    end: float


@dataclass(slots=True)
class Page:
    number: int  # 1-based
    width: float
    height: float
    words: list[Word] = field(default_factory=list)
    rules: list[Rule] = field(default_factory=list)
    # Top and bottom of shaded bands as (y, x0, x1): striped rows mark row borders.
    shade_edges: list[tuple[float, float, float]] = field(default_factory=list)
    omitted: list[dict[str, Any]] = field(default_factory=list)  # text left out, with the reason
    pictured: float = 0.0  # share of the page covered by images
    turned: int = 0  # degrees clockwise, for pages stored sideways
    drawn: int = 0  # curves: some producers print letters as outlines


def read_pdf(path: str | Path, max_pages: int | None = None) -> list[Page]:
    pages: list[Page] = []
    with pdfplumber.open(path) as pdf:
        if max_pages is not None and len(pdf.pages) > max_pages:
            raise ValueError(f"the document has {len(pdf.pages)} pages, the limit is {max_pages}")
        for number, raw in enumerate(pdf.pages, 1):
            raw, degrees = turned(raw)
            page = Page(number, float(raw.width), float(raw.height), turned=degrees)
            # Some producers fake bold by printing a glyph twice, slightly offset.
            clean = raw.dedupe_chars(tolerance=1)
            filled, notes = form_and_notes(raw)
            page.words = [w for f in filled for w in field_words(f)]
            page.omitted = _rotated([c for c in clean.chars if not is_level(c)], number) + notes
            clean = clean.filter(lambda o: o["object_type"] != "char" or is_level(o))
            area = page.width * page.height
            page.pictured = sum(float(i["width"]) * float(i["height"]) for i in raw.images) / area
            page.drawn = len(raw.curves)
            after_space = {
                id(c)
                for b, c in pairwise(clean.chars)
                if b["text"].isspace() and abs(b["top"] - c["top"]) < 2
            }
            for w in clean.extract_words(
                x_tolerance_ratio=0.15, y_tolerance=2, extra_attrs=["fontname", "size"], return_chars=True
            ):
                box = [round(float(w[k]), 2) for k in ("x0", "top", "x1", "bottom")]
                page.words.append(
                    Word(
                        # A bullet glyph without a Unicode name comes out as "(cid:127)".
                        text="•" if re.fullmatch(r"\(cid:\d+\)", w["text"]) else w["text"],
                        source={"page": number, "bbox": box},
                        spaced=id(w["chars"][0]) in after_space,
                        bold=bool(_BOLD.search(w["fontname"])),
                        italic=bool(_ITALIC.search(w["fontname"])),
                        page=number,
                        x0=box[0],
                        top=box[1],
                        x1=box[2],
                        bottom=box[3],
                        size=round(float(w["size"]), 1),
                    )
                )
            for r in raw.rects:
                if not r["stroke"] and 6 < r["height"] < 0.3 * page.height:
                    page.shade_edges += [(r[k], r["x0"], r["x1"]) for k in ("top", "bottom")]
            for e in _edges(raw):
                horizontal = e["orientation"] == "h"
                lo, hi = (e["x0"], e["x1"]) if horizontal else (e["top"], e["bottom"])
                if hi - lo >= 4:
                    pos = e["top"] if horizontal else e["x0"]
                    page.rules.append(Rule(horizontal, float(pos), float(lo), float(hi)))
            pages.append(page)
    return pages


def _edges(page: Any) -> list[dict[str, Any]]:
    """Ruling lines, without the edges of shaded cells.

    Word draws a border as a filled box a point or two thick and cell shading as a large
    filled box, so an unstroked box only counts as a line when it is thin.
    """
    edges = [*page.curve_edges]
    for line in page.lines:
        edges.append(pdfplumber.utils.line_to_edge(line))
    for rect in page.rects:
        if rect["stroke"] or min(rect["width"], rect["height"]) <= 3:
            edges += pdfplumber.utils.rect_to_edges(rect)
    return edges


def _rotated(chars: list[dict[str, Any]], number: int) -> list[dict[str, Any]]:
    """Stamps and margin notes: kept apart from the body text, one entry per printed piece."""
    pieces: list[list[dict[str, Any]]] = []
    for c in chars:
        last = pieces[-1][-1] if pieces else None
        near = last and max(abs(c["x0"] - last["x0"]), abs(c["top"] - last["top"])) < 2.5 * c["size"]
        if near:
            pieces[-1].append(c)
        else:
            pieces.append([c])
    out = []
    for p in pieces:
        if text := " ".join("".join(c["text"] for c in p).split()):
            x0, top = min(c["x0"] for c in p), min(c["top"] for c in p)
            x1, bottom = max(c["x1"] for c in p), max(c["bottom"] for c in p)
            bbox = [round(float(v), 2) for v in (x0, top, x1, bottom)]
            out.append({"text": text, "reason": "rotated text", "source": {"page": number, "bbox": bbox}})
    return out


def needs_ocr(page: Page) -> bool:
    """A page with (almost) no text layer that shows a picture or drawn letters is a scan."""
    printed = sum("field" not in w.source for w in page.words)
    return printed < 5 and (page.pictured > 0.3 or page.drawn > 200)
