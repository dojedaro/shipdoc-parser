"""Cut Markdown into retrieval chunks that keep structure and can be traced to the original.

Rules: a chunk stays inside one section, a table is only cut between rows and repeats its
header row, and each chunk lists the exact Markdown ranges it was built from.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .markdown import Rendered, RenderedBlock
from .sourcemap import merge_sources


@dataclass(slots=True)
class Chunk:
    id: int
    headings: list[str]  # the section path, outermost first
    md: list[list[int]]  # Markdown ranges, in order
    text: str
    sources: list[dict[str, Any]] = field(default_factory=list)


def chunk(rendered: Rendered, max_chars: int = 1200) -> list[Chunk]:
    if max_chars < 100:
        raise ValueError("max_chars must be at least 100")
    md = rendered.markdown
    chunks: list[Chunk] = []
    path: list[tuple[int, str]] = []
    open_ranges: list[list[int]] = []

    def close() -> None:
        # A heading with nothing under it yet waits for its content.
        if open_ranges:
            chunks.append(_make(len(chunks), rendered, [h for _, h in path], open_ranges))
            open_ranges.clear()

    def size() -> int:
        return sum(b - a for a, b in open_ranges)

    only_headings = True
    for block in rendered.blocks:
        if block.kind == "heading":
            if not only_headings:
                close()
            path = [(lv, h) for lv, h in path if lv < block.level]
            path.append((block.level, md[block.start : block.end].lstrip("# ")))
            open_ranges.append([block.start, block.end])
            only_headings = True
            continue
        for ranges in _pieces(block, md, max_chars):
            if not only_headings and size() + sum(b - a for a, b in ranges) > max_chars:
                close()
            open_ranges.extend(ranges)
            only_headings = False
    close()
    return chunks


def _pieces(block: RenderedBlock, md: str, max_chars: int) -> list[list[list[int]]]:
    """A block as one piece, or several when it is longer than a chunk may be."""
    if block.end - block.start <= max_chars:
        return [[[block.start, block.end]]]
    if block.kind == "table":
        header, *body = [list(s) for s in block.row_spans]
        pieces: list[list[list[int]]] = []
        current = [header]
        for row in body:
            if len(current) > 1 and sum(b - a for a, b in [*current, row]) > max_chars:
                pieces.append(current)
                current = [header]
            current.append(row)
        return [*pieces, current]
    out, start = [], block.start
    while block.end - start > max_chars:
        window = md[start : start + max_chars]
        cut = max(window.rfind(". ") + 1, 0) or window.rfind(" ")
        cut = cut if cut > 0 else max_chars
        out.append([[start, start + cut]])
        start += cut
        while md[start] == " ":
            start += 1
    return [*out, [[start, block.end]]]


def _make(number: int, rendered: Rendered, headings: list[str], ranges: list[list[int]]) -> Chunk:
    parts: list[str] = []
    for i, (a, b) in enumerate(ranges):
        if i:
            before = ranges[i - 1][0]
            same_table = any(b.kind == "table" and b.start <= before < a < b.end for b in rendered.blocks)
            parts.append("\n" if same_table else "\n\n")
        parts.append(rendered.markdown[a:b])
    inside = [s.source for a, b in ranges for s in rendered.segments if s.start < b and s.end > a]
    return Chunk(number, headings, [list(r) for r in ranges], "".join(parts), merge_sources(inside))
