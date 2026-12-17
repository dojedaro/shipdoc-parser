"""Render blocks to Markdown while recording where every word landed."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .model import Block, Word

_SPECIAL = re.compile(r"([\\`*_|<>\[\]])")


@dataclass(slots=True)
class Segment:
    """Markdown characters [start, end) came from `source`. `text` is the unescaped word."""

    start: int
    end: int
    text: str
    source: dict[str, Any]


@dataclass(slots=True)
class RenderedBlock:
    id: int
    kind: str
    level: int
    start: int
    end: int
    row_spans: list[tuple[int, int]] = field(default_factory=list)  # tables only


@dataclass(slots=True)
class Rendered:
    markdown: str
    segments: list[Segment]
    blocks: list[RenderedBlock]


def escape(text: str) -> str:
    return _SPECIAL.sub(r"\\\1", text)


class _Writer:
    def __init__(self) -> None:
        self.parts: list[str] = []
        self.pos = 0
        self.segments: list[Segment] = []

    def raw(self, text: str) -> None:
        self.parts.append(text)
        self.pos += len(text)

    def word(self, w: Word, *, line_start: bool = False) -> None:
        text = escape(w.text)
        if line_start:
            # A paragraph that happens to start like Markdown must not become a list or heading.
            text = re.sub(r"^([#+-])(?=$|#)", r"\\\1", text)
            text = re.sub(r"^(\d+)([.)])$", r"\1\\\2", text)
        start = self.pos
        self.raw(text)
        self.segments.append(Segment(start, self.pos, w.text, w.source))

    def inline(self, words: list[Word], *, styled: bool, line_start: bool = False) -> None:
        """Write words, opening and closing emphasis markers where the style changes."""
        style = ""
        for i, w in enumerate(words):
            wanted = ("**" if w.bold else "") + ("*" if w.italic else "") if styled else ""
            if wanted != style and style:
                self.raw(style)
            if i and w.space_before:
                self.raw(" ")
            if wanted != style and wanted:
                self.raw(wanted)
            style = wanted
            self.word(w, line_start=line_start and i == 0 and not wanted)
        self.raw(style)


def render(blocks: list[Block]) -> Rendered:
    out = _Writer()
    rendered: list[RenderedBlock] = []
    number = 0
    previous = ""
    for i, b in enumerate(blocks):
        if i:
            tight = b.kind == "list_item" == previous
            out.raw("\n" if tight else "\n\n")
        number = number + 1 if b.kind == "list_item" == previous and b.ordered else 1
        start = out.pos
        spans: list[tuple[int, int]] = []
        if b.kind == "heading":
            out.raw("#" * b.level + " ")
            out.inline(b.words, styled=False)
        elif b.kind == "list_item":
            out.raw(_marker(b, number))
            out.inline(b.words, styled=True)
        elif b.kind == "table":
            spans = _table(out, b)
        else:
            out.inline(b.words, styled=True, line_start=True)
        rendered.append(RenderedBlock(i, b.kind, b.level, start, out.pos, spans))
        previous = b.kind
    out.raw("\n")
    return Rendered("".join(out.parts), out.segments, rendered)


def _marker(b: Block, number: int) -> str:
    """Keep the printed number when the source shows one; Word lists are counted instead."""
    if not b.ordered:
        return "- "
    printed = re.fullmatch(r"\(?(\d+)[.)]", b.marker.text) if b.marker else None
    if b.marker and not printed:
        return f"- {escape(b.marker.text)} "  # (a), iv., 2.1: Markdown has no such list type
    return f"{printed.group(1) if printed else number}. "


def _table(out: _Writer, b: Block) -> list[tuple[int, int]]:
    spans = []
    for r, row in enumerate(b.rows):
        if r:
            out.raw("\n")
        start = out.pos
        out.raw("|")
        for cell in row:
            out.raw(" ")
            out.inline(cell, styled=False)
            out.raw(" |" if cell else "|")
        if r == 0:
            out.raw("\n|" + " --- |" * len(row))
        spans.append((start, out.pos))
    return spans
