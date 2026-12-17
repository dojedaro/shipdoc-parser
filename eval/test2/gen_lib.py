"""Shared helpers for the held-out generator: markup, block constructors, data pools, renderers."""

import re
from pathlib import Path

# ---------------------------------------------------------------- markup / blocks
TAG = re.compile(r"</?[bi]>")


def parse_runs(s):
    runs, b, i, pos = [], False, False, 0
    for m in TAG.finditer(s):
        if m.start() > pos:
            runs.append([s[pos : m.start()], b, i])
        tag = m.group()
        on = not tag.startswith("</")
        if tag[-2] == "b":
            b = on
        else:
            i = on
        pos = m.end()
    if pos < len(s):
        runs.append([s[pos:], b, i])
    merged = []
    for t, bb, ii in runs:
        if not t:
            continue
        if merged and merged[-1][1] == bb and merged[-1][2] == ii:
            merged[-1][0] += t
        else:
            merged.append([t, bb, ii])
    return [{"t": t, "b": bb, "i": ii} for t, bb, ii in merged]


def S(s):
    return TAG.sub("", s)


def cell_text(x):
    return " ".join(p.strip() for p in x.split("\n") if p.strip())


def H(level, text, hint):
    return dict(type="heading", level=level, markup=text.upper() if hint == "caps" else text, hint=hint)


def P(markup, **kw):
    return dict(type="paragraph", markup=markup, **kw)


def LI(markup, ordered=False, **kw):
    return dict(type="list_item", markup=markup, ordered=ordered, **kw)


def T(rows, widths, grid="full", header=True, merges=(), align=None, size=0, shade=True, **kw):
    n = len(rows[0])
    assert all(len(r) == n for r in rows), rows
    assert len(widths) == n
    return dict(
        type="table",
        rows=rows,
        widths=widths,
        grid=grid,
        header=header,
        merges=list(merges),
        align=align or ["l"] * n,
        size=size,
        shade=shade,
        **kw,
    )


def CB(n, newpage=False):
    return dict(type="cols", n=n, newpage=newpage)


def PB():
    return dict(type="pagebreak")


def truth_blocks(blocks):
    out = []
    for b in blocks:
        t = b["type"]
        if t == "heading":
            out.append({"type": "heading", "level": b["level"], "runs": parse_runs(b["markup"])})
        elif t == "paragraph":
            out.append({"type": "paragraph", "runs": parse_runs(b["markup"])})
        elif t == "list_item":
            out.append({"type": "list_item", "ordered": b["ordered"], "runs": parse_runs(b["markup"])})
        elif t == "table":
            out.append({"type": "table", "rows": [[cell_text(c) for c in r] for r in b["rows"]]})
    return out


# ---------------------------------------------------------------- data helpers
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


def ordinal(n):
    return f"{n}{'th' if 11 <= n % 100 <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def fmt_date(d, f):
    m = MONTHS[d.month - 1]
    if f == "iso":
        return d.isoformat()
    if f == "dmy":
        return f"{d.day:02d} {m[:3]} {d.year}"
    if f == "long":
        return f"{m} {d.day}, {d.year}"
    if f == "dotted":
        assert d.day > 12
        return f"{d.day:02d}.{d.month:02d}.{d.year}"
    if f == "ord":
        return f"{ordinal(d.day)} {m} {d.year}"
    if f == "full":
        return f"{d.day} {m} {d.year}"
    if f == "upper":
        return f"{d.day:02d}-{m[:3].upper()}-{d.year}"
    if f == "slashmon":
        return f"{d.day:02d}/{m[:3]}/{d.year}"
    if f == "weekday":
        return f"{d.strftime('%A')} {d.day} {m} {d.year}"
    if f == "ymddot":
        return f"{d.year}.{d.month:02d}.{d.day:02d}"
    if f == "compact":
        return f"{d.day}{m[:3].upper()}{d.year}"
    if f == "us":
        return f"{m[:3]} {d.day}, {d.year}"
    raise ValueError(f)


def coord_str(deg, mn, hemi, lon, fmt):
    d = f"{deg:03d}" if lon else f"{deg:02d}"
    if fmt == "dm":
        return f"{d}\u00b0{mn:04.1f}'{hemi}"
    if fmt == "dash":
        return f"{d}-{mn:04.1f}{hemi}"
    if fmt == "dms":
        sec = int(round((mn - int(mn)) * 60))
        return f"{d}\u00b0{int(mn):02d}'{sec:02d}\"{hemi}"
    if fmt == "dec":
        return f"{deg + mn / 60:.4f}\u00b0 {hemi}"
    if fmt == "pre":
        return f"{hemi} {d}\u00b0 {mn:04.1f}'"
    if fmt == "dm2":
        return f"{d}\u00b0{mn:05.2f}' {hemi}"
    if fmt == "dsp":
        return f"{d} {mn:04.1f}{hemi}"
    if fmt == "dech":
        return f"{deg + mn / 60:.4f}\u00b0{hemi}"
    if fmt == "plain":
        return f"{d} {mn:04.1f} {hemi}"
    raise ValueError(fmt)


def imo_from(R):
    digs = [R.choice([8, 9])] + [R.randint(0, 9) for _ in range(5)]
    s = sum(d * (7 - i) for i, d in enumerate(digs))
    return "".join(map(str, digs)) + str(s % 10)


def imo_ok(s):
    return len(s) == 7 and sum(int(s[i]) * (7 - i) for i in range(6)) % 10 == int(s[6])


def num(v, nd=1):
    return f"{v:.{nd}f}"


def thousands(n):
    return f"{n:,}"


# ---------------------------------------------------------------- fonts
RL_FONTS = {
    "Arial": ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"),
    "Calibri": ("calibri.ttf", "calibrib.ttf", "calibrii.ttf", "calibriz.ttf"),
    "Times New Roman": ("times.ttf", "timesbd.ttf", "timesi.ttf", "timesbi.ttf"),
    "Georgia": ("georgia.ttf", "georgiab.ttf", "georgiai.ttf", "georgiaz.ttf"),
    "Verdana": ("verdana.ttf", "verdanab.ttf", "verdanai.ttf", "verdanaz.ttf"),
    "Trebuchet MS": ("trebuc.ttf", "trebucbd.ttf", "trebucit.ttf", "trebucbi.ttf"),
    "Segoe UI": ("segoeui.ttf", "segoeuib.ttf", "segoeuii.ttf", "segoeuiz.ttf"),
    "Candara": ("Candara.ttf", "Candarab.ttf", "Candarai.ttf", "Candaraz.ttf"),
    "Palatino Linotype": ("pala.ttf", "palab.ttf", "palai.ttf", "palabi.ttf"),
    "Corbel": ("corbel.ttf", "corbelb.ttf", "corbeli.ttf", "corbelz.ttf"),
    "Constantia": ("constan.ttf", "constanb.ttf", "constani.ttf", "constanz.ttf"),
}


def register_rl_fonts():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    for name, files in RL_FONTS.items():
        names = [name, name + "-B", name + "-I", name + "-BI"]
        for n, f in zip(names, files):
            pdfmetrics.registerFont(TTFont(n, str(Path("C:/Windows/Fonts") / f)))
        pdfmetrics.registerFontFamily(
            name, normal=names[0], bold=names[1], italic=names[2], boldItalic=names[3]
        )


# ---------------------------------------------------------------- docx renderer
def render_docx(spec, blocks, path):
    from docx import Document
    from docx.enum.section import WD_ORIENT, WD_SECTION
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Emu, Mm, Pt, RGBColor

    d = Document()
    d.core_properties.author = spec.get("author", "Fleet Operations")
    d.core_properties.title = spec["id"]
    sec = d.sections[0]
    pw, ph = (210, 297) if spec["page"] == "A4" else (215.9, 279.4)
    if spec.get("landscape"):
        pw, ph = ph, pw
        sec.orientation = WD_ORIENT.LANDSCAPE
    sec.page_width, sec.page_height = Mm(pw), Mm(ph)
    ml, mr, mt, mb = spec["m"]
    sec.left_margin, sec.right_margin, sec.top_margin, sec.bottom_margin = Mm(ml), Mm(mr), Mm(mt), Mm(mb)
    sec.header_distance = Mm(9)
    sec.footer_distance = Mm(9)
    tw_mm = pw - ml - mr
    gap_mm = 8
    font, size = spec["font"], spec["size"]

    def setfont(style, name, sz=None, bold=None, color=None, italic=None):
        f = style.font
        f.name = name
        if sz:
            f.size = Pt(sz)
        if bold is not None:
            f.bold = bold
        if italic is not None:
            f.italic = italic
        if color:
            f.color.rgb = RGBColor.from_string(color)
        rpr = style.element.get_or_add_rPr()
        rf = rpr.find(qn("w:rFonts"))
        for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
            rf.attrib.pop(qn(a), None)
        rf.set(qn("w:eastAsia"), name)
        rf.set(qn("w:cs"), name)

    normal = d.styles["Normal"]
    setfont(normal, font, size)
    normal.paragraph_format.space_after = Pt(spec.get("after", 5))
    normal.paragraph_format.space_before = Pt(0)
    normal.paragraph_format.line_spacing = spec.get("ls", 1.08)
    hfont = spec.get("hfont", font)
    for lvl, dsz in ((1, 6), (2, 2.5), (3, 1)):
        st = d.styles[f"Heading {lvl}"]
        setfont(st, hfont, size + dsz, True, spec.get("hcolor"), False)
        st.paragraph_format.space_before = Pt(10 if lvl > 1 else 4)
        st.paragraph_format.space_after = Pt(4)
        st.paragraph_format.keep_with_next = True
    for nm in ("List Bullet", "List Number"):
        d.styles[nm].paragraph_format.space_after = Pt(spec.get("after", 5) * 0.6)

    def hf_par(par, left, right, sz, rule):
        par.text = ""
        ps = par.paragraph_format
        ps.tab_stops.add_tab_stop(Emu(4680 * 635), WD_TAB_ALIGNMENT.CLEAR)
        ps.tab_stops.add_tab_stop(Emu(9360 * 635), WD_TAB_ALIGNMENT.CLEAR)
        ps.tab_stops.add_tab_stop(Mm(tw_mm), WD_TAB_ALIGNMENT.RIGHT)
        return ps

    def add_field(par, instr, sz):
        def mk(tp):
            r = par.add_run()
            r.font.size = Pt(sz)
            e = OxmlElement("w:fldChar")
            e.set(qn("w:fldCharType"), tp)
            r._r.append(e)
            return r

        mk("begin")
        r = par.add_run()
        r.font.size = Pt(sz)
        it = OxmlElement("w:instrText")
        it.set(qn("xml:space"), "preserve")
        it.text = f" {instr} "
        r._r.append(it)
        mk("separate")
        r = par.add_run("1")
        r.font.size = Pt(sz)
        mk("end")

    def border(par, where="bottom"):
        pPr = par._p.get_or_add_pPr()
        pb = OxmlElement("w:pBdr")
        e = OxmlElement(f"w:{where}")
        e.set(qn("w:val"), "single")
        e.set(qn("w:sz"), "4")
        e.set(qn("w:space"), "1")
        e.set(qn("w:color"), "808080")
        pb.append(e)
        pPr.append(pb)

    hsz = max(size - 2, 7)
    if spec.get("hdr"):
        l, r = spec["hdr"]
        p = sec.header.paragraphs[0]
        hf_par(p, l, r, hsz, True)
        rr = p.add_run(l + ("\t" + r if r else ""))
        rr.font.size = Pt(hsz)
        if spec.get("hdr_rule", True):
            border(p, "bottom")
    if spec.get("ftr"):
        fl, mode = spec["ftr"]
        p = sec.footer.paragraphs[0]
        hf_par(p, fl, "", hsz, False)
        if mode in ("center", "dash"):
            if fl:
                rr = p.add_run(fl)
                rr.font.size = Pt(hsz)
                p.add_run("\n")
                p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
        else:
            rr = p.add_run((fl or "") + "\t")
            rr.font.size = Pt(hsz)
        pn = spec["pn"]
        # split pn format into pieces around {p}/{n}
        for piece in re.split(r"(\{p\}|\{n\})", pn):
            if piece == "{p}":
                add_field(p, "PAGE", hsz)
            elif piece == "{n}":
                add_field(p, "NUMPAGES", hsz)
            elif piece:
                rr = p.add_run(piece)
                rr.font.size = Pt(hsz)

    cur_w = [tw_mm]
    after_table = [False]

    def add_runs(par, markup, bold_all=False, sz=None, italic_all=False):
        for r in parse_runs(markup):
            run = par.add_run(r["t"])
            if r["b"] or bold_all:
                run.bold = True
            if r["i"] or italic_all:
                run.italic = True
            if sz:
                run.font.size = Pt(sz)

    def start_par(par):
        if after_table[0]:
            par.paragraph_format.space_before = Pt(7)
            after_table[0] = False

    def shade(cell, color):
        tcPr = cell._tc.get_or_add_tcPr()
        sh = OxmlElement("w:shd")
        sh.set(qn("w:val"), "clear")
        sh.set(qn("w:color"), "auto")
        sh.set(qn("w:fill"), color)
        tcPr.append(sh)

    def cborder(cell, **kw):
        tcPr = cell._tc.get_or_add_tcPr()
        tb = tcPr.find(qn("w:tcBorders"))
        if tb is None:
            tb = OxmlElement("w:tcBorders")
            tcPr.append(tb)
        for side, sz in kw.items():
            e = OxmlElement(f"w:{side}")
            e.set(qn("w:val"), "single")
            e.set(qn("w:sz"), str(sz))
            e.set(qn("w:space"), "0")
            e.set(qn("w:color"), "666666")
            tb.append(e)

    def do_table(b):
        rows = b["rows"]
        nr, nc = len(rows), len(rows[0])
        t = d.add_table(rows=nr, cols=nc)
        t.autofit = False
        t.alignment = WD_TABLE_ALIGNMENT.LEFT
        if b["grid"] == "full":
            t.style = d.styles["Table Grid"]
        tblPr = t._tbl.tblPr
        lay = OxmlElement("w:tblLayout")
        lay.set(qn("w:type"), "fixed")
        tblPr.append(lay)
        tot = sum(b["widths"])
        wmm = [cur_w[0] * w / tot for w in b["widths"]]
        for ci, w in enumerate(wmm):
            t.columns[ci].width = Mm(w)
        tsz = size + b["size"]
        merged_nonorigin = set()
        for r, c, rs, cs in b["merges"]:
            for rr in range(r, r + rs):
                for cc in range(c, c + cs):
                    if (rr, cc) != (r, c):
                        merged_nonorigin.add((rr, cc))
        for ri, row in enumerate(rows):
            trPr = t.rows[ri]._tr.get_or_add_trPr()
            trPr.append(OxmlElement("w:cantSplit"))
            for ci, txt in enumerate(row):
                cell = t.cell(ri, ci)
                cell.width = Mm(wmm[ci])
                if (ri, ci) in merged_nonorigin:
                    continue
                parts = txt.split("\n") if txt else [""]
                for pi, part in enumerate(parts):
                    par = cell.paragraphs[0] if pi == 0 else cell.add_paragraph()
                    par.paragraph_format.space_before = Pt(1.5)
                    par.paragraph_format.space_after = Pt(1.5)
                    par.paragraph_format.line_spacing = 1.0
                    al = b["align"][ci]
                    par.alignment = {
                        "l": WD_ALIGN_PARAGRAPH.LEFT,
                        "r": WD_ALIGN_PARAGRAPH.RIGHT,
                        "c": WD_ALIGN_PARAGRAPH.CENTER,
                    }[al]
                    if part:
                        run = par.add_run(part)
                        run.font.size = Pt(
                            tsz - (1 if (b.get("smalllabel") and pi == 0 and len(parts) > 1) else 0)
                        )
                        if (
                            (b["header"] and ri == 0)
                            or (b.get("boldlabel") and ci in b["boldlabel"])
                            or (b.get("smalllabel") and pi == 0 and len(parts) > 1)
                        ):
                            run.bold = True if not b.get("smalllabel") else None
                            if b.get("smalllabel"):
                                run.italic = True
                if b["header"] and ri == 0 and b["shade"]:
                    shade(cell, "E4E4E4")
                if b["grid"] == "box":
                    kw = {}
                    if ri == 0:
                        kw["top"] = 10
                    if ri == nr - 1:
                        kw["bottom"] = 10
                    if ci == 0:
                        kw["left"] = 10
                    if ci == nc - 1:
                        kw["right"] = 10
                    if b["header"] and ri == 0:
                        kw["bottom"] = 5
                    if kw:
                        cborder(cell, **kw)
                if b["grid"] == "zebra" and ri > 0 and ri % 2 == 0:
                    shade(cell, "EFEFEF")
                if b["grid"] == "rows":
                    cborder(cell, bottom=4)
                elif b["grid"] == "header":
                    if ri == 0:
                        cborder(cell, top=8, bottom=6)
                    if ri == nr - 1:
                        cborder(cell, bottom=8)
        for r, c, rs, cs in b["merges"]:
            t.cell(r, c).merge(t.cell(r + rs - 1, c + cs - 1))
        after_table[0] = True

    list_open = [False]
    for b in blocks:
        ty = b["type"]
        if ty == "heading":
            lvl, hint = b["level"], b["hint"]
            if hint == "style":
                par = d.add_paragraph(style=f"Heading {lvl}")
                start_par(par)
                add_runs(par, b["markup"])
            else:
                par = d.add_paragraph()
                start_par(par)
                dsz = {1: 5, 2: 1.5, 3: 0}[lvl]
                add_runs(par, b["markup"], bold_all=True, sz=size + dsz)
                par.paragraph_format.space_before = Pt(10 if lvl > 1 else 2)
                par.paragraph_format.space_after = Pt(3)
                par.paragraph_format.keep_with_next = True
        elif ty == "paragraph":
            par = d.add_paragraph()
            start_par(par)
            if b.get("tight"):
                par.paragraph_format.space_after = Pt(1.5)
            if b.get("align") == "j":
                par.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            elif b.get("align") == "r":
                par.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            elif b.get("align") == "c":
                par.alignment = WD_ALIGN_PARAGRAPH.CENTER
            if b.get("indent"):
                par.paragraph_format.left_indent = Mm(b["indent"])
            add_runs(par, b["markup"], sz=(size + b["small"]) if b.get("small") else None)
        elif ty == "list_item":
            par = d.add_paragraph(style="List Number" if b["ordered"] else "List Bullet")
            start_par(par)
            if b.get("align") == "j":
                par.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            add_runs(par, b["markup"], sz=(size + b["small"]) if b.get("small") else None)
        elif ty == "table":
            do_table(b)
        elif ty == "pagebreak":
            d.add_page_break()
        elif ty == "cols":
            s2 = d.add_section(WD_SECTION.CONTINUOUS)
            sp = s2._sectPr
            cols = sp.find(qn("w:cols"))
            if cols is None:
                cols = OxmlElement("w:cols")
                sp.append(cols)
            cols.set(qn("w:num"), str(b["n"]))
            cols.set(qn("w:space"), str(int(gap_mm * 56.7)))
            cur_w[0] = tw_mm if b["n"] == 1 else (tw_mm - gap_mm) / 2
    d.save(str(path))


# ---------------------------------------------------------------- reportlab renderer
def render_rl(spec, blocks, path, total):
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
    from reportlab.lib.pagesizes import A4, landscape, letter
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        BaseDocTemplate,
        Frame,
        FrameBreak,
        NextPageTemplate,
        PageBreak,
        PageTemplate,
        Paragraph,
        Spacer,
        Table,
        TableStyle,
    )

    register_rl_fonts()
    font, size = spec["font"], spec["size"]
    ps = A4 if spec["page"] == "A4" else letter
    if spec.get("landscape"):
        ps = landscape(ps)
    W, Ht = ps
    ml, mr, mt, mb = [x * mm for x in spec["m"]]
    tw = W - ml - mr
    gap = 8 * mm
    colw = (tw - gap) / 2
    body_h = Ht - mt - mb
    lead = size * spec.get("lead", 1.25)
    after = spec.get("after", 5)
    hfont = spec.get("hfont", font)

    def fn(f, b=False, i=False):
        base = f if f in RL_FONTS else f
        if f not in RL_FONTS:
            return f
        return base + ("-BI" if b and i else "-B" if b else "-I" if i else "")

    body = ParagraphStyle("body", fontName=font, fontSize=size, leading=lead, spaceAfter=after)
    tight = ParagraphStyle("tight", parent=body, spaceAfter=1.5)
    just = ParagraphStyle("just", parent=body, alignment=TA_JUSTIFY)
    hcol = colors.HexColor("#" + spec["hcolor"]) if spec.get("hcolor") else colors.black

    def hstyle(lvl, hint):
        dsz = {1: 5, 2: 1.5, 3: 0}[lvl]
        if hint == "style":
            dsz = {1: 6, 2: 2.5, 3: 1}[lvl]
        sz = size + dsz
        fname = hfont if hint == "style" else font
        fname = fname + "-B" if fname in RL_FONTS else fname
        if fname == "Helvetica":
            fname = "Helvetica-Bold"
        return ParagraphStyle(
            f"h{lvl}{hint}",
            fontName=fname,
            fontSize=sz,
            leading=sz * 1.2,
            spaceBefore=(10 if lvl > 1 else 2),
            spaceAfter=4,
            keepWithNext=1,
            textColor=hcol if hint == "style" else colors.black,
        )

    def esc(s):
        return (
            s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            if not TAG.search(s)
            else re.sub(r"(?<!<)&", "&amp;", s)
        )

    def mk(markup):
        # escape everything except our own b/i tags
        parts = re.split(r"(</?[bi]>)", markup)
        return "".join(
            p if TAG.fullmatch(p) else p.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            for p in parts
        )

    def pageDeco(canvas, doc):
        canvas.saveState()
        hs = max(size - 2, 7)
        fnm = font if font in RL_FONTS else font
        canvas.setFont(fnm, hs)
        canvas.setFillColor(colors.black)
        p = doc.page
        if spec.get("hdr"):
            l, r = spec["hdr"]
            y = Ht - 11 * mm
            canvas.drawString(ml, y, l)
            if r:
                canvas.drawRightString(W - mr, y, r)
            if spec.get("hdr_rule", True):
                canvas.setStrokeColor(colors.grey)
                canvas.setLineWidth(0.5)
                canvas.line(ml, y - 3, W - mr, y - 3)
        if spec.get("ftr"):
            fl, mode = spec["ftr"]
            pn = spec["pn"].replace("{p}", str(p)).replace("{n}", str(total))
            y = 10 * mm
            if mode in ("center", "dash"):
                canvas.drawCentredString(W / 2, y, pn)
                if fl:
                    canvas.drawCentredString(W / 2, y + hs + 2, fl)
            else:
                canvas.drawString(ml, y, fl or "")
                canvas.drawRightString(W - mr, y, pn)
        canvas.restoreState()

    # frames and templates
    title_h = spec.get("title_h", 80) * mm / mm  # in mm
    templates = []
    uses_two = any(b["type"] == "cols" and b["n"] == 2 for b in blocks)
    first_cols = [b for b in blocks if b["type"] == "cols"]
    mixed = bool(first_cols and first_cols[0].get("newpage"))
    one = Frame(ml, mb, tw, body_h, id="one", leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
    if not uses_two:
        templates.append(PageTemplate(id="one", frames=[one], onPage=pageDeco))
    else:
        th = title_h * mm
        cA = Frame(
            ml, mb, colw, body_h, id="cA", leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0
        )
        cB = Frame(
            ml + colw + gap,
            mb,
            colw,
            body_h,
            id="cB",
            leftPadding=0,
            rightPadding=0,
            topPadding=0,
            bottomPadding=0,
        )
        if mixed:
            templates.append(PageTemplate(id="one", frames=[one], onPage=pageDeco))
        else:
            tF = Frame(
                ml, Ht - mt - th, tw, th, id="t", leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0
            )
            cA1 = Frame(
                ml,
                mb,
                colw,
                body_h - th,
                id="cA1",
                leftPadding=0,
                rightPadding=0,
                topPadding=0,
                bottomPadding=0,
            )
            cB1 = Frame(
                ml + colw + gap,
                mb,
                colw,
                body_h - th,
                id="cB1",
                leftPadding=0,
                rightPadding=0,
                topPadding=0,
                bottomPadding=0,
            )
            templates.append(PageTemplate(id="first", frames=[tF, cA1, cB1], onPage=pageDeco))
        templates.append(PageTemplate(id="two", frames=[cA, cB], onPage=pageDeco))

    story = []
    if uses_two and not mixed:
        story.append(NextPageTemplate("two"))
    cur_w = tw
    ordn = 0
    for b in blocks:
        ty = b["type"]
        if ty != "list_item":
            ordn = 0
        if ty == "heading":
            story.append(Paragraph(mk(b["markup"]), hstyle(b["level"], b["hint"])))
        elif ty == "paragraph":
            st = tight if b.get("tight") else (just if b.get("align") == "j" else body)
            if b.get("align") in ("r", "c"):
                st = ParagraphStyle("al", parent=body, alignment=TA_RIGHT if b["align"] == "r" else TA_CENTER)
            if b.get("indent") or b.get("small"):
                st = ParagraphStyle(
                    "ind",
                    parent=st,
                    leftIndent=(b.get("indent") or 0) * mm,
                    fontSize=size + b.get("small", 0),
                    leading=(size + b.get("small", 0)) * 1.25,
                )
            story.append(Paragraph(mk(b["markup"]), st))
        elif ty == "list_item":
            if b["ordered"]:
                ordn += 1
                bt = f"{ordn}."
            else:
                bt = "\u2022"
            sz = size + b.get("small", 0)
            st = ParagraphStyle(
                "li",
                parent=just if b.get("align") == "j" else body,
                leftIndent=16,
                bulletIndent=3,
                fontSize=sz,
                leading=sz * 1.25,
                spaceAfter=after * 0.6,
                bulletFontName=font,
                bulletFontSize=sz,
            )
            story.append(Paragraph(mk(b["markup"]), st, bulletText=bt))
        elif ty == "table":
            tsz = size + b["size"]
            cst = ParagraphStyle("cell", fontName=font, fontSize=tsz, leading=tsz * 1.2)
            tot = sum(b["widths"])
            cws = [cur_w * w / tot for w in b["widths"]]
            data = []
            for ri, row in enumerate(b["rows"]):
                out = []
                for ci, txt in enumerate(row):
                    al = {"l": TA_LEFT, "r": TA_RIGHT, "c": TA_CENTER}[b["align"][ci]]
                    st = ParagraphStyle("c", parent=cst, alignment=al)
                    parts = txt.split("\n") if txt else [""]
                    html = ""
                    for pi, part in enumerate(parts):
                        h = part.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                        if b.get("smalllabel") and pi == 0 and len(parts) > 1:
                            h = f'<i><font size="{tsz - 1}">{h}</font></i>'
                        elif (b["header"] and ri == 0) or (b.get("boldlabel") and ci in b["boldlabel"]):
                            h = f"<b>{h}</b>"
                        html += ("<br/>" if pi else "") + h
                    out.append(Paragraph(html, st))
                data.append(out)
            tbl = Table(data, colWidths=cws, repeatRows=0)
            cmds = [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 2.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
            ]
            nr = len(data)
            if b["grid"] == "full":
                cmds.append(("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#444444")))
            elif b["grid"] == "rows":
                cmds.append(("LINEBELOW", (0, 0), (-1, -1), 0.4, colors.HexColor("#777777")))
            elif b["grid"] == "box":
                cmds.append(("BOX", (0, 0), (-1, -1), 1.0, colors.black))
                if b["header"]:
                    cmds.append(("LINEBELOW", (0, 0), (-1, 0), 0.5, colors.black))
            elif b["grid"] == "zebra":
                cmds.append(("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#EFEFEF")]))
            elif b["grid"] == "header":
                cmds += [
                    ("LINEABOVE", (0, 0), (-1, 0), 1.0, colors.black),
                    ("LINEBELOW", (0, 0), (-1, 0), 0.6, colors.black),
                    ("LINEBELOW", (0, nr - 1), (-1, nr - 1), 1.0, colors.black),
                ]
            if b["header"] and b["shade"]:
                cmds.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E4E4E4")))
            for r, c, rs, cs in b["merges"]:
                cmds.append(("SPAN", (c, r), (c + cs - 1, r + rs - 1)))
            tbl.setStyle(TableStyle(cmds))
            story.append(tbl)
            story.append(Spacer(1, 7))
        elif ty == "pagebreak":
            story.append(PageBreak())
        elif ty == "cols":
            if b["n"] == 2:
                if b.get("newpage"):
                    story.append(NextPageTemplate("two"))
                    story.append(PageBreak())
                else:
                    story.append(FrameBreak())
                cur_w = colw
            else:
                cur_w = tw
    dt = BaseDocTemplate(
        str(path),
        pagesize=ps,
        pageTemplates=templates,
        leftMargin=ml,
        rightMargin=mr,
        topMargin=mt,
        bottomMargin=mb,
        title=spec["id"],
        author=spec.get("author", "Fleet Operations"),
    )
    dt.build(story)
    return dt.page
