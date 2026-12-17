"""One call from file to Markdown, source map, chunks and fields."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from . import chunks as chunking
from . import fields as fielding
from . import layout, sourcemap
from .docx_reader import read_docx
from .markdown import render
from .model import Block
from .pdf_reader import needs_ocr, read_pdf


class UnsupportedDocument(ValueError):
    """The file is not a type this parser reads."""


@dataclass(slots=True)
class ParseResult:
    markdown: str
    source_map: dict[str, Any]
    chunks: list[dict[str, Any]]
    fields: list[dict[str, Any]]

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


def read_blocks(path: Path) -> tuple[list[Block], str]:
    suffix = path.suffix.lower()
    if suffix == ".docx":
        return read_docx(path), "docx"
    if suffix != ".pdf":
        raise UnsupportedDocument(f"expected .pdf or .docx, got {suffix or 'no extension'}")
    pages = read_pdf(path)
    if not needs_ocr(pages):
        return layout.analyse(pages), "pdf"
    from .ocr import read_scan  # heavy, and only scans need it

    return layout.analyse(read_scan(path)), "ocr"


def parse(path: str | Path, max_chunk_chars: int = 1200) -> ParseResult:
    path = Path(path)
    blocks, method = read_blocks(path)
    rendered = render(blocks)
    return ParseResult(
        markdown=rendered.markdown,
        source_map=sourcemap.build(rendered, path, method),
        chunks=[asdict(c) for c in chunking.chunk(rendered, max_chunk_chars)],
        fields=[
            {"name": f.name, "value": f.value, "evidence": [w.source for w in f.evidence]}
            for f in fielding.extract(blocks)
        ],
    )
