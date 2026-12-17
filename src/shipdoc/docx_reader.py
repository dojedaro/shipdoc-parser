"""Read a Word document from its own structure, with no layout guessing."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import docx
from docx.document import Document
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

from .layout import heading_style
from .model import Block, Word


def read_docx(path: str | Path) -> list[Block]:
    doc = docx.Document(str(path))
    default = doc.styles["Normal"].font.size
    reader = _Reader(doc, float(default.pt) if default else 11.0)
    return reader.blocks()


class _Reader:
    def __init__(self, doc: Document, default_size: float) -> None:
        self.doc = doc
        self.default_size = default_size

    def blocks(self) -> list[Block]:
        out: list[Block] = []
        for index, item in enumerate(self._body()):
            where = {"block": index}
            if isinstance(item, Table):
                out.append(self._table(item, where))
            elif block := self._paragraph(item, where):
                out.append(block)
        _visual_headings(out)
        return out

    def _body(self) -> Iterator[Paragraph | Table]:
        for el in self.doc.element.body.iterchildren():
            if el.tag == qn("w:p"):
                yield Paragraph(el, self.doc)
            elif el.tag == qn("w:tbl"):
                yield Table(el, self.doc)

    def _paragraph(self, p: Paragraph, where: dict[str, Any]) -> Block | None:
        words = self._words(p, where)
        if not words:
            return None
        style = (p.style.name or "") if p.style is not None else ""
        if m := re.match(r"Heading (\d)", style):
            return Block("heading", words, level=min(3, int(m.group(1))))
        if style == "Title":
            return Block("heading", words, level=1)
        num = p._p.find(f"{qn('w:pPr')}/{qn('w:numPr')}")
        if num is not None or style.startswith("List"):
            return Block("list_item", words, ordered=self._is_ordered(p, num, style))
        return Block("paragraph", words)

    def _words(self, p: Paragraph, where: dict[str, Any]) -> list[Word]:
        words: list[Word] = []
        spaced = True
        for r, run in enumerate(p.runs):
            bold, italic = bool(_font(run, p, "bold")), bool(_font(run, p, "italic"))
            size = _font(run, p, "size")
            points = float(size.pt) if size else self.default_size
            for m in re.finditer(r"\s+|\S+", run.text):
                if m.group().isspace():
                    spaced = True
                    continue
                source = {**where, "run": r, "chars": [m.start(), m.end()]}
                words.append(Word(m.group(), source, bold, italic, spaced, size=points))
                spaced = False
        return words

    def _is_ordered(self, p: Paragraph, num: Any, style: str) -> bool:
        """Follow the paragraph's numbering definition to see if it prints numbers."""
        num_id = None if num is None else num.find(qn("w:numId"))
        if num_id is None:
            return "Number" in style
        root = p.part.numbering_part.element
        abstract = root.xpath(f'w:num[@w:numId="{num_id.get(qn("w:val"))}"]/w:abstractNumId/@w:val')
        if not abstract:
            return False
        fmt = root.xpath(f'w:abstractNum[@w:abstractNumId="{abstract[0]}"]/w:lvl[1]/w:numFmt/@w:val')
        return bool(fmt) and fmt[0] != "bullet"

    def _table(self, t: Table, where: dict[str, Any]) -> Block:
        rows: list[list[list[Word]]] = []
        seen: set[Any] = set()
        for r, row in enumerate(t.rows):
            cells: list[list[Word]] = []
            for c, cell in enumerate(row.cells):
                # python-docx returns a merged cell at every grid position; keep the first.
                words: list[Word] = []
                if cell._tc not in seen:
                    seen.add(cell._tc)
                    for i, p in enumerate(cell.paragraphs):
                        words += self._words(p, {**where, "cell": [r, c], "paragraph": i})
                cells.append(words)
            rows.append(cells)
        return Block("table", rows=rows)


def _font(run: Any, paragraph: Paragraph, name: str) -> Any:
    """Resolve a font property through the run, its character style and the paragraph style."""
    value = getattr(run.font, name)
    for style in (run.style, paragraph.style):
        while value is None and style is not None:
            value, style = getattr(style.font, name), style.base_style
    return value


def _visual_headings(blocks: list[Block]) -> None:
    """Many ship forms use bold or capitals instead of heading styles; treat those alike."""
    sizes: Counter[float] = Counter()
    for b in blocks:
        for w in b.all_words():
            sizes[w.size] += len(w.text)
    if not sizes:
        return
    body = sizes.most_common(1)[0][0]
    styles: dict[int, tuple[float, int, int]] = {}
    for i, b in enumerate(blocks):
        if b.kind == "paragraph":
            size, bold = max(w.size for w in b.words), all(w.bold for w in b.words)
            if style := heading_style(b.text, size, bold, body):
                styles[i] = style
    deepest = max((b.level for b in blocks if b.kind == "heading"), default=0)
    order = sorted(set(styles.values()), reverse=True)
    for i, s in styles.items():
        blocks[i].kind = "heading"
        blocks[i].level = min(3, deepest + order.index(s) + 1)
