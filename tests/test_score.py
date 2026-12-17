"""The scorer decides every published number, so it gets its own tests."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "eval"))

from score import read_markdown, score, score_fields, table_f1

TRUTH = {
    "furniture": ["Fleet Ops", "Page 1"],
    "blocks": [
        {"type": "heading", "level": 1, "runs": [{"t": "NOON REPORT", "b": True, "i": False}]},
        {
            "type": "paragraph",
            "runs": [
                {"t": "Wind ", "b": False, "i": False},
                {"t": "force 5", "b": True, "i": False},
                {"t": ", sea ", "b": False, "i": False},
                {"t": "rough", "b": False, "i": True},
                {"t": ".", "b": False, "i": False},
            ],
        },
        {"type": "list_item", "ordered": False, "runs": [{"t": "All well", "b": False, "i": False}]},
        {"type": "table", "rows": [["Fuel", "ROB"], ["VLSFO", "612.7"]]},
    ],
}
GOOD = "| Fuel | ROB |\n| --- | --- |\n| VLSFO | 612.7 |\n"


@pytest.mark.parametrize(
    "markdown",
    [
        f"# NOON REPORT\n\nWind **force 5**, sea *rough*.\n\n- All well\n\n{GOOD}",
        # The same content in other parsers' styles must score the same.
        "## **NOON REPORT** \n\nWind **force 5** , sea _rough_ . \n\n* All well \n\n"
        "|**Fuel**|**ROB**|\n|---|---|\n|VLSFO|612.7|\n",
        "# __NOON REPORT__\n\nWind __force 5__,\nsea _rough_.\n\n1. All well\n\n" + GOOD,
    ],
)
def test_a_perfect_parse_scores_one_in_any_style(markdown: str) -> None:
    assert all(v == 1 for v in score(markdown, TRUTH).values())


def test_empty_output_scores_zero() -> None:
    got = score("", TRUTH)
    assert got.pop("furniture") is None
    assert set(got.values()) == {0}


def test_a_missed_table_costs_only_itself() -> None:
    second = "| A | B |\n| --- | --- |\n| 1 | 2 |\n"
    want = read_markdown(GOOD + "\ntext\n\n" + second)
    assert table_f1(read_markdown(second), want) == pytest.approx(2 * 4 / 12)


def test_repeating_a_merged_cell_is_not_an_error() -> None:
    once = read_markdown("| Fuel | | Note |\n|---|---|---|\n| Used | ROB | |\n")
    repeated = read_markdown("| Fuel | Fuel | Note |\n|---|---|---|\n| Used | ROB | Note |\n")
    assert table_f1(repeated, once) == 1


def test_lost_emphasis_and_kept_footers_are_noticed() -> None:
    got = score(f"# NOON REPORT\n\nWind force 5, sea rough.\n\nPage 1\n\n{GOOD}", TRUTH)
    assert got["emphasis"] == 0
    assert got["furniture"] == 0.5


def test_underscores_inside_words_are_text() -> None:
    assert read_markdown("file_name_here")[0]["text"] == "file_name_here"


def test_fields_count_each_fuel_grade() -> None:
    want = {"vessel_name": "MV Corrin Bay", "fuel_rob": {"VLSFO": 612.7, "IFO 380": 1.0}}
    assert score_fields({"vessel_name": "MV CORRIN BAY", "fuel_rob": {"VLSFO": 612.7}}, want) == (2, 2, 3)
