from __future__ import annotations

from pathlib import Path

import pytest

from shipdoc import parse
from shipdoc.fields import extract, parse_date, valid_imo
from shipdoc.model import Block, Word

DEV = Path(__file__).parents[1] / "eval" / "dev"


def paragraph(text: str) -> Block:
    return Block("paragraph", [Word(w, {"n": i}) for i, w in enumerate(text.split())])


def table(*rows: list[str]) -> Block:
    return Block("table", rows=[[[Word(w, {}) for w in c.split()] for c in r] for r in rows])


def values(*blocks: Block) -> dict[str, object]:
    return {f.name: f.value for f in extract(list(blocks))}


def test_imo_check_digit() -> None:
    assert valid_imo("9074729")
    assert not valid_imo("9074728")
    assert not valid_imo("907472")


def test_an_imo_number_that_fails_the_check_is_left_out() -> None:
    assert "imo_number" not in values(paragraph("IMO: 9074728"))


@pytest.mark.parametrize(
    ("text", "iso"),
    [
        ("14 March 2026", "2026-03-14"),
        ("21-JAN-26", "2026-01-21"),
        ("March 3rd, 2026", "2026-03-03"),
        ("2026/02/09", "2026-02-09"),
        ("25.12.2025", "2025-12-25"),
        ("04/05/2026", None),  # day or month first? Ambiguous, so no guess
        ("31 February 2026", None),
        ("n/a", None),
    ],
)
def test_dates(text: str, iso: str | None) -> None:
    assert parse_date(text) == iso


def test_several_labels_on_one_line() -> None:
    got = values(paragraph("Vessel: Corrin Bay Voyage No: 12W IMO: 9321483"))
    assert got == {"vessel_name": "Corrin Bay", "voyage_number": "12W", "imo_number": "9321483"}


def test_rob_from_a_table_and_from_a_sentence() -> None:
    by_table = values(table(["Fuel", "Used", "ROB"], ["VLSFO", "28.4", "1,612.7"]))
    assert by_table["fuel_rob"] == {"VLSFO": 1612.7}
    by_text = values(paragraph("ROB on arrival: VLSFO 388.5 MT, MGO 61.2 MT"))
    assert by_text["fuel_rob"] == {"VLSFO": 388.5, "MGO": 61.2}


def test_rob_under_a_two_row_header() -> None:
    got = values(table(["Grade", "Quantity", ""], ["", "Consumed", "ROB"], ["LSMGO", "6.0", "142.8"]))
    assert got["fuel_rob"] == {"LSMGO": 142.8}


def test_evidence_points_at_the_printed_value() -> None:
    result = parse(DEV / "dev-noon" / "doc.pdf")
    by_source = {str(s["source"]): s["text"] for s in result.source_map["segments"]}
    distance = next(f for f in result.fields if f["name"] == "distance_nm")
    assert distance["value"] == 318
    assert [by_source[str(e)] for e in distance["evidence"]] == ["318"]


def test_names_and_dates_written_in_a_sentence() -> None:
    got = values(paragraph("The Corrin Bay (IMO 9321483) sailed on voyage V-0456 on 20 September 2026."))
    assert got["vessel_name"] == "Corrin Bay"
    assert got["voyage_number"] == "V-0456"
    assert got["report_date"] == "2026-09-20"


def test_two_different_dates_without_a_label_give_no_date() -> None:
    assert "report_date" not in values(paragraph("Laydays 3 June 2026 to 12 June 2026"))


def test_kilograms_become_tonnes() -> None:
    got = values(paragraph("Remaining on board at noon: MGO 928,900 kg and LSFO 0.5%S 483,600 kg"))
    assert got["fuel_rob"] == {"MGO": 928.9, "LSFO 0.5%S": 483.6}


def test_label_and_value_in_one_boxed_cell() -> None:
    got = values(table(["Vessel Corrin Bay", "Port of loading Ulsan"]))
    assert got == {"vessel_name": "Corrin Bay", "port_of_loading": "Ulsan"}


def test_rob_column_called_on_board_with_the_sulphur_limit_in_the_grade() -> None:
    got = values(table(["Fuel grade", "Burned 24 h", "On board (tonnes)"], ["MGO 0.1%", "7.1", "61.7"]))
    assert got["fuel_rob"] == {"MGO 0.1%": 61.7}


def test_fuel_received_on_board_is_not_rob() -> None:
    assert "fuel_rob" not in values(table(["Grade", "Received on board (MT)"], ["VLSFO", "500.0"]))


def test_rob_in_a_list_under_its_introduction() -> None:
    intro = paragraph("Remaining on board at noon, by grade:")
    items = [paragraph("DMB: 842.2 mt"), paragraph("HSFO 3.5%: 741.7 mt")]
    for item in items:
        item.kind = "list_item"
    got = {f.name: f.value for f in extract([intro, *items])}
    assert got["fuel_rob"] == {"DMB": 842.2, "HSFO 3.5%": 741.7}


def test_a_name_stops_before_the_text_next_to_it() -> None:
    assert values(paragraph("M/V Corrin Bay At anchor"))["vessel_name"] == "M/V Corrin Bay"


def test_date_with_a_month_name_between_slashes() -> None:
    assert values(paragraph("She arrived on 17/Nov/2026 at noon"))["report_date"] == "2026-11-17"


def test_a_label_is_never_a_value() -> None:
    assert values(table(["Vessel", "Voyage No."], ["Port of loading", "Port of discharge"])) == {}


def test_voyage_number_after_the_vessel_name() -> None:
    got = values(paragraph("Loaded on MV KESTREL DAWN V.044E at Aalborg"))
    assert got == {"vessel_name": "MV KESTREL DAWN", "voyage_number": "044E"}
