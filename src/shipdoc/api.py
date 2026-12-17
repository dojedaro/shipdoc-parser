"""HTTP API. Run with: uvicorn shipdoc.api:app"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, HTTPException, Query, UploadFile

from .pipeline import parse

MAX_BYTES = 20 * 1024 * 1024
MAX_PAGES = 50
MAGIC = {".pdf": b"%PDF-", ".docx": b"PK\x03\x04"}

app = FastAPI(title="shipdoc-parser", version="0.1.0")


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/parse")
def parse_document(
    file: UploadFile, max_chunk_chars: Annotated[int, Query(ge=100, le=20000)] = 1200
) -> dict[str, Any]:
    """Parse one PDF or DOCX. A plain `def`, so FastAPI runs the CPU work in a thread."""
    name = Path(file.filename or "").name
    suffix = Path(name).suffix.lower()
    if suffix not in MAGIC:
        raise HTTPException(415, "only .pdf and .docx files are supported")
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "file is larger than 20 MB")
    if not data.startswith(MAGIC[suffix]):
        raise HTTPException(415, f"the content is not a {suffix} file")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / f"document{suffix}"  # never use the client's name on disk
        path.write_bytes(data)
        try:
            result = parse(path, max_chunk_chars, MAX_PAGES)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        except Exception as e:  # damaged or encrypted files fail in many library-specific ways
            raise HTTPException(422, f"could not read this document ({type(e).__name__})") from e
    result.source_map["document"] = name
    return {
        "markdown": result.markdown,
        "source_map": result.source_map,
        "chunks": result.chunks,
        "fields": result.fields,
        "warnings": result.warnings,
    }
