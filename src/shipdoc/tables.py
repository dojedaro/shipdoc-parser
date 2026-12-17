"""Find tables from ruling lines, and from alignment when there are no lines."""

from __future__ import annotations

import itertools
from bisect import bisect
from dataclasses import dataclass
from statistics import median

from .model import Block, Word
from .pdf_reader import Rule

SNAP = 3.0  # points: lines closer than this are the same border


@dataclass(slots=True)
class TableRegion:
    x0: float
    top: float
    x1: float
    bottom: float
    block: Block
    columns: list[float]  # left edges, used to join a table that continues on the next page


def _cluster(values: list[float], tol: float = SNAP) -> list[float]:
    groups: list[list[float]] = []
    for v in sorted(values):
        if groups and v - groups[-1][-1] <= tol:
            groups[-1].append(v)
        else:
            groups.append([v])
    return [sum(g) / len(g) for g in groups]


def _find(parent: list[int], i: int) -> int:
    while parent[i] != i:
        parent[i] = parent[parent[i]]
        i = parent[i]
    return i


def _union(parent: list[int], i: int, j: int) -> None:
    """Merge two sets, keeping the smaller index (the top-left cell) as the root."""
    a, b = sorted((_find(parent, i), _find(parent, j)))
    parent[b] = a


def _connected(rules: list[Rule]) -> list[list[Rule]]:
    """Group rules that touch each other; each group is a candidate grid."""
    parent = list(range(len(rules)))
    for i, a in enumerate(rules):
        for j in range(i + 1, len(rules)):
            b = rules[j]
            if a.horizontal == b.horizontal:
                touch = abs(a.pos - b.pos) <= SNAP and a.start - SNAP <= b.end and b.start - SNAP <= a.end
            else:
                h, v = (a, b) if a.horizontal else (b, a)
                touch = h.start - SNAP <= v.pos <= h.end + SNAP and v.start - SNAP <= h.pos <= v.end + SNAP
            if touch:
                _union(parent, i, j)
    groups: dict[int, list[Rule]] = {}
    for i, r in enumerate(rules):
        groups.setdefault(_find(parent, i), []).append(r)
    return list(groups.values())


def _covered(rules: list[Rule], pos: float, lo: float, hi: float) -> bool:
    """True when lines at `pos` cover at least 60% of the span lo-hi."""
    spans = sorted(
        (max(r.start, lo), min(r.end, hi))
        for r in rules
        if abs(r.pos - pos) <= SNAP and r.end > lo and r.start < hi
    )
    total, reach = 0.0, lo
    for a, b in spans:
        a = max(a, reach)
        if b > a:
            total += b - a
            reach = b
    return total >= 0.6 * (hi - lo)


def reading_order(words: list[Word]) -> list[Word]:
    """Order words inside one cell: top to bottom, left to right, and mark joins."""
    lines: list[list[Word]] = []
    for w in sorted(words, key=lambda w: (w.cy, w.x0)):
        if lines and abs(w.cy - lines[-1][0].cy) <= 0.5 * max(w.height, lines[-1][0].height):
            lines[-1].append(w)
        else:
            lines.append([w])
    out: list[Word] = []
    for line in lines:
        line.sort(key=lambda w: w.x0)
        prev: Word | None = None
        for w in line:
            w.space_before = prev is None or w.spaced or w.x0 - prev.x1 > 0.12 * max(w.size, 1)
            prev = w
        out += line
    return out


def ruled_tables(words: list[Word], rules: list[Rule]) -> list[TableRegion]:
    found: list[TableRegion] = []
    for group in _connected(rules):
        hs = [r for r in group if r.horizontal]
        vs = [r for r in group if not r.horizontal]
        ys, xs = _cluster([r.pos for r in hs]), _cluster([r.pos for r in vs])
        n_rows, n_cols = len(ys) - 1, len(xs) - 1
        if n_rows < 1 or n_cols < 2:
            continue  # an underline, a frame or a row-ruled list: handled by alignment
        parent = list(range(n_rows * n_cols))
        for r in range(n_rows):
            for c in range(n_cols):
                i = r * n_cols + c
                if c + 1 < n_cols and not _covered(vs, xs[c + 1], ys[r], ys[r + 1]):
                    _union(parent, i, i + 1)
                if r + 1 < n_rows and not _covered(hs, ys[r + 1], xs[c], xs[c + 1]):
                    _union(parent, i, i + n_cols)
        cells: list[list[Word]] = [[] for _ in parent]
        for w in words:
            if xs[0] <= w.cx <= xs[-1] and ys[0] <= w.cy <= ys[-1]:
                r = max(i for i in range(n_rows) if ys[i] <= w.cy)
                c = max(i for i in range(n_cols) if xs[i] <= w.cx)
                cells[_find(parent, r * n_cols + c)].append(w)
        grid = [[reading_order(cells[r * n_cols + c]) for c in range(n_cols)] for r in range(n_rows)]
        rows = [row for row in grid if any(row)]
        # An empty sliver between double borders is not a column; an empty wide one is.
        keep = [c for c in range(n_cols) if xs[c + 1] - xs[c] > 9 or any(row[c] for row in rows)]
        if rows and len(keep) >= 2:
            block = Block("table", rows=[[row[c] for c in keep] for row in rows])
            columns = [xs[c] for c in keep]
            found.append(TableRegion(xs[0], ys[0], xs[-1], ys[-1], block, columns))
    return found


# --- tables without a full grid --------------------------------------------------------------
#
# `rows` below is a list of printed lines, each a list of words from left to right.

Gutter = tuple[float, float]


def find_gutters(rows: list[list[Word]]) -> list[Gutter]:
    """Vertical strips that (almost) no line crosses and that the text lines up against."""
    size = median(w.size for r in rows for w in r)
    left, right = min(w.x0 for r in rows for w in r), max(w.x1 for r in rows for w in r)
    step = 0.5
    crossed = [0] * (int((right - left) / step) + 2)
    for r in rows:
        bins = {b for w in r for b in range(int((w.x0 - left) / step), int((w.x1 - left) / step) + 1)}
        for b in bins:
            crossed[b] += 1
    allowed = len(rows) // 10  # a total or section line may run across a gutter
    out: list[Gutter] = []
    start: int | None = None
    for b, n in enumerate(crossed):
        if n <= allowed:
            start = b if start is None else start
        elif start is not None:
            a, z = left + start * step, left + b * step
            wide = z - a > size
            if start > 0 and (wide or (z - a > max(2.5, 0.3 * size) and _lined_up(rows, a, z))):
                out.append((a, z))
            start = None
    return _without_slivers(rows, out, size)


def _lined_up(rows: list[list[Word]], left: float, right: float) -> bool:
    """For a narrow gap: most lines must start a word at its right edge or end one at its left."""
    starts = sum(any(abs(w.x0 - right) < 1.5 for w in r) for r in rows)
    ends = sum(any(abs(w.x1 - left) < 1.5 for w in r) for r in rows)
    return len(rows) >= 4 and max(starts, ends) >= 0.6 * len(rows)


def _without_slivers(rows: list[list[Word]], gutters: list[Gutter], size: float) -> list[Gutter]:
    """Drop a gutter that only splits one cell, such as `Distance (nm)` over right-aligned numbers."""
    for i in range(len(gutters)):
        rest = gutters[:i] + gutters[i + 1 :]
        cells = [cut(r, gutters) for r in rows]
        for column in (i, i + 1):
            users = [c for c in cells if c[column]]
            if len(users) <= 1 and len(rows) > 2:
                both = users and users[0][i] and users[0][i + 1]
                if both and users[0][i + 1][0].x0 - users[0][i][-1].x1 < size:
                    return _without_slivers(rows, rest, size)
    return gutters


def cut(row: list[Word], gutters: list[Gutter]) -> list[list[Word]]:
    """Split one printed line into cells. Text that runs across a gutter stays in one cell."""
    cells: list[list[Word]] = [[] for _ in range(len(gutters) + 1)]
    previous: Word | None = None
    column = 0
    for w in row:
        touching = previous is not None and w.x0 - previous.x1 < 0.45 * max(w.size, 1)
        crosses = any(w.x0 < a and w.x1 > z for a, z in gutters)
        home = sum(w.cx > (a + z) / 2 for a, z in gutters)
        if not (touching and (crosses or _spilled(cells[column], gutters))):
            column = max(column, home)
        cells[column].append(w)
        previous = w
    return cells


def _spilled(cell: list[Word], gutters: list[Gutter]) -> bool:
    return any(w.x0 < a and w.x1 > z for w in cell for a, z in gutters)


def is_header_of(lines: list[list[Word]], first_row: list[Word], gutters: list[Gutter]) -> bool:
    """True when tightly spaced lines of text are really the header above `first_row`."""
    parts = [c for c in cut(lines[0], gutters) if c]
    words = [w for line in lines for w in line]
    size = median(w.size for w in words)
    slack = 1.25 if "confidence" in words[0].source else 1.06  # OCR sizes are estimates
    if len(parts) < max(2, len(gutters)) or size > median(w.size for w in first_row) * slack:
        return False
    gap = min(w.top for w in first_row) - max(w.bottom for w in lines[-1])
    between = [min(w.top for w in b) - max(w.bottom for w in a) for a, b in itertools.pairwise(lines)]
    edges = [min(w.x0 for w in first_row), *(z for _, z in gutters)]
    ends = [a for a, _ in gutters]
    placed = sum(
        any(abs(p[0].x0 - e) < 3 for e in edges) or any(abs(p[-1].x1 - e) < 3 for e in ends) for p in parts
    )
    close = -0.35 * size <= gap < 2 * size and all(-0.35 * size <= b < 0.6 * size for b in between)
    return close and placed >= 0.6 * len(parts)


def aligned_table(
    rows: list[list[Word]], gutters: list[Gutter], separators: list[float]
) -> tuple[Block, list[float]] | None:
    """Build a table from printed lines, its column gutters and any horizontal rules."""
    if len(rows) < 2 or not gutters:
        return None
    top, bottom = min(w.top for w in rows[0]), max(w.bottom for w in rows[-1])
    inner = [y for y in _cluster(separators) if top < y < bottom]
    if len(inner) >= max(1, 0.3 * (len(rows) - 1)) and _rules_between_lines(rows, inner):
        bands: list[list[Word]] = [[] for _ in range(len(inner) + 1)]
        for w in (w for r in rows for w in r):
            bands[bisect(inner, w.cy)].append(w)
        grid = [_stack(b, gutters) for b in bands if b]
    else:
        grid = _group_lines(rows, gutters)
    if len(grid) < 2:
        return None
    ordered = [[reading_order(c) for c in r] for r in grid]
    return Block("table", rows=ordered), [min(w.x0 for r in rows for w in r), *(z for _, z in gutters)]


def _rules_between_lines(rows: list[list[Word]], rules: list[float]) -> bool:
    """Rules under every row split the table; a single rule under the header does not."""
    if len(rows) == 2 or len(rules) > 1:
        tops = [min(w.top for w in r) for r in rows]
        bands = {bisect(rules, t) for t in tops}
        tallest = max(sum(bisect(rules, t) == b for t in tops) for b in bands)
        return tallest <= 5
    return False


def _stack(words: list[Word], gutters: list[Gutter]) -> list[list[Word]]:
    """Cells of one ruled row that may hold several printed lines."""
    cells: list[list[Word]] = [[] for _ in range(len(gutters) + 1)]
    lines: dict[int, list[Word]] = {}
    for w in sorted(words, key=lambda w: (w.cy, w.x0)):
        key = next((k for k in lines if abs(k / 100 - w.cy) < 0.4 * max(w.height, 1)), round(w.cy * 100))
        lines.setdefault(key, []).append(w)
    for line in lines.values():
        for c, part in enumerate(cut(sorted(line, key=lambda w: w.x0), gutters)):
            cells[c] += part
    return cells


def _group_lines(rows: list[list[Word]], gutters: list[Gutter]) -> list[list[list[Word]]]:
    """Without rules, spacing tells a wrapped cell from a new row."""
    size = median(w.size for r in rows for w in r)
    tops, bottoms = [min(w.top for w in r) for r in rows], [max(w.bottom for w in r) for r in rows]
    gaps = [t - b for t, b in zip(tops[1:], bottoms, strict=False)]
    two_spacings = max(gaps) - min(gaps) > 0.25 * size and min(gaps) < 0.45 * size
    limit = (max(min(gaps), 0) + sorted(gaps)[int(0.9 * (len(gaps) - 1))]) / 2
    out: list[list[list[Word]]] = []
    for i, r in enumerate(rows):
        cells = cut(r, gutters)
        filled = sum(bool(c) for c in cells)
        if i == 0:
            fresh = True
        elif two_spacings:
            fresh = gaps[i - 1] > limit or (bool(cells[0]) and filled > 0.7 * len(cells))
        else:
            fresh = bool(cells[0]) or gaps[i - 1] >= 0.45 * size
        if fresh:
            out.append(cells)
        else:
            for cell, extra in zip(out[-1], cells, strict=True):
                cell += extra
    return out
