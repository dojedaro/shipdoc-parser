"""Command line: `shipdoc parse report.pdf -o out/` and `shipdoc verify report.pdf out/source-map.json`."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .pipeline import UnsupportedDocument, parse
from .sourcemap import verifiable, verify


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="shipdoc", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("parse", help="write document.md, source-map.json, chunks.json, fields.json")
    p.add_argument("file", type=Path)
    p.add_argument("-o", "--out", type=Path, default=Path("out"))
    p.add_argument("--max-chunk-chars", type=int, default=1200)
    v = commands.add_parser("verify", help="re-read every mapped word from the original file")
    v.add_argument("file", type=Path)
    v.add_argument("source_map", type=Path)
    args = parser.parse_args(argv)

    for path in (args.file, *([args.source_map] if args.command == "verify" else [])):
        if not path.is_file():
            print(f"error: no such file: {path}", file=sys.stderr)
            return 2
    try:
        if args.command == "parse":
            result = parse(args.file, args.max_chunk_chars)
            result.save(args.out)
            n = len(result.source_map["segments"])
            print(f"{args.out}: {n} words mapped, {len(result.chunks)} chunks, {len(result.fields)} fields")
            for piece in result.source_map["omitted"]:
                where = f"page {piece['source']['page']}, " if "source" in piece else ""
                print(f"left out ({where}{piece['reason']}): {piece['text'][:80]}")
            for warning in result.warnings:
                print(f"warning: {warning}", file=sys.stderr)
            return 0
        source_map = json.loads(args.source_map.read_text(encoding="utf-8"))
        problems = verify(source_map, args.file)
    except (UnsupportedDocument, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    except Exception as e:  # damaged files fail in many library-specific ways
        locked = "password" in repr(e).lower()
        reason = "it needs a password" if locked else f"damaged or not a real document: {type(e).__name__}"
        print(f"error: could not read {args.file} ({reason})", file=sys.stderr)
        return 2
    for line in problems[:20]:
        print(line)
    total = len(verifiable(source_map))
    print(f"{total - len(problems)} of {total} words match the original")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
