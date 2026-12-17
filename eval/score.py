"""Score any Markdown parser against truth.json, with the same code for every parser.

The Markdown is read back with one small reader, so a parser is judged only on its output.

Metrics (document averages, 0 to 1, higher is better)
  text        word-level similarity of all text, in order
  structure   F1 over (block type, text): right block, right type, right boundaries
  headings    F1 over heading text; levels are reported separately
  tables      F1 over cells (row, column, text), with tables paired by best overlap
  emphasis    F1 over bold and italic words outside headings and tables
  furniture   share of page headers and footers left out
"""

from __future__ import annotations

import html
import re
from collections import Counter
from difflib import SequenceMatcher
from typing import Any

Block = dict[str, Any]


def norm(text: str) -> str:
    """Ignore differences that are typographic, not parsing errors."""
    text = html.unescape(text)
    for a, b in {"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-", "−": "-"}.items():
        text = text.replace(a, b)
    text = re.sub(r"\s+", " ", text.replace("\u00a0", " "))
    return re.sub(r" (?=[.,;:!?)])", "", text).strip().lower()


_MARKER = re.compile(r"\*{1,3}|_{1,3}")


def _inside_word(md: str, start: int, end: int) -> bool:
    return start > 0 and end < len(md) and md[start - 1].isalnum() and md[end].isalnum()


def _runs(md: str) -> list[tuple[str, bool, bool]]:
    """Split inline Markdown into (text, bold, italic)."""
    out: list[tuple[str, bool, bool]] = []
    bold = italic = False
    buffer = ""
    i = 0
    md = re.sub(r"<br\s*/?>", " ", md)
    md = re.sub(r"</?(?:u|sup|sub)>", "", md)
    while i < len(md):
        if md[i] == "\\" and i + 1 < len(md) and not md[i + 1].isalnum():
            buffer += md[i + 1]
            i += 2
            continue
        marker = _MARKER.match(md, i)
        if marker and md[i] == "_" and _inside_word(md, i, marker.end()):
            marker = None  # snake_case
        if marker:
            out.append((buffer, bold, italic))
            buffer = ""
            n = len(marker[0])
            if n >= 2:
                bold = not bold
            if n in (1, 3):
                italic = not italic
            i += n
            continue
        buffer += md[i]
        i += 1
    out.append((buffer, bold, italic))
    return [r for r in out if r[0]]


def _plain(md: str) -> str:
    return norm("".join(t for t, _, _ in _runs(md)))


def _styled_words(runs: list[tuple[str, bool, bool]]) -> list[tuple[str, str]]:
    out = []
    for text, bold, italic in runs:
        for word in re.findall(r"\w[\w.,'/°-]*\w|\w", norm(text)):
            out += [(word, "b")] if bold else []
            out += [(word, "i")] if italic else []
    return out


def _canonical(rows: list[list[str]]) -> list[list[str]]:
    """Blank a cell that repeats its left or upper neighbour.

    Some parsers print a merged cell once, others repeat it. Applied to output and truth
    alike, this makes both styles score the same.
    """
    return [
        [
            ""
            if (c and row[c - 1] == text) or (r and c < len(rows[r - 1]) and rows[r - 1][c] == text)
            else text
            for c, text in enumerate(row)
        ]
        for r, row in enumerate(rows)
    ]


def read_markdown(md: str) -> list[Block]:
    """A forgiving reader for the Markdown subset that document parsers emit."""
    md = re.sub(r"<!--.*?-->", "", md, flags=re.S)
    blocks: list[Block] = []
    paragraph: list[str] = []

    def flush() -> None:
        if paragraph:
            text = " ".join(paragraph)
            blocks.append({"type": "paragraph", "text": _plain(text), "styled": _styled_words(_runs(text))})
            paragraph.clear()

    lines = md.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        if not line or re.fullmatch(r"[-*_]{3,}", line):
            flush()
        elif m := re.match(r"(#{1,6})\s+(.*)", line):
            flush()
            blocks.append({"type": "heading", "level": len(m[1]), "text": _plain(m[2]), "styled": []})
        elif line.startswith("|"):
            flush()
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                row = lines[i].strip()
                if not re.fullmatch(r"\|(?:\s*:?-{2,}:?\s*\|)+", row):
                    cells = re.split(r"(?<!\\)\|", row.strip("|") if not row.startswith("||") else row[1:-1])
                    rows.append([_plain(c.strip()) for c in cells])
                i += 1
            blocks.append({"type": "table", "rows": _canonical([r for r in rows if any(r)])})
            continue
        elif m := re.match(r"(?:[-*+•]|\d{1,3}[.)])\s+(.*)", line):
            flush()
            text = m[1]
            # Continuation lines belong to the item.
            while (
                i + 1 < len(lines)
                and re.match(r"\s{2,}\S", lines[i + 1])
                and not re.match(r"\s*(?:[-*+•]|\d{1,3}[.)])\s", lines[i + 1])
            ):
                i += 1
                text += " " + lines[i].strip()
            blocks.append({"type": "list_item", "text": _plain(text), "styled": _styled_words(_runs(text))})
        else:
            paragraph.append(line)
        i += 1
    flush()
    return blocks


def read_truth(truth: dict[str, Any]) -> list[Block]:
    out: list[Block] = []
    for b in truth["blocks"]:
        if b["type"] == "table":
            rows = [[norm(c) for c in r] for r in b["rows"]]
            out.append({"type": "table", "rows": _canonical([r for r in rows if any(r)])})
            continue
        runs = [(r["t"], r.get("b", False), r.get("i", False)) for r in b["runs"]]
        out.append(
            {
                "type": b["type"],
                "level": b.get("level", 0),
                "text": norm("".join(t for t, _, _ in runs)),
                "styled": [] if b["type"] == "heading" else _styled_words(runs),
            }
        )
    return out


def f1(got: Counter[Any], want: Counter[Any]) -> float | None:
    if not want:
        return None if not got else 0.0
    hit = sum((got & want).values())
    return 2 * hit / (sum(got.values()) + sum(want.values()))


def _tables(blocks: list[Block]) -> list[Counter[Any]]:
    """Each table as its cells, keyed by row, column and text; empty cells don't count."""
    return [
        Counter((r, c, text) for r, row in enumerate(b["rows"]) for c, text in enumerate(row) if text)
        for b in blocks
        if b["type"] == "table"
    ]


def table_f1(got: list[Block], want: list[Block]) -> float | None:
    """Cell F1 after pairing tables by overlap, so one missed table can't shift the others."""
    a, b = _tables(got), _tables(want)
    if not b:
        return None if not a else 0.0
    pairs = sorted(
        ((sum((x & y).values()), i, j) for i, x in enumerate(a) for j, y in enumerate(b)), reverse=True
    )
    hit, used_a, used_b = 0, set(), set()
    for n, i, j in pairs:
        if i not in used_a and j not in used_b:
            hit += n
            used_a.add(i)
            used_b.add(j)
    return 2 * hit / sum(sum(t.values()) for t in [*a, *b])


def _words(blocks: list[Block]) -> list[str]:
    parts = [" ".join(c for r in b["rows"] for c in r) if b["type"] == "table" else b["text"] for b in blocks]
    return " ".join(parts).split()


def _strip_marker(text: str) -> str:
    return re.sub(r"^\(?(?:\d{1,2}(?:\.\d{1,2})*|[a-z]|[ivx]{1,4})[.)]\s+", "", text)


def score(markdown: str, truth: dict[str, Any]) -> dict[str, float | None]:
    got, want = read_markdown(markdown), read_truth(truth)

    def keyed(blocks: list[Block]) -> Counter[Any]:
        return Counter(
            (
                b["type"],
                _strip_marker(b["text"]) if b["type"] != "table" else "/".join(map("|".join, b["rows"])),
            )
            for b in blocks
        )

    def headings(blocks: list[Block]) -> Counter[str]:
        return Counter(b["text"] for b in blocks if b["type"] == "heading")

    text = " ".join(_words(got))
    # A footer may repeat words that the body also says, so only extra copies are leaks.
    body = " ".join(_words(want))
    furniture = [norm(f) for f in truth.get("furniture", [])]
    return {
        "text": SequenceMatcher(None, _words(got), _words(want), autojunk=False).ratio(),
        "structure": f1(keyed(got), keyed(want)),
        "headings": f1(headings(got), headings(want)),
        "tables": table_f1(got, want),
        "emphasis": f1(
            Counter(w for b in got for w in b.get("styled", [])),
            Counter(w for b in want for w in b.get("styled", [])),
        ),
        "furniture": sum(text.count(f) <= body.count(f) for f in furniture) / len(furniture)
        if furniture and text
        else None,
    }


def score_fields(got: dict[str, Any], want: dict[str, Any]) -> tuple[int, int, int]:
    """(correct, extracted, expected). Fuel counts once per grade."""

    def flat(fields: dict[str, Any]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, v in fields.items():
            if isinstance(v, dict):
                out |= {f"{k}.{re.sub(r'[^A-Z0-9]', '', g.upper())}": float(x) for g, x in v.items()}
            else:
                out[k] = v if isinstance(v, int | float) else re.sub(r"[\s.,]+", "", norm(str(v)))
        return out

    a, b = flat(got), flat(want)
    for fields in (a, b):  # "M/V Corrin Bay" and "Corrin Bay" name the same ship
        if "vessel_name" in fields:
            fields["vessel_name"] = re.sub(r"^m/?v", "", fields["vessel_name"])
    return sum(1 for k, v in a.items() if k in b and b[k] == v), len(a), len(b)
