"""Find tables from ruling lines, and from alignment when there are no lines."""

from __future__ import annotations

from dataclasses import dataclass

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
            w.space_before = prev is None or w.x0 - prev.x1 > 0.12 * max(w.size, 1)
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


def aligned_table(rows: list[list[list[Word]]], separators: list[float]) -> tuple[Block, list[float]] | None:
    """Build a table from printed lines that were split at wide gaps.

    `rows` holds the fragments of each line. `separators` are the y positions of wide
    horizontal rules, which mark true row borders when a table has them.
    """
    multi = [r for r in rows if len(r) >= 2]
    if len(multi) < 2:
        return None
    # Columns are the x ranges left after merging overlapping fragments of multi-part lines.
    cols: list[list[float]] = []
    for a, b in sorted((f[0].x0, f[-1].x1) for r in multi for f in r):
        if cols and a <= cols[-1][1] + 1:
            cols[-1][1] = max(cols[-1][1], b)
        else:
            cols.append([a, b])
    if len(cols) < 2:
        return None

    def column(f: list[Word]) -> int:
        mid = (f[0].x0 + f[-1].x1) / 2
        inside = [i for i, (a, b) in enumerate(cols) if a <= mid <= b]
        return inside[0] if inside else min(range(len(cols)), key=lambda i: abs(cols[i][0] - f[0].x0))

    top_edge = min(f[0].top for f in rows[0])
    bottom_edge = max(w.bottom for f in rows[-1] for w in f)
    inner = [y for y in _cluster(separators) if top_edge < y < bottom_edge]
    ruled_body = len(inner) >= max(2, 0.4 * len(rows))

    out: list[list[list[Word]]] = []
    last_bottom = 0.0
    for r in rows:
        placed: list[list[Word]] = [[] for _ in cols]
        for f in r:
            placed[column(f)] += f
        top = min(f[0].top for f in r)
        size = max(w.size for f in r for w in f)
        new_row = any(last_bottom - 2 <= y <= top + 2 for y in inner)
        close = top - last_bottom < 0.45 * size
        if out and not new_row and (ruled_body or (close and not placed[0])):
            for cell, extra in zip(out[-1], placed, strict=True):
                cell += extra
        else:
            out.append(placed)
        last_bottom = max(w.bottom for f in r for w in f)
    if len(out) < 2:
        return None
    return Block("table", rows=[[reading_order(c) for c in r] for r in out]), [c[0] for c in cols]
