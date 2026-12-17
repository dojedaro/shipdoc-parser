"""The document model every reader produces and every later step consumes.

The smallest unit is a `Word` that remembers where it came from. Nothing downstream
creates text that has no source, which is what makes the source map exact.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

BlockKind = Literal["heading", "paragraph", "list_item", "table"]


@dataclass(slots=True)
class Word:
    """A run of non-space characters in one style, with its origin."""

    text: str
    source: dict[str, Any]
    bold: bool = False
    italic: bool = False
    space_before: bool = True
    spaced: bool = False  # the file itself has a space character before this word
    # Geometry is only set for PDF and OCR words; DOCX has no fixed layout.
    page: int = 0
    x0: float = 0.0
    top: float = 0.0
    x1: float = 0.0
    bottom: float = 0.0
    size: float = 0.0

    @property
    def height(self) -> float:
        return self.bottom - self.top

    @property
    def cx(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def cy(self) -> float:
        return (self.top + self.bottom) / 2


@dataclass(slots=True)
class Block:
    kind: BlockKind
    words: list[Word] = field(default_factory=list)
    level: int = 0  # headings only, 1-3
    ordered: bool = False  # list items only
    marker: Word | None = None  # list items only
    rows: list[list[list[Word]]] = field(default_factory=list)  # tables: rows > cells > words

    @property
    def text(self) -> str:
        return join(self.words)

    def all_words(self) -> list[Word]:
        if self.kind == "table":
            return [w for row in self.rows for cell in row for w in cell]
        return self.words


def join(words: list[Word]) -> str:
    """Plain text of a word list, honouring words that touch (`VLSFO` + `:`)."""
    out: list[str] = []
    for i, w in enumerate(words):
        if i and w.space_before:
            out.append(" ")
        out.append(w.text)
    return "".join(out)
