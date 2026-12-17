"""Prompt, parsing and image loading shared by training and evaluation."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from PIL import Image

MODEL = "Qwen/Qwen2-VL-2B-Instruct"
KEYS = {
    "vessel_name": "string",
    "imo_number": "string of 7 digits",
    "voyage_number": "string",
    "report_date": "date of the document as YYYY-MM-DD",
    "port_of_loading": "string",
    "port_of_discharge": "string",
    "latitude": "string as printed",
    "longitude": "string as printed",
    "distance_nm": "number, nautical miles run",
    "average_speed_kn": "number, knots",
    "fuel_rob": "object, fuel grade to metric tonnes remaining on board",
}
PROMPT = (
    "Read this shipping document and return one JSON object with the fields below. "
    "Leave out every field the page does not state. Return only the JSON.\n"
    + "\n".join(f"- {k}: {v}" for k, v in KEYS.items())
)


def message(answer: str | None = None) -> list[dict[str, Any]]:
    chat: list[dict[str, Any]] = [
        {"role": "user", "content": [{"type": "image"}, {"type": "text", "text": PROMPT}]}
    ]
    if answer is not None:
        chat.append({"role": "assistant", "content": [{"type": "text", "text": answer}]})
    return chat


def load_image(path: str | Path) -> Image.Image:
    return Image.open(path).convert("RGB")


def parse_answer(text: str) -> dict[str, Any] | None:
    """The fields in a model's reply, or None when it holds no valid JSON object."""
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        data = json.loads(m[0])
    except json.JSONDecodeError:
        return None
    return clean(data) if isinstance(data, dict) else None


def clean(data: dict[str, Any]) -> dict[str, Any]:
    """Keep known, stated fields, in comparable types. The same rules apply to every model."""
    out: dict[str, Any] = {}
    for key, value in data.items():
        if key not in KEYS or value in (None, "", {}, []):
            continue
        if key == "fuel_rob":
            if isinstance(value, dict):
                grades = {str(g): number(v) for g, v in value.items()}
                out[key] = {g: v for g, v in grades.items() if v is not None}
        elif key in ("distance_nm", "average_speed_kn"):
            if number(value) is not None:
                out[key] = number(value)
        elif not isinstance(value, dict | list):
            out[key] = str(value)
    return {k: v for k, v in out.items() if v != {}}


def number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value)
    m = re.search(r"-?\d[\d,]*(?:\.\d+)?", str(value))
    return float(m[0].replace(",", "")) if m else None
