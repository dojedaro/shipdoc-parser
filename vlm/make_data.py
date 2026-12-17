"""Synthetic training pages for field extraction: page image in, JSON fields out.

    python vlm/make_data.py --out vlm/data --train 700 --val 60 --seed 7

Every page has random wording, fonts, layout, values and scan damage. The generator shares
no code, names or templates with the test documents in eval/, which another model wrote.
Labels come from the same values that are printed, so they can't drift from the image.
"""

from __future__ import annotations

import argparse
import io
import json
import random
from pathlib import Path
from typing import Any

import numpy as np
import pypdfium2 as pdfium
from PIL import Image, ImageFilter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

LONG_SIDE = 1120  # pixels; a multiple of the 28-pixel patch Qwen2-VL uses
MONTHS = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]
A = [
    "Amber",
    "Boreal",
    "Cedar",
    "Dorian",
    "Elsinore",
    "Fjord",
    "Granite",
    "Harrow",
    "Iris",
    "Juniper",
    "Kelp",
    "Linden",
    "Mistle",
    "Norse",
]
B = [
    "Breeze",
    "Crown",
    "Drift",
    "Echo",
    "Gull",
    "Haven",
    "Isle",
    "Lantern",
    "Mariner",
    "North",
    "Pearl",
    "Quest",
    "Rider",
    "Spirit",
    "Tide",
    "Wave",
]
PORTS = [
    "Rotterdam",
    "Singapore",
    "Santos",
    "Durban",
    "Busan",
    "Antwerp",
    "Houston",
    "Fujairah",
    "Gdansk",
    "Colombo",
    "Piraeus",
    "Callao",
    "Tarragona",
    "Mersin",
    "Incheon",
    "Qingdao",
    "Chittagong",
    "Valparaiso",
    "Hamburg",
    "Marsaxlokk",
]
GRADES = ["VLSFO", "HSFO", "LSMGO", "MGO", "ULSFO", "HFO", "MDO", "LNG"]

LABELS = {
    "vessel_name": ["Vessel", "Vessel Name", "Ship's Name", "Name of Ship", "M/V", "Vessel:", "SHIP"],
    "imo_number": ["IMO", "IMO No.", "IMO Number", "IMO #"],
    "voyage_number": ["Voyage", "Voy. No.", "Voyage Number", "Voy", "Voyage Ref."],
    "report_date": ["Date", "Report Date", "Date of Report", "Dated", "Issue Date"],
    "port_of_loading": ["Port of Loading", "Load Port", "POL", "Loading Port", "Loaded at"],
    "port_of_discharge": ["Port of Discharge", "Discharge Port", "POD", "Disport", "For discharge at"],
    "latitude": ["Latitude", "Lat", "Lat.", "Noon Latitude"],
    "longitude": ["Longitude", "Long", "Long.", "Noon Longitude"],
    "distance_nm": ["Distance Run (nm)", "Distance Sailed", "Dist. Made Good", "Steamed Distance"],
    "average_speed_kn": ["Average Speed", "Avg Speed (kn)", "Mean Speed", "Speed Made Good"],
}
OTHER = {
    "Master": lambda r: "Capt. " + r.choice(["A. Moreau", "J. Tan", "P. Novak", "S. Iyer", "L. Costa"]),
    "Main Engine RPM": lambda r: str(r.randint(55, 98)),
    "Wind": lambda r: f"{r.choice(['NE', 'SW', 'W', 'SSE'])} force {r.randint(2, 8)}",
    "Sea State": lambda r: r.choice(["slight", "moderate", "rough"]),
    "Draft Fwd / Aft (m)": lambda r: f"{r.uniform(6, 12):.2f} / {r.uniform(7, 13):.2f}",
    "Cargo": lambda r: r.choice(["Iron ore", "Soybeans", "Coal", "Containers", "Urea", "Steel coils"]),
    "Next Port ETA": lambda r: f"{r.randint(1, 28):02d}/{r.randint(0, 23):02d}00 LT",
    "Agent": lambda r: r.choice(["Seawell Agency", "Portline Services", "Harbourmark Ltd"]),
    "Slip (%)": lambda r: f"{r.uniform(-2, 9):.1f}",
}
TITLES = [
    "Noon Report", "Arrival Report", "Departure Report", "Bunker Report", "Daily Position Report",
    "Voyage Summary", "Statement of Facts", "Port Log", "Vessel Status Report", "Notice of Readiness",
]  # fmt: skip
PROSE = [
    "All hatches were inspected and found weathertight. No pollution was observed.",
    "The vessel reduced speed because of head swell and resumed normal revolutions at 1800 hours.",
    "Garbage was landed ashore and receipts were filed. Crew are in good health.",
    "Figures are subject to final survey and are given without prejudice to either party.",
]


def imo(r: random.Random) -> str:
    digits = [9, *(r.randint(0, 9) for _ in range(5))]
    return "".join(map(str, digits)) + str(
        sum(d * w for d, w in zip(digits, range(7, 1, -1), strict=True)) % 10
    )


def coordinate(r: random.Random, top: int, sides: str) -> str:
    degrees, minutes, side = r.randint(0, top), r.uniform(0, 59.9), r.choice(sides)
    width = 2 if top < 100 else 3
    return r.choice([
        f"{degrees:0{width}d}°{minutes:04.1f}'{side}",
        f"{degrees:0{width}d}-{minutes:04.1f}{side}",
        f"{degrees:0{width}d} {minutes:04.1f} {side}",
        f"{degrees + minutes / 60:.3f}° {side}",
    ])  # fmt: skip


def printed_date(r: random.Random) -> tuple[str, str]:
    y, m, d = r.randint(2023, 2027), r.randint(1, 12), r.randint(1, 28)
    name = MONTHS[m - 1]
    styles = [f"{d} {name} {y}", f"{d:02d}-{name[:3].upper()}-{y}", f"{name} {d}, {y}", f"{y}-{m:02d}-{d:02d}",
              f"{d:02d} {name[:3]} {y % 100:02d}"]  # fmt: skip
    if d > 12:
        styles.append(f"{d:02d}/{m:02d}/{y}")
    return r.choice(styles), f"{y}-{m:02d}-{d:02d}"


def sample_fields(r: random.Random) -> tuple[dict[str, str], dict[str, Any]]:
    """(text as printed, label). A page states a random subset of the fields."""
    ship = f"{r.choice(A)} {r.choice(B)}"
    ship = ship.upper() if r.random() < 0.35 else ship
    load, discharge = r.sample(PORTS, 2)
    date_text, date_iso = printed_date(r)
    distance, speed = round(r.uniform(120, 420), r.choice([0, 1])), round(r.uniform(8, 16), 1)
    distance = int(distance) if float(distance).is_integer() else distance
    voyage = r.choice(
        [
            f"{r.randint(1, 99):03d}{r.choice('EWNS')}",
            f"V{r.randint(100, 999)}",
            f"{r.randint(20, 27)}-{r.randint(1, 60):02d}",
        ]
    )
    printed = {
        "vessel_name": ship, "imo_number": imo(r), "voyage_number": voyage, "report_date": date_text,
        "port_of_loading": load, "port_of_discharge": discharge,
        "latitude": coordinate(r, 70, "NS"), "longitude": coordinate(r, 179, "EW"),
        "distance_nm": f"{distance}{r.choice(['', ' nm', ' NM'])}", "average_speed_kn": f"{speed}{r.choice(['', ' kn', ' kts'])}",
    }  # fmt: skip
    label: dict[str, Any] = {
        **printed,
        "report_date": date_iso,
        "distance_nm": distance,
        "average_speed_kn": speed,
    }
    for name in list(printed):
        if name != "vessel_name" and r.random() < 0.28:
            del printed[name], label[name]
    return printed, label


def table(rows: list[list[str]], r: random.Random, font: str, size: float, width: float) -> Table:
    t = Table(rows, colWidths=[width / len(rows[0])] * len(rows[0]), hAlign="LEFT")
    style: list[Any] = [("FONT", (0, 0), (-1, -1), font, size)]
    look = r.choice(["grid", "rows", "bare", "stripes"])
    if look == "grid":
        style.append(("GRID", (0, 0), (-1, -1), 0.5, colors.black))
    elif look == "rows":
        style.append(("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.grey))
    elif look == "stripes":
        style.append(("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.whitesmoke, colors.white]))
    t.setStyle(TableStyle(style))
    return t


def build(r: random.Random) -> tuple[bytes, dict[str, Any]]:
    printed, label = sample_fields(r)
    font = r.choice(["Helvetica", "Times-Roman", "Courier"])
    bold = {"Helvetica": "Helvetica-Bold", "Times-Roman": "Times-Bold", "Courier": "Courier-Bold"}[font]
    size = r.uniform(8.5, 11)
    body = ParagraphStyle("b", fontName=font, fontSize=size, leading=size * 1.3, spaceAfter=r.uniform(3, 8))
    head = ParagraphStyle(
        "h", fontName=bold, fontSize=size * r.uniform(1.1, 1.8), leading=size * 2, spaceAfter=6
    )
    margin = r.uniform(40, 75)
    width = A4[0] - 2 * margin
    story: list[Any] = []
    title = r.choice(TITLES)
    if r.random() < 0.25:  # the vessel sometimes appears only in the title
        story.append(Paragraph(f"{title} - {printed.pop('vessel_name')}", head))
    else:
        story.append(Paragraph(title.upper() if r.random() < 0.4 else title, head))

    facts = [(r.choice(LABELS[k]).rstrip(":"), v) for k, v in printed.items()]
    facts += [(k, OTHER[k](r)) for k in r.sample(list(OTHER), r.randint(2, 6))]
    if r.random() < 0.5:
        r.shuffle(facts)
    layout = r.choice(["lines", "table2", "table4", "mixed"])
    cutoff = {"lines": len(facts), "table2": 0, "table4": 0, "mixed": len(facts) // 2}[layout]
    sep = r.choice([": ", ": ", " - "])
    for k, v in facts[:cutoff]:
        story.append(Paragraph(f"<b>{k}</b>{sep}{v}" if r.random() < 0.6 else f"{k}{sep}{v}", body))
    rest = [[k, v] for k, v in facts[cutoff:]]
    if rest and layout == "table4":
        rest = [a + b for a, b in zip(rest[::2], [*rest[1::2], ["", ""]], strict=False)]
    if rest:
        story += [table(rest, r, font, size, width), Spacer(1, 8)]

    if r.random() < 0.7:
        grades = r.sample(GRADES, r.randint(1, 3))
        rob = {g: round(r.uniform(10, 1500), 1) for g in grades}
        label["fuel_rob"] = rob
        used = {g: f"{r.uniform(0, 45):.1f}" for g in grades}
        story.append(Paragraph(r.choice(["Bunkers", "Fuel", "Fuel remaining on board", "ROB"]), head))
        unit = r.choice(["MT", "mt"])
        shape = r.random()
        if shape < 0.5:
            rows = [
                ["Grade", f"Consumed ({unit})", f"ROB ({unit})"],
                *[[g, used[g], f"{rob[g]:,.1f}"] for g in grades],
            ]
            story.append(table(rows, r, font, size, width * 0.8))
        elif shape < 0.75:
            rows = [
                ["", *grades],
                ["Consumed", *used.values()],
                [f"ROB {unit}", *[str(v) for v in rob.values()]],
            ]
            story.append(table(rows, r, font, size, width * 0.8))
        else:
            text = ", ".join(f"{g} {v} {unit}" for g, v in rob.items())
            story.append(Paragraph(f"Remaining on board: {text}.", body))
        story.append(Spacer(1, 8))
    for text in r.sample(PROSE, r.randint(0, 3)):
        story.append(Paragraph(text, body))
    r.random() < 0.3 and story.append(Paragraph(f"Signed: {OTHER['Master'](r)}", body))

    buffer = io.BytesIO()
    SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=margin, rightMargin=margin, topMargin=margin * 0.8
    ).build(story)
    order = [*LABELS, "fuel_rob"]
    return buffer.getvalue(), {k: label[k] for k in order if k in label}


def to_image(pdf: bytes, r: random.Random) -> Image.Image:
    page = pdfium.PdfDocument(pdf)[0]
    image = page.render(scale=LONG_SIDE / page.get_height(), grayscale=True).to_pil()
    if r.random() < 0.7:  # scan damage
        image = image.rotate(r.uniform(-1, 1), Image.Resampling.BICUBIC, fillcolor=255)
        image = image.filter(ImageFilter.GaussianBlur(r.uniform(0.1, 0.7)))
        noise = np.random.default_rng(r.randrange(2**32)).normal(
            0, r.uniform(2, 11), (image.height, image.width)
        )
        image = Image.fromarray(np.clip(np.asarray(image, float) + noise, 0, 255).astype("uint8"))
    return image


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=Path("vlm/data"))
    ap.add_argument("--train", type=int, default=700)
    ap.add_argument("--val", type=int, default=60)
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()
    for split, count in (("train", args.train), ("val", args.val)):
        (args.out / split).mkdir(parents=True, exist_ok=True)
        with (args.out / f"{split}.jsonl").open("w", encoding="utf-8", newline="\n") as f:
            for i in range(count):
                r = random.Random(f"{args.seed}-{split}-{i}")
                pdf, label = build(r)
                name = f"{split}/{i:04d}.jpg"
                to_image(pdf, r).save(args.out / name, quality=r.randint(55, 90))
                f.write(json.dumps({"image": name, "fields": label}, ensure_ascii=False) + "\n")
    print(f"{args.train} training and {args.val} validation pages in {args.out}")


if __name__ == "__main__":
    main()
