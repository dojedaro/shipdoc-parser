"""Development documents: the only documents the parser was tuned on. All content is fictional.

python eval/dev/generate.py            # writes truth.json, doc.docx and reportlab PDFs
powershell eval/to_pdf.ps1 eval/dev    # Word exports doc.docx to doc.pdf (Windows only)
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt
from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import BaseDocTemplate, Frame, PageTemplate, Paragraph, Spacer, Table, TableStyle

HERE = Path(__file__).parent
Block = dict[str, Any]


def runs(text: str) -> list[dict[str, Any]]:
    """`**bold**` and `*italic*` shorthand to truth runs."""
    out = []
    for part in re.split(r"(\*\*.+?\*\*|\*.+?\*)", text):
        if part:
            bold, italic = part.startswith("**"), part.startswith("*") and not part.startswith("**")
            out.append({"t": part.strip("*"), "b": bold, "i": italic})
    return out


def h(level: int, text: str) -> Block:
    return {"type": "heading", "level": level, "runs": [{"t": text, "b": True, "i": False}]}


def p(text: str) -> Block:
    return {"type": "paragraph", "runs": runs(text)}


def li(text: str, ordered: bool = False) -> Block:
    return {"type": "list_item", "ordered": ordered, "runs": runs(text)}


def t(*rows: list[str]) -> Block:
    return {"type": "table", "rows": [list(r) for r in rows]}


LONG = (
    "Vessel encountered **south-westerly swell of 3.5 metres** from 0400 onwards and reduced to 82 RPM "
    "to limit slamming. The Master considers the loss of time *beyond the vessel's control* and reserves "
    "the Owners' rights in full. Main engine parameters were normal throughout and no alarms were recorded."
)

DOCS: dict[str, dict[str, Any]] = {
    "dev-noon": {
        "kind": "noon report",
        "font": "Calibri",
        "header": "Larkfell Maritime - Fleet Operations",
        "blocks": [
            h(1, "DAILY NOON REPORT"),
            p("**Vessel:** MV Larkfell Dawn"),
            p("**IMO:** 9074729"),
            p("**Voyage No:** LD-118E"),
            p("**Date:** 14 March 2026"),
            h(2, "Position and progress"),
            t(
                ["Item", "Value"],
                ["Latitude", "24°18.4'N"],
                ["Longitude", "061°02.7'E"],
                ["Distance run (nm)", "318"],
                ["Average speed (kn)", "13.2"],
            ),
            h(2, "Fuel"),
            t(["Grade", "Consumed (MT)", "ROB (MT)"], ["VLSFO", "28.4", "612.7"], ["LSMGO", "1.1", "84.0"]),
            h(2, "Remarks"),
            p(LONG),
            li("Fresh water produced: **14 MT**"),
            li("No. 2 generator under planned maintenance, *completed 1130 LT*"),
            li("Next weather routing call at 1800 UTC"),
        ],
        "fields": {
            "vessel_name": "MV Larkfell Dawn",
            "imo_number": "9074729",
            "voyage_number": "LD-118E",
            "report_date": "2026-03-14",
            "latitude": "24°18.4'N",
            "longitude": "061°02.7'E",
            "distance_nm": 318,
            "average_speed_kn": 13.2,
            "fuel_rob": {"VLSFO": 612.7, "LSMGO": 84.0},
        },
    },
    "dev-sof": {
        "kind": "statement of facts",
        "font": "Times New Roman",
        "header": "Port Agency Brannick & Co.",
        "blocks": [
            h(1, "Statement of Facts"),
            p(
                "This statement records the port call of **MV Tessaly Reach** at Port Orvane for loading "
                "**42,000 MT of milling wheat in bulk**. All times are local time. " + LONG
            ),
            h(2, "Sequence of events"),
            t(
                ["Date", "Time", "Event", "Remarks"],
                *[
                    [f"{4 + i // 4:02d}-05-2026", f"{(i * 5) % 24:02d}{(i * 10) % 60:02d}", e, r]
                    for i, (e, r) in enumerate(
                        [
                            ("End of sea passage", ""),
                            ("NOR tendered", "By e-mail"),
                            ("Pilot on board", ""),
                            ("First line ashore", "Berth 7"),
                            ("Gangway down", ""),
                            ("Free pratique granted", ""),
                            ("Commenced loading", "Holds 1 and 3"),
                            ("Stopped, rain", "Hatches closed"),
                            ("Resumed loading", ""),
                            ("Shore crane breakdown", "Crane 2, hydraulic leak"),
                            ("Resumed loading", "One gang"),
                            ("Draught survey", "Initial"),
                            ("Stopped, rain", ""),
                            ("Resumed loading", "All gangs"),
                            ("Trimming", "Holds 2 and 4"),
                            ("Completed loading", "42,000 MT"),
                            ("Final draught survey", ""),
                            ("Cargo documents on board", ""),
                            ("Pilot on board", ""),
                            ("Vessel sailed", ""),
                        ]
                        * 2
                    )
                ],
            ),
            h(2, "Remarks"),
            li("Rain stoppages are *weather working day* exceptions under the charter party.", True),
            li("The Master protests the **crane breakdown** for time lost.", True),
            p("Signed without prejudice by the agent, the Master and the shipper's representative."),
        ],
        "fields": {"vessel_name": "MV Tessaly Reach"},
    },
    "dev-bdn": {
        "kind": "bunker delivery note",
        "font": "Arial",
        "blocks": [
            h(1, "BUNKER DELIVERY NOTE"),
            t(
                ["Vessel name", "Corrin Bay", "IMO No.", "9321483"],
                ["Port of delivery", "Marlhaven", "Delivery date", "2026-02-09"],
                ["Gross tonnage", "31,240", "Barge", "Sable Tern"],
            ),
            h(2, "PRODUCT"),
            t(
                ["Property", "Result", "Limit"],
                ["Grade", "VLSFO RMG 380", ""],
                ["Density at 15 °C", "0.9512", "0.9910"],
                ["Viscosity at 50 °C (cSt)", "184.6", "380.0"],
                ["Sulphur (% m/m)", "0.47", "0.50"],
                ["Flash point (°C)", "71", "min 60"],
            ),
            h(2, "QUANTITY"),
            p("Delivered quantity: **650.214 MT** in vacuum."),
            h(2, "DECLARATION"),
            p(
                "The supplier declares that the fuel supplied is in conformity with *MARPOL Annex VI, "
                "regulations 14.1 and 18.3*, and that the sulphur content does not exceed **0.50% m/m**."
            ),
        ],
        "fields": {"vessel_name": "Corrin Bay", "imo_number": "9321483", "report_date": "2026-02-09"},
    },
    "dev-recap": {
        "kind": "charter party recap",
        "origin": "reportlab",
        "layout": "two-column",
        "font": "Times-Roman",
        "header": "FIXTURE RECAP - PRIVATE AND CONFIDENTIAL",
        "blocks": [
            h(1, "Charter Party Recap"),
            p(
                "We are pleased to confirm the following fixture, **subject to receivers' approval** within two "
                "working days. Terms not stated here follow the *GENCON 1994* form, logically amended."
            ),
            h(2, "Vessel and cargo"),
            p(
                "MV Halden Crest, 58,100 DWT on 12.8 metres, built 2014, *geared with four 30 MT cranes*. Cargo is "
                "**55,000 MT of bauxite, 10 per cent more or less** in Owners' option, stowing about 28 cubic feet "
                "per tonne, loaded and discharged free of expense to the vessel."
            ),
            h(2, "Laytime and demurrage"),
            p(
                "Laydays are 3 to 12 June 2026. Loading at **15,000 MT** and discharging at **12,000 MT** per weather "
                "working day, Sundays and holidays excepted unless used. Demurrage is USD 18,500 per day pro rata "
                "and despatch is half demurrage on laytime saved at both ends."
            ),
            h(2, "Payment"),
            p(
                "Freight is USD 21.40 per tonne, *fully earned on completion of loading*, and 95 per cent is payable "
                "within three banking days after signing and releasing bills of lading marked freight payable as "
                "per charter party. The balance is due with demurrage or despatch after right and true delivery."
            ),
            h(2, "Law and arbitration"),
            p(
                "English law applies and any dispute goes to arbitration in London under the *LMAA small claims "
                "procedure* when the amount claimed is below USD 100,000. " + LONG
            ),
        ],
        "fields": {"vessel_name": "MV Halden Crest"},
    },
    "dev-arrival": {
        "kind": "arrival report",
        "origin": "reportlab",
        "font": "Helvetica",
        "blocks": [
            h(1, "ARRIVAL REPORT"),
            {
                **t(
                    ["Vessel", "Orla Venture"],
                    ["IMO number", "9456783"],
                    ["Voyage", "0426N"],
                    ["Date of report", "21 Jan 2026"],
                    ["Port of loading", "Kessing"],
                    ["Port of discharge", "Amberwick Roads"],
                ),
                "style": "bare",
            },
            h(2, "Fuel remaining on board at arrival"),
            {
                **t(
                    ["", "HSFO", "VLSFO", "MGO"],
                    ["ROB (MT)", "0.0", "388.5", "61.2"],
                    ["Consumed on passage (MT)", "0.0", "214.9", "3.4"],
                ),
                "style": "lines",
            },
            h(2, "Comments"),
            p(LONG),
            p("Distance sailed from last port was 2,104 nm at an average speed of 12.6 knots."),
            li("Stores received: none"),
            li("Crew changes: **two off, two on**"),
        ],
        "fields": {
            "vessel_name": "Orla Venture",
            "imo_number": "9456783",
            "voyage_number": "0426N",
            "report_date": "2026-01-21",
            "port_of_loading": "Kessing",
            "port_of_discharge": "Amberwick Roads",
            "distance_nm": 2104,
            "average_speed_kn": 12.6,
            "fuel_rob": {"HSFO": 0.0, "VLSFO": 388.5, "MGO": 61.2},
        },
    },
    "dev-nor": {
        "kind": "notice of readiness",
        "origin": "reportlab",
        "font": "Helvetica",
        "blocks": [
            h(1, "Notice of Readiness"),
            p("To: Charterers and receivers at Port Sundmark"),
            p(
                "Please be advised that **MV Quillon Star**, IMO 9387425, arrived at Port Sundmark anchorage at "
                "0615 hours local time on 2 April 2026 in position 57°41.2'N 011°38.9'E and is *in all respects "
                "ready* to discharge her cargo of 24,500 MT of fertiliser in bulk in accordance with the terms of "
                "the charter party dated 18 February 2026."
            ),
            p("Kindly acknowledge receipt by signing below. Laytime counts as per charter party."),
            h(2, "Cargo on board"),
            {
                **t(
                    ["Hold", "Commodity", "Quantity (MT)"],
                    ["1", "Urea, granular, in bulk, for agricultural use only", "8,200"],
                    ["2", "Urea, granular", "8,100"],
                    ["3", "Ammonium sulphate", "8,200"],
                ),
                "style": "bare",
            },
        ],
        "fields": {
            "vessel_name": "MV Quillon Star",
            "imo_number": "9387425",
            "latitude": "57°41.2'N",
            "longitude": "011°38.9'E",
        },
    },
    "dev-clauses": {
        "kind": "charter party recap",
        "origin": "reportlab",
        "font": "Helvetica",
        "header": "RIDER CLAUSES / MV NORDHAVN TRADER",
        "blocks": [
            h(1, "Rider clauses"),
            p(
                "To the charter party dated 9 January 2026 between **Nordhavn Tankers** and *Cressida Trading*."
            ),
            {**h(2, "SPEED AND CONSUMPTION"), "style": "caps"},
            li(
                "The vessel shall maintain **about 12.5 knots** laden on 24 MT VLSFO in winds up to Beaufort force 4 and "
                "Douglas sea state 3, without adverse currents. " + LONG,
                True,
            ),
            li("Time lost through *slow steaming ordered by Charterers* is for their account.", True),
            {**h(2, "HULL FOULING"), "style": "caps"},
            *[
                li(
                    f"Clause text {i}: if the vessel stays in tropical waters for more than {10 + i} days, any "
                    "under-performance until the next cleaning is for Charterers' account. " + LONG,
                    True,
                )
                for i in range(3, 9)
            ],
            p("These clauses continue in force for the whole period, and " + LONG[0].lower() + LONG[1:]),
        ],
        "fields": {"vessel_name": "MV NORDHAVN TRADER"},
    },
    "dev-manifest": {
        "kind": "cargo manifest",
        "origin": "reportlab",
        "font": "Times-Roman",
        "blocks": [
            h(1, "Cargo Manifest"),
            {
                **t(
                    ["Vessel", "Isolde Tide", "Voyage", "IT-044"],
                    ["Load port", "Varnmouth", "Discharge port", "Kessing"],
                ),
                "style": "bare",
            },
            h(2, "Parcels"),
            {
                **t(
                    ["B/L No.", "Description of goods", "Packages", "Weight (kg)"],
                    [
                        "VM-001",
                        "Machine parts, crated, keep dry, consigned to order of the issuing bank",
                        "14",
                        "22,410",
                    ],
                    ["VM-002", "Paper reels", "120", "96,000"],
                    [
                        "VM-003",
                        "Steel coils, oiled, with edge protectors and lashing certificates attached",
                        "36",
                        "540,250",
                    ],
                    ["", "Total", "170", "658,660"],
                ),
                "style": "rows",
            },
            p("Shipped on board in apparent good order and condition unless noted."),
        ],
        "fields": {
            "vessel_name": "Isolde Tide",
            "voyage_number": "IT-044",
            "port_of_loading": "Varnmouth",
            "port_of_discharge": "Kessing",
        },
    },
    "dev-merged": {
        "kind": "departure report",
        "font": "Verdana",
        "blocks": [
            h(1, "Departure Report"),
            {
                **t(
                    ["Vessel particulars", "", "", ""],
                    ["Ship's name", "Tamsin Gale", "IMO", "9411367"],
                    ["Report date", "27-Nov-2025", "Voyage no.", "TG 31/25"],
                ),
                "merge": [(0, 0, 0, 3)],
            },
            h(2, "Bunkers"),
            {
                **t(
                    ["Grade", "Quantity (MT)", "", "Remarks"],
                    ["", "Consumed", "ROB", ""],
                    ["VLSFO", "12.4", "701.3", "Change-over completed\nbefore entering ECA"],
                    ["LSMGO", "6.0", "142.8", ""],
                ),
                "merge": [(0, 1, 0, 2), (0, 0, 1, 0), (0, 3, 1, 3)],
            },
            h(3, "Notes"),
            p("Departure draughts were 11.20 m forward and 11.45 m aft. " + LONG),
        ],
        "fields": {
            "vessel_name": "Tamsin Gale",
            "imo_number": "9411367",
            "voyage_number": "TG 31/25",
            "report_date": "2025-11-27",
            "fuel_rob": {"VLSFO": 701.3, "LSMGO": 142.8},
        },
    },
}


# --- Word --------------------------------------------------------------------------------------


def write_docx(spec: dict[str, Any], path: Path) -> None:
    doc = docx.Document()
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = spec["font"], Pt(10.5)
    if spec.get("header"):
        section = doc.sections[0]
        section.header.paragraphs[0].text = spec["header"]
        footer = section.footer.paragraphs[0]
        footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
        footer.add_run("Page ")
        _field(footer, "PAGE")
        footer.add_run(" of ")
        _field(footer, "NUMPAGES")
    for b in spec["blocks"]:
        if b["type"] == "table":
            table = doc.add_table(len(b["rows"]), len(b["rows"][0]), style="Table Grid")
            for r, row in enumerate(b["rows"]):
                for c, text in enumerate(row):
                    if text:
                        table.cell(r, c).text = text
            for r0, c0, r1, c1 in b.get("merge", []):
                cell = table.cell(r0, c0).merge(table.cell(r1, c1))
                for extra in cell.paragraphs[1:]:
                    extra._p.getparent().remove(extra._p)
            doc.add_paragraph()
            continue
        if b["type"] == "heading":
            paragraph = doc.add_paragraph()
            run = paragraph.add_run(b["runs"][0]["t"])
            run.bold, run.font.size = True, Pt({1: 16, 2: 12.5, 3: 10.5}[b["level"]])
            continue
        style = None
        if b["type"] == "list_item":
            style = "List Number" if b["ordered"] else "List Bullet"
        paragraph = doc.add_paragraph(style=style)
        for r in b["runs"]:
            run = paragraph.add_run(r["t"])
            run.bold, run.italic = r["b"] or None, r["i"] or None
    doc.save(str(path))


def _field(paragraph: Any, code: str) -> None:
    for kind, text in (("begin", ""), ("", code), ("end", "")):
        run = paragraph.add_run()
        tag = OxmlElement("w:fldChar" if kind else "w:instrText")
        if kind:
            tag.set(qn("w:fldCharType"), kind)
        else:
            tag.text = text
        run._r.append(tag)


# --- reportlab ---------------------------------------------------------------------------------


def write_pdf(spec: dict[str, Any], path: Path) -> None:
    font = spec["font"]
    bold = {"Times-Roman": "Times-Bold"}.get(font, f"{font}-Bold")
    body = ParagraphStyle("body", fontName=font, fontSize=10, leading=12.5, spaceAfter=7)
    if spec.get("layout") == "two-column":
        body.alignment = TA_JUSTIFY
    heads = {
        1: ParagraphStyle("h1", fontName=bold, fontSize=16, leading=20, spaceAfter=8),
        2: ParagraphStyle("h2", fontName=bold, fontSize=11.5, leading=14, spaceBefore=5, spaceAfter=5),
    }
    story: list[Any] = []
    count = 0
    for b in spec["blocks"]:
        if b["type"] == "table":
            story += [_pdf_table(b, font, bold), Spacer(1, 9)]
            continue
        text = "".join(
            f"<b>{r['t']}</b>" if r["b"] else f"<i>{r['t']}</i>" if r["i"] else r["t"] for r in b["runs"]
        )
        if b["type"] == "heading":
            style = body if b.get("style") == "caps" else heads[b["level"]]
            story.append(Paragraph(b["runs"][0]["t"], style))
        elif b["type"] == "list_item":
            item = ParagraphStyle("li", parent=body, leftIndent=14, bulletIndent=3, spaceAfter=2)
            count = count + 1 if b["ordered"] else 0
            story.append(Paragraph(text, item, bulletText=f"{count}." if b["ordered"] else "\u2022"))
        else:
            story.append(Paragraph(text, body))
    w, height = A4
    frames = [Frame(50, 60, w - 100, height - 130)]
    if spec.get("layout") == "two-column":
        half = (w - 120) / 2
        frames = [Frame(50, 60, half, height - 130), Frame(70 + half, 60, half, height - 130)]

    def decorate(canvas: Any, doc: Any) -> None:
        canvas.setFont(font, 8)
        if spec.get("header"):
            canvas.drawString(50, height - 40, spec["header"])
        canvas.drawCentredString(w / 2, 34, f"Page {doc.page}")

    template = BaseDocTemplate(str(path), pagesize=A4, title=spec["kind"], invariant=1)
    template.addPageTemplates(PageTemplate(frames=frames, onPage=decorate))
    template.build(story)


def _pdf_table(b: Block, font: str, bold: str) -> Table:
    cell = ParagraphStyle("cell", fontName=font, fontSize=9.5, leading=11.5)
    rows = [[Paragraph(c, cell) if len(c) > 34 else c for c in r] for r in b["rows"]]
    table = Table(rows, colWidths=[150] + [130] * (len(rows[0]) - 1), hAlign="LEFT")
    style: list[Any] = [("FONT", (0, 0), (-1, -1), font, 9.5), ("VALIGN", (0, 0), (-1, -1), "TOP")]
    if b.get("style") == "lines":
        style += [
            ("LINEABOVE", (0, 0), (-1, 0), 1, colors.black),
            ("LINEBELOW", (0, 0), (-1, 0), 0.5, colors.black),
            ("LINEBELOW", (0, -1), (-1, -1), 1, colors.black),
            ("FONT", (0, 0), (-1, 0), bold, 9.5),
        ]
    elif b.get("style") == "rows":
        style.append(("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.grey))
    elif b.get("style") != "bare":
        style.append(("GRID", (0, 0), (-1, -1), 0.5, colors.black))
    table.setStyle(TableStyle(style))
    return table


def main() -> None:
    for doc_id, spec in DOCS.items():
        folder = HERE / doc_id
        folder.mkdir(exist_ok=True)
        origin = spec.get("origin", "docx")
        furniture = [spec["header"]] if spec.get("header") else []
        furniture += ["Page 1"] if origin == "reportlab" or spec.get("header") else []
        blocks = [{k: v for k, v in b.items() if k not in ("style", "merge")} for b in spec["blocks"]]
        truth = {
            "id": doc_id,
            "kind": spec["kind"],
            "origin": origin,
            "furniture": furniture,
            "blocks": blocks,
            "fields": spec["fields"],
        }
        (folder / "truth.json").write_text(json.dumps(truth, ensure_ascii=False, indent=1), encoding="utf-8")
        if origin == "docx":
            write_docx(spec, folder / "doc.docx")
        else:
            write_pdf(spec, folder / "doc.pdf")


if __name__ == "__main__":
    main()
