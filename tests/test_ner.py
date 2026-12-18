from __future__ import annotations

import sys
from pathlib import Path

import pytest

pytest.importorskip("sklearn")
sys.path.insert(0, str(Path(__file__).parents[1] / "ner"))
from data import mark
from train import read_fields, self_train


def doc(ship: str) -> dict:
    texts = [f"Vessel : {ship}", "Sea state : slight", "Master : Capt. J. Tan"]
    pieces = [{"tokens": t.split(), "kind": "paragraph", "left": "", "above": ""} for t in texts]
    mark(pieces, {"vessel_name": ship})
    return {"pieces": pieces, "fields": {"vessel_name": ship}}


def test_a_printed_value_gets_begin_and_inside_labels() -> None:
    assert doc("Amber Tide")["pieces"][0]["labels"] == ["O", "O", "B-vessel_name", "I-vessel_name"]


def test_labels_of_unlabelled_documents_are_never_used() -> None:
    known = [doc(s) for s in ("Amber Tide", "Cedar Wave", "Iris Pearl", "Norse Gull")]
    honest, poisoned = [doc("Kelp Crown")], [doc("Kelp Crown")]
    for piece in poisoned[0]["pieces"]:
        piece["labels"] = ["B-voyage_number"] * len(piece["tokens"])
    new = doc("Fjord Echo")
    answers = [read_fields(self_train(known, extra, 0.5, 2), new) for extra in (honest, poisoned)]
    assert answers[0] == answers[1] == {"vessel_name": "Fjord Echo"}
