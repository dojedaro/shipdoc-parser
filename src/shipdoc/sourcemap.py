"""Build `source-map.json`, look positions up in it, and prove it against the original file."""

from __future__ import annotations

import hashlib
import re
from bisect import bisect_right
from pathlib import Path
from typing import Any

import pdfplumber
from docx.table import Table

from .docx_walk import body_items, cell_paragraphs, open_docx
from .markdown import Rendered
from .pdf_pages import form_and_notes, is_level, turned

VERSION = 1


def build(rendered: Rendered, path: Path, method: str) -> dict[str, Any]:
    """The source map: one segment per word, one entry per block, hashes of both ends."""
    return {
        "version": VERSION,
        "document": path.name,
        "document_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "markdown_sha256": hashlib.sha256(rendered.markdown.encode()).hexdigest(),
        "method": method,
        "units": "points from the top-left of the page" if method != "docx" else "word structure",
        "blocks": [
            {"id": b.id, "kind": b.kind, "md": [b.start, b.end], "source": _block_source(b, rendered)}
            for b in rendered.blocks
        ],
        "segments": [{"md": [s.start, s.end], "text": s.text, "source": s.source} for s in rendered.segments],
    }


def _block_source(block: Any, rendered: Rendered) -> list[dict[str, Any]]:
    inside = [s.source for s in rendered.segments if block.start <= s.start < block.end]
    return merge_sources(inside)


def merge_sources(sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Summarise word sources: one box per page for PDFs, one entry per block for DOCX."""
    boxes: dict[int, list[float]] = {}
    docx_blocks: list[int] = []
    for s in sources:
        if "bbox" in s:
            x0, top, x1, bottom = s["bbox"]
            b = boxes.setdefault(s["page"], [x0, top, x1, bottom])
            boxes[s["page"]] = [min(b[0], x0), min(b[1], top), max(b[2], x1), max(b[3], bottom)]
        elif s["block"] not in docx_blocks:
            docx_blocks.append(s["block"])
    return [{"page": p, "bbox": b} for p, b in boxes.items()] or [{"block": b} for b in docx_blocks]


def lookup(source_map: dict[str, Any], start: int, end: int) -> list[dict[str, Any]]:
    """Segments of the original that produced Markdown characters [start, end)."""
    segments = source_map["segments"]
    first = bisect_right([s["md"][1] for s in segments], start)
    found = []
    for s in segments[first:]:
        if s["md"][0] >= end:
            break
        found.append(s)
    return found


def verify(source_map: dict[str, Any], path: str | Path) -> list[str]:
    """Re-read every segment from the original file; return a list of mismatches.

    This opens the document again and reads only the recorded location, so it does not
    trust anything the parser kept in memory. Words read by OCR are skipped: they have no
    text layer to compare with.
    """
    if source_map["method"] == "ocr":
        raise ValueError("an OCR source map points at pixels; there is no text layer to verify")
    read = _docx_texts if source_map["method"] == "docx" else _pdf_texts
    segments = verifiable(source_map)
    problems = []
    for s, actual in zip(segments, read(segments, path), strict=True):
        if _squash(actual) != _squash(s["text"]):
            problems.append(f"{s['source']}: expected {s['text']!r}, found {actual!r}")
    return problems


def verifiable(source_map: dict[str, Any]) -> list[dict[str, Any]]:
    return [s for s in source_map["segments"] if "confidence" not in s["source"]]


def _squash(text: str) -> str:
    return re.sub(r"\s+", "", text)


def _pdf_texts(segments: list[dict[str, Any]], path: str | Path) -> list[str]:
    out = []
    with pdfplumber.open(path) as pdf:
        raw = [turned(p)[0] for p in pdf.pages]
        pages = [p.dedupe_chars(tolerance=1) for p in raw]
        filled: dict[int, list[dict[str, Any]]] = {}
        chars = [[c for c in p.chars if is_level(c)] for p in pages]
        for s in segments:
            number = s["source"]["page"]
            x0, top, x1, bottom = s["source"]["bbox"]
            if "field" in s["source"]:
                if number not in filled:
                    filled[number] = form_and_notes(raw[number - 1])[0]
                here = [f["value"] for f in filled[number] if f["source"]["bbox"] == s["source"]["bbox"]]
                out.append(next((t for v in here for t in v.split() if t == s["text"]), " ".join(here)))
                continue
            hit = [
                c
                for c in chars[number - 1]
                if x0 <= (c["x0"] + c["x1"]) / 2 <= x1 and top <= (c["top"] + c["bottom"]) / 2 <= bottom
            ]
            out.append("".join(c["text"] for c in sorted(hit, key=lambda c: c["x0"])))
    return out


def _docx_texts(segments: list[dict[str, Any]], path: str | Path) -> list[str]:
    body = body_items(open_docx(path))
    tables: dict[int, list[Any]] = {}
    out = []
    for s in segments:
        src = s["source"]
        item = body[src["block"]]
        if isinstance(item, Table):
            if src["block"] not in tables:
                tables[src["block"]] = [list(r.cells) for r in item.rows]
            r, c = src["cell"]
            paragraph = cell_paragraphs(tables[src["block"]][r][c])[src["paragraph"]]
        else:
            paragraph = item
        a, b = src["chars"]
        out.append(paragraph.runs[src["run"]].text[a:b])
    return out
