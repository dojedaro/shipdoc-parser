"""Scanned PDFs: render, straighten, OCR (RapidOCR, CPU), and find ruling lines in the image.

Produces the same `Page` objects as the PDF reader, so layout analysis is shared. Font size,
bold lines and bullets are estimated from the pixels. Italic, and bold inside a normal line,
are not recovered.
"""

from __future__ import annotations

import itertools
import re
from functools import lru_cache
from pathlib import Path
from statistics import median
from typing import Any

import numpy as np

from .model import Word
from .pdf_reader import Page, Rule

DPI = 200
SCALE = 72 / DPI  # pixels -> points


@lru_cache(maxsize=1)
def _engine() -> Any:
    from rapidocr import RapidOCR

    return RapidOCR()


def read_scan(path: str | Path, numbers: list[int]) -> list[Page]:
    """OCR the given pages (1-based)."""
    import pypdfium2 as pdfium

    pages = []
    pdf = pdfium.PdfDocument(str(path))
    try:
        for number in numbers:
            bitmap = pdf[number - 1].render(scale=DPI / 72, grayscale=True)
            pages.append(_read_image(bitmap.to_numpy().squeeze(), number))
    finally:
        pdf.close()
    return pages


def _read_image(gray: np.ndarray, number: int) -> Page:
    import cv2

    angle = skew_angle(gray)
    h, w = gray.shape
    turn = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    straight = cv2.warpAffine(gray, turn, (w, h), flags=cv2.INTER_CUBIC, borderValue=255)
    page = Page(number, w * SCALE, h * SCALE, rules=_rules(straight))
    result = _engine()(cv2.cvtColor(straight, cv2.COLOR_GRAY2BGR))
    if result.boxes is None:
        return page
    _, ink = cv2.threshold(straight, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    reader = _LineReader(ink, number, cv2.invertAffineTransform(turn))
    for box, text, score in zip(result.boxes, result.txts, result.scores, strict=True):
        reader.add(np.asarray(box), text, float(score))
    page.words = reader.finish()
    return page


def skew_angle(gray: np.ndarray) -> float:
    """Angle in degrees that makes text rows horizontal, by maximising row contrast."""
    import cv2

    small = cv2.resize(gray, None, fx=0.4, fy=0.4, interpolation=cv2.INTER_AREA)
    ink = (small < 160).astype(np.float32)
    h, w = ink.shape

    def contrast(angle: float) -> float:
        turn = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
        rows = cv2.warpAffine(ink, turn, (w, h)).sum(axis=1)
        return float(np.square(np.diff(rows)).sum())

    coarse = max(np.arange(-3, 3.01, 0.25), key=contrast)
    return float(max(np.arange(coarse - 0.2, coarse + 0.21, 0.05), key=contrast))


# Typical glyph widths as a share of the font size, enough to estimate size from line width.
_NARROW, _WIDE = set("iljtfrI.,:;'|!()[]/- "), set("mwMW%@")


def _em_width(text: str) -> float:
    return sum(0.28 if c in _NARROW else 0.85 if c in _WIDE else 0.67 if c.isupper() else 0.5 for c in text)


def _keep_spacing(words: list[Word]) -> None:
    """Trust the recogniser's spaces: make the layout gaps agree with them.

    Only the layout coordinates move. The source boxes keep the measured position.
    """
    for prev, w in itertools.pairwise(words):
        prev.x1 = max(prev.x0 + 0.1, min(prev.x1, w.x0 - 0.2 * w.size))
        if w.x0 - prev.x1 > 0.9 * w.size and prev.text != "\u2022":
            prev.x1 = w.x0 - 0.9 * w.size


class _LineReader:
    """Turns recognised lines into words, reading size, weight and bullets from the pixels."""

    BOLD = 1.2  # stroke width relative to the page's normal text

    def __init__(self, ink: np.ndarray, number: int, back: np.ndarray) -> None:
        self.ink, self.number, self.back = ink, number, back
        self.lines: list[tuple[list[Word], float]] = []  # words, estimated size
        self.strokes: dict[int, float] = {}  # id(word) -> stroke width in pixels

    def add(self, box: np.ndarray, text: str, score: float) -> None:
        x0, x1 = round(float(box[:, 0].min())), round(float(box[:, 0].max()))
        top, bottom = round(float(box[:, 1].min())), round(float(box[:, 1].max()))
        x0, top = max(0, x0), max(0, top)
        # "8.Commission" is a list number whose space the recogniser dropped.
        text = re.sub(r"^(\(?\d{1,2}[.)])(?=[A-Za-z])", r"\1 ", text)
        tokens = text.split()
        if not tokens or x1 - x0 < 2 or bottom - top < 2:
            return
        size = (x1 - x0) / max(0.3, _em_width(text)) * SCALE
        words = []
        for token, (a, b) in zip(tokens, self._word_spans(tokens, x0, x1, top, bottom), strict=True):
            word = self._word(token, a, b, top, bottom, score)
            self.strokes[id(word)] = self._stroke(a, b, top, bottom)
            words.append(word)
        if bullet := self._bullet(x0, top, bottom, size / SCALE):
            words.insert(0, self._word("\u2022", *bullet, top, bottom, score))
        self.lines.append((words, size))

    def _word(self, text: str, a: float, b: float, top: float, bottom: float, score: float) -> Word:
        corners = np.array([[a, top, 1], [b, top, 1], [b, bottom, 1], [a, bottom, 1]])
        original = corners @ self.back.T  # position on the page as scanned, before straightening
        bbox = [*original.min(axis=0), *original.max(axis=0)]
        source = {
            "page": self.number,
            "bbox": [round(float(v) * SCALE, 2) for v in bbox],
            "confidence": round(score, 3),
        }
        x0, y0, x1, y1 = (v * SCALE for v in (a, top, b, bottom))
        return Word(text, source, page=self.number, x0=x0, top=y0, x1=x1, bottom=y1)

    def _word_spans(
        self, tokens: list[str], x0: int, x1: int, top: int, bottom: int
    ) -> list[tuple[int, int]]:
        """Cut the line at its widest blank gaps near where the characters predict a space."""
        columns = self.ink[top:bottom, x0:x1].any(axis=0)
        blank = np.flatnonzero(np.diff(np.concatenate([[1], columns.astype(int), [1]])))
        # `blank` alternates between the end and the start of a gap inside the line.
        gaps = [(int(a), int(b)) for a, b in zip(blank[1::2], blank[2::2], strict=False)]
        total = _em_width(" ".join(tokens))
        cuts, done = [], 0.0
        for token in tokens[:-1]:
            done += _em_width(token + " ")
            expected = (done - 0.14) / total * (x1 - x0)
            reach = 0.9 * (bottom - top)
            near = [g for g in gaps if abs((g[0] + g[1]) / 2 - expected) < reach]
            near = [g for g in near if not cuts or g[0] > cuts[-1][1]]
            best = max(near, key=lambda g: g[1] - g[0], default=(int(expected), int(expected)))
            cuts.append(best)
        starts = [0, *(c[1] for c in cuts)]
        ends = [*(c[0] for c in cuts), x1 - x0]
        return [(x0 + a, x0 + max(b, a + 1)) for a, b in zip(starts, ends, strict=True)]

    def _stroke(self, a: int, b: int, top: int, bottom: int) -> float:
        """Mean stroke width in pixels: ink area over half its outline."""
        import cv2

        crop = cv2.copyMakeBorder(self.ink[top:bottom, a:b], 1, 1, 1, 1, cv2.BORDER_CONSTANT)
        area = float(np.count_nonzero(crop))
        edges = np.count_nonzero(np.diff(crop, axis=0)) + np.count_nonzero(np.diff(crop, axis=1))
        return 2 * area / edges if edges else 0.0

    def _bullet(self, x0: int, top: int, bottom: int, em: float) -> tuple[int, int] | None:
        """A small round blob left of the text, which OCR engines drop."""
        import cv2

        left = max(0, int(x0 - 2.6 * em))
        strip = self.ink[top:bottom, left : max(left, int(x0 - 0.15 * em))]
        if strip.size == 0:
            return None
        count, _, stats, centres = cv2.connectedComponentsWithStats(strip)
        blobs = [(s, c) for s, c in zip(stats[1:count], centres[1:count], strict=True) if s[4] > 6]
        further = self.ink[top:bottom, max(0, int(x0 - 6 * em)) : left]
        if len(blobs) != 1 or further.any():
            return None  # other text on the line: a table cell, not a list item
        (x, _, w, h, area), (_, cy) = blobs[0]
        round_ish = 0.6 < w / h < 1.7 and area > 0.55 * w * h and 0.12 * em < h < 0.6 * em
        return (left + int(x), left + int(x + w)) if round_ish and 0.2 < cy / (bottom - top) < 0.8 else None

    def finish(self) -> list[Word]:
        """Compare each line with the page's normal text to settle size and weight."""
        if not self.lines:
            return []
        long = [(ws, s) for ws, s in self.lines if sum(len(w.text) for w in ws) >= 12] or self.lines
        body = median(s for _, s in long)
        normal = median(
            self.strokes[id(w)] for ws, _ in long for w in ws if id(w) in self.strokes for _ in w.text
        )
        out = []
        for words, size in self.lines:
            chars = sum(len(w.text) for w in words)
            stroke = sum(self.strokes.get(id(w), 0) * len(w.text) for w in words) / chars
            heavy = chars >= 3 and stroke > self.BOLD * normal
            # Width gives a noisy size, so a small increase counts only with heavier strokes.
            ratio = min(size / body, 1.2) if chars < 8 else size / body
            larger = ratio >= 1.13 if heavy else ratio >= 1.4 and chars >= 8
            scale = round(ratio * 5) / 5 if larger or ratio < 0.8 else 1.0
            for w in words:
                w.size, w.bold = round(body * scale, 1), heavy
            _keep_spacing(words)
            out += words
        return out


def _rules(gray: np.ndarray) -> list[Rule]:
    """Find table lines with morphological opening."""
    import cv2

    ink = cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 31, 12)
    rules = []
    for horizontal in (True, False):
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (70, 1) if horizontal else (1, 45))
        lines = cv2.morphologyEx(ink, cv2.MORPH_OPEN, kernel)
        grow = cv2.getStructuringElement(cv2.MORPH_RECT, (15, 3) if horizontal else (3, 15))
        lines = cv2.dilate(lines, grow)
        count, _, stats, _ = cv2.connectedComponentsWithStats(lines)
        for x, y, w, h, _ in stats[1:count]:
            if horizontal and h <= 16:
                rules.append(Rule(True, (y + h / 2) * SCALE, x * SCALE, (x + w) * SCALE))
            elif not horizontal and w <= 16:
                rules.append(Rule(False, (x + w / 2) * SCALE, y * SCALE, (y + h) * SCALE))
    return rules
