"""Show where a parse differs from the truth: python eval/diff.py heldout noon-04 [pdf|docx|scan]"""

from __future__ import annotations

import difflib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from run import FILES, ROOT
from score import read_markdown, read_truth

from shipdoc import parse


def flat(blocks: list[dict]) -> list[str]:
    out = []
    for b in blocks:
        if b["type"] == "table":
            out += ["table", *("  " + "|".join(r) for r in b["rows"])]
        else:
            out.append(f"{b['type']}: {b['text']}")
    return out


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    split, doc_id, fmt = [*sys.argv[1:], "pdf"][:3]
    folder = ROOT / split / doc_id
    truth = json.loads((folder / "truth.json").read_text(encoding="utf-8"))
    got = read_markdown(parse(folder / FILES[fmt]).markdown)
    print(
        "\n".join(
            difflib.unified_diff(flat(read_truth(truth)), flat(got), "truth", "parsed", lineterm="", n=1)
        )
    )
