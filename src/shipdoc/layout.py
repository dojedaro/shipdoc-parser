"""Turn positioned words into ordered blocks: columns, tables, paragraphs, lists, headings.

Works the same on words from a PDF text layer and on words from OCR.
"""

from __future__ import annotations

import itertools
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from statistics import median

from .model import Block, Word, join
from .pdf_reader import Page
from .tables import TableRegion, aligned_table, find_gutters, is_header_of, ruled_tables

BULLET = re.compile(r"^[•◦▪●○■□‣∙·\uf0b7\uf0a7\uf06f–—\-*]$")
ORDERED = re.compile(r"^\(?(?:\d{1,2}|[a-z]|[ivx]{1,4})[.)]$|^\d{1,2}(?:\.\d{1,2})+[.)]?$")
PAGE_NUMBER = re.compile(
    r"^(?:page|pg\.?|sheet)\s*\d+(?:\s*(?:of|/|-)\s*\d+)?$|^\d+\s*(?:of|/)\s*\d+$|^-?\s*\d{1,3}\s*-?$",
    re.I,
)
SENTENCE_END = re.compile(r"[.!?:;][\"')\]]*$")


@dataclass(slots=True)
class Line:
    """One printed line, or the part of it that lies in one column."""

    words: list[Word]
    page: int = 0

    @property
    def x0(self) -> float:
        return self.words[0].x0

    @property
    def x1(self) -> float:
        return max(w.x1 for w in self.words)

    @property
    def top(self) -> float:
        return min(w.top for w in self.words)

    @property
    def bottom(self) -> float:
        return max(w.bottom for w in self.words)

    @property
    def size(self) -> float:
        return Counter(w.size for w in self.words for _ in w.text).most_common(1)[0][0]

    @property
    def bold(self) -> bool:
        return all(w.bold for w in self.words)

    @property
    def text(self) -> str:
        return join(self.words)


Item = Line | TableRegion


@dataclass(slots=True)
class Flow:
    """A stream of lines and tables read top to bottom (a column or a full page)."""

    x0: float
    x1: float
    items: list[Item] = field(default_factory=list)


@dataclass(slots=True)
class Para:
    """A block before headings are known, with the geometry needed to classify it."""

    block: Block
    page: int
    size: float = 0.0
    bold: bool = False
    lines: int = 1
    columns: list[float] = field(default_factory=list)
    x1: float = 0.0
    flow_x1: float = 0.0


def _same_row(a: Item | Word, b: Item | Word) -> bool:
    overlap = min(a.bottom, b.bottom) - max(a.top, b.top)
    return overlap > 0.55 * min(a.bottom - a.top, b.bottom - b.top)


def _is_marker(w: Word) -> bool:
    return bool(BULLET.match(w.text) or ORDERED.match(w.text))


def fragments(words: list[Word]) -> list[Line]:
    """Group words into printed lines, then cut each line at wide gaps."""
    rows: list[list[Word]] = []
    for w in sorted(words, key=lambda w: (w.cy, w.x0)):
        for row in reversed(rows[-6:]):
            if _same_row(w, row[0]):
                row.append(w)
                break
        else:
            rows.append([w])
    out: list[Line] = []
    for row in rows:
        row.sort(key=lambda w: w.x0)
        current = [row[0]]
        row[0].space_before = True
        for prev, w in itertools.pairwise(row):
            gap = w.x0 - prev.x1
            w.space_before = w.spaced or gap > 0.12 * max(w.size, 1)
            after_marker = len(current) == 1 and _is_marker(prev) and gap < 4.5 * w.size
            if gap > max(w.size, prev.size) and not after_marker:
                out.append(Line(current, w.page))
                current = [w]
                w.space_before = True
            else:
                current.append(w)
        out.append(Line(current, row[0].page))
    return sorted(out, key=lambda f: (f.top, f.x0))


# --- repeated headers, footers and page numbers ---------------------------------------------


def _signature(f: Line) -> tuple[str, int]:
    return re.sub(r"\d+", "#", f.text).strip().lower(), round(f.top / 12)


def _in_margin(f: Line, lines: list[Line], page: Page) -> bool:
    """A small plain line high in the top margin, clearly apart from the text below it."""
    below = [o.top for o in lines if o.top > f.bottom]
    body = median(o.size for o in lines)
    return (
        f.bottom < 0.07 * page.height
        and f.size <= body + 0.6
        and not f.bold
        and bool(below)
        and min(below) - f.bottom > 1.2 * f.size
    )


def drop_furniture(pages: list[Page]) -> None:
    """Remove text repeated in the same place on most pages, and lone page numbers."""
    edge = {
        p.number: [f for f in fragments(p.words) if f.top < 0.13 * p.height or f.bottom > 0.87 * p.height]
        for p in pages
    }
    seen: dict[tuple[str, int], set[int]] = defaultdict(set)
    for number, lines in edge.items():
        for f in lines:
            seen[_signature(f)].add(number)
    for p in pages:
        bad: set[int] = set()
        lines = fragments(p.words)

        def removable(f: Line, lines: list[Line] = lines, p: Page = p) -> bool:
            repeated = len(pages) > 1 and len(seen[_signature(f)]) > len(pages) / 2
            return repeated or bool(PAGE_NUMBER.match(f.text)) or _in_margin(f, lines, p)

        for f in edge[p.number]:
            # Only whole printed lines go: a table cell may look like a page number or repeat.
            # "Page 2 of 3" is never a cell, so it takes the rest of its line with it.
            row = [o for o in lines if _same_row(o, f)]
            footer = any(PAGE_NUMBER.match(o.text) and re.search("[a-z]", o.text, re.I) for o in row)
            if footer or all(removable(o) for o in row):
                bad |= {id(w) for w in f.words}
                box = [round(v, 2) for v in (f.x0, f.top, f.x1, f.bottom)]
                source = {"page": p.number, "bbox": box}
                p.omitted.append({"text": f.text, "reason": "page header or footer", "source": source})
        p.words = [w for w in p.words if id(w) not in bad]


# --- columns ---------------------------------------------------------------------------------


def split_flows(items: list[Item]) -> list[Flow]:
    """Split a page into reading flows, separating side-by-side prose columns."""
    if not items:
        return []
    items = sorted(items, key=lambda i: (i.top, i.x0))
    left, right = min(i.x0 for i in items), max(i.x1 for i in items)
    rows: list[list[Item]] = []
    for it in items:
        if rows and _same_row(it, rows[-1][0]):
            rows[-1].append(it)
        else:
            rows.append([it])
    best: tuple[float, list[Item]] | None = None
    for step in range(25, 76):
        x = left + (right - left) * step / 100
        band: list[Item] = []
        cells = [_is_cells(row, x) for row in rows]
        for n, row in enumerate([*rows, []]):
            # One such row may be the short last line of a paragraph beside a table.
            table = n < len(rows) and cells[n] and (any(cells[n + 1 : n + 2]) or (n > 0 and cells[n - 1]))
            if row and not table and not _crosses(row, x):
                band += row
                continue
            if _is_prose_columns(band, x) and (best is None or len(band) > len(best[1])):
                best = (x, band)
            band = []
    if best is None:
        return [Flow(left, right, items)]
    x, band = best
    inside, top = {id(i) for i in band}, min(i.top for i in band)
    rest = [i for i in items if id(i) not in inside]
    flows = split_flows([i for i in rest if i.top < top])
    for side in ([i for i in band if i.x1 <= x], [i for i in band if i.x0 >= x]):
        flows.append(Flow(min(i.x0 for i in side), max(i.x1 for i in side), side))
    return flows + split_flows([i for i in rest if i.top >= top])


def _crosses(row: list[Item], x: float) -> bool:
    return any(i.x0 < x + 4 and i.x1 > x - 4 for i in row)


def _is_cells(row: list[Item], x: float) -> bool:
    """Short pieces on both sides of x and no running text: a row of one wide table."""
    short = all(isinstance(i, Line) and len(i.words) < 4 for i in row)
    return len(row) >= 3 and short and row[0].x1 <= x <= row[-1].x0


def _is_prose_columns(band: list[Item], x: float) -> bool:
    """Side-by-side text columns, as opposed to the columns of one table.

    At least one side must look like running text, and the other must be a column of its
    own (it may hold a table or a list), not a narrow strip of labels.
    """
    sides = [[i for i in band if i.x1 <= x], [i for i in band if i.x0 >= x]]
    widths = [max(i.x1 for i in s) - min(i.x0 for i in s) if s else 0 for s in sides]
    if min(len(s) for s in sides) < 4 or min(widths) < 0.35 * sum(widths):
        return False
    running = 0
    for side, width in zip(sides, widths, strict=True):
        lines = [i for i in side if isinstance(i, Line)]
        full = [i for i in lines if i.x1 - i.x0 > 0.7 * width and len(i.words) >= 5]
        running += len(full) >= max(4, 0.5 * len(lines))
    return running >= 1


# --- lines -> paragraphs, lists, tables ------------------------------------------------------


def build_paras(flow: Flow, page: Page, leading: dict[float, float]) -> list[Para]:
    rows: list[list[Line] | TableRegion] = []
    for it in flow.items:
        last = rows[-1] if rows else None
        if isinstance(it, Line) and isinstance(last, list) and _same_row(it, last[0]):
            last.append(it)
            last.sort(key=lambda f: f.x0)
        else:
            rows.append([it] if isinstance(it, Line) else it)
    wide = 0.5 * (flow.x1 - flow.x0)
    separators = [r.pos for r in page.rules if r.horizontal and r.end - r.start > wide]
    separators += [y for y, x0, x1 in page.shade_edges if x1 - x0 > wide and x0 < flow.x1 and x1 > flow.x0]

    out: list[Para] = []
    pending: list[Line] = []
    i = 0
    while i < len(rows):
        row = rows[i]
        made: tuple[Block, list[float]] | None = None
        end = i + 1
        if isinstance(row, TableRegion):
            made = row.block, row.columns
        elif len(row) >= 2:
            end = _table_extent(rows, i)
            body = [[w for f in r for w in f.words] for r in rows[i:end] if isinstance(r, list)]
            gutters = find_gutters(body) if len(body) > 1 else []
            # A header whose labels sit close together was read as ordinary lines of text.
            for n in (1, 2, 3):
                above = pending[-n:]
                if (
                    gutters
                    and len(above) == n
                    and is_header_of([line.words for line in above], body[0], gutters)
                ):
                    body[:0] = [line.words for line in above]
                    del pending[-n:]
                    break
            made = aligned_table(body, gutters, separators)
        if made:
            out += _paragraphs(pending, flow, leading)
            pending = []
            out.append(Para(made[0], page.number, columns=made[1]))
            i = end
            continue
        pending.append(Line([w for f in row for w in f.words], page.number))  # type: ignore[union-attr]
        i += 1
    return out + _paragraphs(pending, flow, leading)


def _table_extent(rows: list[list[Line] | TableRegion], start: int) -> int:
    """How far an unruled table that starts at row `start` reaches."""
    prev = rows[start]
    assert isinstance(prev, list)
    gaps: list[float] = []
    end = start + 1
    while end < len(rows):
        row = rows[end]
        if isinstance(row, TableRegion):
            break
        size = row[0].size
        gap = min(f.top for f in row) - max(f.bottom for f in prev)
        airy = len(row) == 1 and len(gaps) >= 2 and gap > max(gaps) + 0.35 * size
        if gap > 1.8 * size or airy:
            break  # a lone line with more air than the rows so far is the next heading
        if len(row) == 1 and not _belongs(row[0], rows, start, end, gap):
            break
        gaps.append(gap)
        prev = row
        end += 1
    return end


def _belongs(line: Line, rows: list[list[Line] | TableRegion], start: int, at: int, gap: float) -> bool:
    """Is a lone piece of text at row `at` part of the table that began at row `start`?"""
    above = [[w for f in r for w in f.words] for r in rows[start:at] if isinstance(r, list)]
    left = min(w.x0 for r in above for w in r)
    if line.x0 > left + 3:
        # A wrapped cell sits exactly under the start of a word in a later column.
        under = sum(any(abs(w.x0 - line.x0) < 1.5 for w in r) for r in above)
        return gap < 0.6 * line.size and (under >= 2 or (under == 1 and len(above) == 1))
    if line.x0 < left - 3:
        return False
    after = rows[at + 1] if at + 1 < len(rows) else None
    if isinstance(after, list) and len(after) >= 2 and abs(after[0].x0 - left) < 3:
        # A section title or a wrapped first cell, when the same columns go on below it.
        starts = [f.x0 for r in rows[start:at] if isinstance(r, list) for f in r]
        same = sum(any(abs(f.x0 - x) < 3 for x in starts) for f in after)
        return same >= 2 and after[0].top - line.bottom < 1.3 * line.size
    return gap < 0.25 * line.size and line.x1 - line.x0 < 12 * line.size


def _paragraphs(lines: list[Line], flow: Flow, leading: dict[float, float]) -> list[Para]:
    groups: list[list[Line]] = []
    for line in lines:
        if groups and not _starts_new(groups[-1], line, flow, leading):
            groups[-1].append(line)
        else:
            groups.append([line])
    out: list[Para] = []
    for g in groups:
        for above, ln in itertools.pairwise(g):
            # A word broken after a hyphen continues without a space.
            ln.words[0].space_before = not re.search(r"\w-$", above.words[-1].text)
        words = [w for ln in g for w in ln.words]
        first, bold = words[0], all(w.bold for w in words)
        block = Block("paragraph", words=words)
        if len(words) > 1 and _is_marker(first) and not (bold and ORDERED.match(first.text)):
            ordered = not BULLET.match(first.text)
            block = Block("list_item", words=words[1:], ordered=ordered, marker=first)
        out.append(Para(block, g[-1].page, g[0].size, bold, len(g), x1=g[-1].x1, flow_x1=flow.x1))
    return out


def _starts_new(group: list[Line], line: Line, flow: Flow, leading: dict[float, float]) -> bool:
    prev = group[-1]
    if _is_marker(line.words[0]) and len(line.words) > 1:
        return True
    if abs(prev.size - line.size) > 0.6:
        return True
    if prev.bold != line.bold and not (len(group) > 1 and not group[0].bold):
        # A fully bold line beside normal text is a heading; inside a paragraph it is emphasis.
        whole = prev if prev.bold else line
        if whole.x1 < flow.x1 - 4 * line.size:
            return True
    if line.top - prev.top > 1.3 * leading.get(line.size, 1.25 * line.size):
        return True
    # If the next word would have fitted on the previous line, the break was deliberate.
    first = line.words[0]
    slack = 2.0 if "confidence" in first.source else 0.5  # OCR widths are less exact
    return prev.x1 + 0.3 * line.size + (first.x1 - first.x0) < flow.x1 - slack * line.size


def line_leading(lines: list[Line]) -> dict[float, float]:
    """Typical baseline distance for each font size: the spacing inside paragraphs."""
    steps: dict[float, list[float]] = defaultdict(list)
    for a, b in itertools.pairwise(lines):
        d = b.top - a.top
        if a.page == b.page and a.size == b.size and 0.9 * a.size < d < 2.2 * a.size:
            steps[a.size].append(round(d, 1))
    return {s: sorted(v)[len(v) // 4] for s, v in steps.items() if len(v) >= 2}


# --- headings and page joins -----------------------------------------------------------------


def mark_headings(paras: list[Para]) -> None:
    chars: Counter[float] = Counter()
    for p in paras:
        for w in p.block.all_words():
            chars[w.size] += len(w.text)
    if not chars:
        return
    body = chars.most_common(1)[0][0]
    styles: dict[int, tuple[float, int, int]] = {}
    for i, p in enumerate(paras):
        if p.block.kind == "paragraph" and p.lines <= 2:
            style = heading_style(p.block.text, p.size, p.bold, body)
            if style:
                styles[i] = style
    order = sorted(set(styles.values()), reverse=True)
    for i, s in styles.items():
        paras[i].block.kind = "heading"
        paras[i].block.level = min(3, order.index(s) + 1)


def heading_style(text: str, size: float, bold: bool, body: float) -> tuple[float, int, int] | None:
    """Style key of a line that looks like a heading, or None. Bigger keys rank higher."""
    letters = [c for c in text if c.isalpha()]
    if len(text) > 110 or len(letters) < 3 or re.search(r"[.;,]$", text):
        return None
    if re.search(r":\s+\S", text) and size < 1.1 * body:
        return None  # `IMO No.: 9074729` in bold is a labelled value
    caps = all(c.isupper() for c in letters)
    shouted = caps and len(letters) >= 5 and ":" not in text
    if size >= 1.1 * body or bold or shouted:
        return size, int(bold), int(caps)
    return None


def join_pages(paras: list[Para]) -> list[Para]:
    """Rejoin paragraphs and tables that a page break cut in two."""
    out: list[Para] = []
    for p in paras:
        prev = out[-1] if out else None
        if prev is None or p.page != prev.page + 1:
            out.append(p)
            continue
        a, b = prev.block, p.block
        if a.kind == b.kind == "table" and _same_columns(prev, p):
            repeated = [join(c) for c in b.rows[0]] == [join(c) for c in a.rows[0]]
            a.rows += b.rows[1:] if repeated else b.rows
            prev.page = p.page
        elif (
            b.kind == "paragraph"
            and a.kind in ("paragraph", "list_item")
            and abs(prev.size - p.size) < 0.6
            and not SENTENCE_END.search(a.text)
            and (b.words[0].text[:1].islower() or prev.x1 > 0.8 * prev.flow_x1)
        ):
            a.words += b.words
            prev.page, prev.x1 = p.page, p.x1
            prev.lines += p.lines
            prev.bold = prev.bold and p.bold
        else:
            out.append(p)
    return out


def _same_columns(a: Para, b: Para) -> bool:
    return len(a.block.rows[0]) == len(b.block.rows[0]) and all(
        abs(x - y) < 12 for x, y in zip(a.columns, b.columns, strict=False)
    )


def analyse(pages: list[Page]) -> list[Block]:
    """Blocks of the whole document, in reading order."""
    drop_furniture(pages)
    prepared: list[tuple[Page, list[Flow]]] = []
    lines: list[Line] = []
    for page in pages:
        tables = ruled_tables(page.words, page.rules)
        used = {id(w) for t in tables for w in t.block.all_words()}
        frags = fragments([w for w in page.words if id(w) not in used])
        flows = split_flows([*frags, *tables])
        prepared.append((page, flows))
        lines += [i for f in flows for i in f.items if isinstance(i, Line)]
    leading = line_leading(lines)
    paras = [p for page, flows in prepared for f in flows for p in build_paras(f, page, leading)]
    paras = join_pages(paras)
    mark_headings(paras)
    return [p.block for p in paras]
