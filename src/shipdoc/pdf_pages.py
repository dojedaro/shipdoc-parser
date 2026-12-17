"""Open PDF pages the way a person would read them: sideways pages turned, form fields filled in.

The parser and the verifier both use this module, so positions mean the same to both.
"""

from __future__ import annotations

import copy
import math
import re
from collections import Counter
from typing import Any

from pdfminer.pdftypes import resolve1
from pdfminer.psparser import PSLiteral
from pdfminer.utils import decode_text
from pdfplumber.page import Page as RawPage

from .model import Word


def is_level(char: dict[str, Any]) -> bool:
    """Printed left to right, within about three degrees."""
    a, b = char["matrix"][:2]
    return a > 0 and abs(b) <= 0.05 * a


def turned(page: RawPage) -> tuple[RawPage, int]:
    """The page turned so that most of its text is level, and the clockwise degrees it took."""
    angles = Counter(round(math.degrees(math.atan2(*c["matrix"][1::-1])) / 90) % 4 for c in page.chars)
    if not angles:
        return page, 0
    quarter, count = angles.most_common(1)[0]
    if quarter == 0 or count <= 0.5 * len(page.chars):
        return page, 0
    obj = copy.copy(page.page_obj)
    obj.rotate = (page.rotation + 90 * quarter) % 360
    obj.attrs = {**obj.attrs, "Rotate": obj.rotate}
    return RawPage(page.pdf, obj, page.page_number), 90 * quarter


def _text(value: Any) -> str:
    value = resolve1(value)
    if isinstance(value, list):
        return "\n".join(_text(v) for v in value)
    if isinstance(value, PSLiteral):
        value = value.name
    return decode_text(value) if isinstance(value, bytes) else str(value or "")


def form_and_notes(page: RawPage) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Filled text fields of the page, and entries for `omitted`: ticked boxes and comments."""
    fields, omitted = [], []
    for annot in page.annots:
        data = annot["data"]
        parent = resolve1(data.get("Parent")) or {}

        def get(key: str, data: dict = data, parent: dict = parent) -> Any:
            return data.get(key, parent.get(key))

        bbox = [round(float(annot[k]), 2) for k in ("x0", "top", "x1", "bottom")]
        source = {"page": page.page_number, "bbox": bbox}
        kind, subtype = _text(get("FT")), _text(data.get("Subtype"))
        if subtype == "Widget":
            name, value = _text(get("T")), _text(get("V")).strip()
            if kind in ("Tx", "Ch") and value:
                multiline = kind == "Tx" and int(resolve1(get("Ff")) or 0) & 4096
                size = re.search(r"([\d.]+)\s+Tf", _text(get("DA")))
                fields.append(
                    {
                        "name": name,
                        "value": value,
                        "source": source,
                        "multiline": bool(multiline),
                        "size": float(size[1]) if size else 0.0,
                    }
                )
            elif kind == "Btn" and _text(data.get("AS")) not in ("", "Off"):
                text = f"{name}: {_text(data.get('AS'))}"
                omitted.append({"text": text, "reason": "ticked box or button", "source": source})
        elif subtype not in ("Link", "Popup") and (note := _text(data.get("Contents")).strip()):
            omitted.append({"text": note, "reason": "comment", "source": source})
    return fields, omitted


def field_words(field: dict[str, Any]) -> list[Word]:
    """Place the words of a form field inside its box, where a viewer would print them."""
    x0, top, x1, bottom = field["source"]["bbox"]
    size = field["size"] or min(10.0, 0.7 * (bottom - top))
    source = {**field["source"], "field": field["name"]}
    out: list[Word] = []
    y = top + 2 if field["multiline"] else (top + bottom - size) / 2
    for line in field["value"].splitlines():
        x = x0 + 2
        for token in line.split():
            width = 0.5 * size * len(token)
            if field["multiline"] and x > x0 + 2 and x + width > x1:
                x, y = x0 + 2, y + 1.2 * size
            out.append(
                Word(
                    token,
                    source,
                    spaced=True,
                    page=source["page"],
                    x0=round(x, 2),
                    top=round(y, 2),
                    x1=round(x + width, 2),
                    bottom=round(y + size, 2),
                    size=round(size, 1),
                )
            )
            x += width + 0.28 * size
        y += 1.2 * size
    return out
