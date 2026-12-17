"""Seeded generator for the second held-out shipdoc set (16 documents, eval/test2).

Run with a python that has python-docx, reportlab, pywin32, pymupdf, pillow, numpy
(e.g. ..\\heldout\\.venv\\Scripts\\python):  generate.py [--only id,id] [--no-word]
Document and truth are built from the same block objects. All names are invented.
"""

import argparse
import datetime
import io
import json
import random
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from gen_lib import *  # noqa

COMPANIES = [
    "Aldermoor Ship Management",
    "Pinnacle-Vale Tankers",
    "Thornbury Maritime Ltd",
    "Casteel Bulk Pte Ltd",
    "Rosendal Shipping AS",
    "Meridian Cove Agencies",
    "Garrowby Navigation",
    "Oyelaran Marine Services",
    "Stanhope Reach Lines",
    "Vantongeren Chartering BV",
    "Halcyon-Brae Offshore",
    "Eskdale Port Services",
    "Lowrance Freight Co.",
    "Bexley Anchor Ltd",
    "Tamsin Quay Surveyors",
    "Orsolya Bunkering Kft",
    "Windermere Crew Services",
    "Kinloch Weather Routing",
]
VESSELS = [
    "Aster Valence",
    "Brigid Harrow",
    "Caldwell Spirit",
    "Dorian Marsh",
    "Elsinore Pride",
    "Fennimore Bay",
    "Galdor Star",
    "Hesper Quay",
    "Ivanhoe Reach",
    "Juniper Crest",
    "Kestrel Lowe",
    "Lorient Trader",
    "Merrin Dawn",
    "Nasrin Venture",
    "Ostara Harbour",
    "Perrin Glory",
]
PORTS = [
    "Ulsan, South Korea",
    "Rotterdam, Netherlands",
    "Singapore",
    "Santos, Brazil",
    "Port Klang, Malaysia",
    "Gladstone, Australia",
    "Hamburg, Germany",
    "Richards Bay, South Africa",
    "Corpus Christi, USA",
    "Ningbo, China",
    "Izmir, Turkey",
    "Vizag, India",
    "Kashima, Japan",
    "Dunkirk, France",
    "Mundra, India",
    "Gijon, Spain",
    "Tallinn, Estonia",
    "Bremerhaven, Germany",
]
MASTERS = [
    "Capt. Oskar Lindholm",
    "Capt. Priya Raghunathan",
    "Capt. Emeka Obi",
    "Capt. Valentina Cruz",
    "Capt. Henrik Dalgaard",
    "Capt. Bashir Qureshi",
    "Capt. Marta Wolska",
    "Capt. Ivo Petrenko",
]
CHIEFS = [
    "C/E Aldo Ferretti",
    "C/E Nikhil Rao",
    "C/E Sven Ekdahl",
    "C/E Tomas Silva",
    "C/E Dariusz Mazur",
    "C/E Kofi Mensah",
]
GRADES = [
    "RMG 380",
    "DMA",
    "DMB",
    "VLSFO 0.50%",
    "ULSFO 0.10%",
    "LSMGO 0.1%S",
    "HSFO 3.5%",
    "Biofuel B30",
    "MGO 0.1%",
    "LSFO 0.5%",
]
CARGOS = [
    "steel pipes",
    "bulk fertiliser",
    "soybean meal",
    "crude palm oil",
    "coal",
    "bagged cement",
    "wood pellets",
    "project cargo (transformers)",
    "scrap metal",
    "iron ore fines",
    "containerised general cargo",
    "bauxite",
]
NAMES = [
    "A. Lindqvist",
    "R. Pereira",
    "M. Chaudhry",
    "J. Kowalczyk",
    "S. Okonkwo",
    "L. Haddad",
    "D. Santos",
    "K. Ivanov",
    "P. Mehta",
    "T. Nakagawa",
    "E. Vargas",
    "B. Fontaine",
]
RANKS = [
    "Master",
    "Chief Officer",
    "Second Officer",
    "Third Officer",
    "Chief Engineer",
    "Second Engineer",
    "Third Engineer",
    "Electro-Technical Officer",
    "Bosun",
    "Able Seaman",
    "Oiler",
    "Cook",
]
NATS = ["Philippines", "India", "Poland", "Ukraine", "Croatia", "Myanmar", "Indonesia", "Romania"]

LABELS = {
    "vessel": ["Ship", "M/V", "Vessel", "Name of ship"],
    "imo": ["IMO Reg. No.", "IMO no", "IMO number", "IMO"],
    "voy": ["Voyage ref.", "Voy", "Voyage No", "Voyage"],
    "date": ["Statement date", "Date", "Dated", "Date of issue"],
}


def lab(c, k):
    return LABELS[k][c.get("lv", 0) % 4]


def hmaker(c):
    cnt = [0, 0]

    def h(l, t):
        if c.get("num") and l >= 2:
            if l == 2:
                cnt[0] += 1
                cnt[1] = 0
                t = f"{cnt[0]}. {t}"
            else:
                cnt[1] += 1
                t = f"{cnt[0]}.{cnt[1]} {t}"
        return H(l, t, c["hh"])

    return h


def common(R, c):
    D = dict(company=c["company"], vessel=c["vessel_print"], imo=imo_from(R))
    D["voy"] = R.choice(
        [
            f"{R.randint(1, 99):02d}-{R.randint(100, 999)}",
            f"T{R.randint(2601, 2688)}",
            f"{R.randint(10, 99)}/{R.choice('NSEW')}{R.randint(1, 9)}",
            f"{R.choice(['KR', 'SG', 'NL'])}{R.randint(26001, 26480)}",
        ]
    )
    D["date"] = datetime.date(2026, R.choice([8, 9, 10, 11, 12]), R.randint(13, 28))
    D["dstr"] = fmt_date(D["date"], c["df"])
    D["p1"], D["p2"] = R.sample(PORTS, 2)
    D["master"] = R.choice(MASTERS)
    D["chief"] = R.choice(CHIEFS)
    return D


def base_fields(D):
    F = dict(vessel_name=D["vessel"], imo_number=D["imo"], report_date=D["date"].isoformat())
    PR = dict(vessel_name=D["vessel"], imo_number=D["imo"], report_date=D["dstr"])
    return F, PR


def add_voy(F, PR, D):
    F["voyage_number"] = D["voy"]
    PR["voyage_number"] = D["voy"]


def add_ports(F, PR, D, load=True, disch=True):
    if load:
        F["port_of_loading"] = PR["port_of_loading"] = D["p1"]
    if disch:
        F["port_of_discharge"] = PR["port_of_discharge"] = D["p2"]


def coords(R, c):
    la = (R.randint(3, 58), R.randint(0, 59) + R.randint(0, 9) / 10, R.choice("NS"))
    lo = (R.randint(2, 178), R.randint(0, 59) + R.randint(0, 9) / 10, R.choice("EW"))
    return coord_str(la[0], la[1], la[2], False, c["cf"]), coord_str(lo[0], lo[1], lo[2], True, c["cf"])


def kv(c, pairs, ls=None, widths=None):
    ls = ls or c["ls"]
    if ls == "colon":
        return [P((f"<b>{l}:</b> {v}" if c.get("bl", True) else f"{l}: {v}"), tight=True) for l, v in pairs]
    if ls == "grid2":
        return [T([[l, S(v)] for l, v in pairs], widths or [1, 2], grid=c["ts"], header=False, boldlabel=[0])]
    rows = []
    for i in range(0, len(pairs), 2):
        a = pairs[i]
        b = pairs[i + 1] if i + 1 < len(pairs) else ("", "")
        rows.append([a[0], S(a[1]), b[0], S(b[1])])
    return [T(rows, widths or [1.1, 1.5, 1.1, 1.5], grid=c["ts"], header=False, boldlabel=[0, 2])]


def fcell(mt, c):
    if c.get("fu") == "kg":
        kg = int(round(mt * 1000))
        return thousands(kg), kg / 1000.0
    s = f"{mt:.{c.get('fd', 1)}f}"
    return s, float(s)


FUNIT = {"MT": "MT", "mt": "mt", "tonnes": "tonnes", "t": "t", "kg": "kg", "metric tons": "metric tons"}


def fuel_items(R, c, F, PR, n):
    out, fr, fp = [], {}, {}
    for g in R.sample(GRADES, n):
        s, v = fcell(round(R.uniform(30, 900), 1), c)
        fr[g], fp[g] = v, s
        out.append((g, s))
    F["fuel_rob"] = fr
    PR["fuel_rob"] = fp
    return out


def fuel_table(R, c, F, PR, n, cons=True):
    items = fuel_items(R, c, F, PR, n)
    u = FUNIT[c.get("fu", "MT")]
    rows = [["Fuel grade"] + (["Burned 24 h"] if cons else []) + [f"On board ({u})"]]
    for g, s in items:
        row = [g]
        if cons:
            row.append(fcell(round(R.uniform(0.8, 36), 1), c)[0])
        row.append(s)
        rows.append(row)
    k = len(rows[0])
    return T(rows, [1.7] + [1] * (k - 1), grid=c["ts"], align=["l"] + ["r"] * (k - 1))


# ---------------------------------------------------------------- pools
def remarks(R, k):
    pool = [
        "Passage conditions were <b>{wx}</b> with the wind {wd} {bf} Beaufort. <i>Speed was not affected</i>, and the engine log shows steady parameters throughout the watch.",
        "A fire and boat drill was carried out at {tm} LT. <b>All crew mustered within {mn} minutes</b>, and the lifeboat engines were started and run for five minutes.",
        "The auxiliary boiler was in use for {bh} hours for fuel heating. <i>Cylinder oil consumption</i> remains in line with the feed-rate recommendation.",
        "Rolling reached {rl} degrees during the night; <b>cargo lashings were inspected</b> at 0600 LT with no slack found.",
        "The purifier for the heavy fuel was cleaned at {tm} LT and returned to service. Sludge generated: {sl} litres.",
        "Navigational warnings for the coming 24 hours were reviewed. <b>A military exercise area</b> lies ten miles to starboard of track and will be avoided by <i>altering one degree to port</i>.",
    ]
    return [
        t.format(
            wx=R.choice(["fine", "cloudy", "showery", "hazy"]),
            wd=R.choice(["NNE", "SSW", "WNW", "ESE"]),
            bf=R.randint(2, 6),
            tm=f"{R.randint(8, 16):02d}{R.choice(['00', '15', '30', '45'])}",
            mn=R.randint(4, 9),
            bh=R.randint(3, 14),
            rl=R.randint(8, 18),
            sl=R.randint(120, 480),
        )
        for t in R.sample(pool, k)
    ]


def hrs(m):
    return f"{m // 60}h {m % 60:02d}m"


# ---------------------------------------------------------------- builders
def b_noon_a(R, c, D):
    F, PR = base_fields(D)
    add_voy(F, PR, D)
    h = hmaker(c)
    B = [
        P(f"<b>{D['company']}</b>", align="r", tight=True),
        P("Technical Department / Fleet Desk", align="r"),
        h(1, c["title"]),
    ]
    B.append(h(2, "Identification"))
    B += kv(
        c,
        [
            (lab(c, "vessel"), D["vessel"]),
            (lab(c, "imo"), D["imo"]),
            (lab(c, "voy"), D["voy"]),
            (lab(c, "date"), D["dstr"]),
        ],
    )
    lat, lon = coords(R, c)
    dist, spd = round(R.uniform(150, 330), 1), round(R.uniform(8.5, 14.5), 1)
    F.update(latitude=lat, longitude=lon, distance_nm=dist, average_speed_kn=spd)
    PR.update(latitude=lat, longitude=lon, distance_nm=num(dist), average_speed_kn=num(spd))
    B.append(h(2, "Position and run"))
    B.append(
        T(
            [
                ["Position at 1200 LT", f"{lat}, {lon}"],
                ["Run over 24 hours", f"{dist} NM"],
                ["Average speed", f"{spd} knots"],
                ["Course made good", f"{R.randint(1, 359):03d} degrees true"],
            ],
            [1.2, 2],
            grid=c["ts"],
            header=False,
            boldlabel=[0],
        )
    )
    B.append(h(2, "Bunkers remaining"))
    u = FUNIT[c["fu"]]
    B.append(P("Remaining on board at noon, by grade:", tight=True))
    for g, s in fuel_items(R, c, F, PR, 3):
        B.append(LI(f"<b>{g}</b>: {s} {u}", False))
    B.append(h(2, "Engine room notes"))
    for t in [
        "Main engine running at <b>MCR 78%</b>, exhaust temperatures balanced.",
        "Generator no. 2 on load; no. 1 on standby after <i>12 hours running</i>.",
        "Fresh water generator producing 22 tons per day.",
        "Inert gas plant not required on this leg.",
    ][: c.get("ni", 4)]:
        B.append(LI(t, True))
    B.append(h(3, "Remarks"))
    for t in remarks(R, c["n"]):
        B.append(P(t, align=c.get("just")))
    return B, F, PR


def b_noon_b(R, c, D):
    F, PR = base_fields(D)
    add_voy(F, PR, D)
    h = hmaker(c)
    B = [h(1, c["title"])]
    B.append(
        T(
            [
                [lab(c, "vessel"), D["vessel"], lab(c, "imo"), D["imo"]],
                [lab(c, "voy"), D["voy"], lab(c, "date"), D["dstr"]],
                ["Master", D["master"], "Chief Eng.", D["chief"]],
            ],
            [0.9, 1.5, 0.9, 1.2],
            grid=c["ts"],
            header=False,
            boldlabel=[0, 2],
        )
    )
    lat, lon = coords(R, c)
    dist, spd = round(R.uniform(150, 330), 1), round(R.uniform(8.5, 14.5), 1)
    F.update(latitude=lat, longitude=lon, distance_nm=dist, average_speed_kn=spd)
    PR.update(latitude=lat, longitude=lon, distance_nm=num(dist), average_speed_kn=num(spd))
    B.append(h(2, "Noon position"))
    B += kv(
        c, [("Lat.", lat), ("Long.", lon), ("Distance", f"{dist} nm"), ("Speed", f"{spd} kn")], ls="colon"
    )
    B.append(h(2, "Fuel"))
    B.append(fuel_table(R, c, F, PR, 3))
    B.append(h(2, "Notes"))
    for t in remarks(R, c["n"]):
        B.append(P(t))
    return B, F, PR


def b_arrival(R, c, D):
    F, PR = base_fields(D)
    add_voy(F, PR, D)
    h = hmaker(c)
    dist, spd = round(R.uniform(600, 3900), 1), round(R.uniform(10, 14.2), 1)
    F.update(distance_nm=dist, average_speed_kn=spd)
    PR.update(distance_nm=num(dist), average_speed_kn=num(spd))
    B = [
        h(1, c["title"]),
        P(
            f"The <b>{D['vessel']}</b> (IMO {D['imo']}) completed her sea passage and arrived at {D['p2'].split(',')[0]} on {D['dstr']}, "
            f"voyage {D['voy']}. <i>All times below are local time.</i>",
            align=c.get("just"),
        ),
    ]
    h2 = h(2, "Passage figures")
    B.append(h2)
    B += kv(
        c,
        [
            ("Distance sailed", f"{dist} nautical miles"),
            ("Average speed", f"{spd} knots"),
            ("Master", D["master"]),
            ("Chief Engineer", D["chief"]),
        ],
        ls="grid4",
    )
    B.append(h(2, "Arrival timetable"))
    rows = [["Event", "Time", "Draught fwd/aft (m)", "Comment"]]
    t = R.randint(1, 5) * 60
    evs = [
        "End of sea passage",
        "Anchored at roads",
        "Anchor aweigh",
        "Pilot boarded",
        "Tugs made fast",
        "Berthed, all fast",
        "Gangway rigged",
        "Port health boarded",
        "Customs clearance",
        "Cargo surveyor on board",
        "Ready for cargo operations",
    ]
    mer = []
    for i, e in enumerate(evs):
        if i == 6:
            rows.append(["Formalities", "", "", ""])
            mer.append((len(rows) - 1, 0, 1, 4))
        t += R.randint(15, 110)
        rows.append(
            [
                e,
                f"{(t // 60) % 24:02d}:{t % 60:02d}",
                f"{num(R.uniform(7, 12), 1)} / {num(R.uniform(7.5, 12.4), 1)}" if i in (2, 5) else "",
                R.choice(
                    [
                        "",
                        "",
                        "Two tugs, bow and stern",
                        "Pilot station ten miles off",
                        "Waited for the berth to clear after the previous ship had sailed from the quay",
                        "Agent attended",
                    ]
                ),
            ]
        )
    B.append(T(rows, [2.2, 0.8, 1.4, 2.8], grid=c["ts"], merges=mer, align=["l", "r", "r", "l"]))
    B.append(h(2, "Fuel on board at arrival"))
    B.append(fuel_table(R, c, F, PR, 3, cons=False))
    B.append(h(2, "Checks completed"))
    for t in [
        "Pre-arrival security declaration sent to the port facility.",
        "<b>Ballast water report</b> handed to the inspector.",
        "Garbage and <i>sludge declaration</i> passed to the agent.",
        "Crew list and stores list delivered to <b>immigration</b>.",
        "Gangway watch posted with the ISPS access log.",
    ]:
        B.append(LI(t, False))
    B.append(h(2, "Remarks"))
    for t in remarks(R, c["n"]):
        B.append(P(t, align=c.get("just")))
    return B, F, PR


def b_bunker(R, c, D):
    F, PR = base_fields(D)
    h = hmaker(c)
    B = [
        h(1, c["title"]),
        P(
            f"Issued by <b>{D['company']}</b> to the master and chief engineer of the receiving ship.",
            tight=True,
        ),
    ]
    B += kv(
        c,
        [
            ("Receiving ship", D["vessel"]),
            ("IMO", D["imo"]),
            ("Place of supply", D["p1"]),
            ("Supply date", D["dstr"]),
            ("Supply vessel", "Bunker Tanker Halden 3"),
            ("Reference", f"BSC/{R.randint(1000, 9999)}"),
        ],
    )
    B.append(h(2, "Grades supplied"))
    rows = [["Grade", "Qty (MT)", "Density 15C (kg/m3)", "Visc. 50C (cSt)", "Sulphur (% m/m)"]]
    for g in R.sample(GRADES, 3):
        rows.append(
            [
                g,
                num(R.uniform(100, 880), 2),
                num(R.uniform(850, 995), 1),
                num(R.uniform(3, 380), 1),
                R.choice(["0.46", "0.09", "0.49", "2.9"]),
            ]
        )
    B.append(T(rows, [1.6, 1, 1.4, 1.2, 1.2], grid=c["ts"], align=["l", "r", "r", "r", "r"]))
    B.append(h(2, "Samples and seals"))
    B.append(
        T(
            [
                ["Sample", "Seal no.", "Retained by"],
                ["A", f"{R.randint(100000, 999999)}", "Receiving ship"],
                ["B", f"{R.randint(100000, 999999)}", "Supplier"],
                ["C", f"{R.randint(100000, 999999)}", "Supply vessel"],
                ["D", f"{R.randint(100000, 999999)}", "Port authority"],
            ],
            [0.6, 1.2, 1.4],
            grid="rows",
        )
    )
    B.append(h(2, "Declaration"))
    B.append(
        P(
            "The supplier confirms that the fuel delivered <b>meets the specification</b> of ISO 8217 and that no chemical wastes or used lubricating oils were added. "
            "<i>Quantity is determined at the supply vessel's meter and verified by tank gauging</i>, and any claim must be filed in writing within <b>14 days</b>.",
            align=c.get("just"),
        )
    )
    B.append(
        T(
            [["For the supplier", "For the receiving ship"], ["", ""], [R.choice(NAMES), D["chief"]]],
            [1, 1],
            grid="none",
            header=True,
            shade=False,
        )
    )
    return B, F, PR


def b_sof(R, c, D):
    F, PR = base_fields(D)
    add_voy(F, PR, D)
    add_ports(F, PR, D, load=False)
    h = hmaker(c)
    B = [h(1, c["title"])]
    B += kv(
        c,
        [
            (lab(c, "vessel"), D["vessel"]),
            (lab(c, "imo"), D["imo"]),
            (lab(c, "voy"), D["voy"]),
            (lab(c, "date"), D["dstr"]),
            ("Port of discharge", D["p2"]),
            ("Cargo", f"{R.choice(CARGOS)}, {thousands(R.randint(9, 55) * 1000)} MT"),
        ],
    )
    B.append(h(2, "Time log"))
    ev = [
        "Vessel anchored at roads",
        "Anchor aweigh",
        "Pilot embarked",
        "Tugs made fast",
        "Berthed, all fast",
        "Port health clearance",
        "Customs clearance",
        "Surveyor attended",
        "Cargo hoses connected",
        "Commenced discharging",
        "Stopped, shore equipment breakdown",
        "Resumed discharging",
        "Stopped, heavy rain",
        "Resumed discharging",
        "Gang change",
        "Completed discharging",
        "Hoses disconnected",
        "Documents received on board",
        "Pilot embarked for sailing",
        "Let go all lines",
        "Pilot disembarked",
    ]
    rows = [["No.", "Description", "From", "To", "Duration"]]
    t = R.randint(1, 5) * 60
    mer = []
    n = 0
    for i, e in enumerate(ev[: c["nev"]]):
        if i in (0, 9, 18):
            rows.append(["", {0: "ARRIVAL", 9: "DISCHARGE", 18: "DEPARTURE"}[i], "", "", ""])
            mer.append((len(rows) - 1, 1, 1, 4))
        d = R.randint(10, 150)
        a, b = t, t + d
        n += 1
        rows.append(
            [str(n), e, f"{(a // 60) % 24:02d}{a % 60:02d}", f"{(b // 60) % 24:02d}{b % 60:02d}", hrs(d)]
        )
        t = b + R.randint(0, 20)
    B.append(T(rows, [0.45, 3, 0.8, 0.8, 1], grid=c["ts"], merges=mer, align=["r", "l", "r", "r", "r"]))
    B.append(h(2, "Observations"))
    B.append(h(3, "Weather"))
    B.append(
        P(
            "Light rain on arrival, clearing by midday. <b>Wind NE 12 knots</b>; the rain stoppage above is the <i>only weather delay</i> claimed.",
            align=c.get("just"),
        )
    )
    B.append(h(3, "Shore equipment"))
    B.append(
        P(
            "The terminal reported a <b>grab hydraulic fault</b> that was repaired in under an hour; the vessel's own gear was not requested.",
            align=c.get("just"),
        )
    )
    for t in [
        "Times are those logged in the deck log and agreed with the terminal.",
        "Signed without prejudice to the rights of either party.",
    ]:
        B.append(LI(t, False))
    return B, F, PR


def b_protest1(R, c, D):
    F, PR = base_fields(D)
    add_voy(F, PR, D)
    add_ports(F, PR, D, load=False)
    h = hmaker(c)
    B = [
        P(f"<b>M/V {D['vessel']}</b>", align="r", tight=True),
        P("At anchor, c/o the ship's agent", align="r"),
        P(f"<b>To:</b> {R.choice(COMPANIES)}, Charterers", tight=True),
        P(f"<b>Copy:</b> {D['company']}, Owners", tight=True),
        P(f"<b>Date:</b> {D['dstr']}", tight=True),
        P(f"<b>IMO:</b> {D['imo']}", tight=True),
        P(f"<b>Voyage:</b> {D['voy']}", tight=True),
        P(f"<b>Port of discharge:</b> {D['p2']}", tight=True),
        h(1, c["title"]),
    ]
    B.append(
        P(
            f"I, <b>{D['master']}</b>, Master of the above vessel, hereby give notice that the vessel has been delayed and that I <b>protest against</b> the conditions described below. "
            "This letter is written in good faith and <i>without prejudice</i> to the rights of the owners.",
            align=c.get("just"),
        )
    )
    B.append(h(2, "Facts"))
    for t in [
        "On arrival the berth was <b>occupied</b>; the vessel waited at the anchorage for a period that, in my opinion, exceeded the time reasonably expected.",
        "The terminal advised that the <i>shore unloading equipment was out of service</i> and that discharge could not begin until repairs were complete.",
        "No written confirmation of the repair schedule was given to the vessel, despite <b>three requests</b> made through the agent.",
        "The holds were opened and made ready; the crew remained on standby, <b>incurring overtime</b> that is recorded in the deck log.",
        "Weather conditions during the waiting period were moderate and <i>did not cause</i> any of the delay.",
    ][: c["nf"]]:
        B.append(LI(t, True, align=c.get("just")))
    B.append(h(2, "Reservation of rights"))
    B.append(
        P(
            "The Master therefore <b>reserves all rights</b> on behalf of the owners to claim demurrage, additional costs and expenses and any other loss arising from the delay, "
            "and requests that <i>this letter be acknowledged and countersigned</i>.",
            align=c.get("just"),
        )
    )
    B.append(
        P(
            "Copies of the deck log extract, the agent's correspondence and the time sheet will be made available on request.",
            align=c.get("just"),
        )
    )
    B.append(
        T(
            [["Master", "Received by (Charterers / terminal)"], ["", ""], [D["master"], ""]],
            [1, 1.2],
            grid=c["ts"],
            header=True,
            shade=False,
        )
    )
    return B, F, PR


def b_protest2(R, c, D):
    F, PR = base_fields(D)
    add_voy(F, PR, D)
    h = hmaker(c)
    B = [h(1, c["title"])]
    B += kv(
        c,
        [
            (lab(c, "vessel"), D["vessel"]),
            (lab(c, "imo"), D["imo"]),
            (lab(c, "voy"), D["voy"]),
            (lab(c, "date"), D["dstr"]),
            ("Addressed to", R.choice(COMPANIES)),
            ("Subject", "Heavy weather damage notice"),
        ],
    )
    B.append(h(2, "Statement"))
    B.append(
        P(
            f"On passage from {D['p1']}, the vessel encountered <b>heavy weather</b> and I wish to record the following. "
            "<i>The conditions were beyond those normally expected</i> for this season and route.",
            align=c.get("just"),
        )
    )
    B.append(h(2, "Weather log extract"))
    rows = [["Time (LT)", "Wind", "Sea (m)", "Action taken"]]
    t = R.randint(0, 3) * 60
    for i in range(c["nrow"]):
        t += 120
        rows.append(
            [
                f"{(t // 60) % 24:02d}00",
                f"{R.choice(['NW', 'W', 'SW'])} {R.randint(7, 11)} Bf",
                num(R.uniform(3, 7.5), 1),
                R.choice(
                    [
                        "Speed reduced",
                        "Course altered 20 degrees to ease motion",
                        "All hands called; lashings inspected",
                        "Ballast pumped to improve trim",
                        "Maintained course",
                    ]
                ),
            ]
        )
    B.append(T(rows, [0.9, 1, 0.8, 3], grid=c["ts"], align=["r", "l", "r", "l"]))
    B.append(h(2, "Damage and reservations"))
    for t in [
        "Two <b>hatch cover seals</b> were displaced and have been refitted.",
        "A ventilator cowl on the <i>forecastle</i> was lost overboard.",
        "The cargo lashings on deck were tightened twice.",
    ]:
        B.append(LI(t, False))
    B.append(
        P(
            "The owners and underwriters are advised that this protest is lodged <b>so that a record exists</b> and is signed by the Master and the officer of the watch.",
            align=c.get("just"),
        )
    )
    B.append(
        T(
            [["Master", "Officer of the watch"], ["", ""], [D["master"], R.choice(NAMES)]],
            [1, 1],
            grid="rows",
            header=True,
            shade=False,
        )
    )
    return B, F, PR


def fcast_rows(R, n):
    rows = [["Forecast hour", "Wind", "Significant wave (m)", "Swell", "Routing comment"]]
    for i in range(n):
        rows.append(
            [
                f"T+{(i + 1) * 12} h",
                f"{R.choice(['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'])} {R.randint(8, 34)} kn",
                num(R.uniform(0.6, 5.2), 1),
                f"{R.choice(['N', 'NE', 'E', 'SW', 'W'])} {num(R.uniform(0.8, 4.5), 1)} m / {R.randint(7, 14)} s",
                R.choice(
                    [
                        "No action",
                        "Reduce speed to avoid slamming in the head sea",
                        "Favourable current expected near the shelf edge, keep the rhumb line",
                        "Track passes south of the low pressure centre with a margin of 120 nm",
                        "",
                    ]
                ),
            ]
        )
    return rows


def b_weather(R, c, D):
    F, PR = base_fields(D)
    add_voy(F, PR, D)
    add_ports(F, PR, D)
    h = hmaker(c)
    lat, lon = coords(R, c)
    F.update(latitude=lat, longitude=lon)
    PR.update(latitude=lat, longitude=lon)
    B = [h(1, c["title"])]
    B += kv(
        c,
        [
            (lab(c, "vessel"), D["vessel"]),
            (lab(c, "imo"), D["imo"]),
            (lab(c, "voy"), D["voy"]),
            (lab(c, "date"), D["dstr"]),
            ("Port of loading", D["p1"]),
            ("Port of discharge", D["p2"]),
            ("Current position", f"{lat} {lon}"),
        ],
    )
    B.append(h(2, "Synoptic situation"))
    B.append(
        P(
            "A <b>deepening low</b> is forecast to move east over the next 48 hours, with the strongest winds on its southern flank. "
            "<i>Confidence in track is moderate</i>, and the routing office will update this summary every 12 hours.",
            align=c.get("just"),
        )
    )
    B.append(h(2, "Forecast along track"))
    B.append(
        T(fcast_rows(R, c["nrow"]), [0.9, 0.9, 1, 1.4, 2.8], grid=c["ts"], align=["l", "l", "r", "l", "l"])
    )
    B.append(h(2, "Recommendation"))
    B.append(h(3, "Track"))
    B.append(
        P(
            "Proceed on the <b>southern alternative route</b> for the next 600 nm, rejoining the great-circle track afterwards.",
            align=c.get("just"),
        )
    )
    B.append(h(3, "Speed"))
    B.append(
        P(
            "Hold engine load; <i>voluntary reduction</i> is advised only if slamming is observed by the officer of the watch.",
            align=c.get("just"),
        )
    )
    for t in [
        "Report noon position and observed wave height by e-mail.",
        "Do not <b>deviate</b> without contacting the routing desk.",
        "Secure all deck cargo before the wind exceeds 30 kn.",
    ]:
        B.append(LI(t, False))
    for t in remarks(R, c.get("n", 1)):
        B.append(P(t, align=c.get("just")))
    return B, F, PR


def b_draught(R, c, D):
    F, PR = base_fields(D)
    add_ports(F, PR, D, load=True, disch=False)
    h = hmaker(c)
    B = [h(1, c["title"])]
    B += kv(
        c,
        [
            (lab(c, "vessel"), D["vessel"]),
            (lab(c, "imo"), D["imo"]),
            ("Port of loading", D["p1"]),
            (lab(c, "date"), D["dstr"]),
            ("Surveyor", R.choice(NAMES)),
            ("Cargo", R.choice(CARGOS)),
        ],
    )
    B.append(h(2, "Draught readings"))
    rows = [["Position", "Port side (m)", "Starboard (m)", "Mean (m)"]]
    for pos in ["Forward", "Midship", "Aft"]:
        a, b = R.uniform(8, 13), R.uniform(8, 13)
        rows.append([pos, num(a, 2), num(b, 2), num((a + b) / 2, 2)])
    B.append(T(rows, [1.2, 1, 1, 1], grid=c["ts"], align=["l", "r", "r", "r"]))
    B.append(h(2, "Calculation"))
    rows = [["Item", "Initial survey", "Final survey"]]
    for it, lo, hi, nd in [
        ("Mean draught", 8, 13, 3),
        ("Displacement (MT)", 30000, 75000, 1),
        ("Density of water (t/m3)", 1.0, 1.025, 4),
        ("Ballast water (MT)", 0, 4000, 1),
        ("Fuel and fresh water (MT)", 400, 1600, 1),
        ("Constant (MT)", 150, 420, 1),
    ]:
        rows.append([it, num(R.uniform(lo, hi), nd), num(R.uniform(lo, hi), nd)])
    B.append(T(rows, [1.6, 1, 1], grid=c["ts"], align=["l", "r", "r"]))
    B.append(
        P(
            f"The cargo quantity determined by the survey is <b>{thousands(R.randint(12, 60) * 1000 + R.randint(0, 9) * 100)} MT</b>, with an accuracy of <i>plus or minus 0.5 percent</i>.",
            align=c.get("just"),
        )
    )
    B.append(h(2, "Tank soundings"))
    rows = [["Tank", "Sounding (cm)", "Volume (m3)", "Weight (MT)"]]
    for i in range(c["ntank"]):
        rows.append(
            [
                f"{R.choice(['Fore peak', 'Aft peak', 'WBT'])} {R.choice(['No.1', 'No.2', 'No.3', 'No.4'])} {R.choice(['P', 'S'])}",
                num(R.uniform(10, 900), 0),
                num(R.uniform(50, 2200), 1),
                num(R.uniform(50, 2200), 1),
            ]
        )
    B.append(T(rows, [1.6, 1, 1, 1], grid=c["ts"], align=["l", "r", "r", "r"]))
    B.append(h(2, "Remarks"))
    for t in [
        "Readings were taken from the survey launch in <b>calm water</b>.",
        "The ship was <i>upright within 0.5 degrees</i> at both surveys.",
        "Hydrostatic tables supplied by the ship were used.",
    ]:
        B.append(LI(t, False))
    return B, F, PR


def b_laytime(R, c, D):
    F, PR = base_fields(D)
    add_voy(F, PR, D)
    add_ports(F, PR, D)
    h = hmaker(c)
    B = [h(1, c["title"])]
    B += kv(
        c,
        [
            (lab(c, "vessel"), D["vessel"]),
            (lab(c, "imo"), D["imo"]),
            (lab(c, "voy"), D["voy"]),
            (lab(c, "date"), D["dstr"]),
            ("Port of loading", D["p1"]),
            ("Port of discharge", D["p2"]),
        ],
    )
    B.append(h(2, "Terms applied"))
    B.append(
        P(
            f"Laytime is calculated on the <b>SHINC</b> basis with <i>time to count from six hours after notice of readiness</i>; demurrage is USD {thousands(R.randint(9, 30) * 1000)} per day pro rata.",
            align=c.get("just"),
        )
    )
    B.append(h(2, "Time sheet"))
    rows = [["Event", "From", "To", "Elapsed", "Counts", "Laytime used"]]
    ev = [
        "Notice of readiness tendered",
        "Notice time (six hours)",
        "Berthing",
        "Commenced loading",
        "Rain stoppage",
        "Resumed loading",
        "Shifting between hatches",
        "Break for meals",
        "Gang change",
        "Surveyor waiting",
        "Completed loading",
        "Documents awaited",
        "Hoses disconnected",
    ]
    t = R.randint(1, 20) * 60
    tot = 0
    mer = []
    for i in range(c["nrow"]):
        d = R.randint(20, 900)
        cnt = R.choice(["100%", "100%", "50%", "0%"])
        used = d * int(cnt[:-1]) // 100
        tot += used
        rows.append(
            [
                ev[i if i < 2 else 2 + (i - 2) % (len(ev) - 2)],
                f"{(t // 60) % 24:02d}:{t % 60:02d}",
                f"{((t + d) // 60) % 24:02d}:{(t + d) % 60:02d}",
                hrs(d),
                cnt,
                hrs(used),
            ]
        )
        t += d
    rows.append(["TOTAL LAYTIME USED", "", "", "", "", hrs(tot)])
    mer.append((len(rows) - 1, 0, 1, 5))
    B.append(
        T(rows, [2.4, 0.7, 0.7, 0.9, 0.7, 1], grid=c["ts"], merges=mer, align=["l", "r", "r", "r", "r", "r"])
    )
    B.append(h(2, "Result"))
    B.append(
        P(
            "Laytime allowed was <b>96 hours</b>; the time used exceeds it and demurrage is therefore due. <i>The figures are subject to the owners' final laytime statement</i>.",
            align=c.get("just"),
        )
    )
    return B, F, PR


def b_crew(R, c, D):
    F, PR = base_fields(D)
    h = hmaker(c)
    B = [h(1, c["title"])]
    B += kv(
        c,
        [
            ("Vessel", D["vessel"]),
            ("IMO number", D["imo"]),
            ("Date of notice", D["dstr"]),
            ("Port of crew change", D["p1"]),
            ("Agent", R.choice(COMPANIES)),
        ],
        ls="colon",
    )
    rk = R.sample(RANKS, 6)
    B.append(h(2, "Signing on"))
    rows = [["Rank", "Name", "Nationality", "Certificate ref."]]
    for i in range(3):
        rows.append([rk[i], R.choice(NAMES), R.choice(NATS), f"CoC-{R.randint(10000, 99999)}"])
    B.append(T(rows, [1.4, 1.2, 1.1, 1.2], grid=c["ts"]))
    B.append(h(2, "Signing off"))
    rows = [["Rank", "Name", "Nationality", "Remarks"]]
    for i in range(3, 6):
        rows.append(
            [
                rk[i],
                R.choice(NAMES),
                R.choice(NATS),
                R.choice(
                    [
                        "Contract completed",
                        "Medical leave",
                        "Early relief, family reasons, repatriation by the first available flight",
                    ]
                ),
            ]
        )
    B.append(T(rows, [1.4, 1.2, 1.1, 1.6], grid=c["ts"]))
    B.append(h(2, "Instructions"))
    for t in [
        "Pre-embarkation <b>medical certificates</b> must be sighted by the master before the crew sign on.",
        "Off-signers hand over to their reliefs for <i>at least 24 hours</i>.",
        "The agent arranges <b>transport and hotel</b> if the flight cannot connect the same day.",
        "Crew lists are to be amended and sent to the port authority by the agent.",
    ]:
        B.append(LI(t, True))
    B.append(
        P(
            "Questions should be sent to the manning desk. <b>No crew member may leave the vessel without a signed relief note.</b>"
        )
    )
    return B, F, PR


def b_voyage(R, c, D):
    F, PR = base_fields(D)
    add_voy(F, PR, D)
    add_ports(F, PR, D)
    h = hmaker(c)
    B = [h(1, c["title"])]
    B += kv(
        c,
        [
            (lab(c, "vessel"), D["vessel"]),
            (lab(c, "imo"), D["imo"]),
            (lab(c, "voy"), D["voy"]),
            (lab(c, "date"), D["dstr"]),
        ],
    )
    B.append(h(2, "Itinerary"))
    B.append(
        T(
            [
                ["Port", "Function", "Window"],
                [D["p1"], "Loading", "Day 1 to Day 3"],
                [D["p2"], "Discharge", "Day 17 to Day 19"],
            ],
            [1.8, 1, 1.4],
            grid=c["ts"],
        )
    )
    B.append(P(f"Port of loading: <b>{D['p1']}</b>; port of discharge: <b>{D['p2']}</b>.", tight=True))
    B.append(h(2, "Cargo and stowage"))
    B.append(h(3, "Cargo"))
    B.append(
        P(
            f"The cargo is <b>{R.choice(CARGOS)}</b>, approximately {thousands(R.randint(15, 60) * 1000)} MT, to be loaded in all holds <i>as instructed by the terminal and the chief officer</i>.",
            align=c.get("just"),
        )
    )
    B.append(h(3, "Draught and trim"))
    B.append(
        P(
            "Maximum sailing draught is <b>12.40 m</b> in salt water; the ship must be <i>trimmed by the stern</i> by not more than 0.6 m.",
            align=c.get("just"),
        )
    )
    B.append(h(2, "Navigation"))
    for t in [
        "Follow the routing office recommendations; keep clear of the <b>traffic separation scheme</b> except where it must be crossed.",
        "Report <i>noon position</i> daily by e-mail.",
        "Maintain an economical speed unless the owners instruct otherwise.",
        "Avoid anchoring in the declared pipeline areas.",
    ]:
        B.append(LI(t, False))
    B.append(h(2, "Bunkers"))
    B.append(
        P(
            "Bunkers are to be ordered <b>in good time</b> and notified to the technical department at least five days before the supply.",
            align=c.get("just"),
        )
    )
    B.append(h(2, "Documents"))
    for t in clauses(R, c["nc"]):
        B.append(LI(t, True, align=c.get("just")))
    B.append(
        P(
            "<b>Master's acknowledgement:</b> please confirm receipt of these instructions.",
            align=c.get("just"),
        )
    )
    return B, F, PR


def clauses(R, k):
    pool = [
        "The <b>bill of lading</b> must be signed only after the cargo is on board and the mate's receipt is in hand.",
        "Letters of protest are to be issued for any <i>damaged or wet cargo</i> noted at loading.",
        "A copy of the <b>stowage plan</b> must be sent to the discharge port agent before arrival.",
        "Hold cleanliness certificates must be obtained <i>prior to loading</i> at the load port.",
        "Draught survey results are to be reported to the office <b>within two hours</b> of completion.",
        "The vessel's <b>security level</b> and any port restrictions must be confirmed with the agent on arrival.",
        "Time sheets and the statement of facts must be signed by the master, the agent and the terminal representative.",
        "Any cargo claim notice received is to be passed to the owners without comment.",
    ]
    return R.sample(pool, k)


def b_stowage(R, c, D):
    F, PR = base_fields(D)
    add_voy(F, PR, D)
    add_ports(F, PR, D)
    h = hmaker(c)
    B = [h(1, c["title"])]
    B += kv(
        c,
        [
            (lab(c, "vessel"), D["vessel"]),
            (lab(c, "imo"), D["imo"]),
            (lab(c, "voy"), D["voy"]),
            (lab(c, "date"), D["dstr"]),
            ("Port of loading", D["p1"]),
            ("Port of discharge", D["p2"]),
        ],
    )
    B.append(h(2, "Distribution by hold"))
    rows = [["Hold", "Parcel", "Cargo", "Weight (MT)"]]
    mer = []
    for hd in range(1, c["holds"] + 1):
        start = len(rows)
        k = R.choice([2, 3])
        for j in range(k):
            rows.append(
                [
                    f"Hold {hd}" if j == 0 else "",
                    f"{chr(64 + j + 1)}",
                    R.choice(CARGOS),
                    thousands(R.randint(8, 90) * 100),
                ]
            )
        mer.append((start, 0, k, 1))
    B.append(T(rows, [0.8, 0.6, 2.2, 1], grid=c["ts"], merges=mer, align=["l", "l", "l", "r"]))
    B.append(h(2, "Special stowage notes"))
    for t in [
        "Hold 1 cargo is trimmed level and <b>separated by tarpaulins</b> from the adjacent parcel.",
        "Dunnage placed under <i>all heavy lifts</i> to spread the load.",
        "Cargo gear is stowed and the <b>hatch coamings checked</b> before sailing.",
    ]:
        B.append(LI(t, False))
    B.append(
        P(
            "The chief officer confirms that the stability condition after loading was <b>approved by the class software</b>, and the printed result is held in the cargo office.",
            align=c.get("just"),
        )
    )
    return B, F, PR


def S_(**k):
    return k


DOCS = [
    S_(
        id="noon-01",
        kind="noon report",
        origin="docx",
        b=b_noon_a,
        seed=1101,
        font="Corbel",
        size=10.5,
        page="A4",
        m=(22, 22, 24, 20),
        hdr=None,
        ftr=("Aldermoor Ship Management - internal", "right"),
        pn="Page {p} of {n}",
        hcolor="5B2A86",
        after=6,
        cfg=dict(
            title="Position & Consumption Statement",
            ls="grid2",
            ts="zebra",
            hh="style",
            num=True,
            df="weekday",
            cf="dm2",
            fu="mt",
            n=3,
            ni=4,
            company="Aldermoor Ship Management",
            vessel_print="Aster Valence",
            lv=0,
        ),
    ),
    S_(
        id="noon-02",
        kind="noon report",
        origin="reportlab",
        b=b_noon_b,
        seed=1102,
        font="Calibri",
        size=10,
        page="Letter",
        m=(16, 16, 18, 16),
        scan=True,
        hdr=("Pinnacle-Vale Tankers", "Daily Report No. 2"),
        ftr=("", "center"),
        pn="{p} of {n}",
        cfg=dict(
            title="DAILY NOON REPORT",
            ls="colon",
            ts="box",
            hh="caps",
            df="compact",
            cf="dech",
            fu="tonnes",
            n=2,
            company="Pinnacle-Vale Tankers",
            vessel_print="BRIGID HARROW",
            lv=1,
            bl=True,
        ),
    ),
    S_(
        id="arrival-01",
        kind="arrival report",
        origin="docx",
        b=b_arrival,
        seed=1103,
        font="Palatino Linotype",
        size=10.5,
        page="A4",
        m=(24, 24, 24, 22),
        hdr=("Thornbury Maritime Ltd", ""),
        ftr=("", "center"),
        pn="- {p} -",
        hcolor="1B4D3E",
        cfg=dict(
            title="Port Arrival Advice",
            ls="grid4",
            ts="box",
            hh="style",
            num=False,
            df="slashmon",
            cf="dm",
            fu="metric tons",
            n=4,
            company="Thornbury Maritime Ltd",
            vessel_print="Caldwell Spirit",
            lv=2,
            just="j",
        ),
    ),
    S_(
        id="bunker-01",
        kind="bunker delivery note",
        origin="reportlab",
        b=b_bunker,
        seed=1104,
        font="Georgia",
        size=9.5,
        page="A4",
        m=(20, 20, 20, 18),
        scan=True,
        hdr=None,
        ftr=("Orsolya Bunkering Kft", "right"),
        pn="Page {p}",
        hcolor="222222",
        cfg=dict(
            title="Bunker Supply Confirmation",
            ls="colon",
            ts="zebra",
            hh="bold",
            df="ymddot",
            company="Orsolya Bunkering Kft",
            vessel_print="Dorian Marsh",
            lv=3,
            just="j",
        ),
    ),
    S_(
        id="sof-01",
        kind="statement of facts",
        origin="docx",
        b=b_sof,
        seed=1105,
        font="Candara",
        size=10,
        page="Letter",
        m=(20, 20, 20, 20),
        hdr=("Meridian Cove Agencies", "Port log"),
        ftr=("", "center"),
        pn="Page {p} of {n}",
        hcolor="7A3B00",
        cfg=dict(
            title="Port Time Log & Statement of Facts",
            ls="grid4",
            ts="header",
            hh="style",
            num=True,
            df="ord",
            cf="dm",
            nev=21,
            company="Meridian Cove Agencies",
            vessel_print="Elsinore Pride",
            lv=1,
            just="j",
        ),
    ),
    S_(
        id="protest-01",
        kind="master's protest letter",
        origin="docx",
        b=b_protest1,
        seed=1106,
        font="Times New Roman",
        size=11.5,
        page="A4",
        m=(26, 26, 24, 22),
        hdr=None,
        ftr=("", "center"),
        pn="Page {p} of {n}",
        cfg=dict(
            title="NOTE OF PROTEST",
            ts="none",
            hh="caps",
            df="full",
            cf="dm",
            nf=5,
            company="Garrowby Navigation",
            vessel_print="Fennimore Bay",
            lv=0,
            just="j",
        ),
    ),
    S_(
        id="protest-02",
        kind="master's protest letter",
        origin="reportlab",
        b=b_protest2,
        seed=1107,
        font="Verdana",
        size=9,
        page="A4",
        m=(18, 18, 20, 16),
        scan=True,
        hdr=("Stanhope Reach Lines", "Master to Owners"),
        ftr=("", "center"),
        pn="Page {p} of {n}",
        cfg=dict(
            title="Master's Protest - Heavy Weather",
            ls="grid2",
            ts="rows",
            hh="bold",
            df="dmy",
            cf="dm",
            nrow=9,
            company="Stanhope Reach Lines",
            vessel_print="Galdor Star",
            lv=2,
            just="j",
        ),
    ),
    S_(
        id="weather-01",
        kind="weather routing summary",
        origin="reportlab",
        b=b_weather,
        seed=1108,
        font="Segoe UI",
        size=9.5,
        page="A4",
        m=(18, 18, 22, 18),
        hdr=("Kinloch Weather Routing", "Routing bulletin"),
        ftr=("", "right"),
        pn="Page {p} of {n}",
        hcolor="0B5A8C",
        cfg=dict(
            title="Weather Routing Summary",
            ls="grid2",
            ts="header",
            hh="style",
            num=False,
            df="long",
            cf="dsp",
            nrow=32,
            n=1,
            company="Kinloch Weather Routing",
            vessel_print="Hesper Quay",
            lv=3,
        ),
    ),
    S_(
        id="weather-02",
        kind="weather routing summary",
        origin="docx",
        b=b_weather,
        seed=1109,
        font="Calibri",
        size=10,
        page="A4",
        m=(18, 18, 20, 18),
        hdr=None,
        ftr=("Routing service - confidential", "right"),
        pn="{p}/{n}",
        hcolor="333333",
        cfg=dict(
            title="WEATHER ROUTING SUMMARY",
            ls="colon",
            ts="none",
            hh="caps",
            num=False,
            df="iso",
            cf="dm",
            nrow=6,
            n=2,
            company="Halcyon-Brae Offshore",
            vessel_print="Ivanhoe Reach",
            lv=0,
            bl=False,
        ),
    ),
    S_(
        id="draught-01",
        kind="draught survey report",
        origin="docx",
        b=b_draught,
        seed=1110,
        font="Cambria",
        size=10.5,
        page="A4",
        m=(22, 22, 22, 20),
        scan=True,
        hdr=("Tamsin Quay Surveyors", "Survey No. 4471"),
        ftr=("", "center"),
        pn="Page {p} of {n}",
        cfg=dict(
            title="DRAUGHT SURVEY REPORT",
            ls="grid2",
            ts="full",
            hh="bold",
            num=False,
            df="dmy",
            cf="dm",
            ntank=18,
            company="Tamsin Quay Surveyors",
            vessel_print="Juniper Crest",
            lv=2,
            just="j",
        ),
    ),
    S_(
        id="draught-02",
        kind="draught survey report",
        origin="reportlab",
        b=b_draught,
        seed=1111,
        font="Trebuchet MS",
        size=9.5,
        page="Letter",
        m=(18, 18, 20, 18),
        hdr=None,
        ftr=("", "center"),
        pn="Page {p} of {n}",
        hcolor="6B1E1E",
        cfg=dict(
            title="Initial and Final Draught Survey",
            ls="grid4",
            ts="zebra",
            hh="style",
            num=True,
            df="us",
            cf="dm",
            ntank=34,
            company="Eskdale Port Services",
            vessel_print="Kestrel Lowe",
            lv=0,
        ),
    ),
    S_(
        id="laytime-01",
        kind="laytime calculation",
        origin="docx",
        b=b_laytime,
        seed=1112,
        font="Arial",
        size=9.5,
        page="A4",
        m=(18, 18, 20, 18),
        hdr=("Vantongeren Chartering BV", "Laytime statement"),
        ftr=("", "right"),
        pn="Page {p} of {n}",
        cfg=dict(
            title="LAYTIME CALCULATION",
            ls="grid4",
            ts="box",
            hh="caps",
            df="long",
            cf="dm",
            nrow=62,
            company="Vantongeren Chartering BV",
            vessel_print="Lorient Trader",
            lv=1,
            just="j",
        ),
    ),
    S_(
        id="laytime-02",
        kind="laytime calculation",
        origin="reportlab",
        b=b_laytime,
        seed=1113,
        font="Constantia",
        size=10,
        page="A4",
        m=(20, 20, 20, 18),
        scan=True,
        hdr=None,
        ftr=("Lowrance Freight Co.", "right"),
        pn="Page {p}/{n}",
        cfg=dict(
            title="Laytime and Demurrage Statement",
            ls="colon",
            ts="rows",
            hh="bold",
            df="full",
            cf="dm",
            nrow=28,
            company="Lowrance Freight Co.",
            vessel_print="Merrin Dawn",
            lv=3,
        ),
    ),
    S_(
        id="crew-01",
        kind="crew change notice",
        origin="reportlab",
        b=b_crew,
        seed=1114,
        font="Arial",
        size=9.5,
        page="A4",
        m=(20, 20, 22, 18),
        scan=True,
        hdr=("Windermere Crew Services", "Manning"),
        ftr=("", "center"),
        pn="Page {p} of {n}",
        cfg=dict(
            title="Crew Change Notice",
            ls="colon",
            ts="full",
            hh="style",
            df="dotted",
            company="Windermere Crew Services",
            vessel_print="Nasrin Venture",
            lv=0,
        ),
    ),
    S_(
        id="voyage-01",
        kind="voyage instructions",
        origin="docx",
        b=b_voyage,
        seed=1115,
        font="Segoe UI",
        size=10,
        page="A4",
        m=(20, 20, 20, 20),
        hdr=("Casteel Bulk Pte Ltd", "Operations"),
        ftr=("", "center"),
        pn="Page {p} of {n}",
        hcolor="1F3864",
        cfg=dict(
            title="Voyage Instructions",
            ls="grid2",
            ts="rows",
            hh="style",
            num=True,
            df="weekday",
            cf="dm",
            nc=8,
            company="Casteel Bulk Pte Ltd",
            vessel_print="Ostara Harbour",
            lv=2,
            just="j",
        ),
    ),
    S_(
        id="stowage-01",
        kind="cargo stowage summary",
        origin="docx",
        b=b_stowage,
        seed=1116,
        font="Georgia",
        size=10,
        page="Letter",
        m=(20, 20, 20, 20),
        hdr=None,
        ftr=("Bexley Anchor Ltd", "right"),
        pn="Page {p}",
        hcolor="444444",
        cfg=dict(
            title="Cargo Stowage Summary",
            ls="colon",
            ts="full",
            hh="bold",
            df="compact",
            cf="dm",
            holds=14,
            company="Bexley Anchor Ltd",
            vessel_print="Perrin Glory",
            lv=1,
        ),
    ),
]
assert len(DOCS) == 16


def build_content(spec):
    R = random.Random(spec["seed"])
    c = dict(spec["cfg"])
    D = common(R, c)
    blocks, F, PR = spec["b"](R, c, D)
    return blocks, F, PR, D


def furniture(spec, n):
    f = []
    if spec.get("hdr"):
        f += [x for x in spec["hdr"] if x]
    if spec.get("ftr"):
        if spec["ftr"][0]:
            f.append(spec["ftr"][0])
        f += [spec["pn"].replace("{p}", str(p)).replace("{n}", str(n)) for p in range(1, n + 1)]
    return f


def write_truth(spec, blocks, F, n, outdir):
    truth = {
        "id": spec["id"],
        "kind": spec["kind"],
        "origin": spec["origin"],
        "furniture": furniture(spec, n),
        "blocks": truth_blocks(blocks),
        "fields": F,
    }
    (outdir / "truth.json").write_text(json.dumps(truth, ensure_ascii=False, indent=1), encoding="utf-8")


def make_scan(pdf, out, seed):
    import fitz
    import numpy as np
    from PIL import Image, ImageFilter

    R = random.Random(seed)
    src = fitz.open(str(pdf))
    dst = fitz.open()
    for page in src:
        pix = page.get_pixmap(dpi=200, colorspace=fitz.csGRAY)
        im = Image.frombytes("L", (pix.width, pix.height), pix.samples)
        im = im.rotate(R.uniform(-0.7, 0.7), resample=Image.BICUBIC, fillcolor=255)
        im = im.filter(ImageFilter.GaussianBlur(R.uniform(0.5, 0.9)))
        a = np.asarray(im).astype(np.float32)
        a = a + np.random.default_rng(R.randint(0, 10**6)).normal(0, R.uniform(4, 8), a.shape)
        a = a * R.uniform(0.94, 1.0) + R.uniform(0, 6)
        im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "L")
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=R.randint(45, 65))
        np_ = dst.new_page(width=page.rect.width, height=page.rect.height)
        np_.insert_image(np_.rect, stream=buf.getvalue())
    dst.save(str(out), deflate=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--no-word", action="store_true")
    a = ap.parse_args()
    only = set(x for x in a.only.split(",") if x)
    specs = [s for s in DOCS if not only or s["id"] in only]
    t0 = time.time()
    built = {}
    (HERE / "_work").mkdir(exist_ok=True)
    for s in specs:
        outdir = HERE / s["id"]
        outdir.mkdir(exist_ok=True)
        blocks, F, PR, D = build_content(s)
        assert imo_ok(D["imo"])
        built[s["id"]] = (blocks, F, PR)
        (HERE / "_work" / f"{s['id']}.fprint.json").write_text(
            json.dumps(PR, ensure_ascii=False), encoding="utf-8"
        )
        if s["origin"] == "docx":
            render_docx(s, blocks, outdir / "doc.docx")
    docx_specs = [s for s in specs if s["origin"] == "docx"]
    if docx_specs and not a.no_word:
        import pythoncom
        import win32com.client as wc

        pythoncom.CoInitialize()
        w = wc.DispatchEx("Word.Application")
        try:
            w.Visible = False
            w.DisplayAlerts = 0
            for s in docx_specs:
                p = (HERE / s["id"] / "doc.docx").resolve()
                q = (HERE / s["id"] / "doc.pdf").resolve()
                doc = w.Documents.Open(str(p), ReadOnly=True, AddToRecentFiles=False, Visible=False)
                try:
                    doc.ExportAsFixedFormat(str(q), 17)
                finally:
                    doc.Close(0)
        finally:
            w.Quit(0)
    import fitz

    for s in specs:
        outdir = HERE / s["id"]
        blocks, F, PR = built[s["id"]]
        pdf = outdir / "doc.pdf"
        if s["origin"] == "reportlab":
            n1 = render_rl(s, blocks, pdf, 0)
            n = render_rl(s, blocks, pdf, n1)
        else:
            with fitz.open(str(pdf)) as d:
                n = d.page_count
        write_truth(s, blocks, F, n, outdir)
        if s.get("scan"):
            make_scan(pdf, outdir / "scan.pdf", s["seed"])
        elif (outdir / "scan.pdf").exists():
            (outdir / "scan.pdf").unlink()
        print(f"{s['id']:12s} {s['origin']:9s} pages={n} scan={'yes' if s.get('scan') else 'no'}", flush=True)
    print("done in", round(time.time() - t0, 1), "s")


if __name__ == "__main__":
    main()
