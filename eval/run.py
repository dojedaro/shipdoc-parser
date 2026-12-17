"""Run parsers over a split and score them.

    python eval/run.py dev --parsers shipdoc
    python eval/run.py heldout --parsers shipdoc pymupdf4llm docling --save

Formats: pdf (text layer), docx, scan (image only). Each parser's Markdown is saved next to
the scores, so every number can be traced to an output.
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
import time
from collections import defaultdict
from functools import lru_cache
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from statistics import mean
from typing import Any

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from score import score, score_fields

ROOT = Path(__file__).parent
FILES = {"pdf": "doc.pdf", "docx": "doc.docx", "scan": "scan.pdf"}
METRICS = ["text", "structure", "headings", "tables", "emphasis", "furniture"]


def run_shipdoc(path: Path) -> tuple[str, dict[str, Any]]:
    from shipdoc import parse
    from shipdoc.sourcemap import verify

    result = parse(path)
    extra: dict[str, Any] = {"fields": {f["name"]: f["value"] for f in result.fields}}
    extra["words"] = len(result.source_map["segments"])
    if result.source_map["method"] != "ocr":
        extra["source_mismatches"] = len(verify(result.source_map, path))
    return result.markdown, extra


def run_pymupdf4llm(path: Path) -> tuple[str, dict[str, Any]]:
    import pymupdf4llm

    return pymupdf4llm.to_markdown(str(path), header=False, footer=False, show_progress=False), {}


@lru_cache(maxsize=1)
def _docling() -> Any:
    from docling.document_converter import DocumentConverter

    return DocumentConverter()


def run_docling(path: Path) -> tuple[str, dict[str, Any]]:
    return _docling().convert(path).document.export_to_markdown(), {}


PARSERS = {"shipdoc": run_shipdoc, "pymupdf4llm": run_pymupdf4llm, "docling": run_docling}


def evaluate(split: str, name: str, formats: list[str], save: Path | None) -> list[dict[str, Any]]:
    out = []
    for folder in sorted(p.parent for p in (ROOT / split).glob("*/truth.json")):
        truth = json.loads((folder / "truth.json").read_text(encoding="utf-8"))
        for fmt in formats:
            path = folder / FILES[fmt]
            if not path.exists() or (fmt == "docx" and name == "pymupdf4llm"):
                continue
            started = time.perf_counter()
            error = None
            try:
                markdown, extra = PARSERS[name](path)
            except Exception as e:  # a crash is a result: it scores zero and is reported
                markdown, extra, error = "", {}, f"{type(e).__name__}: {e}"
            row = {"parser": name, "id": truth["id"], "format": fmt, "seconds": time.perf_counter() - started}
            row |= {"scores": score(markdown, truth), "error": error}
            if name == "shipdoc":
                correct, got, want = score_fields(extra.get("fields", {}), truth["fields"])
                row |= {"fields": [correct, got, want], "extracted": extra.get("fields", {})}
                row |= {k: extra[k] for k in ("words", "source_mismatches") if k in extra}
            out.append(row)
            if save:
                target = save / "outputs" / name / f"{truth['id']}.{fmt}.md"
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(markdown, encoding="utf-8", newline="\n")
    return out


def summarise(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        groups[r["format"], r["parser"]].append(r)
    table = []
    for (fmt, name), rs in sorted(groups.items()):
        line: dict[str, Any] = {"format": fmt, "parser": name, "documents": len(rs)}
        for m in METRICS:
            values = [r["scores"][m] for r in rs if r["scores"][m] is not None]
            line[m] = round(mean(values), 3) if values else None
        line["seconds_per_document"] = round(mean(r["seconds"] for r in rs), 2)
        line["errors"] = sum(1 for r in rs if r["error"])
        if name == "shipdoc":
            c, g, w = (sum(r["fields"][i] for r in rs) for i in range(3))
            line["fields"] = {"correct": c, "extracted": g, "expected": w}
            if fmt != "scan":
                line["source_map"] = {
                    "words": sum(r.get("words", 0) for r in rs),
                    "mismatches": sum(r.get("source_mismatches", 0) for r in rs),
                }
        table.append(line)
    return table


def check(split: str, name: str, table: list[dict[str, Any]]) -> None:
    """Guard the published numbers against regressions."""
    saved = json.loads((ROOT / "results" / split / f"{name}.json").read_text(encoding="utf-8"))["summary"]
    before = {line["format"]: line for line in saved}
    worse = [
        f"{line['format']} {m}: {line[m]} < {before[line['format']][m]}"
        for line in table
        for m in METRICS
        if line[m] is not None and line[m] < before[line["format"]][m] - 0.002
    ]
    worse += [
        f"{line['format']}: source map mismatches"
        for line in table
        if line.get("source_map", {}).get("mismatches")
    ]
    worse += [
        f"{line['format']}: fewer correct fields"
        for line in table
        if line["fields"]["correct"] < before[line["format"]]["fields"]["correct"]
    ]
    if worse:
        raise SystemExit("\n".join(worse))


def _version(package: str) -> str:
    try:
        return version(package)
    except PackageNotFoundError:
        return "not installed"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("split")
    ap.add_argument("--parsers", nargs="+", default=["shipdoc"], choices=PARSERS)
    ap.add_argument("--formats", nargs="+", default=list(FILES), choices=FILES)
    ap.add_argument("--save", action="store_true", help="write eval/results/<split>/")
    ap.add_argument("--detail", action="store_true", help="print every document")
    ap.add_argument("--check", action="store_true", help="fail if a score is below the saved one")
    args = ap.parse_args()
    for name in args.parsers:
        folder = ROOT / "results" / args.split if args.save else None
        rows = evaluate(args.split, name, args.formats, folder)
        table = summarise(rows)
        if folder:
            info = {
                "python": platform.python_version(),
                "machine": platform.processor(),
                "versions": {
                    p: _version(p)
                    for p in ("pdfplumber", "python-docx", "rapidocr", "pymupdf4llm", "docling")
                },
            }
            data = {
                "split": args.split,
                "parser": name,
                "environment": info,
                "summary": table,
                "documents": rows,
            }
            text = json.dumps(data, ensure_ascii=False, indent=1)
            (folder / f"{name}.json").write_text(text, encoding="utf-8", newline="\n")
        if args.detail:
            for r in rows:
                s = "  ".join(f"{m}={v:.2f}" if v is not None else f"{m}=-" for m, v in r["scores"].items())
                print(f"{r['id']:14} {r['format']:5} {s}  fields={r.get('fields')} {r['error'] or ''}")
        for line in table:
            print(json.dumps(line, ensure_ascii=False))
        if args.check:
            check(args.split, name, table)


if __name__ == "__main__":
    main()
