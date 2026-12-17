"""How much do unlabelled documents help when only a few have labels? (self-training)

    python ner/train.py         # writes ner/results.json

The tagger is logistic regression on words and their surroundings. Self-training lets it
label new documents and learn from the pieces it is confident about. The confidence threshold
is chosen on `val`; `test` is only scored with that choice.
"""

from __future__ import annotations

import json
import random
import re
import sys
from pathlib import Path
from statistics import mean, stdev
from typing import Any

import numpy as np
import yaml
from joblib import Parallel, delayed
from sklearn.feature_extraction import FeatureHasher
from sklearn.linear_model import LogisticRegression

from shipdoc.fields import parse_date

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "eval"))
from score import score_fields  # noqa: E402

Doc = dict[str, Any]
Piece = dict[str, Any]
HASHER = FeatureHasher(2**18, input_type="string")


def shape(token: str) -> str:
    s = re.sub(r"[A-Z]", "X", re.sub(r"[a-z]", "x", re.sub(r"\d", "9", token)))
    return re.sub(r"(.)\1{3,}", r"\1\1\1+", s)


def features(piece: Piece, i: int) -> list[str]:
    tokens = piece["tokens"]
    low = [t.lower() for t in tokens]
    out = [f"w={low[i]}", f"s={shape(tokens[i])}", f"kind={piece['kind']}", f"at={min(i, 6)}"]
    out += [f"end={min(len(tokens) - i, 4)}", f"p3={low[i][:3]}", f"z3={low[i][-3:]}"]
    for d in (-4, -3, -2, -1, 1, 2, 3):
        j = i + d
        inside = 0 <= j < len(tokens)
        out.append(f"w{d}={low[j] if inside else '-'}")
        if abs(d) < 3:
            out.append(f"s{d}={shape(tokens[j]) if inside else '-'}")
    out += [f"before={w}" for w in low[max(0, i - 6) : i]]
    for side in ("left", "above"):
        words = re.findall(r"[a-z]+|#", piece[side].lower())
        out += [f"{side}={w}" for w in words] + [f"{side}=<{' '.join(words)}>"]
    return out


def matrix(pieces: list[Piece]) -> Any:
    return HASHER.transform(features(p, i) for p in pieces for i in range(len(p["tokens"])))


def fit(pieces: list[Piece], labels: list[list[str]]) -> LogisticRegression:
    model = LogisticRegression(C=3.0, max_iter=150, tol=1e-3)
    return model.fit(matrix(pieces), [y for ys in labels for y in ys])


def predict(model: LogisticRegression, pieces: list[Piece]) -> list[tuple[list[str], np.ndarray]]:
    """Labels and confidence of every token, piece by piece."""
    p = model.predict_proba(matrix(pieces))
    best, sure = model.classes_[p.argmax(1)], p.max(1)
    out, at = [], 0
    for piece in pieces:
        n = len(piece["tokens"])
        out.append((list(best[at : at + n]), sure[at : at + n]))
        at += n
    return out


def self_train(
    labelled: list[Doc], unlabelled: list[Doc], threshold: float, rounds: int
) -> LogisticRegression:
    known = [p for d in labelled for p in d["pieces"]]
    truth = [p["labels"] for p in known]
    # Labels of the unlabelled documents are dropped here, so they can't leak into training.
    new = [{k: v for k, v in p.items() if k != "labels"} for d in unlabelled for p in d["pieces"]]
    model = fit(known, truth)
    empty = sum(set(ys) == {"O"} for ys in truth) / len(truth)
    for _ in range(rounds):
        guesses = predict(model, new)
        sure = [i for i, (_, confidence) in enumerate(guesses) if confidence.min() >= threshold]
        # "Nothing here" is the easy answer. Keep its share as in the labelled documents, or the
        # model drifts towards finding fewer fields every round.
        found = [i for i in sure if set(guesses[i][0]) != {"O"}]
        nothing = [i for i in sure if set(guesses[i][0]) == {"O"}]
        random.Random(0).shuffle(nothing)
        sure = found + nothing[: round(len(found) * empty / (1 - empty))]
        model = fit(known + [new[i] for i in sure], truth + [guesses[i][0] for i in sure])
    return model


def read_fields(model: LogisticRegression, doc: Doc) -> dict[str, Any]:
    """The most confident value for every field of one document."""
    best: dict[str, tuple[float, str]] = {}
    for piece, (labels, sure) in zip(doc["pieces"], predict(model, doc["pieces"]), strict=True):
        i = 0
        while i < len(labels):
            name = labels[i][2:]
            end = i + 1
            while name and end < len(labels) and labels[end] == f"I-{name}":
                end += 1
            if name:
                score = float(sure[i:end].mean())
                text = " ".join(piece["tokens"][i:end]).strip(" .,;")
                if score > best.get(name, (0.0, ""))[0]:
                    best[name] = (score, text)
            i = end
    out: dict[str, Any] = {}
    for name, (_, text) in best.items():
        value: Any = text
        if name == "report_date":
            value = parse_date(text)
        elif name in ("distance_nm", "average_speed_kn"):
            m = re.search(r"\d[\d,]*(?:\.\d+)?", text)
            value = float(m[0].replace(",", "")) if m else None
        if value:
            out[name] = value
    return out


def f1(model: LogisticRegression, docs: list[Doc]) -> dict[str, float]:
    """Field scores. Fuel tables are left to the rules, so they are not counted here."""
    counts = np.zeros(3)
    for d in docs:
        want = {k: v for k, v in d["fields"].items() if k != "fuel_rob"}
        counts += score_fields(read_fields(model, d), want)
    correct, given, expected = counts
    return {
        "precision": round(correct / max(given, 1), 3),
        "recall": round(correct / expected, 3),
        "f1": round(float(2 * correct / (given + expected)), 3),
    }


def load(name: str) -> list[Doc]:
    text = (ROOT / "ner" / "data" / f"{name}.jsonl").read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines()]


def summary(runs: list[dict[str, float]]) -> dict[str, float]:
    out = {k: round(mean(r[k] for r in runs), 3) for k in runs[0]}
    return out | {"f1_sd": round(stdev(r["f1"] for r in runs), 3)} if len(runs) > 1 else out


def main() -> None:
    p = yaml.safe_load((ROOT / "params.yaml").read_text(encoding="utf-8"))["train"]
    pool, val, dev, target, test = (load(n) for n in ("pool", "val", "dev", "target", "test"))
    splits = []
    for s in range(p["samples"]):
        chosen = set(random.Random(s).sample(range(len(pool)), p["labelled"]))
        parts = (
            [d for i, d in enumerate(pool) if i in chosen],
            [d for i, d in enumerate(pool) if i not in chosen],
        )
        splits.append(parts)

    few = [
        fit([x for d in a for x in d["pieces"]], [x["labels"] for d in a for x in d["pieces"]])
        for a, _ in splits
    ]
    jobs = [(t, a, b) for t in p["thresholds"] for a, b in splits]
    run = Parallel(n_jobs=4)
    models = run(delayed(self_train)(a, b, t, p["rounds"]) for t, a, b in jobs)
    tried: dict[float, list[LogisticRegression]] = {t: [] for t in p["thresholds"]}
    for (t, _, _), model in zip(jobs, models, strict=True):
        tried[t].append(model)
    # Chosen on val (same generator) and dev (other layouts), never on test.
    on_val = {t: summary([f1(m, d) for m in ms for d in (val, dev)]) for t, ms in tried.items()}
    print(on_val, flush=True)
    chosen_t = max(on_val, key=lambda t: on_val[t]["f1"])
    adapted = run(delayed(self_train)(a, b + target, chosen_t, p["rounds"]) for a, b in splits)
    every = [x for d in pool for x in d["pieces"]]
    full = [fit(every, [x["labels"] for x in every])]

    result: dict[str, Any] = {"threshold": chosen_t, "labelled": p["labelled"], "samples": p["samples"]}
    for name, models in (
        ("few labels", few),
        ("few labels + unlabelled generated", tried[chosen_t]),
        ("few labels + unlabelled generated + unlabelled target", adapted),
        ("all 700 labelled", full),
    ):
        result[name] = {
            split: summary([f1(m, docs) for m in models])
            for split, docs in (("val", val), ("dev", dev), ("test", test))
            for split, docs in (("val", val), ("dev", dev), ("test", test))
        }
        result[name]["test_f1_each"] = [f1(m, test)["f1"] for m in models]
        print(name, result[name], flush=True)
    (ROOT / "ner" / "results.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
