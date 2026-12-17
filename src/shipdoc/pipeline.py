"""One call from file to Markdown, source map, chunks and fields."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from . import chunks as chunking
from . import fields as fielding
from . import layout, sourcemap
from .docx_reader import read_docx
from .markdown import render
from .model import Block
from .pdf_reader import Page, needs_ocr, read_pdf


class UnsupportedDocument(ValueError):
    """The file is not a type this parser reads."""


@dataclass(slots=True)
class ParseResult:
    markdown: str
    source_map: dict[str, Any]
    chunks: list[dict[str, Any]]
    fields: list[dict[str, Any]]
    warnings: list[str] = field(default_factory=list)

    def save(self, folder: str | Path) -> None:
        out = Path(folder)
        out.mkdir(parents=True, exist_ok=True)
        (out / "document.md").write_text(self.markdown, encoding="utf-8", newline="\n")
        for name, data in (
            ("source-map.json", self.source_map),
            ("chunks.json", self.chunks),
            ("fields.json", self.fields),
        ):
            text = json.dumps(data, ensure_ascii=False, indent=1)
            (out / name).write_text(text, encoding="utf-8", newline="\n")


def read_blocks(path: Path, max_pages: int | None = None) -> tuple[list[Block], dict[str, Any], list[str]]:
    """Blocks, how they were read (for the source map), and warnings about what was not read."""
    suffix = path.suffix.lower()
    if suffix == ".docx":
        blocks, omitted = read_docx(path)
        return blocks, {"method": "docx", "omitted": omitted}, []
    if suffix != ".pdf":
        raise UnsupportedDocument(f"expected .pdf or .docx, got {suffix or 'no extension'}")
    pages = read_pdf(path, max_pages)
    scans = [p.number for p in pages if needs_ocr(p)]
    if scans:
        pages = _with_ocr(path, pages, scans)
    warnings = [
        f"page {p.number}: an image covers most of the page and any text in it was not read"
        for p in pages
        if p.number not in scans and p.pictured > 0.5 and len(p.words) < 60
    ]
    method = "pdf" if not scans else "ocr" if len(scans) == len(pages) else "mixed"
    blocks = layout.analyse(pages)
    how = {
        "method": method,
        "omitted": [o for p in pages for o in p.omitted],
        "turned_pages": {str(p.number): p.turned for p in pages if p.turned},
    }
    return blocks, how, warnings


def _with_ocr(path: Path, pages: list[Page], scans: list[int]) -> list[Page]:
    try:
        from .ocr import read_scan  # heavy, and only scans need it
    except ImportError as e:
        raise UnsupportedDocument(
            f"page {scans[0]} is a scan; install the OCR extra: pip install shipdoc-parser[ocr]"
        ) from e
    read = {p.number: p for p in read_scan(path, scans)}
    for number, scan in read.items():
        seen = {w.text for w in scan.words}
        page = pages[number - 1]
        scan.words += [w for w in page.words if "field" in w.source and w.text not in seen]
        scan.omitted = page.omitted
    return [read.get(p.number, p) for p in pages]


def parse(path: str | Path, max_chunk_chars: int = 1200, max_pages: int | None = None) -> ParseResult:
    path = Path(path)
    blocks, how, warnings = read_blocks(path, max_pages)
    rendered = render(blocks)
    if not rendered.segments:
        warnings.append("no text was found in this document")
    return ParseResult(
        markdown=rendered.markdown,
        source_map=sourcemap.build(rendered, path, how["method"]) | how,
        chunks=[asdict(c) for c in chunking.chunk(rendered, max_chunk_chars)],
        fields=[
            {"name": f.name, "value": f.value, "evidence": [w.source for w in f.evidence]}
            for f in fielding.extract(blocks)
        ],
        warnings=warnings,
    )
