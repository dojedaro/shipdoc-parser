"""Token-level training data for a shipping-field tagger (named entity recognition).

    python ner/data.py          # writes ner/data/{pool,val,dev,target,test}.jsonl

Each line is one document: its parsed text pieces (a paragraph or a table cell) with context.
`pool` and `val` come from the generator in vlm/make_data.py and have token labels.
`target` (eval/heldout) is written WITHOUT labels: it is only used as unlabelled text.
`dev` and `test` (eval/dev, eval/test2) keep their field values for scoring only.
"""

from __future__ import annotations

import json
import random
import re
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).parents[1]
OUT = ROOT / "ner" / "data"


def pieces(path: Path) -> list[dict[str, Any]]:
    """Text pieces in reading order, with the words a person would use as their label."""
    from shipdoc.model import join
    from shipdoc.pipeline import read_blocks

    out: list[dict[str, Any]] = []

    def add(words: list[Any], kind: str, left: str = "", above: str = "") -> None:
        if words:
            tokens = [t for w in words for t in re.findall(r"[^\s:]+|:", w.text)]
            out.append({"tokens": tokens, "kind": kind, "left": left, "above": above})

    for block in read_blocks(path)[0]:
        if block.kind != "table":
            add(block.words, block.kind)
            continue
        head = [join(c) for c in block.rows[0]]
        for r, row in enumerate(block.rows):
            texts = [join(c) for c in row]
            for c, cell in enumerate(row):
                left = next((t for t in reversed(texts[:c]) if t), "")
                add(cell, "cell", left[:60], head[c][:60] if r else "")
    return out


def mark(doc: list[dict[str, Any]], printed: dict[str, str]) -> None:
    """BIO labels: every place where a value is printed exactly."""
    values = {k: re.findall(r"[^\s:]+|:", v) for k, v in printed.items()}
    for piece in doc:
        tokens, labels = piece["tokens"], ["O"] * len(piece["tokens"])
        plain = [t.strip(".,;()") for t in tokens]
        for name, want in values.items():
            for i in range(len(tokens) - len(want) + 1):
                if plain[i : i + len(want)] == [w.strip(".,;()") for w in want] and labels[i] == "O":
                    labels[i : i + len(want)] = [f"B-{name}"] + [f"I-{name}"] * (len(want) - 1)
        piece["labels"] = labels


def generated(job: tuple[str, int, int]) -> dict[str, Any]:
    sys.path.insert(0, str(ROOT / "vlm"))
    from make_data import build, sample_fields

    split, seed, i = job
    key = f"ner-{seed}-{split}-{i}"
    pdf, fields = build(random.Random(key))
    printed, _ = sample_fields(random.Random(key))  # the same draw, as printed on the page
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "doc.pdf"
        path.write_bytes(pdf)
        doc = pieces(path)
    mark(doc, printed)
    return {"id": f"{split}-{i}", "pieces": doc, "fields": fields}


def written(path: Path) -> dict[str, Any]:
    """A document from eval/, whose field values are kept apart from its text."""
    truth = json.loads((path.parent / "truth.json").read_text(encoding="utf-8"))
    return {"id": path.parent.name, "pieces": pieces(path), "fields": truth["fields"]}


def save(name: str, docs: list[dict[str, Any]]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / f"{name}.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        f.writelines(json.dumps(d, ensure_ascii=False) + "\n" for d in docs)
    print(f"{name}: {len(docs)} documents, {sum(len(d['pieces']) for d in docs)} pieces")


def main() -> None:
    p = yaml.safe_load((ROOT / "params.yaml").read_text(encoding="utf-8"))["data"]
    with ProcessPoolExecutor(4) as run:
        for split in ("pool", "val"):
            jobs = [(split, p["seed"], i) for i in range(p[split])]
            save(split, list(run.map(generated, jobs, chunksize=10)))
        for name, folder in (("dev", "dev"), ("target", "heldout"), ("test", "test2")):
            docs = list(run.map(written, sorted((ROOT / "eval" / folder).glob("*/doc.pdf"))))
            if name == "target":
                for d in docs:
                    del d["fields"]
            save(name, docs)


if __name__ == "__main__":
    main()
