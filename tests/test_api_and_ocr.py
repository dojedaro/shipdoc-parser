from __future__ import annotations

from pathlib import Path

import pytest

DEV = Path(__file__).parents[1] / "eval" / "dev"


@pytest.fixture(scope="module")
def client():  # type: ignore[no-untyped-def]
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from shipdoc.api import app

    return TestClient(app)


def test_api_parses_a_pdf(client) -> None:  # type: ignore[no-untyped-def]
    data = (DEV / "dev-bdn" / "doc.pdf").read_bytes()
    r = client.post("/parse", files={"file": ("../../bdn.pdf", data)})
    assert r.status_code == 200
    body = r.json()
    assert body["markdown"].startswith("# BUNKER DELIVERY NOTE")
    assert body["source_map"]["document"] == "bdn.pdf"  # the path in the client's name is dropped
    assert {f["name"]: f["value"] for f in body["fields"]}["imo_number"] == "9321483"


@pytest.mark.parametrize(
    ("name", "data", "status"),
    [
        ("x.txt", b"hello", 415),
        ("x.pdf", b"not a pdf", 415),
        ("x.pdf", b"%PDF-1.7 broken", 422),
        ("x.docx", b"PK\x03\x04 broken", 422),
    ],
)
def test_api_refuses_bad_files(client, name: str, data: bytes, status: int) -> None:  # type: ignore[no-untyped-def]
    assert client.post("/parse", files={"file": (name, data)}).status_code == status


def test_a_scan_gives_text_tables_bullets_and_boxes() -> None:
    pytest.importorskip("rapidocr")
    from shipdoc import parse
    from shipdoc.sourcemap import verify

    path = DEV / "dev-arrival" / "scan.pdf"
    result = parse(path)
    assert result.source_map["method"] == "ocr"
    assert "# ARRIVAL REPORT" in result.markdown
    assert "| Port of loading | Kessing |" in result.markdown
    assert "- Stores received: none" in result.markdown
    assert all(0 < s["source"]["confidence"] <= 1 for s in result.source_map["segments"])
    with pytest.raises(ValueError, match="OCR"):
        verify(result.source_map, path)


def test_skew_is_measured() -> None:
    pytest.importorskip("cv2")
    import numpy as np
    from PIL import Image

    from shipdoc.ocr import skew_angle

    page = np.full((1600, 1200), 255, np.uint8)
    for y in range(150, 1450, 40):
        page[y : y + 12, 150:1050] = 0
    tilted = Image.fromarray(page).rotate(0.6, Image.Resampling.BICUBIC, fillcolor=255)
    assert skew_angle(np.asarray(tilted)) == pytest.approx(-0.6, abs=0.1)
