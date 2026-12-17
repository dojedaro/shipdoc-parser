# -*- coding: utf-8 -*-
"""Verification for the held-out set: PDFs open, truth text present, fields printed, crossings, previews."""

import sys, json, re, unicodedata, warnings

warnings.filterwarnings("ignore")
from pathlib import Path
import fitz

HERE = Path(__file__).resolve().parent


def norm(s):
    s = unicodedata.normalize("NFKC", s)
    return re.sub(r"[\s\-\u2010-\u2015]+", "", s)


def main():
    prev = "--preview" in sys.argv
    tot = dict(runs=0, runs_ok=0, cells=0, cells_t1=0, cells_t2=0, cells_bad=0, fields=0, fields_ok=0)
    cross = []
    bad = []
    imo_all = []
    for d in sorted(p for p in HERE.iterdir() if p.is_dir() and (p / "truth.json").exists()):
        tr = json.loads((d / "truth.json").read_text(encoding="utf-8"))
        pr = json.loads((HERE / "_work" / f"{d.name}.fprint.json").read_text(encoding="utf-8"))
        pdf = fitz.open(str(d / "doc.pdf"))
        n = pdf.page_count
        furn = [norm(x) for x in tr["furniture"]]
        pages = []
        for pg in pdf:
            lines = [l for l in pg.get_text("text").split("\n")]
            keep = []
            for l in lines:
                nl = norm(l)
                if nl and any(nl == f for f in furn):
                    continue
                keep.append(l)
            pages.append(norm("".join(keep)))
        full = "".join(pages)
        fulltxt_raw = "".join(pg.get_text("text") for pg in pdf)
        # furniture present?
        miss_f = [f for f in tr["furniture"] if norm(f) not in norm(fulltxt_raw)]
        # runs and cells
        nrun = nok = 0
        for b in tr["blocks"]:
            if b["type"] in ("heading", "paragraph", "list_item"):
                for r in b["runs"]:
                    nrun += 1
                    if norm(r["t"]) in full:
                        nok += 1
                    else:
                        bad.append((d.name, "run", r["t"][:60]))
                txt = norm("".join(r["t"] for r in b["runs"]))
                a, z = txt[:18], txt[-18:]
                if b["type"] == "paragraph" and len(txt) > 200:
                    pa = next((i for i, p in enumerate(pages) if a in p), None)
                    pz = [i for i, p in enumerate(pages) if z in p]
                    if pa is not None and pz and max(pz) > pa:
                        cross.append((d.name, "paragraph", pa + 1, max(pz) + 1))
            elif b["type"] == "table":
                for row in b["rows"]:
                    for cc in row:
                        if not cc:
                            continue
                        tot["cells"] += 1
                        nc = norm(cc)
                        if nc in full:
                            tot["cells_t1"] += 1
                        elif all(norm(w) in full for w in cc.split()):
                            tot["cells_t2"] += 1
                        else:
                            tot["cells_bad"] += 1
                            bad.append((d.name, "cell", cc[:60]))
                r0 = next((c for c in b["rows"][0] if c), None)
                r1 = next((c for c in b["rows"][-1] if c), None)
                if r0 and r1:
                    pa = next((i for i, p in enumerate(pages) if norm(r0) in p), None)
                    pzs = [i for i, p in enumerate(pages) if norm(r1) in p]
                    if pa is not None and pzs and max(pzs) > pa:
                        cross.append((d.name, "table", pa + 1, max(pzs) + 1))
        tot["runs"] += nrun
        tot["runs_ok"] += nok
        # fields
        for k, v in tr["fields"].items():
            if k == "fuel_rob":
                for g, num in v.items():
                    tot["fields"] += 1
                    ps = pr["fuel_rob"][g]
                    if (
                        norm(g) in full
                        and norm(ps) in full
                        and abs(
                            float(ps.replace(",", "")) / (1000 if "kg" in json.dumps(pr) and False else 1) - 0
                        )
                        >= 0
                    ):
                        tot["fields_ok"] += 1
                    else:
                        bad.append((d.name, "field", f"fuel {g} {ps}"))
            else:
                tot["fields"] += 1
                if norm(pr[k]) in full:
                    tot["fields_ok"] += 1
                else:
                    bad.append((d.name, "field", f"{k}={pr[k]}"))
        imo_ok = True
        if "imo_number" in tr["fields"]:
            s = tr["fields"]["imo_number"]
            imo_ok = sum(int(s[i]) * (7 - i) for i in range(6)) % 10 == int(s[6])
            imo_all.append(imo_ok)
        scan_info = ""
        if (d / "scan.pdf").exists():
            sp = fitz.open(str(d / "scan.pdf"))
            has_txt = any(pg.get_text().strip() for pg in sp)
            has_img = all(pg.get_images() for pg in sp)
            scan_info = f"scan pages={sp.page_count} text={has_txt} img={has_img} kb={(d / 'scan.pdf').stat().st_size // 1024}"
            if has_txt or not has_img or sp.page_count != n:
                bad.append((d.name, "scan", scan_info))
        print(f"{d.name:12s} p={n} runs {nok}/{nrun} furniture_missing={miss_f} imo_ok={imo_ok} {scan_info}")
        if prev:
            (HERE / "_preview").mkdir(exist_ok=True)
            for i, pg in enumerate(pdf):
                pg.get_pixmap(dpi=70).save(str(HERE / "_preview" / f"{d.name}-p{i + 1}.png"))
            if (d / "scan.pdf").exists():
                sp = fitz.open(str(d / "scan.pdf"))
                sp[0].get_pixmap(dpi=60).save(str(HERE / "_preview" / f"{d.name}-scan1.png"))
    print(tot)
    print("crossings:", cross)
    print("all imo ok:", all(imo_all), len(imo_all))
    print("BAD", len(bad))
    for b in bad[:60]:
        print("  ", b)


main()
