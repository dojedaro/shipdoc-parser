"""Read words and ruling lines from a born-digital PDF (pdfplumber / pdfminer, both MIT)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import pdfplumber

from .model import Word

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


def read_pdf(path: str | Path) -> list[Page]:
    pages: list[Page] = []
    with pdfplumber.open(path) as pdf:
        for number, raw in enumerate(pdf.pages, 1):
            page = Page(number, float(raw.width), float(raw.height))
            # Some producers fake bold by printing a glyph twice, slightly offset.
            clean = raw.dedupe_chars(tolerance=1)
            for w in clean.extract_words(
                x_tolerance_ratio=0.15, y_tolerance=2, extra_attrs=["fontname", "size"]
            ):
                if not w["upright"]:
                    continue  # rotated stamps and margin notes are not body text
                box = [round(float(w[k]), 2) for k in ("x0", "top", "x1", "bottom")]
                page.words.append(
                    Word(
                        # A bullet glyph without a Unicode name comes out as "(cid:127)".
                        text="•" if re.fullmatch(r"\(cid:\d+\)", w["text"]) else w["text"],
                        source={"page": number, "bbox": box},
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
            for e in raw.edges:
                horizontal = e["orientation"] == "h"
                lo, hi = (e["x0"], e["x1"]) if horizontal else (e["top"], e["bottom"])
                if hi - lo >= 4:
                    pos = e["top"] if horizontal else e["x0"]
                    page.rules.append(Rule(horizontal, float(pos), float(lo), float(hi)))
            pages.append(page)
    return pages


def needs_ocr(pages: list[Page]) -> bool:
    """A PDF whose pages carry (almost) no text layer is a scan."""
    return sum(len(p.words) for p in pages) < 5 * max(1, len(pages))
