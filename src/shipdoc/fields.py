"""Extract shipping fields with evidence: every value points at the words it was read from.

Deliberately simple and auditable: label synonyms, patterns and one checksum, no model.
A field is left out rather than guessed.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from typing import Any

from .model import Block, Word, join

LABELS: dict[str, str] = {
    "vessel_name": r"(?:name of (?:the |receiving )?|receiving )?(?:vessel|ship)(?:'s)?(?: name)?|m/?v",
    "voyage_number": r"voy(?:age)?\.?\s*(?:no\.?|number|#|ref\.?)?",
    "report_date": r"(?:[a-z]+ )?date(?: of [a-z]+)?|dated",
    "port_of_loading": r"(?:port of loading|load(?:ing|ed)?\s*port|pol|load port)",
    "port_of_discharge": r"(?:port of discharge|disch(?:arge|arging)?\.?\s*port|pod)",
    "latitude": r"lat(?:itude)?\.?",
    "longitude": r"lon(?:g|gitude)?\.?",
    "distance_nm": r"(?:distance (?:run|sailed|steamed|made good|travelled|covered)|dist\.? run|"
    r"steaming distance|distance)[^:|]{0,25}",
    "average_speed_kn": r"(?:average|avg\.?|mean) speed[^:|]{0,20}|speed \(?(?:average|avg\.?)\)?[^:|]{0,12}"
    r"|speed",
}
# Trade names and ISO 8217 codes, with the sulphur limit when it is printed as part of the name.
GRADES = (
    r"(?:ULSMGO|LSMGO|VLSFO|ULSFO|HSFO|LSFO|MGO|MDO|HFO|IFO ?\d{3}|DM[ABXZ]|RM[A-K] ?\d{2,3}"
    r"|LNG|METHANOL|BIOFUEL)"
    r"(?: ?\d(?:\.\d+)?%S?)?"
)
_GRADE = rf"\b(?:{GRADES})(?!\w)"
_ROB = r"(?i)\brob\b|remaining|^(?!.*\b(?:received|loaded|supplied|lifted)\b).*\bon board\b"
_LAT = (
    r"(?:[NS]\s*)?\d{1,2}\s*[°º\-\s]\s*\d{1,2}(?:[.,]\d+)?\s*['’′]?\s*(?:\d{1,2}(?:\.\d+)?\s*[\"”″])?\s*[NS]?"
)
_LON = _LAT.replace("[NS]", "[EW]").replace(r"\d{1,2}\s*[°º", r"\d{1,3}\s*[°º", 1)
_LAT = rf"{_LAT}|\d{{1,2}}\.\d+\s*°?\s*[NS]"
_LON = rf"{_LON}|\d{{1,3}}\.\d+\s*°?\s*[EW]"
_MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]


@dataclass(slots=True)
class Field:
    name: str
    value: Any
    evidence: list[Word]


@dataclass(slots=True)
class _Text:
    """Text of some words, with the character range of each word."""

    words: list[Word]
    text: str
    spans: list[tuple[int, int]]

    @classmethod
    def of(cls, words: list[Word]) -> _Text:
        spans, pos = [], 0
        for i, w in enumerate(words):
            pos += 1 if i and w.space_before else 0
            spans.append((pos, pos + len(w.text)))
            pos += len(w.text)
        return cls(words, join(words), spans)

    def between(self, a: int, b: int) -> list[Word]:
        return [w for w, (s, e) in zip(self.words, self.spans, strict=True) if s < b and e > a]


def valid_imo(number: str) -> bool:
    """IMO check digit: first six digits weighted 7 to 2, last digit of the sum."""
    digits = [int(c) for c in number]
    return (
        len(digits) == 7
        and sum(d * w for d, w in zip(digits, range(7, 1, -1), strict=False)) % 10 == digits[6]
    )


def parse_date(text: str) -> str | None:
    """ISO date, or None when the text is not a date or day and month are ambiguous."""
    t = text.strip().lower()
    if m := re.search(r"\b(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})\b", t):
        return _iso(int(m[1]), int(m[2]), int(m[3]))
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?[\s\-/.]*(?:of )?([a-z]{3})[a-z]*[\s\-/.,]*(\d{4}|\d{2})\b", t)
    if m and m[2] in _MONTHS:
        return _iso(_year(m[3]), _MONTHS.index(m[2]) + 1, int(m[1]))
    m = re.search(r"\b([a-z]{3})[a-z]*\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b", t)
    if m and m[1] in _MONTHS:
        return _iso(int(m[3]), _MONTHS.index(m[1]) + 1, int(m[2]))
    if m := re.search(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})\b", t):
        first, second, year = int(m[1]), int(m[2]), int(m[3])
        if first > 12 or first == second:
            return _iso(year, second, first)
        if second > 12:
            return _iso(year, first, second)
    return None


def _year(text: str) -> int:
    return int(text) if len(text) == 4 else 2000 + int(text)


def _iso(y: int, m: int, d: int) -> str | None:
    try:
        return date(y, m, d).isoformat()
    except ValueError:
        return None


def _number(text: str) -> float | None:
    m = re.search(r"-?\d{1,3}(?:,\d{3})+(?:\.\d+)?|-?\d+(?:\.\d+)?", text)
    return float(m[0].replace(",", "")) if m else None


def _pairs(blocks: list[Block]) -> Iterator[tuple[str, _Text]]:
    """Every (label, value) the layout suggests: `Label: value` and neighbouring cells."""
    for b in blocks:
        if b.kind != "table":
            t = _Text.of(b.words)
            # `a: x  b: y` on one line gives two pairs; a value runs until the next label.
            labels = "|".join(LABELS.values())
            marks = [*re.finditer(rf"(?i)(?<![\w/])({labels}|imo[^:]{{0,10}})\s*:", t.text)]
            ends = [*(m.start() for m in marks[1:]), len(t.text)]
            for m, end in zip(marks, ends, strict=False):
                yield m[1], _Text.of(t.between(m.end(), end))
            continue
        for r, row in enumerate(b.rows):
            for c, cell in enumerate(row):
                inner = _Text.of(cell)
                m = re.match(r"([^:]{2,40}):\s*(?=\S)", inner.text) or _label_in_cell(inner.text)
                if m:
                    yield m[1], _Text.of(inner.between(m.end(), len(inner.text)))
                    continue
                right = next((x for x in row[c + 1 :] if x), None)
                if right:
                    yield inner.text, _Text.of(right)
                if r == 0 and len(b.rows) > 1 and b.rows[1][c]:
                    yield inner.text, _Text.of(b.rows[1][c])


def _label_in_cell(text: str) -> re.Match[str] | None:
    """`Port of loading Ulsan` in one cell: boxed forms print the label above its value."""
    if any(re.fullmatch(p, text, re.I) for p in LABELS.values()):
        return None
    found = [re.match(rf"((?i:{p}))\s+(?=[A-Z0-9])", text) for p in LABELS.values()]
    return max((m for m in found if m), key=lambda m: m.end(), default=None)


def extract(blocks: list[Block]) -> list[Field]:
    found: dict[str, Field] = {}

    def keep(name: str, value: Any, evidence: list[Word]) -> None:
        label = isinstance(value, str) and any(re.fullmatch(p, value, re.I) for p in LABELS.values())
        if value not in (None, "") and evidence and not label:
            found.setdefault(name, Field(name, value, evidence))

    for label, value in _pairs(blocks):
        label = label.strip(" :*").lower()
        for name, pattern in LABELS.items():
            if name not in found and re.fullmatch(pattern, label, re.I):
                _read(name, value, keep)
    texts = [_Text.of(b.words) for b in blocks if b.kind != "table"]
    texts += [_Text.of([w for cell in row for w in cell]) for b in blocks for row in b.rows]
    for t in texts:
        _patterns(t, keep)
    _only_date(texts, keep)
    rob = _fuel_rob(blocks, texts)
    if rob:
        words = [w for _, ws in rob.values() for w in ws]
        found["fuel_rob"] = Field("fuel_rob", {g: v for g, (v, _) in rob.items()}, words)
    return list(found.values())


def _read(name: str, value: _Text, keep: Any) -> None:
    """Parse one labelled value according to the kind of field."""
    text = value.text
    if name == "report_date":
        keep(name, parse_date(text), value.words)
    elif name in ("latitude", "longitude"):
        if m := re.search(_LAT if name == "latitude" else _LON, text):
            keep(name, m[0].strip(), value.between(*m.span()))
    elif name in ("distance_nm", "average_speed_kn"):
        keep(name, _number(text), value.words)
    elif name == "vessel_name" and re.match(r"IMO\b", text):
        return  # the next label, printed in the same cell
    elif len(text) <= 60 and re.search(r"\w", text):
        cut = re.split(r"\s+(?:/|\||IMO\b|\()", text)[0] if name == "vessel_name" else text
        keep(name, cut.strip(" ,;"), value.between(0, len(cut)))


def _only_date(texts: list[_Text], keep: Any) -> None:
    """Without a labelled date, use the document's date if it prints exactly one."""
    words = rf"\d{{4}}-\d\d-\d\d|\d{{1,2}}(?:st|nd|rd|th)? (?i:{'|'.join(_MONTHS)})[a-z]* \d{{4}}"
    words += rf"|\d{{1,2}}([/-])(?i:{'|'.join(_MONTHS)})[a-z]*\1\d{{4}}"
    words += rf"|(?i:{'|'.join(_MONTHS)})[a-z]* \d{{1,2}}, \d{{4}}"
    hits = [(parse_date(m[0]), t.between(*m.span())) for t in texts for m in re.finditer(words, t.text)]
    if len({d for d, _ in hits}) == 1:
        keep("report_date", *hits[0])


def _patterns(t: _Text, keep: Any) -> None:
    """Values that are recognisable without a label."""
    for m in re.finditer(r"(?i)\bIMO\b\D{0,15}(\d{7})\b", t.text):
        if valid_imo(m[1]):
            keep("imo_number", m[1], t.between(*m.span(1)))
    if m := re.search(rf"({_LAT.replace('[NS]?', '[NS]')})\s*[,/;&]?\s*(?:and\s*)?({_LON})", t.text):
        keep("latitude", m[1].strip(), t.between(*m.span(1)))
        keep("longitude", m[2].strip(), t.between(*m.span(2)))
    if m := re.search(
        r"(?i)(?:distance|steamed|sailed)[^.]{0,40}?(\d[\d,]*(?:\.\d+)?)\s*"
        r"(?:nm|n\.?m\.?|n\.? ?miles|nautical miles)(?!\w)",
        t.text,
    ):
        keep("distance_nm", _number(m[1]), t.between(*m.span(1)))
    if m := re.search(
        r"(?i)(?:average|avg\.?|mean) speed[^.]{0,30}?(\d+(?:\.\d+)?)\s*(?:kn|kts?|knots)\b", t.text
    ):
        keep("average_speed_kn", float(m[1]), t.between(*m.span(1)))
    name = r"(?!The )[A-Z][\w\-]+(?: (?!(?:At|On|In|From|To|And|Is|Was|V|Voy)\b)[A-Z][\w\-]*){0,3}"
    if m := re.search(rf"\b(?:M/?V|M/T)\.?\s+{name}|{name}(?=,? \(?IMO\b)", t.text):
        keep("vessel_name", m[0].strip(), t.between(*m.span()))
        # "MV Corrin Bay V.044E": the voyage number follows the name.
        if v := re.compile(r"[\s,/]+V(?:oy)?\.?\s*(\d[\w/\-]*)", re.I).match(t.text, m.end()):
            keep("voyage_number", v[1], t.between(*v.span(1)))
    if m := re.search(r"(?i)\bvoyage (?:no\.? |number )?([a-z0-9][\w/\-]*\d[\w/\-]*)", t.text):
        keep("voyage_number", m[1], t.between(*m.span(1)))


def _about_rob(blocks: list[Block], texts: list[_Text]) -> Iterator[_Text]:
    """Text that states fuel on board itself, and list items under a line that introduces it."""
    states_rob = r"\bROB\b|(?i:remaining on board)"
    yield from (t for t in texts if re.search(states_rob, t.text))
    introduced = False
    for b in blocks:
        text = join(b.words)
        if b.kind == "list_item":
            if introduced:
                yield _Text.of(b.words)
        else:
            introduced = bool(re.search(states_rob, text)) and text.rstrip().endswith(":")


def _fuel_rob(blocks: list[Block], texts: list[_Text]) -> dict[str, tuple[float, list[Word]]]:
    """Fuel remaining on board, from a table with a ROB column or row, or from text."""
    out: dict[str, tuple[float, list[Word]]] = {}

    def keep(grade: str, words: list[Word], unit: str = "") -> None:
        value = _number(join(words))
        if value is not None:
            in_kg = re.search(r"(?i)\bkgs?\b", f"{unit} {join(words)}")
            out.setdefault(grade.upper(), (round(value / 1000, 3) if in_kg else value, words))

    for b in blocks:
        if b.kind != "table":
            continue
        grid = [[join(c) for c in row] for row in b.rows]
        # A merged heading puts the column names in the second row ("Quantity" over "ROB").
        two_rows = len(grid) > 2 and not grid[1][0]
        heads = [f"{a} {b}" for a, b in zip(grid[0], grid[1], strict=False)] if two_rows else grid[0]
        rob_cols = [c for c, h in enumerate(heads) if re.search(_ROB, h)]
        grade_cols = {c: m[0] for c, h in enumerate(heads) if (m := re.search(_GRADE, h))}
        for r, row in enumerate(grid[1:], 1):
            grade = re.search(_GRADE, row[0])
            if grade and rob_cols and b.rows[r][rob_cols[-1]]:
                keep(grade[0], b.rows[r][rob_cols[-1]], heads[rob_cols[-1]])
            if re.search(_ROB, row[0]):
                for c, g in grade_cols.items():
                    if b.rows[r][c]:
                        keep(g, b.rows[r][c], row[0])
                if grade and len(row) > 1 and b.rows[r][1]:
                    keep(grade[0], b.rows[r][1], row[0])
    for t in _about_rob(blocks, texts):
        for m in re.finditer(
            rf"\b({GRADES})(?!\w)\D{{0,12}}?(\d[\d,]*(?:\.\d+)?)\s*(MT|mt|t\b|tonnes|kgs?\b)", t.text
        ):
            keep(m[1], t.between(*m.span(2)), m[3])
        for m in re.finditer(
            rf"(\d[\d,]*(?:\.\d+)?)\s*(?:MT|mt|t|tonnes)\s*(?:of\s+)?({GRADES})(?!\w)", t.text
        ):
            keep(m[2], t.between(*m.span(1)))
    return out
