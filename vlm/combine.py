"""Let the fine-tuned model fill the fields that the rules left out.

    python vlm/combine.py test2 --model vlm/results/fine-tuned.json --rules eval/results/test2/shipdoc.json

The rules answer first. A model value is only accepted when it is printed in the parsed
document and has the right form, so the model can point at text but not invent it.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from shipdoc import parse
from shipdoc.fields import GRADES, parse_date, valid_imo

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "eval"))
from score import score_fields

# On the development documents the model's additions were right 14 of 14 times for these fields,
# and mostly wrong for ports, positions, speed and distance, where other values look alike.
TRUSTED = ("vessel_name", "voyage_number", "report_date", "imo_number", "fuel_rob")


def printed(value: str, text: str) -> bool:
    """The value stands in the text as whole words."""
    parts = [re.escape(p) for p in re.split(r"[\s,]+", value.strip(" .,")) if p]
    return bool(parts) and re.search(r"(?<!\w)" + r"[\s,|*]+".join(parts) + r"(?!\w)", text, re.I) is not None


def number_printed(value: float, text: str) -> bool:
    found = re.findall(r"(?<![\w.,-])\d[\d,]*(?:\.\d+)?(?!\w)", text)
    return any(float(n.replace(",", "").rstrip(".") or "nan") == value for n in found)


def dates(text: str) -> set[str]:
    words = text.split()
    spans = (" ".join(words[i : i + n]) for n in (1, 2, 3, 4) for i in range(len(words)))
    return {d for s in spans if (d := parse_date(s))}


def acceptable(name: str, value: Any, text: str) -> bool:
    if name == "fuel_rob":
        return isinstance(value, dict) and bool(re.search(r"(?i)\brob\b|remain|on board", text))
    value = str(value)
    if name == "imo_number":
        return bool(re.fullmatch(r"\d{7}", value)) and valid_imo(value) and printed(value, text)
    if name == "report_date":
        return value in dates(text)
    return len(value) <= 60 and printed(value, text)


def fuel(value: dict[str, Any], text: str) -> dict[str, float]:
    """Known grades only, named as printed: "VLSFO" becomes "VLSFO 0.50%" if the page says so."""
    out = {}
    for grade, amount in value.items():
        if re.fullmatch(GRADES, grade, re.I) and printed(grade, text) and number_printed(amount, text):
            full = re.search(rf"(?i)(?<!\w){re.escape(grade)}(?: ?\d(?:\.\d+)?%S?)?", text)
            out[full[0] if full else grade] = amount
    return out


def combine(rules: dict[str, Any], model: dict[str, Any], markdown: str) -> dict[str, Any]:
    text = re.sub(r"[*\\#|]+", " ", markdown)
    out = dict(rules)
    for name, value in model.items():
        if name in rules or name not in TRUSTED or not acceptable(name, value, text):
            continue
        if name == "fuel_rob":
            value = fuel(value, text)
            if not value:
                continue
        out[name] = value
    return out


def f1(counts: list[tuple[int, int, int]]) -> dict[str, Any]:
    a, b, c = (sum(x[i] for x in counts) for i in range(3))
    return {"correct": a, "extracted": b, "expected": c, "f1": round(2 * a / (b + c), 3)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("split")
    ap.add_argument("--model", type=Path, required=True)
    ap.add_argument("--rules", type=Path, help="saved rule results; default: run the current rules")
    ap.add_argument("--save", type=Path)
    args = ap.parse_args()
    saved = {}
    if args.rules:
        rows = json.loads(args.rules.read_text(encoding="utf-8"))["documents"]
        saved = {(r["id"], r["format"]): r["extracted"] for r in rows}
    replies = json.loads(args.model.read_text(encoding="utf-8"))["documents"]
    table: dict[str, dict[str, list[tuple[int, int, int]]]] = {}
    detail = []
    for row in replies:
        if row["split"] != args.split:
            continue
        kind = {"doc.pdf": "pdf", "scan.pdf": "scan"}[row["file"]]
        folder = ROOT / "eval" / args.split / row["id"]
        result = parse(folder / row["file"])
        rules = saved.get((row["id"], kind)) if saved else {f["name"]: f["value"] for f in result.fields}
        if rules is None:
            continue
        truth = json.loads((folder / "truth.json").read_text(encoding="utf-8"))["fields"]
        both = combine(rules, row["fields"], result.markdown)
        for name, fields in (("rules", rules), ("model", row["fields"]), ("rules + model", both)):
            table.setdefault(kind, {}).setdefault(name, []).append(score_fields(fields, truth))
        added = {k: v for k, v in both.items() if k not in rules}
        detail.append({"id": row["id"], "format": kind, "added": added})
    summary = {kind: {name: f1(c) for name, c in rows.items()} for kind, rows in table.items()}
    print(json.dumps(summary, indent=1))
    if args.save:
        text = json.dumps(
            {"split": args.split, "summary": summary, "documents": detail}, ensure_ascii=False, indent=1
        )
        args.save.write_text(text + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
