# -*- coding: utf-8 -*-
"""Seeded generator for the held-out shipdoc test set (24 documents).

Run with the venv python:  .venv\\Scripts\\python generate.py [--only id,id] [--no-word] [--verify]
Everything (document and truth) is built from the same block objects, so they cannot drift.
All names, companies and people are invented. IMO numbers pass the check digit.
"""
import sys, os, json, random, datetime, argparse, time, shutil, io
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from gen_lib import *  # noqa

COMPANIES = ["Tarnwick Marine Services", "Velmora Shipping S.A.", "Quillon Bulk Carriers Ltd", "Harrowgate Tankers Pte Ltd",
             "Ostrander Lines GmbH", "Brevik-Sol Maritime AS", "Kaldera Navigation Co.", "Lunaris Ship Management",
             "Marrowby Bunkers Ltd", "Fenwick-Dale Charterers", "Pelagia Tern Ltd", "Sundar Coast Shipping",
             "Corvane Maritime GmbH", "Helmsley Quay Agencies", "Norvik Gas Carriers", "Atlas-Rowe Chartering",
             "Wexcombe Port Services", "Ilvermorny Freight Ltd", "Dunmarra Offshore", "Teschen Trading Co.",
             "Oakhaven Marine Surveyors", "Saltmarsh & Pike Ltd", "Zephyrine Logistics", "Brannock Agency Ltd"]
VESSELS = ["Calder Venture", "Mistral Harbour", "Orvane Spirit", "Tessaly Dawn", "Brannoch Pride", "Kestrel Meridian",
           "Valdrin Express", "Solmara Bay", "Hollis Tern", "Aurelian Quest", "Pelham Crest", "Norwick Trader",
           "Idun Meridian", "Lyra Fenwick", "Corbin Star", "Marisol Reach", "Thessaly Crown", "Ambrose Falcon",
           "Wren Harbour", "Odalys Bay", "Sorrel Passage", "Dunmore Grace", "Kelvin Horizon", "Vesper Anchorage"]
PORTS = ["Ulsan, South Korea", "Busan, South Korea", "Singapore", "Rotterdam, Netherlands", "Antwerp, Belgium",
         "Port Hedland, Australia", "Santos, Brazil", "Houston, USA", "Fujairah, UAE", "Qingdao, China",
         "Hamburg, Germany", "Gdansk, Poland", "Piraeus, Greece", "Durban, South Africa", "Yokohama, Japan",
         "Incheon, South Korea", "Pohang, South Korea", "Mombasa, Kenya", "Colombo, Sri Lanka", "Jebel Ali, UAE",
         "Algeciras, Spain", "Tubarao, Brazil", "Newcastle, Australia", "Dalian, China"]
MASTERS = ["Capt. Ilmari Voss", "Capt. Renata Okafor", "Capt. Dmitri Halloran", "Capt. Mateo Quiroga",
           "Capt. Sunil Varghese", "Capt. Astrid Lindqvist", "Capt. Tomasz Brzezinski", "Capt. Femi Adeyemi"]
CHIEFS = ["C/E Teodor Banach", "C/E Rohan Pillai", "C/E Karl Henning", "C/E Joao Meireles", "C/E Yusuf Demir",
          "C/E Pavel Nowak", "C/E Arjun Kapoor", "C/E Lars Eidsvold"]
GRADES = ["VLSFO", "HSFO", "LSMGO", "MGO", "ULSFO", "IFO 380", "MDO", "LSFO", "HFO 380 cSt", "ULSMGO", "LSFO 0.5%S"]
CARGOS = ["Cold-rolled steel coils", "Polypropylene granules in 25 kg bags", "Automotive parts in cartons",
          "Frozen squid in master cartons", "Wheat in bulk", "Palletised ceramic tiles", "Lithium-free batteries (UN 3481)",
          "Sawn timber bundles", "Industrial pumps in wooden cases", "Bagged rice", "Copper cathodes", "Coiled wire rod",
          "Paper reels", "Packaged lubricants (IMDG Class 3)", "Textile bales", "Machine tools in crates"]
SHIPPERS = ["Orvane Foods Ltd", "Kyle & Marsh Metals", "Daehan-Brook Chemicals", "Pantheon Timber Co", "Rue Verde Exports",
            "Halden Steelworks AS", "Mirabel Ceramics SA", "Ngozi Agro Trading", "Sutter Machinery GmbH", "Tidewell Paper Mills"]
CONSIGNEES = ["Bluewater Imports Inc.", "Kovac & Daughters Ltd", "Ferrous Trade Holdings", "Alder Row Distribution",
              "Port Meridian Wholesale", "Larkspur Industrial", "Westerly Retail Group", "Nakamura-Reyes Co.",
              "Svalbard Fisheries AS", "Eastgate Builders Merchants"]

LABELS = {
    'vessel': ['Vessel', 'Vessel name', "Ship's name", 'Name of vessel'],
    'imo': ['IMO number', 'IMO No.', 'IMO', 'IMO Number'],
    'voy': ['Voyage No.', 'Voyage', 'Voy. no.', 'Voyage number'],
    'date': ['Report date', 'Date', 'Date of report', 'Date of issue'],
}


def lab(c, k):
    return LABELS[k][c.get('lv', 0) % 4]


def common(R, c):
    D = {}
    D['company'] = c['company']
    D['vessel'] = c['vessel_print']
    D['imo'] = imo_from(R)
    D['voy'] = R.choice([f"{R.randint(2601, 2652)}{R.choice('EWNS')}", f"V-{R.randint(10, 480):04d}",
                         f"{R.randint(1, 98):03d}/26", f"SGP-26-{R.randint(5, 61):02d}", f"{R.randint(14, 90)}{R.choice('AB')}"])
    day = R.randint(13, 28)
    D['date'] = datetime.date(2026, R.choice([9, 10, 11, 12]), day)
    D['dstr'] = fmt_date(D['date'], c['df'])
    p = R.sample(PORTS, 2)
    D['p1'], D['p2'] = p
    D['master'] = R.choice(MASTERS)
    D['chief'] = R.choice(CHIEFS)
    return D


def coords(R, c):
    la = (R.randint(3, 52), R.randint(0, 59) + R.randint(0, 9) / 10, R.choice('NS'))
    lo = (R.randint(2, 175), R.randint(0, 59) + R.randint(0, 9) / 10, R.choice('EW'))
    return coord_str(la[0], la[1], la[2], False, c['cf']), coord_str(lo[0], lo[1], lo[2], True, c['cf'])


def kv(c, pairs, ls=None, widths=None):
    ls = ls or c['ls']
    if ls == 'colon':
        return [P((f"<b>{l}:</b> {v}" if c.get('bl', True) else f"{l}: {v}"), tight=True) for l, v in pairs]
    if ls == 'grid2':
        return [T([[l, S(v)] for l, v in pairs], widths or [1, 2], grid=c['ts'], header=False, boldlabel=[0])]
    if ls == 'grid4':
        rows = []
        for i in range(0, len(pairs), 2):
            a = pairs[i]
            b = pairs[i + 1] if i + 1 < len(pairs) else ('', '')
            rows.append([a[0], S(a[1]), b[0], S(b[1])])
        return [T(rows, widths or [1.15, 1.5, 1.15, 1.5], grid=c['ts'], header=False, boldlabel=[0, 2])]
    raise ValueError(ls)


def fuel_unit(c):
    return c.get('fu', 'MT')


def fuel_cell(R, mt, c):
    """Return (printed, truth_number) for a quantity given in MT."""
    u = fuel_unit(c)
    if u == 'kg':
        kg = int(round(mt * 1000))
        return thousands(kg), kg / 1000.0
    nd = c.get('fd', 1)
    s = f"{mt:.{nd}f}"
    return s, float(s)


def fuel_header(c):
    return {'MT': 'ROB (MT)', 'mt': 'ROB (mt)', 'tonnes': 'ROB (tonnes)', 'kg': 'ROB (kg)'}[fuel_unit(c)]


def fuel_table(R, c, F, PR, ngrades=3, cons=True, extra_col=False):
    grades = R.sample(GRADES, ngrades)
    rows = [['Grade'] + (['Cons. 24 h'] if cons else []) + ([] if not extra_col else ['Sulphur % m/m']) + [fuel_header(c)]]
    fr, fp = {}, {}
    for g in grades:
        rob = round(R.uniform(35, 980), 3 if c.get('fd', 1) == 3 else 1)
        rob_s, rob_n = fuel_cell(R, rob, c)
        row = [g]
        if cons:
            cs, _ = fuel_cell(R, round(R.uniform(0.8, 38), 3 if c.get('fd', 1) == 3 else 1), c)
            row.append(cs)
        if extra_col:
            row.append(R.choice(['0.49', '0.10', '0.08', '2.80', '0.50']))
        row.append(rob_s)
        rows.append(row)
        fr[g] = rob_n
        fp[g] = rob_s
    F['fuel_rob'] = fr
    PR['fuel_rob'] = fp
    n = len(rows[0])
    return T(rows, [1.6] + [1] * (n - 1), grid=c['ts'], align=['l'] + ['r'] * (n - 1), size=c.get('tsz', 0))


def fuel_sentence(R, c, F, PR, ngrades=3):
    grades = R.sample(GRADES, ngrades)
    fr, fp, parts = {}, {}, []
    u = {'MT': 'MT', 'mt': 'mt', 'tonnes': 'tonnes', 'kg': 'kg'}[fuel_unit(c)]
    for g in grades:
        rob = round(R.uniform(35, 980), 1)
        s, n = fuel_cell(R, rob, c)
        fr[g], fp[g] = n, s
        parts.append(f"<b>{g}</b> {s} {u}")
    F['fuel_rob'] = fr
    PR['fuel_rob'] = fp
    return ', '.join(parts[:-1]) + ' and ' + parts[-1]


def pick(R, seq, k):
    return R.sample(seq, k)


# ---------------------------------------------------------------- filler pools
def noon_remarks(R, k):
    pool = [
        "The vessel is making good progress in <b>{wx}</b> conditions; wind {wd} force {bf}, sea state {ss}. <i>No adverse effect on speed</i> was observed during the period.",
        "Main engine load was held at {ld}% MCR with average RPM <b>{rpm}</b>. Turbocharger exhaust gas temperatures were balanced and within the maker's limits throughout.",
        "Fresh water production was {fw} m3 against a consumption of {fwc} m3. The bilge holding tank was sounded and found at <b>{bt} m3</b> at 0800 LT.",
        "The deck crew carried out routine safety rounds and <b>hatch cover seal checks</b> were completed with no findings. <i>All hold bilges were dry</i> at the time of sounding.",
        "At 0330 LT the vessel altered course {ac} degrees to starboard to pass clear of a fishing fleet, resuming the planned track at 0415 LT after the traffic had cleared.",
        "The slop tank content stands at {sl} m3. Discharge ashore is planned at the next port, <i>subject to terminal and agent confirmation</i> of a suitable reception facility.",
        "A <b>strong head current of about {cu} knots</b> was experienced between 0100 and 0600 LT, which reduced the speed over ground compared with the speed through the water.",
    ]
    out = []
    for t in R.sample(pool, k):
        out.append(t.format(wx=R.choice(['fair weather', 'moderate seas', 'overcast', 'rough']), wd=R.choice(['NE', 'SW', 'NW', 'E', 'S']),
                            bf=R.randint(2, 7), ss=R.randint(2, 6), ld=R.randint(62, 88), rpm=R.randint(64, 92),
                            fw=R.randint(14, 31), fwc=R.randint(11, 25), bt=num(R.uniform(1, 9), 1), ac=R.randint(8, 25),
                            sl=num(R.uniform(3, 18), 1), cu=num(R.uniform(0.5, 2.6), 1)))
    return out


CLAUSES = [
    ("Laytime", "Laytime shall commence {lt} hours after Notice of Readiness is tendered within office hours, whether in berth or not, and shall <b>continue until hoses are disconnected</b>."),
    ("Demurrage", "Demurrage at the rate of <b>USD {dem} per day</b> or pro rata, payable within {dd} banking days of receipt of the invoice with supporting statement of facts and time sheets."),
    ("Cargo", "Charterers shall load a full and complete cargo of <i>{cargo}</i>, always within the vessel's deadweight, stability and draft limits at the loading port."),
    ("Bunkers", "Bunkers on delivery and redelivery to be as on board, and the vessel to be redelivered with <b>about {rb} MT</b> of fuel oil and {rm} MT of marine gas oil."),
    ("Commission", "Address commission of <b>{ac}%</b> and brokerage commission of {bc}% on freight, deadfreight and demurrage are payable to the brokers named in this recap."),
    ("Notices", "Owners shall give Charterers <i>{nd} / {nd2} / 3 / 2 / 1 days</i> approximate and definite notice of the vessel's expected arrival at the loading port."),
    ("Ice", "The vessel shall not be required to force ice nor to follow icebreakers. If the port is inaccessible by reason of ice, Owners may <b>cancel</b> this fixture without liability."),
    ("Arbitration", "Any dispute arising out of this charter shall be referred to arbitration in London in accordance with the Arbitration Act, each party appointing one arbitrator."),
    ("Sanctions", "Neither party shall be required to perform any obligation that would breach applicable sanctions. <i>The parties will cooperate in good faith</i> to find a compliant alternative."),
    ("Lien", "Owners shall have a lien on the cargo and all sub-freights for amounts due under this charter, and Charterers shall have a lien on the vessel for all monies paid in advance and not earned."),
    ("Stevedores", "Stevedores to be appointed and paid by Charterers but to be <b>considered as Owners' servants</b> as regards the stowage of the cargo, which is always at Charterers' risk."),
    ("Overlap", "Any overlap in time spent at port shall be {pc} for Charterers' account unless the delay is caused by the vessel, in which event Owners will bear the associated port charges."),
]

BL_TERMS = [
    "<b>Definitions.</b> In this bill of lading the Carrier means the party on whose behalf it is signed and Merchant includes the shipper, holder, consignee and receiver of the goods and any person owning or entitled to the possession of them.",
    "<b>Carrier's responsibility.</b> The Carrier shall be liable for loss of or damage to the goods occurring between the time of receipt and the time of delivery <i>only</i> to the extent provided by the applicable convention or national law.",
    "<b>Limitation of liability.</b> Unless the nature and value of the goods have been declared by the shipper before shipment and inserted in this bill of lading, the Carrier's liability shall not exceed the amount allowed by the Hague-Visby Rules.",
    "<b>Deck cargo.</b> Goods stowed on deck, and live animals, are carried at the Merchant's risk and the Carrier shall not be liable for any loss, damage or delay arising from such carriage.",
    "<b>Dangerous goods.</b> No dangerous goods shall be tendered without prior written notice to the Carrier and proper marking. The Merchant is liable for all consequences of goods not so declared.",
    "<b>Notification and delivery.</b> Any mention in this bill of lading of parties to be notified is solely for information, and failure to give notice shall not involve the Carrier in any liability.",
    "<b>Lien.</b> The Carrier shall have a lien on the goods and any documents relating thereto for freight, deadfreight, demurrage, detention and all other charges whatsoever.",
    "<b>General average.</b> General average shall be adjusted at <i>the port of destination</i> according to the York-Antwerp Rules 2016 and settled in the currency of the freight.",
    "<b>Both-to-blame collision.</b> If the vessel comes into collision with another ship as a result of the negligence of the other ship, the Merchant will indemnify the Carrier against all loss or liability to the other ship.",
    "<b>Heavy lifts.</b> The weight of any single piece exceeding two tonnes must be declared by the shipper and stated on the face hereof.",
    "<b>Law and jurisdiction.</b> Disputes arising under this bill of lading shall be determined by the courts of <i>the place named on the face hereof</i>, to the exclusion of the courts of any other country.",
    "<b>Packing and marks.</b> The shipper warrants that the goods are properly packed, marked and labelled for the voyage and that the particulars furnished by the shipper are correct.",
    "<b>Delay.</b> The Carrier does not undertake that the goods will arrive at the port of discharge at any particular time and shall not be liable for consequential loss caused by delay.",
    "<b>Inspection.</b> The Carrier may open any package or container at any time, and if necessary scan or fumigate it, <i>at the Merchant's risk and expense</i>.",
    "<b>Liberty to deviate.</b> The Carrier shall be at liberty to call at any port, in or out of the customary route, for bunkering, repairs, to save life or property, or for any other reasonable purpose.",
    "<b>Strikes and war.</b> If the performance of the carriage is likely to expose the vessel or cargo to the risk of capture or seizure, or <i>to be affected by strike or lock-out</i>, the Carrier may discharge the goods at any safe port.",
    "<b>Notice of loss.</b> Unless notice of loss or damage and its general nature is given in writing at the time of removal of the goods, such removal shall be prima facie evidence of delivery as described in this bill of lading.",
    "<b>Time bar.</b> The Carrier shall be discharged from all liability unless suit is brought within <b>one year</b> after delivery of the goods or the date when they should have been delivered.",
    "<b>Himalaya.</b> Every servant, agent and subcontractor of the Carrier shall have the benefit of all exceptions and limitations of liability provided for the benefit of the Carrier.",
    "<b>Containers.</b> Where the goods are packed into a container by the Merchant, the Carrier shall not be responsible for the condition of the contents, nor for the accuracy of the seal numbers recorded.",
]

PSC_DEFS = [
    ("07105", "Fire dampers: damper on accommodation ventilation duct stuck, unable to close from outside", "Freed and lubricated by ship's crew; re-tested satisfactorily", "Rectified before departure"),
    ("02115", "Lifeboat: on-load release gear found with seized pin on aft hook", "Pin replaced, system operated under load test with the inspector present", "Rectified before departure"),
    ("10104", "Charts: two paper charts for the next passage were not corrected up to the latest notice to mariners", "Corrections entered by second officer and checked by master", "Within 14 days"),
    ("15150", "Oily water separator: 15 ppm alarm not tripping at the test point", "Technician attended; sensor recalibrated; operation witnessed", "Rectify at next port"),
    ("11101", "Navigation: the gyro repeater on the starboard bridge wing deviates 3 degrees from the master gyro", "Repeater re-synchronised and compared against the master gyro", "Rectified before departure"),
    ("07109", "Emergency fire pump: failed to maintain pressure at the remotest hydrant", "Suction strainer cleaned; pressure restored to 5.2 bar", "Rectified before departure"),
    ("06108", "Gangway: safety net missing, handrail stanchion corroded", "Net rigged; stanchion to be renewed at the next dry dock", "Within 30 days"),
    ("13104", "Crew records: rest hour records show non-compliance on three consecutive days for the third officer", "Records reviewed with the master; watch schedule revised", "Within 14 days"),
    ("16105", "Ballast water: management plan not available in the working language of the crew", "Translation provided and posted in the ballast control room", "Within 30 days"),
    ("05202", "Garbage record book: entries for plastics not signed by the master for the previous month", "Entries reviewed and countersigned during the inspection", "Rectified before departure"),
]


def clauses_markup(R, k, extra=None):
    chosen = R.sample(CLAUSES, k)
    out = []
    for t, txt in chosen:
        txt = txt.format(lt=R.choice([6, 12, 24]), dem=thousands(R.randint(9, 28) * 1000), dd=R.choice([5, 10, 15]),
                         cargo=R.choice(CARGOS).lower(), rb=R.randint(300, 650), rm=R.randint(40, 120),
                         ac=R.choice([1.25, 2.5, 3.75]), bc=R.choice([1.25, 2.5]), nd=R.choice([10, 7, 5]), nd2=R.choice([5, 3]),
                         pc=R.choice(['shared', 'borne']))
        out.append(f"<b>{t}.</b> {txt}")
    return out


# ---------------------------------------------------------------- builders
def b_noon(R, c, D):
    B, F, PR = [], {}, {}
    h = lambda l, t: H(l, t, c['hh'])
    lat, lon = coords(R, c)
    dist, spd = round(R.uniform(188, 342), 1), round(R.uniform(9.2, 14.8), 1)
    F.update(vessel_name=D['vessel'], imo_number=D['imo'], voyage_number=D['voy'], report_date=D['date'].isoformat(),
             latitude=lat, longitude=lon, distance_nm=dist, average_speed_kn=spd)
    PR.update(vessel_name=D['vessel'], imo_number=D['imo'], voyage_number=D['voy'], report_date=D['dstr'],
              latitude=lat, longitude=lon, distance_nm=num(dist), average_speed_kn=num(spd))
    B.append(h(1, c['title']))
    B.append(P(f"<b>{D['company']}</b> - Fleet Operations Department" if c.get('bl', True) else f"{D['company']} - Fleet Operations Department", tight=True))
    pairs = [(lab(c, 'vessel'), D['vessel']), (lab(c, 'imo'), D['imo']), (lab(c, 'voy'), D['voy']), (lab(c, 'date'), D['dstr']),
             ('Master', D['master']), ('Chief Engineer', D['chief'])]
    if c.get('ports'):
        pairs += [('Load port', D['p1']), ('Discharge port', D['p2'])]
        F.update(port_of_loading=D['p1'], port_of_discharge=D['p2'])
        PR.update(port_of_loading=D['p1'], port_of_discharge=D['p2'])
    B.append(h(2, 'Vessel and voyage'))
    if c['ls'] == 'sentence':
        extra = f" The vessel is laden from {D['p1']} to {D['p2']}." if c.get('ports') else ''
        B.append(P(f"This report is submitted by {D['master']} for the <b>{D['vessel']}</b> (IMO number {D['imo']}) on voyage {D['voy']}, "
                   f"covering the 24 hours to noon on {D['dstr']}. The chief engineer is {D['chief']}.{extra}", align=c.get('just')))
    else:
        B += kv(c, pairs)
    B.append(h(2, 'Position and passage'))
    dunit, sunit = R.choice(['nm', 'NM', 'n.miles']), R.choice(['kn', 'knots', 'kts'])
    rpm, crs = R.randint(66, 94), R.randint(1, 359)
    if c['ls'] == 'sentence':
        B.append(P(f"At noon ship's time the vessel was in position <b>{lat}</b>, <b>{lon}</b>, having steamed {dist} {dunit} since the last report at an "
                   f"<b>average speed of {spd} {sunit}</b>. The main engine ran at {rpm} rpm on a true course of {crs:03d} degrees.", align=c.get('just')))
    else:
        pp = [('Latitude', lat), ('Longitude', lon), ('Distance since last report', f"{dist} {dunit}"), ('Average speed', f"{spd} {sunit}"),
              ('Main engine RPM', str(rpm)), ('Course (true)', f"{crs:03d}\u00b0")]
        B += kv(c, pp)
    B.append(h(2, 'Fuel remaining on board'))
    if c['ls'] == 'sentence':
        B.append(P("Remaining on board at noon: " + fuel_sentence(R, c, F, PR) + f". Consumption figures are as logged by {D['chief']}.", align=c.get('just')))
        B.append(fuel_table(R, c, {}, {}, 2, cons=True)) if c.get('fuel_tbl') else None
        B = [b for b in B if b]
    else:
        B.append(fuel_table(R, c, F, PR, c.get('ng', 3), cons=True, extra_col=c.get('xcol', False)))
    B.append(h(2, 'Weather and remarks'))
    for t in noon_remarks(R, c['n']):
        B.append(P(t, align=c.get('just')))
    if c.get('olist'):
        B.append(h(3, 'Items for attention'))
        for t in ["Request fresh provisions and <b>two cylinders</b> of acetylene at the next port call.",
                  "The <i>starboard anchor windlass brake band</i> shows wear and is to be inspected on arrival.",
                  "Confirm the pilot boarding arrangements and <b>berthing window</b> with the agent by 1600 LT.",
                  "Renew the expired fire-hose nozzle certificates before the next statutory survey."][:c['olist']]:
            B.append(LI(t, True))
    elif c.get('blist'):
        for t in ["Crew drill held at 1030 LT: <b>fire and abandon ship</b>, all participants accounted for.",
                  "Garbage log updated and <i>no discharge overboard</i> within special areas.",
                  "Voyage plan reviewed; <b>updated ETA</b> sent to the agent and charterers."][:c['blist']]:
            B.append(LI(t, False))
    return B, F, PR


def b_noon_log(R, c, D):
    """Noon report with a multi-day performance log table (crosses pages)."""
    B, F, PR = [], {}, {}
    h = lambda l, t: H(l, t, c['hh'])
    lat, lon = coords(R, c)
    dist, spd = round(R.uniform(188, 342), 1), round(R.uniform(9.2, 14.8), 1)
    F.update(vessel_name=D['vessel'], imo_number=D['imo'], voyage_number=D['voy'], report_date=D['date'].isoformat(),
             latitude=lat, longitude=lon, distance_nm=dist, average_speed_kn=spd)
    PR.update(vessel_name=D['vessel'], imo_number=D['imo'], voyage_number=D['voy'], report_date=D['dstr'],
              latitude=lat, longitude=lon, distance_nm=num(dist), average_speed_kn=num(spd))
    B.append(h(1, c['title']))
    B += kv(c, [(lab(c, 'vessel'), D['vessel']), (lab(c, 'imo'), D['imo']), (lab(c, 'voy'), D['voy']), (lab(c, 'date'), D['dstr'])])
    B.append(h(2, 'Noon position'))
    B += kv(c, [('Lat', lat), ('Long', lon), ('Distance', f"{dist} NM"), ('Avg. speed', f"{spd} kn")])
    B.append(h(2, 'Fuel on board'))
    B.append(fuel_table(R, c, F, PR, 3, cons=True, extra_col=True))
    B.append(h(2, 'Voyage performance log'))
    B.append(P("The table below lists the daily performance since departure. <b>Slip</b> is the apparent propeller slip and <i>wind force is on the Beaufort scale</i>.", ))
    rows = [['Day', 'Distance (NM)', 'Speed (kn)', 'RPM', 'Slip (%)', 'Wind (Bf)', 'Sea / swell', 'Remarks']]
    seas = ['Slight', 'Moderate', 'Rough, head swell 3 m', 'Calm', 'Moderate, following swell', 'Slight, 1.5 m swell from the south-east with occasional spray over the forecastle']
    rem = ['', 'Fuel changeover to low-sulphur grade completed', 'Speed reduced for traffic', '', 'Engine room rounds normal', 'Altered course to avoid a tropical storm centre', '']
    for dn in range(1, c['rows'] + 1):
        rows.append([str(dn), num(R.uniform(180, 350), 1), num(R.uniform(9, 15), 1), str(R.randint(62, 94)),
                     num(R.uniform(-2, 7), 1), str(R.randint(1, 7)), R.choice(seas), R.choice(rem)])
    B.append(T(rows, [0.6, 1, 0.9, 0.7, 0.8, 0.8, 2.4, 2.6], grid=c['ts'], align=['r', 'r', 'r', 'r', 'r', 'r', 'l', 'l']))
    for t in noon_remarks(R, c['n']):
        B.append(P(t))
    return B, F, PR


def b_arrdep(R, c, D):
    B, F, PR = [], {}, {}
    h = lambda l, t: H(l, t, c['hh'])
    dist, spd = round(R.uniform(900, 4200), 1), round(R.uniform(10.1, 14.4), 1)
    F.update(vessel_name=D['vessel'], imo_number=D['imo'], voyage_number=D['voy'], report_date=D['date'].isoformat(),
             distance_nm=dist, average_speed_kn=spd)
    PR.update(vessel_name=D['vessel'], imo_number=D['imo'], voyage_number=D['voy'], report_date=D['dstr'],
              distance_nm=num(dist), average_speed_kn=num(spd))
    port = D['p2']
    kind = c['sub']
    B.append(h(1, c['title']))
    B.append(P(f"{D['company']} - <i>Operations report to office, charterers and port agent</i>", tight=True))
    B.append(h(2, 'Particulars'))
    pairs = [(lab(c, 'vessel'), D['vessel']), (lab(c, 'imo'), D['imo']), (lab(c, 'voy'), D['voy']), (lab(c, 'date'), D['dstr']),
             ('Port', port), ('Master', D['master'])]
    if c.get('ports'):
        pairs += [('Port of loading', D['p1']), ('Port of discharge', D['p2'])]
        F.update(port_of_loading=D['p1'], port_of_discharge=D['p2'])
        PR.update(port_of_loading=D['p1'], port_of_discharge=D['p2'])
    if c['ls'] == 'sentence':
        B.append(P(f"The <b>{D['vessel']}</b>, IMO {D['imo']}, {'arrived at' if kind != 'dep' else 'sailed from'} {port} on voyage {D['voy']} on {D['dstr']}. "
                   f"Master: {D['master']}." + (f" Cargo was loaded at {D['p1']} for discharge at {D['p2']}." if c.get('ports') else '')))
        if c.get('ports'):
            pass
    else:
        B += kv(c, pairs)
    B.append(h(2, 'Passage summary'))
    B.append(P(f"Distance steamed since the last port was <b>{dist} nm</b> with an average speed of <b>{spd} kn</b>. The main engine was operated at "
               f"<i>constant RPM</i> except for the manoeuvring periods, and no machinery defects were reported.", align=c.get('just')))
    B.append(h(2, 'Times (local time)'))
    ev = {'arr': ['End of sea passage', 'Pilot on board', 'First line ashore', 'All fast alongside', 'Gangway down', 'Free pratique granted', 'NOR tendered'],
          'dep': ['Commenced cargo operations', 'Completed cargo operations', 'Pilot on board', 'Last line let go', 'Pilot away', 'Full away on passage', 'Documents on board'],
          'both': ['Pilot on board', 'All fast alongside', 'Free pratique granted', 'Commenced cargo operations', 'Completed cargo operations', 'Last line let go', 'Full away on passage']}[kind]
    tt = R.randint(0, 3) * 100
    rows = [['Event', 'Time (LT)', 'Draft fwd / aft (m)', 'Remarks']]
    for e in ev:
        tt += R.randint(20, 180)
        hh, mm = (tt // 60) % 24, tt % 60
        rows.append([e, f"{hh:02d}{mm:02d}", f"{num(R.uniform(7, 11.4), 2)} / {num(R.uniform(7.6, 11.8), 2)}" if R.random() < 0.5 else '',
                     R.choice(['', '', 'Tugs: two, forward and aft', 'Wind NE 18 kn, fair', 'Delayed by berth congestion at the terminal until the previous vessel sailed', 'Agent attended with officials'])])
    mer = []
    if c.get('merge'):
        rows.insert(4, ['Port formalities (agent attending)', '', '', ''])
        mer = [(4, 0, 1, 4)]
    B.append(T(rows, [2.4, 1, 1.5, 3], grid=c['ts'], merges=mer, align=['l', 'r', 'r', 'l'], size=c.get('tsz', 0)))
    B.append(h(2, 'Bunkers on board'))
    B.append(fuel_table(R, c, F, PR, c.get('ng', 3), cons=False))
    B.append(h(2, 'Port formalities and checks'))
    items = ["Ship's agent <b>boarded after free pratique</b> and collected crew list, stores list and the last port clearance.",
             "Pre-arrival checklist completed; <i>all items signed by the chief officer</i> and filed in the bridge.",
             "Garbage and sludge quantities declared; the <b>reception facility request</b> was passed to the agent.",
             "Ballast water exchange record and exchange report handed to the port state officer on request.",
             "Immigration and customs cleared without remarks."]
    for t in R.sample(items, c.get('ni', 4)):
        B.append(LI(t, c.get('ordered', False)))
    if c.get('n'):
        B.append(h(2, 'Remarks'))
        for t in noon_remarks(R, c['n']):
            B.append(P(t, align=c.get('just')))
    return B, F, PR


def b_bunker(R, c, D):
    B, F, PR = [], {}, {}
    h = lambda l, t: H(l, t, c['hh'])
    sup = D['company']
    F.update(vessel_name=D['vessel'], imo_number=D['imo'], report_date=D['date'].isoformat())
    PR.update(vessel_name=D['vessel'], imo_number=D['imo'], report_date=D['dstr'])
    B.append(h(1, c['title']))
    B.append(P(f"Issued by <b>{sup}</b> in accordance with MARPOL Annex VI, Regulation 18.", tight=True))
    pairs = [('Name of receiving vessel', D['vessel']), ('IMO number', D['imo']), ('Port of delivery', D['p1']),
             ('Date of delivery', D['dstr']), ('Barge / delivery truck', f"{R.choice(['Tidewell', 'Marlow', 'Gannet', 'Aster'])} {R.choice(['Fuel 4', 'Bunker II', 'Supply 7'])}"),
             ('Delivery note no.', f"BDN-{R.randint(10000, 99999)}")]
    B.append(h(2, 'Delivery details'))
    mer = []
    if c['ls'] == 'grid2':
        rows = [[l, S(v)] for l, v in pairs]
        B.append(T(rows, [1.2, 2], grid=c['ts'], header=False, boldlabel=[0]))
    else:
        B += kv(c, pairs)
    B.append(h(2, 'Product delivered'))
    prods = R.sample(GRADES, c.get('np', 2))
    hdr = ['Product', 'Quantity (MT)', 'Density @15 C (kg/m3)', 'Viscosity @50 C (cSt)', 'Sulphur (% m/m)', 'Flash point (C)']
    rows = [hdr]
    nd = 3 if c.get('fd', 1) == 3 else 2
    tot = 0.0
    for g in prods:
        q = round(R.uniform(150, 900), nd)
        tot += q
        rows.append([g, num(q, nd), num(R.uniform(840, 990), 1), num(R.uniform(3, 380), 1),
                     R.choice(['0.49', '0.10', '0.08', '0.47', '2.85']), str(R.randint(62, 98))])
    if c.get('totrow'):
        rows.append(['Total delivered', num(tot, nd), 'Quality parameters as per the supplier laboratory report', '', '', ''])
        mer = [(len(rows) - 1, 2, 1, 4)]
    B.append(T(rows, [1.3, 1, 1.3, 1.2, 1, 1], grid=c['ts'], align=['l', 'r', 'r', 'r', 'r', 'r'], merges=mer, size=c.get('tsz', 0)))
    B.append(h(2, 'Declaration'))
    B.append(P("We hereby declare that the fuel oil supplied to the above vessel <b>conforms to the requirements of MARPOL Annex VI</b>, "
               "Regulation 18.3, and that the sulphur content, <i>as determined by the supplier's laboratory</i>, does not exceed the applicable limit.", align=c.get('just')))
    B.append(P("The vessel's representative signed this note <b>under protest</b> if quantities or quality are disputed; any dispute must be notified "
               "to the supplier in writing within 14 days of delivery.", align=c.get('just')))
    B.append(h(2, 'Sampling and sealing'))
    for t in ["A continuous-drip sample was drawn at the vessel's bunker manifold throughout the delivery.",
              "Four sealed samples were prepared: <b>one for the vessel</b>, one for the supplier, one for the MARPOL authority, and one retained by the barge.",
              "The seal numbers were recorded on the sample labels and in <i>the vessel's oil record book</i>.",
              "The vessel's sample is to be retained on board for <b>not less than 12 months</b> from the date of delivery."][:c.get('ni', 4)]:
        B.append(LI(t, c.get('ordered', False)))
    B.append(h(2, 'Acknowledgement'))
    B.append(T([['Supplier\'s representative', '', 'Chief Engineer of the receiving vessel', ''], ['Name', R.choice(['A. Moreau', 'K. Tanaka', 'P. Oyelaran']), 'Name', D['chief']],
                ['Signature', '', 'Signature', ''], ['Vessel stamp', '', 'Supplier stamp', '']],
               [1.1, 1.2, 1.3, 1.2], grid='full' if c['ts'] != 'none' else 'none', header=False, boldlabel=[0, 2], merges=[(0, 0, 1, 2), (0, 2, 1, 2)]))
    if c.get('n'):
        B.append(h(2, 'Notes'))
        B.append(P("Delivery temperature, <b>quantity corrections</b> and the tank sounding records of the receiving vessel are attached to the supplier's copy of this note. "
                   "<i>No free-water was observed</i> at the manifold sample point during delivery.", align=c.get('just')))
    return B, F, PR


def sof_events(R, n):
    base = ['Arrived pilot station', 'Pilot on board', 'First line ashore', 'All fast', 'Gangway down, free pratique granted', 'Customs and immigration cleared',
            'Notice of readiness tendered', 'Notice of readiness accepted', 'Surveyor on board', 'Initial draft survey commenced', 'Initial draft survey completed',
            'Hoses connected', 'Commenced cargo operations', 'Rain stoppage', 'Resumed cargo operations', 'Shifting of gang', 'Completed cargo operations',
            'Final draft survey commenced', 'Final draft survey completed', 'Documents on board', 'Hoses disconnected', 'Pilot on board for departure',
            'Last line let go', 'Pilot away, sailed']
    rem = ['', '', '', 'Terminal advised berth available', 'Agent attended', 'Heavy rain; hatches closed', 'Gang change at shift end',
           'Awaiting cargo documents from the shipper, delay of about two hours before commencing', 'Surveyor and chief officer agreed the figures', '']
    day, t = 1, R.randint(0, 6) * 60
    rows = []
    for e in base[:n]:
        t += R.randint(15, 140)
        if t >= 24 * 60:
            t -= 24 * 60
            day += 1
        rows.append([e, f"Day {day}", f"{t // 60:02d}{t % 60:02d}", R.choice(rem)])
    return rows


def b_sof(R, c, D):
    B, F, PR = [], {}, {}
    h = lambda l, t: H(l, t, c['hh'])
    F.update(vessel_name=D['vessel'], imo_number=D['imo'], voyage_number=D['voy'], report_date=D['date'].isoformat())
    PR.update(vessel_name=D['vessel'], imo_number=D['imo'], voyage_number=D['voy'], report_date=D['dstr'])
    op = c.get('op', 'loading')
    B.append(h(1, c['title']))
    B.append(P(f"Port of call: <b>{D['p1'].split(',')[0]}</b>", tight=True))
    pairs = [(lab(c, 'vessel'), D['vessel']), (lab(c, 'imo'), D['imo']), (lab(c, 'voy'), D['voy']), ('Statement date', D['dstr']),
             ('Cargo', R.choice(CARGOS)), ('Quantity', f"{thousands(R.randint(12, 58) * 1000 + R.randint(0, 9) * 100)} MT")]
    if c.get('ports'):
        if op == 'loading':
            pairs.append(('Port of loading', D['p1']))
            F['port_of_loading'] = D['p1']
            PR['port_of_loading'] = D['p1']
        else:
            pairs.append(('Port of discharge', D['p1']))
            F['port_of_discharge'] = D['p1']
            PR['port_of_discharge'] = D['p1']
    if c['ls'] == 'sentence':
        B.append(P(f"This statement of facts relates to the <b>{D['vessel']}</b> (IMO {D['imo']}) at {D['p1']} on voyage {D['voy']}, "
                   f"dated {D['dstr']}, {op} {pairs[4][1].lower()}. The quantity recorded was {pairs[5][1]}."))
    else:
        B += kv(c, pairs)
    B.append(h(2, 'Chronology of events'))
    ev = sof_events(R, c['nev'])
    rows = [['Event', 'Day', 'Time (LT)', 'Remarks']]
    mer = []
    if c.get('merge'):
        rows.append(['ARRIVAL FORMALITIES', '', '', ''])
        mer.append((len(rows) - 1, 0, 1, 4))
    for i, r in enumerate(ev):
        if c.get('merge') and i == 8:
            rows.append(['CARGO OPERATIONS', '', '', ''])
            mer.append((len(rows) - 1, 0, 1, 4))
        rows.append(r)
    B.append(T(rows, [2.6, 0.8, 0.9, 3], grid=c['ts'], merges=mer, align=['l', 'l', 'r', 'l'], size=c.get('tsz', 0)))
    B.append(h(2, 'Remarks'))
    for t in ["Weather during the stay was <b>fine with occasional showers</b>; one rain stoppage is recorded above and <i>no time is claimed</i> by Owners in respect of other weather interruptions.",
              "The terminal confirmed that <b>all hoses and loading arms were tested</b> prior to the commencement of operations, with the chief officer and the terminal representative present.",
              "Cargo documents were delivered to the master after completion, and the vessel was cleared by port officials <i>without remarks</i>."][:c.get('nr', 3)]:
        B.append(P(t, align=c.get('just')))
    if c.get('notes'):
        B.append(h(3, 'Notes'))
        for t in ["Times are recorded in <b>local time</b> as logged by the vessel and the terminal.",
                  "This statement is signed <i>without prejudice</i> to any claims of either party.",
                  "Copies were given to the master, the agent and the terminal representative."]:
            B.append(LI(t, False))
    B.append(T([['Master', 'Agent', 'Terminal representative'], ['', '', ''], [D['master'], R.choice(['A. Quist', 'M. Lindgren', 'S. Ferreira']), R.choice(['J. Alvarez', 'T. Hoshino'])]],
               [1, 1, 1], grid=c['ts'] if c['ts'] != 'rows' else 'full', header=True, shade=False))
    return B, F, PR


def b_sof_list(R, c, D):
    """SOF with the timeline as bulleted list items (two columns)."""
    B, F, PR = [], {}, {}
    h = lambda l, t: H(l, t, c['hh'])
    F.update(vessel_name=D['vessel'], imo_number=D['imo'], voyage_number=D['voy'], report_date=D['date'].isoformat(), port_of_discharge=D['p1'])
    PR.update(vessel_name=D['vessel'], imo_number=D['imo'], voyage_number=D['voy'], report_date=D['dstr'], port_of_discharge=D['p1'])
    B.append(h(1, c['title']))
    B += kv(c, [(lab(c, 'vessel'), D['vessel']), (lab(c, 'imo'), D['imo']), (lab(c, 'voy'), D['voy']), ('Date', D['dstr']),
                ('Port of discharge', D['p1']), ('Berth', f"Berth {R.randint(2, 19)}, {R.choice(['Container', 'Bulk', 'General cargo'])} terminal")], ls='colon')
    B.append(CB(2))
    B.append(h(2, 'Arrival'))
    ev = sof_events(R, 22)
    for i, (e, dday, tm, rm) in enumerate(ev):
        if i == 7:
            B.append(h(2, 'Cargo discharge'))
        if i == 17:
            B.append(h(2, 'Departure'))
        txt = f"<b>{tm} hrs</b> ({dday}) - {e}" + (f"; {rm.lower()}" if rm else '')
        B.append(LI(txt, False))
    B.append(h(2, 'Remarks'))
    B.append(P("Discharge was performed with <b>shore cranes</b> at an average rate of 1,150 MT per hour. <i>The vessel's cargo gear was not used</i> because the terminal's equipment was available throughout.", align='j'))
    B.append(P("Delays were limited to a <b>gang change</b> at shift end and a short stoppage when the shore crane was repositioned between hatches. No damage to the cargo was observed by the surveyor.", align='j'))
    return B, F, PR


def b_bl(R, c, D):
    B, F, PR = [], {}, {}
    h = lambda l, t: H(l, t, c['hh'])
    F.update(vessel_name=D['vessel'], imo_number=D['imo'], voyage_number=D['voy'], report_date=D['date'].isoformat(),
             port_of_loading=D['p1'], port_of_discharge=D['p2'])
    PR.update(vessel_name=D['vessel'], imo_number=D['imo'], voyage_number=D['voy'], report_date=D['dstr'],
              port_of_loading=D['p1'], port_of_discharge=D['p2'])
    blno = f"{R.choice(['KBC', 'NVT', 'ORS', 'TLB'])}{R.randint(26000000, 26999999)}"
    ship, cons, noti = R.choice(SHIPPERS), R.choice(CONSIGNEES), R.choice(CONSIGNEES)
    B.append(h(1, c['title']))
    rows = [
        [f"Shipper\n{ship}, {R.randint(2, 99)} {R.choice(['Harbour Road', 'Mill Lane', 'Quay Street'])}", '', f"Bill of Lading No.\n{blno}", ''],
        ['', '', f"Export references\n{R.choice(['PO', 'REF', 'SC'])}-{R.randint(10000, 99999)}", ''],
        [f"Consignee (to order of)\n{cons}, {R.randint(2, 99)} {R.choice(['Dock Street', 'Marina Way', 'Station Road'])}", '', f"Notify party\n{noti}", ''],
        ['', '', f"Forwarding agent\n{R.choice(COMPANIES)}", ''],
        [f"Vessel\n{D['vessel']}", f"Voyage No.\n{D['voy']}", f"Port of loading\n{D['p1']}", f"Port of discharge\n{D['p2']}"],
        [f"IMO number\n{D['imo']}", f"Place of receipt\n{D['p1'].split(',')[0]}", f"Place of delivery\n{D['p2'].split(',')[0]}", f"Freight payable at\n{R.choice(['Origin', 'Destination'])}"],
    ]
    B.append(T(rows, [1, 1, 1, 1], grid=c['ts'], header=False, shade=False, smalllabel=True, size=c.get('tsz', 0),
               merges=[(0, 0, 2, 2), (0, 2, 1, 2), (1, 2, 1, 2), (2, 0, 2, 2), (2, 2, 1, 2), (3, 2, 1, 2)]))
    B.append(h(2, 'Particulars furnished by the shipper'))
    cargo = R.sample(CARGOS, 3)
    prow = [['Marks and numbers', 'No. of packages', 'Description of goods', 'Gross weight (kg)', 'Measurement (m3)']]
    tot = 0
    for i, cg in enumerate(cargo):
        w = R.randint(4, 38) * 1000 + R.randint(0, 9) * 10
        tot += w
        prow.append([f"{ship[:3].upper()}/{R.randint(100, 999)}\nNo. {i * 40 + 1}-{i * 40 + 40}", str(R.randint(12, 480)), f"{cg}\nShipper's load, stow and count", thousands(w), num(R.uniform(12, 220), 2)])
    B.append(T(prow, [1.1, 0.8, 2.4, 1, 1], grid=c['ts'], align=['l', 'r', 'l', 'r', 'r'], size=c.get('tsz', 0)))
    B.append(P("SHIPPED on board in apparent good order and condition, <b>unless otherwise stated</b>, the goods or packages specified above to be transported to the port of discharge named above, or so near thereto as the vessel can safely get and lie always afloat, and there to be delivered in the like good order and condition.", small=-0.5))
    B.append(P(f"<b>Freight:</b> {R.choice(['prepaid', 'collect'])}, as arranged. Number of original bills of lading: <b>{R.choice(['three (3)', 'one (1)'])}</b>. "
               f"Place and date of issue: {D['p1'].split(',')[0]}, {D['dstr']}.", small=-0.5))
    B.append(P("In witness whereof the Master or agent has signed the number of original bills of lading stated above, one of which being accomplished the others to stand void.", small=-0.5))
    B.append(T([['Signed for the Carrier', ''], ['Name', R.choice(['G. Whitcombe', 'L. Haddad'])]], [1, 2], grid=c['ts'], header=False, boldlabel=[0], shade=False))
    if c.get('terms'):
        if c.get('cb'):
            B.append(CB(2, newpage=True))
        B.append(h(2, 'Conditions of carriage (continued)'))
        for t in R.sample(BL_TERMS, c['terms']):
            B.append(LI(t, True, small=c.get('tsmall', -1.0), align='j'))
    return B, F, PR


def b_nor(R, c, D):
    B, F, PR = [], {}, {}
    h = lambda l, t: H(l, t, c['hh'])
    F.update(vessel_name=D['vessel'], imo_number=D['imo'], voyage_number=D['voy'], report_date=D['date'].isoformat())
    PR.update(vessel_name=D['vessel'], imo_number=D['imo'], voyage_number=D['voy'], report_date=D['dstr'])
    op = c.get('op', 'discharge')
    if c.get('ports'):
        F['port_of_discharge' if op == 'discharge' else 'port_of_loading'] = D['p1']
        PR['port_of_discharge' if op == 'discharge' else 'port_of_loading'] = D['p1']
    B.append(h(1, c['title']))
    B.append(P(f"<b>To:</b> {R.choice(COMPANIES)} (Charterers) and {R.choice(COMPANIES)} (Terminal)", tight=True))
    B.append(P(f"<b>From:</b> {D['master']}, Master of the vessel", tight=True))
    B.append(P(f"<b>Date:</b> {D['dstr']}", tight=True))
    B.append(P(f"<b>Voyage:</b> {D['voy']}", tight=True))
    port_lbl = 'Discharge port' if op == 'discharge' else 'Loading port'
    if c.get('ports'):
        B.append(P(f"<b>{port_lbl}:</b> {D['p1']}", tight=True))
    B.append(h(2, 'Notice of Readiness'))
    B.append(P(f"Dear Sirs, please be advised that the <b>M/V {D['vessel']}</b> (IMO number {D['imo']}) arrived at the customary anchorage at {D['p1'].split(',')[0]} at "
               f"{R.randint(0, 23):02d}{R.randint(0, 59):02d} hours local time and is, <b>in all respects, ready to {op}</b> in accordance with the terms of the charter party.", align=c.get('just')))
    B.append(P("The vessel's holds are clean, dry and free from residues of previous cargoes, and the vessel has all documents, certificates and free pratique in place. "
               "This notice is tendered <i>whether in berth or not, whether in port or not, whether in free pratique or not</i>, and whether customs cleared or not.", align=c.get('just')))
    B.append(h(2, 'Reservations'))
    items = ["Laytime shall commence in accordance with the <b>charter party terms</b> and not otherwise.",
             "Owners reserve all rights in respect of any delay to berthing caused by the terminal or Charterers.",
             "This notice is given <i>without prejudice</i> and shall not be taken to waive any claim for demurrage or detention.",
             "Please acknowledge receipt by signing and returning a copy of this notice <b>within office hours</b>."]
    for t in items[:c.get('ni', 4)]:
        B.append(LI(t, c.get('ordered', True)))
    if c.get('extra'):
        B.append(h(2, 'Vessel particulars'))
        B += kv(c, [('Length overall', f"{R.randint(180, 290)}.{R.randint(0, 9)} m"), ('Beam', f"{R.randint(28, 48)}.{R.randint(0, 9)} m"),
                    ('Summer deadweight', f"{thousands(R.randint(32, 98) * 1000 + R.randint(0, 9) * 100)} MT"), ('Flag', R.choice(['Panama', 'Liberia', 'Marshall Islands', 'Malta']))], ls='grid4')
    B.append(P(f"Yours faithfully, <b>{D['master']}</b>, Master"))
    B.append(T([['Received and accepted', 'Time', 'Name', 'Signature'], ['', '', '', '']], [1.6, 0.8, 1.2, 1.2], grid='full', header=True, shade=False))
    B.append(P("Notice accepted subject to the terms of the charter party.", small=-1))
    return B, F, PR


def b_cp(R, c, D):
    B, F, PR = [], {}, {}
    h = lambda l, t: H(l, t, c['hh'])
    F.update(vessel_name=D['vessel'], imo_number=D['imo'], report_date=D['date'].isoformat(), port_of_loading=D['p1'], port_of_discharge=D['p2'])
    PR.update(vessel_name=D['vessel'], imo_number=D['imo'], report_date=D['dstr'], port_of_loading=D['p1'], port_of_discharge=D['p2'])
    B.append(h(1, c['title']))
    B.append(P(f"Recap issued by {D['company']} on {D['dstr']}. <i>Subject to the terms and conditions of the main charter party</i>, "
               f"the following fixture has been agreed between Owners and Charterers.", align=c.get('just')))
    B.append(h(2, 'Main terms'))
    rows = [['Item', 'Agreed term'],
            ['Vessel', D['vessel']], ['IMO number', D['imo']], ['Load port', D['p1']], ['Discharge port', D['p2']],
            ['Cargo', f"{R.choice(CARGOS)}, {thousands(R.randint(15, 60) * 1000)} MT, 5% more or less in Owners' option"],
            ['Freight', f"USD {R.randint(14, 48)}.{R.randint(0, 9)}0 per MT FIOST, paid within {R.choice([3, 5])} banking days of completion of loading"],
            ['Laytime', 'As per the Clauses below, SHINC; reversible'],
            ['Law and arbitration', 'English law, London arbitration']]
    B.append(T(rows, [1, 3.4], grid=c['ts'], header=True, shade=c.get('shade', True)))
    B.append(h(2, 'Clauses'))
    for t in clauses_markup(R, c['nc']):
        B.append(LI(t, True, align=c.get('just')))
    if c.get('tbl2'):
        B.append(h(2, 'Rate summary'))
        rows = [['Cost item', 'Rate', 'Basis', 'Payable by']]
        items = [('Freight', 'USD 31.50 / MT', 'Per MT loaded, no discount', 'Charterers'), ('Demurrage', 'USD 18,000 / day', 'Pro rata, per laytime statement', 'Charterers'),
                 ('Despatch', 'USD 9,000 / day', 'Half demurrage rate on laytime saved', 'Owners'), ('Port costs, load', 'At cost', 'As per port disbursement account', 'Owners'),
                 ('Port costs, discharge', 'At cost', 'As per port disbursement account', 'Owners'), ('Bunker surcharge', 'USD 2.10 / MT', 'If VLSFO price exceeds the base index for the full voyage', 'Charterers'),
                 ('Canal and strait dues', 'At cost', 'Actual tolls on the shortest route', 'Charterers'), ('Cargo claims', 'n/a', 'Per Inter-Club New York Produce Exchange Agreement', 'As agreed')]
        items = items + [(a_ + ' (option B)', b_, c_, d_) for a_, b_, c_, d_ in items]
        for it in items[:c['tbl2']]:
            rows.append(list(it))
        B.append(T(rows, [1.4, 1.3, 2.6, 1.1], grid=c['ts'], size=c.get('tsz', 0)))
    B.append(P("<b>Brokers:</b> as per the main terms; recap prepared by the brokers' chartering desk. <i>Please confirm receipt and that all terms are correctly recorded.</i>", align=c.get('just')))
    return B, F, PR


def b_manifest(R, c, D):
    B, F, PR = [], {}, {}
    h = lambda l, t: H(l, t, c['hh'])
    F.update(vessel_name=D['vessel'], imo_number=D['imo'], voyage_number=D['voy'], report_date=D['date'].isoformat(), port_of_loading=D['p1'], port_of_discharge=D['p2'])
    PR.update(vessel_name=D['vessel'], imo_number=D['imo'], voyage_number=D['voy'], report_date=D['dstr'], port_of_loading=D['p1'], port_of_discharge=D['p2'])
    B.append(h(1, c['title']))
    B += kv(c, [(lab(c, 'vessel'), D['vessel']), (lab(c, 'imo'), D['imo']), (lab(c, 'voy'), D['voy']), ('Date', D['dstr']),
                ('Port of loading', D['p1']), ('Port of discharge', D['p2'])])
    B.append(h(2, 'Consignments'))
    rows = [['B/L No.', 'Shipper', 'Consignee', 'Description of goods', 'Pkgs', 'Gross weight (kg)']]
    tp, tk = 0, 0
    for i in range(c['rows']):
        pk, kg = R.randint(2, 640), R.randint(1, 60) * 1000 + R.randint(0, 99) * 10
        tp += pk
        tk += kg
        rows.append([f"MNF{R.randint(2600000, 2699999)}", R.choice(SHIPPERS), R.choice(CONSIGNEES), R.choice(CARGOS), str(pk), thousands(kg)])
    rows.append([f"TOTAL ({c['rows']} consignments)", '', '', '', thousands(tp), thousands(tk)])
    B.append(T(rows, [1.1, 1.5, 1.5, 2.1, 0.6, 1.1], grid=c['ts'], align=['l', 'l', 'l', 'l', 'r', 'r'], merges=[(len(rows) - 1, 0, 1, 4)], size=c.get('tsz', 0)))
    B.append(h(2, 'Special cargo notes'))
    for t in ["Consignments marked IMDG are stowed <b>on deck, clear of accommodation</b>, in accordance with the dangerous goods manifest.",
              "Temperature-controlled cargo is carried at <b>minus 18 degrees C</b> and monitored by the reefer engineer every four hours.",
              "<i>Weights are as declared by the shippers</i> and have not been verified by the carrier."]:
        B.append(LI(t, False))
    return B, F, PR


def b_psc(R, c, D):
    B, F, PR = [], {}, {}
    h = lambda l, t: H(l, t, c['hh'])
    F.update(vessel_name=D['vessel'], imo_number=D['imo'], report_date=D['date'].isoformat())
    PR.update(vessel_name=D['vessel'], imo_number=D['imo'], report_date=D['dstr'])
    B.append(h(1, c['title']))
    B.append(P(f"Report of inspection by the <b>{R.choice(['Harbour', 'Coastal', 'Maritime'])} State Control Office</b>, {D['p1']}", tight=True))
    pairs = [(lab(c, 'vessel'), D['vessel']), (lab(c, 'imo'), D['imo']), ('Date of inspection', D['dstr']), ('Type of inspection', R.choice(['Initial', 'More detailed', 'Concentrated campaign'])),
             ('Flag', R.choice(['Panama', 'Liberia', 'Malta', 'Marshall Islands'])), ('Classification society', R.choice(['Nordgate Register', 'Admiralty Class', 'Oriel Bureau']))]
    B += kv(c, pairs)
    B.append(h(2, 'Deficiencies recorded'))
    rows = [['No.', 'Code', 'Nature of deficiency', 'Action taken', 'Rectify']]
    for i, dd in enumerate(R.sample(PSC_DEFS, c['nd'])):
        rows.append([str(i + 1), dd[0], dd[1], dd[2], dd[3]])
    B.append(T(rows, [0.6, 0.75, 2.6, 2.3, 1.2], grid=c['ts'], align=['r', 'l', 'l', 'l', 'l'], size=c.get('tsz', 0)))
    B.append(h(2, 'Outcome'))
    B.append(P("The inspector concluded that the vessel <b>is not detained</b>. All deficiencies marked <i>Rectified before departure</i> were verified on board by the inspector "
               "and the master was informed of the remaining items and their time limits.", align=c.get('just')))
    B.append(h(2, 'Master\'s undertaking'))
    for t in ["The master undertakes to rectify the outstanding items within the stated period and to report completion to the <b>flag state and classification society</b>.",
              "Records of the rectification will be kept on board <i>and made available at the next inspection</i>.",
              "A copy of this report was handed to the master and the ship's agent."]:
        B.append(LI(t, c.get('ordered', False)))
    B.append(P(f"Acknowledged by <b>{D['master']}</b>, Master, on behalf of the vessel."))
    return B, F, PR


def b_sludge(R, c, D):
    B, F, PR = [], {}, {}
    h = lambda l, t: H(l, t, c['hh'])
    F.update(vessel_name=D['vessel'], imo_number=D['imo'], report_date=D['date'].isoformat())
    PR.update(vessel_name=D['vessel'], imo_number=D['imo'], report_date=D['dstr'])
    B.append(h(1, c['title']))
    B.append(P(f"Vessel: <b>{D['vessel']}</b>", tight=True))
    B.append(P(f"IMO number: {D['imo']}", tight=True))
    B.append(P(f"Date: {D['dstr']}", tight=True))
    B.append(CB(2))
    B.append(h(2, 'Tank status'))
    B.append(P("Soundings were taken at <b>0800 LT</b> by the second engineer. Tank capacities are at 100% and contents are corrected for trim and list.", ))
    rows = [['Tank', 'Capacity (m3)', 'Content (m3)', 'Filled (%)']]
    for tk, cap in [('Sludge tank', 14.0), ('Bilge holding tank', 22.5), ('Oily bilge tank', 18.0), ('Incinerator waste oil tank', 3.2), ('Leak oil tank', 1.8), ('Used lube oil tank', 8.4)]:
        ct = round(cap * R.uniform(0.15, 0.82), 1)
        rows.append([tk, num(cap, 1), num(ct, 1), f"{ct / cap * 100:.0f}"])
    B.append(T(rows, [1.8, 1, 1, 0.8], grid=c['ts'], align=['l', 'r', 'r', 'r'], size=c.get('tsz', 0)))
    B.append(h(2, 'Disposal during the stay'))
    for t in ["<b>6.0 m3</b> of sludge was transferred to a licensed shore reception barge, receipt number {rc}.".format(rc=R.randint(100000, 999999)),
              "The bilge water was processed through the <i>oily water separator</i>, and no overboard discharge occurred in port.",
              "The oil record book Part I was updated under code <b>C</b>, item 12.1, and signed by the chief engineer.",
              "The incinerator remained <i>out of service</i> in port, as required by the local regulations."]:
        B.append(LI(t, False))
    B.append(h(2, 'Oil record book entries'))
    rows = [['Code', 'Item', 'Description', 'Quantity (m3)']]
    for cd, it, ds in [('C', '12.1', 'Transfer of sludge to shore reception facility'), ('C', '11.1', 'Internal transfer to the sludge tank'),
                       ('D', '15.2', 'Processing of bilge water through the oily water separator'), ('E', '17.1', 'Collection of leak oil')]:
        rows.append([cd, it, ds, num(R.uniform(0.4, 7.5), 1)])
    B.append(T(rows, [0.75, 0.7, 2.4, 0.9], grid=c['ts'], align=['l', 'l', 'l', 'r'], size=c.get('tsz', 0)))
    B.append(h(2, 'Equipment status'))
    for t in ["The <b>oily water separator</b> and the 15 ppm alarm were tested before arrival and found satisfactory.",
              "The sludge pump was operated for 20 minutes against the shore connection; <i>no leakage at the flange</i>.",
              "The drip trays under the bunker manifold were emptied into the leak oil tank.",
              "The incinerator burner was cleaned, and the <b>stack temperature alarm</b> was verified by the electrician."]:
        B.append(LI(t, False))
    B.append(h(2, 'Statement'))
    B.append(P("The undersigned confirms that the quantities recorded above are correct <b>to the best of his knowledge</b> and are consistent with the entries in the oil record book. "
               "<i>No oily residues were discharged to the sea</i> during the period covered by this note.", align='j'))
    B.append(P("The facility's receipt and the sludge transfer log are attached to the vessel's copy of this note and will be retained on board for three years.", align='j'))
    B.append(h(2, 'Next planned disposal'))
    B.append(P("The next disposal is planned at <b>the next port of call</b>, where the agent has been asked to arrange a barge for approximately 8 m3 of sludge and 14 m3 of bilge water. "
               "The confirmation is awaited and will be communicated to the office when received.", align='j'))
    B.append(T([['Chief Engineer', ''], ['Name', D['chief']]], [1, 2], grid=c['ts'], header=False, boldlabel=[0], shade=False))
    return B, F, PR


# ---------------------------------------------------------------- document table
def S_(**k):
    return k


DOCS = [
    # ---- noon reports
    S_(id='noon-01', kind='noon report', origin='docx', b=b_noon, seed=101, font='Calibri', size=10, page='A4', m=(20, 20, 22, 18),
       hdr=('Tarnwick Marine Services - Fleet Operations', 'Form FO-12 Rev 3'), ftr=('', 'center'), pn='Page {p} of {n}', hcolor='1F3864',
       cfg=dict(title='NOON REPORT', ls='colon', ts='full', hh='style', df='dmy', cf='dm', fu='MT', n=2, company='Tarnwick Marine Services', vessel_print='Calder Venture', lv=0)),
    S_(id='noon-02', kind='noon report', origin='docx', b=b_noon, seed=102, font='Arial', size=9.5, page='Letter', m=(18, 18, 20, 18),
       hdr=None, ftr=('', 'right'), pn='{p} / {n}',
       cfg=dict(title='Daily Noon Position Report', ls='grid4', ts='none', hh='caps', df='long', cf='dash', fu='tonnes', n=4, company='Velmora Shipping S.A.', vessel_print='MISTRAL HARBOUR', lv=1, ports=True, olist=0, blist=3, xcol=True)),
    S_(id='noon-03', kind='noon report', origin='docx', b=b_noon, seed=103, font='Times New Roman', size=11, page='A4', m=(25, 25, 25, 22), scan=True,
       hdr=None, ftr=('', 'dash'), pn='- {p} -',
       cfg=dict(title='Noon Report (Position, Consumption, Remarks)', ls='sentence', ts='header', hh='bold', df='ord', cf='dms', fu='kg', n=7, company='Quillon Bulk Carriers Ltd', vessel_print='Orvane Spirit', lv=2, olist=4, just='j', bl=False)),
    S_(id='noon-04', kind='noon report', origin='reportlab', b=b_noon_log, seed=104, font='Verdana', size=8.5, page='A4', landscape=True, m=(15, 15, 18, 16),
       hdr=('Harrowgate Tankers Pte Ltd', 'Noon report and voyage performance log'), ftr=('', 'right'), pn='Page {p}', hcolor='7A1F1F',
       cfg=dict(title='NOON REPORT WITH PERFORMANCE LOG', ls='grid2', ts='rows', hh='style', df='iso', cf='dec', fu='MT', fd=3, n=2, rows=22, company='Harrowgate Tankers Pte Ltd', vessel_print='Tessaly Dawn', lv=3)),
    # ---- arrival / departure
    S_(id='arrdep-01', kind='arrival report', origin='docx', b=b_arrdep, seed=201, font='Cambria', size=10.5, page='A4', m=(22, 22, 22, 20),
       hdr=('Ostrander Lines GmbH', 'Arrival Report'), ftr=('Confidential - for operational use only', 'right'), pn='Page {p} of {n}', hcolor='2E5E4E',
       cfg=dict(title='ARRIVAL REPORT', sub='arr', ls='grid4', ts='rows', hh='style', df='upper', cf='pre', fu='MT', n=3, company='Ostrander Lines GmbH', vessel_print='Brannoch Pride', lv=1, merge=True, ports=True, ni=5)),
    S_(id='arrdep-02', kind='departure report', origin='reportlab', b=b_arrdep, seed=202, font='Arial', size=9, page='A4', m=(18, 18, 20, 18), scan=True,
       hdr=None, ftr=('Brevik-Sol Maritime AS', 'right'), pn='Page {p} of {n}',
       cfg=dict(title='Departure Report', sub='dep', ls='sentence', ts='full', hh='bold', df='long', cf='dm', fu='MT', n=0, company='Brevik-Sol Maritime AS', vessel_print='Kestrel Meridian', lv=2, ports=True, ni=3, ng=2)),
    S_(id='arrdep-03', kind='arrival/departure report', origin='docx', b=b_arrdep, seed=203, font='Georgia', size=10, page='A4', m=(20, 20, 20, 20),
       hdr=('Kaldera Navigation Co.', 'Port Call Report'), ftr=('', 'center'), pn='Page {p} of {n}',
       cfg=dict(title='ARRIVAL AND DEPARTURE REPORT', sub='both', ls='colon', ts='header', hh='caps', df='dmy', cf='plain', fu='mt', n=5, company='Kaldera Navigation Co.', vessel_print='Valdrin Express', lv=3, ordered=True, ni=5, ports=True, merge=True, just='j')),
    # ---- bunker delivery notes
    S_(id='bunker-01', kind='bunker delivery note', origin='reportlab', b=b_bunker, seed=301, font='Times New Roman', size=9.5, page='A4', m=(18, 18, 20, 18), scan=True,
       hdr=('Marrowby Bunkers Ltd', 'Bunker Delivery Note'), ftr=('', 'center'), pn='Page {p} of {n}',
       cfg=dict(title='BUNKER DELIVERY NOTE', ls='grid2', ts='full', hh='caps', df='dotted', cf='dm', fu='MT', company='Marrowby Bunkers Ltd', vessel_print='SOLMARA BAY', lv=0, np=3, totrow=True, ni=4, ordered=True, n=1)),
    S_(id='bunker-02', kind='bunker delivery note', origin='docx', b=b_bunker, seed=302, font='Segoe UI', size=9.5, page='A4', m=(20, 20, 18, 18),
       hdr=None, ftr=('Form BDN/2  -  keep on board for three years', 'right'), pn='{p}/{n}',
       cfg=dict(title='Bunker Delivery Receipt', ls='colon', ts='none', hh='bold', df='us', cf='dm', fu='MT', fd=3, company='Fenwick-Dale Charterers', vessel_print='Hollis Tern', lv=1, np=2, ni=4, ordered=True, n=1)),
    S_(id='bunker-03', kind='bunker delivery note', origin='docx', b=b_bunker, seed=303, font='Tahoma', size=10, page='Letter', m=(20, 20, 20, 20),
       hdr=('Pelagia Tern Ltd', 'MARPOL Annex VI'), ftr=('', 'center'), pn='Page {p} of {n}', hcolor='333333',
       cfg=dict(title='Marine Fuel Delivery Note', ls='grid4', ts='header', hh='style', df='iso', cf='dm', fu='MT', company='Pelagia Tern Ltd', vessel_print='Aurelian Quest', lv=2, np=3, ni=4, n=1, just='j')),
    # ---- statements of facts
    S_(id='sof-01', kind='statement of facts', origin='docx', b=b_sof, seed=401, font='Calibri', size=10, page='A4', m=(20, 20, 22, 20),
       hdr=('Sundar Coast Shipping', 'Statement of Facts'), ftr=('', 'center'), pn='Page {p} of {n}',
       cfg=dict(title='STATEMENT OF FACTS', ls='grid2', ts='full', hh='bold', df='long', cf='dm', company='Sundar Coast Shipping', vessel_print='Pelham Crest', lv=0, nev=24, merge=True, ports=True, op='loading', nr=3, notes=True)),
    S_(id='sof-02', kind='statement of facts', origin='reportlab', b=b_sof, seed=402, font='Georgia', size=10, page='A4', m=(22, 22, 22, 20), scan=True,
       hdr=None, ftr=('', 'right'), pn='Page {p} of {n}',
       cfg=dict(title='Statement of Facts', ls='colon', ts='header', hh='style', df='dmy', cf='dm', company='Corvane Maritime GmbH', vessel_print='Norwick Trader', lv=3, nev=16, ports=True, op='discharge', nr=3, notes=True, just='j')),
    S_(id='sof-03', kind='statement of facts', origin='docx', b=b_sof_list, seed=403, font='Arial', size=9.5, page='A4', m=(18, 18, 20, 18),
       hdr=('Helmsley Quay Agencies', 'Port Agent SOF'), ftr=('', 'center'), pn='Page {p} of {n}', hcolor='1F3864',
       cfg=dict(title='STATEMENT OF FACTS - DISCHARGE', ls='colon', ts='rows', hh='style', df='dotted', cf='dm', company='Helmsley Quay Agencies', vessel_print='Idun Meridian', lv=1)),
    # ---- bills of lading
    S_(id='bol-01', kind='bill of lading', origin='reportlab', b=b_bl, seed=501, font='Arial', size=8.5, page='A4', m=(15, 15, 16, 15), scan=True,
       hdr=None, ftr=('', 'center'), pn='Page {p} of {n}',
       cfg=dict(title='BILL OF LADING', ts='full', hh='caps', df='dmy', cf='dm', company='Norvik Gas Carriers', vessel_print='Lyra Fenwick', lv=0, tsz=0)),
    S_(id='bol-02', kind='bill of lading', origin='docx', b=b_bl, seed=502, font='Times New Roman', size=10, page='Letter', m=(20, 20, 20, 20),
       hdr=('Atlas-Rowe Chartering', 'Original - Negotiable'), ftr=('', 'center'), pn='Page {p} of {n}',
       cfg=dict(title='Combined Transport Bill of Lading', ts='full', hh='style', df='long', cf='dm', company='Atlas-Rowe Chartering', vessel_print='Corbin Star', lv=1, terms=12)),
    S_(id='bol-03', kind='bill of lading', origin='reportlab', b=b_bl, seed=503, font='Calibri', size=9.5, page='A4', m=(16, 16, 18, 16),
       hdr=('Wexcombe Port Services', 'Bill of Lading'), ftr=('', 'right'), pn='Page {p} of {n}',
       cfg=dict(title='BILL OF LADING FOR OCEAN TRANSPORT', ts='rows', hh='bold', df='iso', cf='dm', company='Wexcombe Port Services', vessel_print='Marisol Reach', lv=2, terms=20, cb=True, tsmall=0)),
    # ---- notices of readiness
    S_(id='nor-01', kind='notice of readiness', origin='docx', b=b_nor, seed=601, font='Garamond', size=12, page='A4', m=(25, 25, 25, 22),
       hdr=None, ftr=('', 'center'), pn='Page {p}',
       cfg=dict(title='NOTICE OF READINESS', ts='full', hh='caps', df='long', cf='dm', company='Ilvermorny Freight Ltd', vessel_print='Thessaly Crown', lv=3, ports=True, op='discharge', ni=4, ordered=True)),
    S_(id='nor-02', kind='notice of readiness', origin='reportlab', b=b_nor, seed=602, font='Trebuchet MS', size=10, page='Letter', m=(20, 20, 20, 18),
       hdr=('M/V Ambrose Falcon', 'Notice of Readiness'), ftr=('', 'center'), pn='Page {p} of {n}',
       cfg=dict(title='Notice of Readiness to Load', ts='header', hh='bold', df='ord', cf='dm', company='Dunmarra Offshore', vessel_print='Ambrose Falcon', lv=0, ports=True, op='load', ni=4, ordered=False, extra=True, just='j')),
    # ---- charter-party recaps
    S_(id='cprecap-01', kind='charter-party recap', origin='docx', b=b_cp, seed=701, font='Book Antiqua', size=10.5, page='A4', m=(22, 22, 22, 20),
       hdr=('Teschen Trading Co.', 'Fixture Recap'), ftr=('', 'center'), pn='Page {p} of {n}',
       cfg=dict(title='FIXTURE RECAP', ts='rows', hh='caps', df='dmy', cf='dm', company='Teschen Trading Co.', vessel_print='Wren Harbour', lv=0, nc=11, just='j', tbl2=12)),
    S_(id='cprecap-02', kind='charter-party recap', origin='reportlab', b=b_cp, seed=702, font='Palatino Linotype', size=10, page='A4', m=(20, 20, 20, 20), scan=True,
       hdr=None, ftr=('Oakhaven Marine Surveyors', 'right'), pn='Page {p} of {n}',
       cfg=dict(title='Charter Party Recap', ts='full', hh='bold', df='full', cf='dm', company='Oakhaven Marine Surveyors', vessel_print='Odalys Bay', lv=2, nc=12, tbl2=16, shade=True)),
    # ---- cargo manifests
    S_(id='manifest-01', kind='cargo manifest', origin='docx', b=b_manifest, seed=801, font='Calibri', size=9, page='A4', landscape=True, m=(15, 15, 18, 15),
       hdr=('Saltmarsh & Pike Ltd', 'Cargo Manifest'), ftr=('', 'right'), pn='Page {p} of {n}',
       cfg=dict(title='CARGO MANIFEST', ls='grid4', ts='full', hh='style', df='dotted', cf='dm', company='Saltmarsh & Pike Ltd', vessel_print='Sorrel Passage', lv=0, rows=58, tsz=0)),
    S_(id='manifest-02', kind='cargo manifest', origin='reportlab', b=b_manifest, seed=802, font='Arial', size=8.5, page='A4', m=(15, 15, 18, 15), scan=True,
       hdr=None, ftr=('', 'center'), pn='Page {p} of {n}',
       cfg=dict(title='Outward Cargo Manifest', ls='colon', ts='none', hh='bold', df='us', cf='dm', company='Zephyrine Logistics', vessel_print='Dunmore Grace', lv=1, rows=30)),
    # ---- PSC / sludge
    S_(id='psc-01', kind='port state control inspection report', origin='docx', b=b_psc, seed=901, font='Verdana', size=10, page='A4', m=(18, 18, 20, 18), scan=True,
       hdr=('Form PSC-3  /  Official use', ''), ftr=('', 'center'), pn='Page {p} of {n}', hcolor='1F3864',
       cfg=dict(title='Port State Control Inspection Report', ls='grid2', ts='full', hh='style', df='long', cf='dm', company='Brannock Agency Ltd', vessel_print='Kelvin Horizon', lv=0, nd=10, ordered=True, just='j')),
    S_(id='sludge-01', kind='sludge disposal note', origin='reportlab', b=b_sludge, seed=902, font='Candara', size=9.5, page='A4', m=(18, 18, 20, 18),
       hdr=('Lunaris Ship Management', 'Engine Department'), ftr=('', 'center'), pn='Page {p}', hcolor='555555', title_h=34,
       cfg=dict(title='OILY RESIDUE (SLUDGE) DISPOSAL NOTE', ts='rows', hh='caps', df='ord', cf='dm', company='Lunaris Ship Management', vessel_print='Vesper Anchorage', lv=0)),
]

# default seeds mapping from id to a stable per-document RNG
assert len(DOCS) == 24


def build_content(spec):
    R = random.Random(spec['seed'])
    c = dict(spec['cfg'])
    c.setdefault('company', 'Fleet Operations')
    D = common(R, c)
    blocks, F, PR = spec['b'](R, c, D)
    return blocks, F, PR, D


def make_spec_common(spec):
    return spec


def pn_strings(spec, n):
    if not spec.get('ftr') and not spec.get('pn'):
        return []
    if not spec.get('ftr'):
        return []
    return [spec['pn'].replace('{p}', str(p)).replace('{n}', str(n)) for p in range(1, n + 1)]


def furniture(spec, n):
    f = []
    if spec.get('hdr'):
        f += [x for x in spec['hdr'] if x]
    if spec.get('ftr'):
        if spec['ftr'][0]:
            f.append(spec['ftr'][0])
        f += pn_strings(spec, n)
    return f


def write_truth(spec, blocks, F, n, outdir):
    truth = {"id": spec['id'], "kind": spec['kind'], "origin": spec['origin'], "furniture": furniture(spec, n),
             "blocks": truth_blocks(blocks), "fields": F}
    (outdir / 'truth.json').write_text(json.dumps(truth, ensure_ascii=False, indent=1), encoding='utf-8')


# ---------------------------------------------------------------- scan
def make_scan(pdf, out, seed):
    import fitz
    from PIL import Image, ImageFilter
    import numpy as np
    R = random.Random(seed)
    src = fitz.open(str(pdf))
    dst = fitz.open()
    for page in src:
        pix = page.get_pixmap(dpi=200, colorspace=fitz.csGRAY)
        im = Image.frombytes('L', (pix.width, pix.height), pix.samples)
        ang = R.uniform(-0.7, 0.7)
        im = im.rotate(ang, resample=Image.BICUBIC, expand=False, fillcolor=255)
        im = im.filter(ImageFilter.GaussianBlur(R.uniform(0.5, 0.9)))
        a = np.asarray(im).astype(np.float32)
        rng = np.random.default_rng(R.randint(0, 10 ** 6))
        a = a + rng.normal(0, R.uniform(4, 8), a.shape)
        a = a * R.uniform(0.94, 1.0) + R.uniform(0, 6)
        im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), 'L')
        buf = io.BytesIO()
        im.save(buf, 'JPEG', quality=R.randint(45, 65))
        np_ = dst.new_page(width=page.rect.width, height=page.rect.height)
        np_.insert_image(np_.rect, stream=buf.getvalue())
    dst.save(str(out), deflate=True)
    dst.close()
    src.close()


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--only', default='')
    ap.add_argument('--no-word', action='store_true')
    a = ap.parse_args()
    only = set(x for x in a.only.split(',') if x)
    specs = [s for s in DOCS if not only or s['id'] in only]
    t0 = time.time()
    built = {}
    # pass 1: docx sources
    for s in specs:
        outdir = HERE / s['id']
        outdir.mkdir(exist_ok=True)
        blocks, F, PR, D = build_content(s)
        assert imo_ok(D['imo'])
        built[s['id']] = (blocks, F, PR)
        (HERE / '_work').mkdir(exist_ok=True)
        (HERE / '_work' / f"{s['id']}.fprint.json").write_text(json.dumps(PR, ensure_ascii=False), encoding='utf-8')
        if s['origin'] == 'docx':
            render_docx(s, blocks, outdir / 'doc.docx')
    # word export
    docx_specs = [s for s in specs if s['origin'] == 'docx']
    if docx_specs and not a.no_word:
        import pythoncom
        import win32com.client as wc
        pythoncom.CoInitialize()
        w = wc.DispatchEx('Word.Application')
        try:
            w.Visible = False
            w.DisplayAlerts = 0
            for s in docx_specs:
                p = (HERE / s['id'] / 'doc.docx').resolve()
                q = (HERE / s['id'] / 'doc.pdf').resolve()
                doc = w.Documents.Open(str(p), ReadOnly=True, AddToRecentFiles=False, Visible=False)
                try:
                    doc.ExportAsFixedFormat(str(q), 17)
                finally:
                    doc.Close(0)
        finally:
            w.Quit(0)
    import fitz
    for s in specs:
        outdir = HERE / s['id']
        blocks, F, PR = built[s['id']]
        pdf = outdir / 'doc.pdf'
        if s['origin'] == 'reportlab':
            n1 = render_rl(s, blocks, pdf, 0)
            n = render_rl(s, blocks, pdf, n1)
        else:
            with fitz.open(str(pdf)) as d:
                n = d.page_count
        write_truth(s, blocks, F, n, outdir)
        if s.get('scan'):
            make_scan(pdf, outdir / 'scan.pdf', s['seed'])
        elif (outdir / 'scan.pdf').exists():
            (outdir / 'scan.pdf').unlink()
        print(f"{s['id']:12s} {s['origin']:9s} pages={n} scan={'yes' if s.get('scan') else 'no'}", flush=True)
    print('done in', round(time.time() - t0, 1), 's')


if __name__ == '__main__':
    main()
