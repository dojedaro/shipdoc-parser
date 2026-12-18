# -*- coding: utf-8 -*-
"""Generator for the hidden test set eval/test3 (24 fictional shipping documents).

Usage:  python generate.py            build documents, truth, scans
        python generate.py verify     run the self-checks
        python generate.py png DIR    render pages to PNG sheets in DIR for eyeballing
All entities (ships, people, companies) are invented. IMO numbers carry valid check digits.
"""
import os, re, io, sys, json, datetime as dt
from xml.sax.saxutils import escape
from reportlab.lib.pagesizes import A4, letter
from reportlab.platypus import (BaseDocTemplate, PageTemplate, Frame, Paragraph, Table, TableStyle,
                                Spacer, PageBreak, HRFlowable, CondPageBreak)
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT, TA_JUSTIFY
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.fonts import addMapping

BASE = os.path.dirname(os.path.abspath(__file__))
WF = 'C:/Windows/Fonts/'

# ------------------------------------------------------------------ fonts
FAM = {'Helvetica': ('Helvetica', 'Helvetica-Bold'), 'Times-Roman': ('Times-Roman', 'Times-Bold'),
       'Courier': ('Courier', 'Courier-Bold')}


def _reg(name, files):
    try:
        for suffix, f in zip(('', '-B', '-I', '-BI'), files):
            pdfmetrics.registerFont(TTFont(name + suffix, WF + f))
        addMapping(name, 0, 0, name); addMapping(name, 1, 0, name + '-B')
        addMapping(name, 0, 1, name + '-I'); addMapping(name, 1, 1, name + '-BI')
        FAM[name] = (name, name + '-B')
    except Exception:
        FAM[name] = FAM['Helvetica']


_reg('Arial', ('arial.ttf', 'arialbd.ttf', 'ariali.ttf', 'arialbi.ttf'))
_reg('Calibri', ('calibri.ttf', 'calibrib.ttf', 'calibrii.ttf', 'calibriz.ttf'))
_reg('Georgia', ('georgia.ttf', 'georgiab.ttf', 'georgiai.ttf', 'georgiaz.ttf'))
_reg('Verdana', ('verdana.ttf', 'verdanab.ttf', 'verdanai.ttf', 'verdanaz.ttf'))
_reg('Tahoma', ('tahoma.ttf', 'tahomabd.ttf', 'tahoma.ttf', 'tahomabd.ttf'))
_reg('Consolas', ('consola.ttf', 'consolab.ttf', 'consolai.ttf', 'consolaz.ttf'))
_reg('SegoeUI', ('segoeui.ttf', 'segoeuib.ttf', 'segoeuii.ttf', 'segoeuiz.ttf'))
_reg('Trebuchet', ('trebuc.ttf', 'trebucbd.ttf', 'trebucit.ttf', 'trebucbi.ttf'))
_reg('TNR', ('times.ttf', 'timesbd.ttf', 'timesi.ttf', 'timesbi.ttf'))
_reg('Candara', ('Candara.ttf', 'Candarab.ttf', 'Candarai.ttf', 'Candaraz.ttf'))
_reg('CourierNew', ('cour.ttf', 'courbd.ttf', 'couri.ttf', 'courbi.ttf'))


# ------------------------------------------------------------------ helpers
def imo(six):
    s = str(six)
    assert len(s) == 6
    return s + str(sum(int(c) * w for c, w in zip(s, [7, 6, 5, 4, 3, 2])) % 10)


def imo_ok(x):
    x = str(x)
    return len(x) == 7 and x.isdigit() and sum(int(c) * w for c, w in zip(x[:6], [7, 6, 5, 4, 3, 2])) % 10 == int(x[6])


def date(y, m, d):
    return dt.date(y, m, d)


MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
MONF = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October',
        'November', 'December']
DAYF = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']


def ordn(n):
    return str(n) + ('th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th'))


def dfmt(d, style):
    return {
        'dmy': f"{d.day} {MON[d.month-1]} {d.year}",
        'dMy-': f"{d.day:02d}-{MON[d.month-1]}-{d.year}",
        'long': f"{d.day} {MONF[d.month-1]} {d.year}",
        'ordlong': f"{ordn(d.day)} {MONF[d.month-1]} {d.year}",
        'us': f"{MONF[d.month-1]} {d.day}, {d.year}",
        'iso': d.isoformat(),
        'dot': f"{d.day:02d}.{d.month:02d}.{d.year}",
        'slash': f"{d.day:02d}/{d.month:02d}/{d.year}",
        'slash2': f"{d.day:02d}/{d.month:02d}/{str(d.year)[2:]}",
        'tlx': f"{d.day:02d}{MON[d.month-1].upper()}{d.year}",
        'tlx2': f"{d.day:02d}{MON[d.month-1].upper()}{str(d.year)[2:]}",
        'wd': f"{DAYF[d.weekday()]}, {d.day} {MONF[d.month-1]} {d.year}",
        'wds': f"{DAYF[d.weekday()][:3]}, {d.day} {MON[d.month-1]} {d.year}",
        'wdus': f"{DAYF[d.weekday()]}, {MONF[d.month-1]} {d.day}, {d.year}",
        'ymd/': f"{d.year}/{d.month:02d}/{d.day:02d}",
        'mdy': f"{d.month:02d}/{d.day:02d}/{d.year}",
    }[style]


def n1(x, nd=1, comma=False, thou=False):
    s = f"{x:,.{nd}f}" if thou else f"{x:.{nd}f}"
    if comma:
        s = s.replace(',', '#').replace('.', ',').replace('#', '.')
    return s


# ------------------------------------------------------------------ run markup  **bold**  ~~italic~~
RUNRE = re.compile(r'(\*\*.+?\*\*|~~.+?~~)')


def parse_runs(text, base_b=False, base_i=False):
    runs = []
    for part in RUNRE.split(text):
        if not part:
            continue
        if part.startswith('**'):
            runs.append({"t": part[2:-2], "b": True, "i": base_i})
        elif part.startswith('~~'):
            runs.append({"t": part[2:-2], "b": base_b, "i": True})
        else:
            runs.append({"t": part, "b": base_b, "i": base_i})
    return runs


def runs_xml(runs):
    out = ''
    for r in runs:
        t = escape(r['t'])
        if r['b']:
            t = '<b>' + t + '</b>'
        if r['i']:
            t = '<i>' + t + '</i>'
        out += t
    return out


def plain(text):
    return ''.join(r['t'] for r in parse_runs(text))


AL = {'l': TA_LEFT, 'c': TA_CENTER, 'r': TA_RIGHT, 'j': TA_JUSTIFY}


def flat(mks):
    out = []
    for m in mks:
        r = m()
        if isinstance(r, list):
            out.extend(r)
        else:
            out.append(r)
    return out


# ------------------------------------------------------------------ document builder
class Doc:
    def __init__(s, id, kind, font='Helvetica', size=10, lead=None, page=A4, margins=(54, 54, 66, 64),
                 hdr=None, ftr=None, pageno=None, pn_pos='center', furn_font=None, furn_size=7.5,
                 furn_color=colors.Color(.4, .4, .4), align='l', color=colors.black, hcolor=None,
                 hdr_rule=True, ftr_rule=False, gridc=colors.Color(.45, .45, .45), hbg=colors.Color(.88, .9, .93),
                 lbg=colors.Color(.93, .93, .93), paper=None):
        s.id, s.kind, s.font = id, kind, FAM[font][0]
        s.fontB = FAM[font][1]
        s.size, s.lead = size, lead or size * 1.25
        s.page, s.m = page, margins
        s.hdr, s.ftr, s.pageno, s.pn_pos = hdr, ftr, pageno, pn_pos
        s.furn_font = FAM[furn_font][0] if furn_font else s.font
        s.furn_size, s.furn_color = furn_size, furn_color
        s.align, s.color, s.hcolor = AL[align], color, hcolor
        s.hdr_rule, s.ftr_rule = hdr_rule, ftr_rule
        s.gridc, s.hbg, s.lbg = gridc, hbg, lbg
        s.W = page[0] - margins[0] - margins[1]
        s.curW = s.W
        s.items, s.cur, s._stack = [], None, []
        s.cur = s.items
        s.blocks, s.fields, s.extra, s.N = [], {}, [], 1
        s.furn = []

    # -- plumbing
    def _add(s, mk):
        s.cur.append(mk)

    def begin(s, w):
        w = w * s.curW if w <= 1.01 else w
        s._stack.append((s.cur, s.curW))
        s.cur, s.curW = [], w - 12
        return w

    def end(s, w):
        lst = s.cur
        s.cur, s.curW = s._stack.pop()
        return (lst, w)

    def place(s, cols, pad=6, boxes=False, valign='TOP', gap=0, bg=None):
        widths = [c[1] for c in cols]
        mks = [c[0] for c in cols]

        def mk():
            row = [flat(m) for m in mks]
            t = Table([row], colWidths=widths)
            ts = [('VALIGN', (0, 0), (-1, -1), valign), ('LEFTPADDING', (0, 0), (-1, -1), pad),
                  ('RIGHTPADDING', (0, 0), (-1, -1), pad), ('TOPPADDING', (0, 0), (-1, -1), pad),
                  ('BOTTOMPADDING', (0, 0), (-1, -1), pad)]
            if boxes:
                ts.append(('BOX', (0, 0), (-1, -1), 0.8, s.gridc))
                ts.append(('INNERGRID', (0, 0), (-1, -1), 0.8, s.gridc))
            if bg is not None:
                ts.append(('BACKGROUND', (0, 0), (-1, -1), bg))
            t.setStyle(TableStyle(ts))
            return t
        s._add(mk)

    def st(s, name, **kw):
        base = dict(fontName=s.font, fontSize=s.size, leading=s.lead, textColor=s.color, alignment=s.align)
        base.update(kw)
        return ParagraphStyle(name, **base)

    def f(s, **kw):
        s.fields.update(kw)

    # -- content
    def h(s, level, text, size=None, align='l', color=None, before=None, after=None, rule=False, bold=True,
          font=None):
        size = size or {1: s.size + 6, 2: s.size + 3, 3: s.size + 1}[level]
        runs = parse_runs(text, base_b=bold)
        s.blocks.append({"type": "heading", "level": level, "runs": runs})
        before = {1: 4, 2: 8, 3: 6}[level] if before is None else before
        after = {1: 4, 2: 3, 3: 2}[level] if after is None else after
        fnt = (FAM[font][1] if bold else FAM[font][0]) if font else (s.fontB if bold else s.font)

        def mk():
            stl = s.st('h%d' % level, fontName=fnt, fontSize=size, leading=size * 1.2, alignment=AL[align],
                       textColor=color or s.hcolor or s.color, spaceBefore=before, spaceAfter=after)
            out = [Paragraph(runs_xml(runs), stl)]
            if rule:
                out.append(HRFlowable(width='100%', thickness=0.8, color=color or s.hcolor or s.color,
                                      spaceBefore=1, spaceAfter=4))
            return out
        s._add(mk)

    def p(s, text, size=None, align=None, font=None, color=None, before=0, after=4, left=0, right=0, bold=False,
          italic=False, lead=None):
        runs = parse_runs(text, base_b=bold, base_i=italic)
        s.blocks.append({"type": "paragraph", "runs": runs})
        sz = size or s.size

        def mk():
            stl = s.st('p', fontSize=sz, leading=lead or (sz * 1.25 if size else s.lead),
                       alignment=AL[align] if align else s.align, textColor=color or s.color,
                       spaceBefore=before, spaceAfter=after, leftIndent=left, rightIndent=right,
                       fontName=(FAM[font][0] if font else s.font))
            return Paragraph(runs_xml(runs), stl)
        s._add(mk)

    def li(s, items, ordered=False, bullet='\u2022', size=None, indent=16, after=2, numfmt='{k}.'):
        sz = size or s.size
        for k, it in enumerate(items, 1):
            runs = parse_runs(it)
            s.blocks.append({"type": "list_item", "ordered": ordered, "runs": runs})
            bt = numfmt.format(k=k, a=chr(96 + k)) if ordered else bullet
            s.extra.append(bt)

            def mk(runs=runs, bt=bt):
                stl = s.st('li', fontSize=sz, leading=sz * 1.25, leftIndent=indent, bulletIndent=2, spaceAfter=after)
                return Paragraph(runs_xml(runs), stl, bulletText=bt)
            s._add(mk)

    def tbl(s, rows, widths=None, kind='ruled', hdr=True, size=None, align=None, font=None, span=None, lcols=(),
            pad=3, zebra=False, valign='MIDDLE', color=None, after=6, before=0, hbg=None, bold_cols=(), minh=None):
        rows = [list(r) for r in rows]
        ncol = max(len(r) for r in rows)
        for r in rows:
            r += [''] * (ncol - len(r))
        s.blocks.append({"type": "table", "rows": [[plain(c) for c in r] for r in rows]})
        W = s.curW
        if widths is None:
            cw = [W / ncol] * ncol
        elif sum(widths) <= 1.01:
            cw = [w * W for w in widths]
        else:
            cw = list(widths)
        sz = size or s.size - 1
        fnt = FAM[font][0] if font else s.font
        al = align or ['l'] * ncol

        def mk():
            cs = [ParagraphStyle('c%d' % i, fontName=fnt, fontSize=sz, leading=sz * 1.22, alignment=AL[al[i]],
                                 textColor=color or s.color) for i in range(ncol)]
            data = []
            for ri, r in enumerate(rows):
                data.append([Paragraph(runs_xml(parse_runs(c, base_b=(hdr and ri == 0) or (ci in lcols) or (ci in bold_cols))), cs[ci])
                             for ci, c in enumerate(r)])
            rh = [None] * len(rows)
            for rr, hh in (minh or {}).items():
                rh[rr] = hh
            t = Table(data, colWidths=cw, rowHeights=rh, spaceAfter=after, spaceBefore=before)
            ts = [('VALIGN', (0, 0), (-1, -1), valign), ('LEFTPADDING', (0, 0), (-1, -1), pad),
                  ('RIGHTPADDING', (0, 0), (-1, -1), pad), ('TOPPADDING', (0, 0), (-1, -1), pad - 0.5),
                  ('BOTTOMPADDING', (0, 0), (-1, -1), pad)]
            n = len(rows)
            if kind == 'ruled':
                ts.append(('GRID', (0, 0), (-1, -1), 0.5, s.gridc))
                if hdr:
                    ts.append(('BACKGROUND', (0, 0), (-1, 0), hbg or s.hbg))
            elif kind == 'rows':
                ts.append(('LINEBELOW', (0, 0), (-1, -1), 0.35, colors.Color(.7, .7, .7)))
                if hdr:
                    ts += [('LINEABOVE', (0, 0), (-1, 0), 0.9, s.color), ('LINEBELOW', (0, 0), (-1, 0), 0.9, s.color)]
                ts.append(('LINEBELOW', (0, n - 1), (-1, n - 1), 0.9, s.color))
            elif kind == 'plain':
                if hdr:
                    ts.append(('LINEBELOW', (0, 0), (-1, 0), 0.6, s.color))
            elif kind == 'zebra':
                for r in range(1 if hdr else 0, n):
                    if r % 2 == 0:
                        ts.append(('BACKGROUND', (0, r), (-1, r), colors.Color(.94, .95, .97)))
                if hdr:
                    ts.append(('BACKGROUND', (0, 0), (-1, 0), hbg or s.hbg))
            elif kind == 'box':
                ts += [('BOX', (0, 0), (-1, -1), 1.0, s.gridc), ('INNERGRID', (0, 0), (-1, -1), 0.3, s.gridc)]
                if hdr:
                    ts.append(('BACKGROUND', (0, 0), (-1, 0), hbg or s.hbg))
            elif kind == 'hlines':
                ts.append(('LINEBELOW', (0, 0), (-1, -1), 0.3, colors.Color(.6, .6, .6)))
            if kind in ('ruled', 'box'):
                for c in lcols:
                    ts.append(('BACKGROUND', (c, 1 if hdr else 0), (c, -1), s.lbg))
            for sp in (span or []):
                ts.append(('SPAN', sp[0], sp[1]))
                if len(sp) > 2:
                    ts.append(('BACKGROUND', sp[0], sp[1], sp[2]))
            t.setStyle(TableStyle(ts))
            return t
        s._add(mk)

    def kv(s, pairs, widths=None, size=None, kind='plain', lcols=(0,), **kw):
        s.tbl(pairs, widths=widths, kind=kind, hdr=False, size=size, lcols=lcols, **kw)

    def sp(s, h=6):
        s._add(lambda: Spacer(1, h))

    def rule(s, thick=0.8, color=None, before=2, after=4):
        s._add(lambda: HRFlowable(width='100%', thickness=thick, color=color or s.gridc, spaceBefore=before,
                                  spaceAfter=after))

    def bar(s, color, h=5, w=None):
        def mk():
            t = Table([['']], colWidths=[w or s.curW], rowHeights=[h])
            t.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, -1), color), ('LEFTPADDING', (0, 0), (-1, -1), 0),
                                   ('TOPPADDING', (0, 0), (-1, -1), 0), ('BOTTOMPADDING', (0, 0), (-1, -1), 0)]))
            return t
        s._add(mk)

    def pb(s):
        s._add(lambda: PageBreak())

    def keep(s, h):
        s._add(lambda: CondPageBreak(h))

    # -- rendering
    def _fmt(s, x, n):
        return x.format(n=n, N=s.N) if x else x

    def _onpage(s, c, doc):
        n = c.getPageNumber()
        pw, ph = s.page
        L, R, T, B = s.m
        c.saveState()
        c.setFont(s.furn_font, s.furn_size)
        c.setFillColor(s.furn_color)
        c.setStrokeColor(s.furn_color)
        c.setLineWidth(0.4)
        if s.hdr:
            l, r = [s._fmt(x, n) for x in s.hdr]
            if l:
                c.drawString(L, ph - T + 24, l)
            if r:
                c.drawRightString(pw - R, ph - T + 24, r)
            if s.hdr_rule:
                c.line(L, ph - T + 19, pw - R, ph - T + 19)
        if s.ftr:
            l, m, r = [s._fmt(x, n) for x in s.ftr]
            if l:
                c.drawString(L, B - 26, l)
            if m:
                c.drawCentredString(pw / 2, B - 26, m)
            if r:
                c.drawRightString(pw - R, B - 26, r)
            if s.ftr_rule:
                c.line(L, B - 18, pw - R, B - 18)
        if s.pageno:
            t = s._fmt(s.pageno, n)
            y = B - 40 if s.ftr else B - 26
            if s.pn_pos == 'center':
                c.drawCentredString(pw / 2, y, t)
            elif s.pn_pos == 'right':
                c.drawRightString(pw - R, y, t)
            else:
                c.drawString(L, y, t)
        c.restoreState()

    def build(s, path):
        for pas in (1, 2):
            tgt = io.BytesIO() if pas == 1 else path
            L, R, T, B = s.m
            doc = BaseDocTemplate(tgt, pagesize=s.page, leftMargin=L, rightMargin=R, topMargin=T, bottomMargin=B,
                                  title='', author='', subject='', creator='', producer='')
            fr = Frame(L, B, s.W, s.page[1] - T - B, leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
            doc.addPageTemplates([PageTemplate(id='p', frames=[fr], onPage=s._onpage)])
            doc.build(flat(s.items))
            s.N = doc.page
        furn = []
        for n in range(1, s.N + 1):
            for x in list(s.hdr or ()) + list(s.ftr or ()) + [s.pageno]:
                if x:
                    t = s._fmt(x, n)
                    if t not in furn:
                        furn.append(t)
        s.furn = furn

    def truth(s):
        return {"id": s.id, "kind": s.kind, "origin": "reportlab", "furniture": s.furn, "blocks": s.blocks,
                "fields": s.fields}


# ------------------------------------------------------------------ scans
def make_scan(pdf, out, seed):
    import numpy as np
    import pypdfium2 as pdfium
    from PIL import Image, ImageFilter
    rng = np.random.default_rng(seed)
    d = pdfium.PdfDocument(pdf)
    imgs = []
    for i in range(len(d)):
        im = d[i].render(scale=150 / 72).to_pil().convert('RGB')
        ang = float(rng.uniform(0.5, 1.5) * rng.choice([-1, 1]))
        im = im.rotate(ang, resample=Image.BICUBIC, fillcolor=(250, 250, 248))
        im = im.filter(ImageFilter.GaussianBlur(float(rng.uniform(0.8, 1.3))))
        a = np.asarray(im).astype(np.float32)
        h, w, _ = a.shape
        grad = np.linspace(rng.uniform(0.9, 1.0), rng.uniform(0.94, 1.0), h)[:, None, None]
        a = a * grad * np.array([0.97, 0.965, 0.93])[None, None, :] + 8
        a += rng.normal(0, 10, a.shape[:2])[:, :, None] + rng.normal(0, 3, a.shape)
        imgs.append(Image.fromarray(np.clip(a, 0, 255).astype('uint8')))
    imgs[0].save(out, 'PDF', save_all=True, append_images=imgs[1:], resolution=150.0, quality=72)


# =================================================================== DOCUMENTS 1-12
NAVY = colors.Color(.1, .25, .45)
TEAL = colors.Color(0, .4, .42)
RUST = colors.Color(.6, .25, .1)


def noon01():
    d = Doc('noon-01', 'noon report', 'Helvetica', 9.5, margins=(46, 46, 66, 62),
            hdr=('Halvorsen Bulk Carriers AS  |  Fleet Operations Dept.', 'Form HBC-OPS-07 rev.3'),
            pageno='Page {n} of {N}', pn_pos='right')
    I = imo(931204)
    dd = date(2026, 11, 17)
    d.bar(NAVY, 5)
    d.h(1, 'DAILY NOON REPORT - VESSEL AT SEA', size=15, align='c', before=6)
    d.tbl([["Vessel", "MV KESTREL DAWN", "IMO No.", I],
           ["Voyage No.", "026/N", "Report date", dfmt(dd, 'dMy-')],
           ["Noon position", "Lat. 12°34.5'N", "Long.", "045°10.2'E"],
           ["Last port", "Rotterdam (dep. 29-Oct-2026)", "Next port", "Qingdao"]],
          widths=[.17, .33, .2, .3], kind='ruled', hdr=False, lcols=(0, 2), size=9.5)
    d.h(2, '1. Distance and speed', size=10.5)
    dist, hrs = 306.0, 23.5
    avg = round(dist / hrs, 1)
    d.tbl([["Dist. run since last noon (nm)", "Steaming time (h)", "Avg. speed (kn)", "Dist. to go (nm)",
            "C/P speed (kn)", "ETA Qingdao"],
           [n1(dist), n1(hrs), n1(avg), "5,712", "13.5", "05-Dec-2026 0800 LT"]],
          widths=[.2, .13, .14, .14, .13, .26], align=['c'] * 6, kind='ruled')
    d.h(2, '2. Bunkers', size=10.5)
    rows = [["Grade", "ROB prev. noon (MT)", "Consumed (MT)", "Received (MT)", "ROB noon (MT)"]]
    for g, pv, c in (("VLSFO", 842.3, 27.9), ("LSMGO", 96.8, 2.1)):
        rows.append([g, n1(pv), n1(c), "0.0", n1(pv - c)])
    d.tbl(rows, widths=[.2, .22, .19, .19, .2], align=['l', 'r', 'r', 'r', 'r'], kind='ruled')
    d.h(2, '3. Weather and remarks', size=10.5)
    d.p("Wind NNE Bft 4, sea state 3, swell 1.5 m from N, current +0.4 kn. Visibility good. At 0640 LT passed MV "
        "NORDIC SPRAY on opposite course, CPA 2.3 nm. Main engine ran at 78 rpm throughout; no restrictions. "
        "Piracy watch (BMP5) in force, 4 lookouts posted. Fresh water 212 m3.", size=9.5)
    d.tbl([["Master", "Capt. R. Lindqvist", "Chief Engineer", "J. Haugland"]], widths=[.15, .35, .2, .3], kind='plain',
          hdr=False, lcols=(0, 2), size=9)
    d.f(vessel_name='KESTREL DAWN', imo_number=I, voyage_number='026/N', report_date=dd.isoformat(),
        latitude="12°34.5'N", longitude="045°10.2'E", fuel_rob={'VLSFO': 814.4, 'LSMGO': 94.7},
        distance_nm=dist, average_speed_kn=avg)
    return d


def noon02():
    d = Doc('noon-02', 'noon report (e-mail)', 'Arial', 9.5, margins=(50, 50, 62, 60),
            hdr=('18/11/2026, 12:52', 'Bayard Tankers - Mail'),
            ftr=('https://webmail.bayard-tankers.example/inbox/msg/48812', '', '{n}/{N}'), furn_font='Arial')
    d.tbl([["From:", "Capt. Joaquim Reis <master.tarragonawave@shipmail.example>"],
           ["To:", "Fleet Desk <fleet@bayard-tankers.example>"],
           ["Cc:", "Technical Superintendent <tech@bayard-tankers.example>; Chartering <chart@bayard-tankers.example>"],
           ["Date:", "Wednesday, 18 November 2026 12:41"],
           ["Subject:", "**TARRAGONA WAVE - noon report 18 Nov - voy BT-11/26**"]],
          widths=[.12, .88], kind='hlines', hdr=False, lcols=(0,), size=9.5)
    d.sp(8)
    d.p("Good day,", after=6)
    d.p("Our noon position today is 28°41.0'N / 033°27.6'E, in the Gulf of Suez southbound approach, wind NW 5, "
        "moderate sea. We covered 290.4 miles in the last 24 hrs and our average speed was 12.1 kts. As you know the "
        "charter party speed is 13.0 kts but we are keeping revs down as per Charterers' slow steaming instruction of "
        "16th Nov.", after=6)
    d.p("Fuel remaining on board at noon: HFO 640.2 mt and MGO 71.5 mt. Consumption in the 24 hrs was HFO 26.4 mt and "
        "MGO 1.8 mt (generators only, no boiler use). No bunkers received.", after=6)
    d.p("Distance to go to Augusta is 1,340 nm, so ETA stays 24 Nov 0600 LT. We are 6 nm astern of the Suez Canal "
        "convoy leader, ~~Aurelia Vento~~, and should be at the Southern anchorage by 2200 LT tonight. Agents "
        "have been advised.", after=6)
    d.p("Best regards,", after=0)
    d.p("Capt. Joaquim Reis", after=0)
    d.p("Master, MT TARRAGONA WAVE", after=10)
    d.rule(0.4)
    d.p("On Tue, 17 Nov 2026 at 12:30, Capt. Joaquim Reis wrote:", size=8.5, color=colors.Color(.35, .35, .35), after=2)
    d.p("Noon report yesterday: ROB HFO 666.6 mt, steaming 24 hrs, average 12.4 kts. Will update tomorrow.", size=8.5,
        left=14, color=colors.Color(.35, .35, .35))
    d.f(vessel_name='TARRAGONA WAVE', voyage_number='BT-11/26', report_date='2026-11-18', latitude="28°41.0'N",
        longitude="033°27.6'E", fuel_rob={'HFO': 640.2, 'MGO': 71.5}, distance_nm=290.4, average_speed_kn=12.1)
    return d


def noon03():
    d = Doc('noon-03', 'noon report (telex)', 'Courier', 9.5, margins=(54, 54, 62, 62), lead=12,
            ftr=('', 'MV HOLLIS STAR - NOON REPORT', ''))
    I = imo(884127)
    d.h(1, '=== NOON POSITION REPORT ===', size=12, align='c', font='Courier')
    d.tbl([["01. VSL / IMO", f"MV HOLLIS STAR / IMO {I}"],
           ["02. DATE", dfmt(date(2026, 11, 19), 'tlx')],
           ["03. POSN 1200 LT", "LAT 03-45.2N  LON 105-12.8E"],
           ["04. CRS / SPD NOW", "138 DEG / 13.9 KTS"],
           ["05. DIST LAST 24 HRS", "340.8 NM"],
           ["06. AVG SPD 24 HRS", "14.2 KTS"],
           ["07. DIST TO GO NEXT PORT", "1,086 NM"],
           ["08. CP SPD / CONS", "14.0 KTS ABT / 38.0 MT HSFO"],
           ["09. BUNKERS ROB 1200 LT", "HSFO 1204.8 MT, LSMGO 118.3 MT"],
           ["10. CONS LAST 24 HRS", "HSFO 38.4 MT, LSMGO 0.9 MT"],
           ["11. WEATHER", "WIND SW 4, SEA 3, SWELL 1.0 M, VIS GOOD"],
           ["12. ETA NEXT PORT", "SINGAPORE PILOT STN 21NOV2026 0400 LT"]],
          widths=[.38, .62], kind='plain', hdr=False, font='Courier', size=9.5, pad=2, lcols=())
    d.p("13. REMARKS : ALL WELL ON BOARD. MAIN ENGINE NORMAL. TRANSITED TSS WITH MV BERING ARROW ON PORT SIDE, CPA 1.8 NM. "
        "FUEL CHANGEOVER TO LSMGO PLANNED 2 HRS BEFORE ARRIVAL.", font='Courier', size=9.5, before=4)
    d.p("BRGDS / MASTER CAPT A. VOSS", font='Courier', size=9.5, before=8)
    d.f(vessel_name='HOLLIS STAR', imo_number=I, report_date='2026-11-19', latitude='03-45.2N', longitude='105-12.8E',
        fuel_rob={'HSFO': 1204.8, 'LSMGO': 118.3}, distance_nm=340.8, average_speed_kn=14.2)
    return d


def arrival04():
    d = Doc('arrival-04', 'arrival report', 'Arial', 9, margins=(40, 40, 60, 56),
            hdr=('MERIDIAN TANKER POOL LTD', 'Arrival Report (EOSP) - form MTP/AR/2'), pageno='Page {n}/{N}', pn_pos='right')
    I = imo(953310)
    d.h(1, 'ARRIVAL REPORT  /  END OF SEA PASSAGE', size=14, align='l', color=RUST)
    d.rule(1.2, RUST)
    wL = d.begin(.5)
    d.tbl([["VESSEL PARTICULARS", ""],
           ["Vessel name", "MT PELAGIA ROSE"], ["IMO number", I], ["Voyage ref.", "MP-0925"],
           ["Flag / Type", "Marshall Islands / VLCC"], ["Master", "Capt. S. Anand Rao"]],
          widths=[.4, .6], kind='box', hdr=True, lcols=(0,), span=[((0, 0), (1, 0))], size=9)
    L = d.end(wL)
    wR = d.begin(.5)
    d.tbl([["ARRIVAL DATA", ""],
           ["EOSP (LT)", "22/11/2026  06:42"], ["Pilot station", "Maas Pilot Stn"],
           ["Position at EOSP", "Lat 51°58.4'N  Long 003°43.9'E"], ["Berth ETA", "22/11/2026 15:00 (tide)"],
           ["Tugs ordered", "TUG ARDMORE, TUG ELDRIDGE"]],
          widths=[.38, .62], kind='box', hdr=True, lcols=(0,), span=[((0, 0), (1, 0))], size=9)
    R = d.end(wR)
    d.place([L, R], pad=3)
    d.sp(4)
    d.h(2, 'Sea passage summary', size=10.5)
    dist, hrs = 6820.5, 509.0
    avg = round(dist / hrs, 1)
    d.tbl([["COSP port / time", "Distance sailed (nm)", "Steaming time (h)", "Average speed (kn)", "Ordered speed (kn)",
            "Distance to pilot stn at EOSP-24h (nm)"],
           ["Ras Tanura / 02-11-2026 21:10", n1(dist, 1, thou=True), n1(hrs), n1(avg), "13.0", "322.0"]],
          widths=[.22, .15, .13, .13, .13, .24], align=['l', 'c', 'c', 'c', 'c', 'c'], kind='ruled', size=8.5)
    d.h(2, 'Fuel remaining on board at EOSP', size=10.5)
    d.tbl([["Grade", "ROB at EOSP (MT)", "Consumed since COSP (MT)", "Sulphur"],
           ["HSFO (380 cSt)", "1,102.6", "712.4", "3.5% max"], ["LSMGO", "140.2", "31.0", "0.1% max"],
           ["VLSFO", "206.9", "88.2", "0.5% max"]],
          widths=[.28, .24, .28, .2], align=['l', 'r', 'r', 'c'], kind='ruled', size=9)
    d.h(2, 'Cargo and remarks', size=10.5)
    d.p("Cargo on board: 262,418 MT Arabian Light crude oil, loaded at Ras Tanura and for discharge at Rotterdam "
        "(Europoort) as per Charterers' voyage orders. NOR to be tendered on arrival at the berth. Previous vessel at "
        "the berth, MT NORDEN LARK, expected to sail by 10:00. Ship's tanks inerted, COW programme approved.",
        size=9)
    d.f(vessel_name='PELAGIA ROSE', imo_number=I, voyage_number='MP-0925', report_date='2026-11-22',
        port_of_loading='Ras Tanura', port_of_discharge='Rotterdam', latitude="51°58.4'N", longitude="003°43.9'E",
        fuel_rob={'HSFO': 1102.6, 'LSMGO': 140.2, 'VLSFO': 206.9}, distance_nm=dist, average_speed_kn=avg)
    return d


def departure05():
    d = Doc('departure-05', 'departure report', 'Georgia', 9.5, margins=(52, 52, 66, 62), lead=12.5,
            hdr=('Bright Anchor Container Lines', 'Marine Dept. - Departure Reports'),
            ftr=('BACL/MD/DR-04', '', 'Confidential'), pageno='{n} / {N}', pn_pos='center')
    I = imo(912648)
    d.bar(TEAL, 8)
    d.h(1, 'VESSEL DEPARTURE REPORT', size=17, color=TEAL, font='Georgia', before=8)
    d.p("Completion of cargo operations and sailing (COSP) - to be e-mailed to marine@bright-anchor.example within "
        "one hour of sailing.", italic=True, size=8.5)
    wL = d.begin(.5)
    d.h(3, 'Vessel and voyage')
    d.tbl([["Name", "SOLENT HARMONY"], ["IMO", I], ["Service / Voyage", "AE-5 / 2644W"], ["Master", "Capt. Y. Bakirci"]],
          widths=[.38, .62], kind='hlines', hdr=False, lcols=(0,), font='Georgia', size=9)
    d.h(3, 'Departure data')
    d.tbl([["Report date", "14 November 2026"], ["All lines let go", "18:20 LT"], ["Pilot off", "19:05 LT"],
           ["Cargo loaded", "Port Klang (Westports), 4,212 TEU"], ["Draft F / A", "12.1 m / 12.9 m"]],
          widths=[.38, .62], kind='hlines', hdr=False, lcols=(0,), font='Georgia', size=9)
    L = d.end(wL)
    wR = d.begin(.5)
    d.h(3, 'Position at COSP')
    d.tbl([["Latitude", "03°01.2'N"], ["Longitude", "101°17.5'E"], ["Speed ordered", "17.5 kn"], ["CP speed", "19.0 kn"]],
          widths=[.4, .6], kind='hlines', hdr=False, lcols=(0,), font='Georgia', size=9)
    d.h(3, 'Bunkers on board at departure')
    d.tbl([["Grade", "Quantity (mt)"], ["VLSFO", "3,415.2"], ["LSMGO", "214.6"]], widths=[.5, .5], kind='hlines',
          hdr=True, font='Georgia', size=9, align=['l', 'r'])
    d.h(3, 'Bunkering planned')
    d.p("None at Colombo; next bunker stem Singapore on return leg.", size=9)
    R = d.end(wR)
    d.place([L, R], pad=4)
    d.sp(4)
    d.h(3, 'Remarks')
    d.p("Loading was completed 40 minutes ahead of the berth window. Waypoint WP1 at 02°10.0'N 099°50.0'E, then the "
        "route follows the Malacca Strait TSS. Previous port call in the rotation was Singapore (ex MV ~~Corvette "
        "Aura~~ berth shifted). Next port of call is Colombo, ETA 17 Nov 2026 0900 LT. Weather forecast: SW monsoon "
        "residue, wind SW 3-4.", size=9)
    d.f(vessel_name='SOLENT HARMONY', imo_number=I, voyage_number='2644W', report_date='2026-11-14',
        port_of_loading='Port Klang', latitude="03°01.2'N", longitude="101°17.5'E",
        fuel_rob={'VLSFO': 3415.2, 'LSMGO': 214.6})
    return d


def bunker06():
    d = Doc('bunker-06', 'bunker delivery note', 'Helvetica', 8.5, margins=(40, 40, 58, 56),
            hdr=('Sundara Marine Fuels Pte Ltd - Licence MPA/BS/0412', 'ORIGINAL'),
            ftr=('BDN-26-11-0482', '', 'Retain 3 years (MARPOL Annex VI, Reg. 18)'), pageno='Page {n} of {N}', pn_pos='right')
    I = imo(871936)
    d.h(1, 'BUNKER DELIVERY NOTE', size=16, align='c')
    d.tbl([["BDN No.", "BDN-26-11-0482", "Date of delivery", "12 Nov 2026"],
           ["Receiving vessel", "NORDLYS PIONEER", "IMO number", I],
           ["Port / location", "Singapore, Eastern Anchorage", "Delivery barge", "MT SUNDARA 9 (IMO " + imo(912301) + ")"],
           ["Commenced pumping", "12 Nov 2026  09:10", "Completed pumping", "12 Nov 2026  13:55"]],
          widths=[.2, .3, .2, .3], kind='box', hdr=False, lcols=(0, 2), size=8.5)
    d.sp(6)
    d.h(2, 'Product delivered', size=10)
    d.tbl([["Product name", "Grade / spec", "Quantity (MT)", "Density @15C (kg/m3)", "Viscosity @50C (cSt)", "Sulphur (% m/m)",
            "Flash point (C)"],
           ["Very Low Sulphur Fuel Oil", "RMG 380 / ISO 8217:2017", "1,248.500", "984.7", "358.2", "0.49", ">70"]],
          widths=[.17, .17, .12, .16, .14, .12, .12], kind='box', align=['l', 'l', 'r', 'r', 'r', 'r', 'r'], size=8)
    d.sp(6)
    d.h(2, "Receiving vessel's declaration (Chief Engineer)", size=10)
    d.tbl([["Fuel grade", "ROB before bunkering (MT)", "Quantity received (MT)", "ROB after bunkering (MT)"],
           ["VLSFO", "482.9", "1,248.5", "1,731.4"], ["LSMGO", "156.8", "0.0", "156.8"]],
          widths=[.22, .26, .26, .26], kind='box', align=['l', 'r', 'r', 'r'], size=8.5)
    d.sp(6)
    d.p("This is to certify that the fuel oil delivered to the above vessel complies with the requirements of MARPOL "
        "Annex VI Regulation 14 and that the sample sealed under the supplier's seal number SMF-2209814 was "
        "taken at the barge manifold in the presence of the vessel's representative. The vessel's representative "
        "signs this note for receipt of quantity only; quality is subject to analysis of the MARPOL sample.", size=8.5)
    d.tbl([["Supplier representative", "Capt. L. Wirawan", "Vessel representative", "C/E M. Delacroix-Hart"],
           ["Signature / stamp", "", "Signature / stamp", ""]],
          widths=[.22, .28, .22, .28], kind='box', hdr=False, lcols=(0, 2), size=8.5)
    d.f(vessel_name='NORDLYS PIONEER', imo_number=I, report_date='2026-11-12', fuel_rob={'VLSFO': 1731.4, 'LSMGO': 156.8})
    return d


def sof07():
    d = Doc('sof-07', 'statement of facts', 'Calibri', 10, margins=(50, 50, 66, 62), lead=12.5,
            hdr=('STATEMENT OF FACTS - M/V BARRA TIDE - GLADSTONE', 'Voy BT 19'), pageno='Page {n} of {N}',
            pn_pos='right')
    I = imo(942075)
    d.h(1, 'STATEMENT OF FACTS', size=16, align='c', before=2)
    d.tbl([["Vessel", "M/V BARRA TIDE", "IMO", I], ["Voyage", "BT 19", "Port", "GLADSTONE (Queensland)"],
           ["Operation", "LOADING", "Cargo", "81,200 MT thermal coal in bulk"],
           ["Terminal / berth", "RG Tanna Terminal, berth 3", "Previous port", "Newcastle NSW (sailed 15/11/2026)"],
           ["Agents", "Capricornia Port Agencies Pty Ltd", "Charterers", "Yarraman Resources Trading"]],
          widths=[.16, .3, .16, .38], kind='ruled', hdr=False, lcols=(0, 2), size=9.5)
    d.sp(6)
    ev = [
        ("Wed 18/11", "0348", "Vessel arrived Gladstone pilot station (EOSP); anchored in Outer Anchorage, position 8"),
        ("", "0412", "Anchor dropped, Master gave Notice of Readiness by e-mail to Agents"),
        ("", "0500", "NOR tendered (office hours not applicable - per C/P clause 17)"),
        ("", "1100", "Agents advised berth occupied by MV Port Alma Carrier; vessel to await berth"),
        ("", "1830", "Agents confirmed berthing prospects: 0600 on 19th, subject to tide"),
        ("Thu 19/11", "0545", "Anchor aweigh"),
        ("", "0612", "Pilot on board at Pilot Station"),
        ("", "0640", "Tugs TUG BRAMBLE and TUG CINDER made fast"),
        ("", "0731", "First line ashore, berth 3"),
        ("", "0754", "All fast alongside"),
        ("", "0810", "Gangway down; free pratique, customs and quarantine cleared"),
        ("", "0905", "Draft survey (initial) commenced"),
        ("", "1010", "Initial draft survey completed. Fwd 6.21 m, Aft 6.64 m"),
        ("", "1100", "Terminal surveyor and shipper's representative on board; loading plan agreed"),
        ("", "1230", "Hatches 1, 3, 5 opened"),
        ("", "1300", "Loading commenced"),
        ("", "1745", "Shower; loading stopped hatches closed"),
        ("", "1930", "Rain stopped, loading resumed"),
        ("Fri 20/11", "0200", "Terminal breakdown (shiploader no. 2 electrical fault); loading stopped"),
        ("", "0640", "Loading resumed"),
        ("", "1415", "Ballast water discharging in progress, deballasting completed 1700"),
        ("", "2250", "Loading stopped, awaiting coal from stockpile"),
        ("Sat 21/11", "0030", "Loading resumed"),
        ("", "0930", "Hold no. 7 completed; trimming commenced"),
        ("", "1215", "Loading completed, 81,200 MT"),
        ("", "1240", "Hatches closed and secured"),
        ("", "1300", "Final draft survey commenced"),
        ("", "1420", "Final draft survey completed. Fwd 13.58 m, Aft 13.90 m"),
        ("", "1510", "Documents on board (B/Ls signed by Master per charterers' instructions)"),
        ("", "1650", "Pilot on board"),
        ("", "1700", "Tugs TUG BRAMBLE and TUG CINDER made fast"),
        ("", "1722", "Last line let go; vessel sailed"),
        ("", "1805", "Pilot disembarked, vessel proceeding to sea"),
    ]
    rows = [["Date", "Time", "Event / remarks"]] + [list(e) for e in ev]
    d.tbl(rows, widths=[.12, .09, .79], kind='ruled', size=9.5, pad=4.2, align=['l', 'c', 'l'])
    d.sp(8)
    d.keep(120)
    d.p("**Remarks:** Time lost to terminal breakdown 4 h 40 min. Weather: fine except showers noted above. All times "
        "are local time (UTC+10). Statement signed without prejudice to the rights of Owners and Charterers under the "
        "Charter Party.", size=9.5)
    d.tbl([["For Master", "For Terminal", "For Agents"], ["Capt. D. Pemberton-Ishii", "G. Maloney (Shipping Coordinator)",
                                                       "K. Brandt"], ["", "", ""]],
          widths=[.33, .34, .33], kind='ruled', size=9, minh={2: 30})
    d.f(vessel_name='BARRA TIDE', imo_number=I, voyage_number='BT 19', port_of_loading='GLADSTONE')
    return d


def nor08():
    d = Doc('nor-08', 'notice of readiness', 'Georgia', 10.5, margins=(66, 66, 70, 66), lead=15, align='j')
    I = imo(907554)
    d.h(1, 'M/V ANWEN BRIDGE', size=18, align='c', font='Georgia', before=0, after=0)
    d.p("IMO " + I + "  |  Bulk Carrier  |  Flag: Malta  |  Call sign 9HJK4", size=8.5, align='c', after=2)
    d.p("c/o Master, Rouen Grand Port Maritime Anchorage  -  Inmarsat Fleet Broadband  +870 773 20 4417", size=8.5,
        align='c', after=2)
    d.rule(1.0)
    d.p("Date: 23rd November 2026", align='r', after=8)
    d.p("To:  Messrs. Orion Grain Trading SA, Attn. Operations Department", align='l', after=0)
    d.p("c/o  Seine Maritime Agency, Rouen", align='l', after=8)
    d.p("**Re: M/V ANWEN BRIDGE - Voyage 14/2026 - NOTICE OF READINESS**", align='l', after=8)
    d.p("Dear Sirs,")
    d.p("Please be advised that the above vessel arrived at the Rouen pilot station (port of loading: Rouen) at 06:18 hours "
        "local time on 23rd November 2026 and is in all respects ready to load a cargo of about 28,000 metric tons of "
        "milling wheat in bulk, in accordance with the terms of the Charter Party dated 2nd November 2026, for "
        "carriage to Alexandria, where the cargo is to be discharged.")
    d.p("The vessel's holds have been cleaned and inspected by the independent surveyor and passed; the hold "
        "inspection certificate was issued on 22nd November 2026 at the previous anchorage. The vessel is free of "
        "any liens and has completed all customs, immigration and health formalities that can be done at this "
        "stage. This notice is tendered irrespective of whether the vessel is in berth or not, whether in free "
        "pratique or not and whether customs cleared or not, as provided in the Charter Party.")
    d.p("Kindly acknowledge receipt of this Notice of Readiness and advise the time and date of acceptance by "
        "countersigning and returning a copy to the Master. Laytime shall commence in accordance with the Charter Party. "
        "The vessel previously discharged at Dunkirk and her last cargo was fertiliser.")
    d.p("Yours faithfully,", after=22, align='l')
    d.p("Capt. Tobenna Okonkwo-Reyes", align='l', after=0)
    d.p("Master, M/V ANWEN BRIDGE", align='l', after=14)
    d.tbl([["NOR received and accepted", "Name / stamp", "Date and time"], ["", "", ""]], widths=[.38, .34, .28], kind='ruled',
          size=9, pad=5, minh={1: 30})
    d.f(vessel_name='ANWEN BRIDGE', imo_number=I, voyage_number='14/2026', report_date='2026-11-23',
        port_of_loading='Rouen', port_of_discharge='Alexandria')
    return d


def voyinstr09():
    d = Doc('voyinstr-09', 'voyage instructions (e-mail)', 'Calibri', 10.5, margins=(56, 56, 62, 60), lead=13.5,
            hdr=('20/11/2026, 16:07', 'RE: SAN VALERIO - Voyage Instructions - Voy 31'),
            ftr=('https://outlook.example/mail/id/AAMkAGI2T', '', '{n}/{N}'), furn_font='Calibri')
    I = imo(938816)
    d.p("**Marlowe & Pryce Chartering Ltd**", size=12, after=0)
    d.p("Dry Cargo Desk, London", size=9, after=6, color=colors.Color(.4, .4, .4))
    d.tbl([["From", "Helena Marsh"], ["Sent", "Friday, 20 November 2026 15:58"],
           ["To", "MV SAN VALERIO <sanvalerio@vessel-mail.example>; Fenwick Ship Mgmt <ops@fenwick-mgmt.example>"],
           ["Subject", "**RE: SAN VALERIO - Voyage Instructions - Voy 31/26**"]],
          widths=[.1, .9], kind='plain', hdr=False, lcols=(0,), size=10)
    d.sp(6)
    d.p("Dear Captain, dear Owners,")
    d.p("Further to our fixture recap of 9 November and subsequent to the vessel's completion of her prior employment, "
        "please find the voyage orders for the above vessel's next employment below. Kindly acknowledge receipt.")
    d.li(["**Vessel:** MV SAN VALERIO, IMO " + I + ", geared bulker, 55,800 mt dwt.",
          "**Cargo:** about 55,000 mt soyabean meal in bulk, 1 grade.",
          "**Load port:** Santos, Brazil, one safe berth (Terminal TGG expected). ETA Santos 3 December 2026.",
          "**Discharge port:** Rotterdam, one safe berth. Final instructions on berth to follow via Charterers' agents.",
          "**Speed and consumption:** vessel to maintain about 13.5 kn on about 31 mt VLSFO per day in good weather, as per "
          "C/P. Please do not exceed 14.0 kn without our prior approval.",
          "**Bunkers:** do not bunker at Santos without Charterers' approval; confirm ROB on sailing from the load port."],
         size=10.5)
    d.p("The vessel's previous cargo was a full cargo of iron ore, discharged at Qingdao on 5 November; please make sure "
        "that holds are clean to grain-clean standard before arrival at Santos. Your sister vessel SAN OLIVIA is "
        "scheduled to load at the same terminal on 5 December and the Receivers' sampling rules will be applied as usual.",
        before=4)
    d.p("Please send daily noon reports and ETA updates to ops@marlowepryce.example, copying the Agents once appointed. "
        "The Owners' P&I Club representative in Brazil is Mr. Carvalho (contact on request).")
    d.p("Best regards,", after=0)
    d.p("Helena Marsh | Operator, Dry Cargo", after=0)
    d.p("Marlowe & Pryce Chartering Ltd | +44 20 5550 1189", size=9)
    d.f(vessel_name='SAN VALERIO', imo_number=I, voyage_number='31/26', report_date='2026-11-20',
        port_of_loading='Santos', port_of_discharge='Rotterdam')
    return d


def agentmail10():
    d = Doc('agentmail-10', 'agent e-mail (ETA and berthing)', 'Verdana', 8.5, margins=(48, 48, 62, 60), lead=11.5,
            hdr=('Pacific Coast Agencies SAC', 'Operations mailbox'), pageno='- {n} -', pn_pos='center')
    I = imo(965501)
    d.tbl([["From:", "Eduardo Quispe <e.quispe@pacificcoast-agencies.example>"],
           ["Sent:", "Tue, 24 Nov 2026 07:35 (GMT-5)"],
           ["To:", "Master, MV DELPHINE OAKLEY; Owners' Ops; Receivers' Rep."],
           ["Subject:", "**MV DELPHINE OAKLEY (IMO " + I + ") / Callao / ETA and berthing programme / Voy 07-2026**"]],
          widths=[.1, .9], kind='hlines', hdr=False, lcols=(0,), size=8.5)
    d.sp(6)
    d.p("Dear Captain,")
    d.p("Welcome to Peru. We are your appointed agents for the port call at Callao, where the vessel will discharge her "
        "cargo of 24,500 mts urea in bulk. Please find below the current programme:")
    d.tbl([["Item", "Details"],
           ["ETA Callao pilot station", "27 Nov 2026 at 0600 LT (please confirm 72 / 48 / 24 hrs)"],
           ["Berth", "Muelle Sur, berth 11 (subject to the vessel MV SOUTHERN MIRA completing and sailing)"],
           ["Tugs", "2 tugs: TUG RIMAC and TUG CHANCAY, ordered for 1 hour before the pilot boards"],
           ["Pilot", "Compulsory; boards at the Callao pilot station, 3.5 nm WSW of La Punta"],
           ["Discharge rate", "about 6,000 mts per day on 2 gangs, commencing on all fast + 4 hrs"],
           ["Draft limit at berth", "11.8 m salt water; the vessel's expected arrival draft is 10.9 m"],
           ["Crew change", "none planned; shore pass as per Immigration"]],
          widths=[.27, .73], kind='zebra', size=8.5, pad=3.5)
    d.p("Please note that the last port was Vancouver, where the vessel loaded; the Receivers' surveyor will "
        "come on board at arrival, accompanied by Customs (SUNAT). Kindly send the documents listed below by "
        "e-mail 48 hrs before arrival:")
    d.li(["Crew list, stores list and last-port clearance", "Cargo documents: Bills of Lading (copies), cargo manifest and stowage plan",
          "Ship's particulars, including FW and bunker ROB", "Garbage record book last entry"], size=8.5)
    d.p("Port disbursement estimates will follow separately. For any urgent matter please call our 24-hour line "
        "+51 1 555 0173.", before=3)
    d.p("Best regards / Saludos,", after=0)
    d.p("Eduardo Quispe, Operations Manager", after=0)
    d.f(vessel_name='DELPHINE OAKLEY', imo_number=I, voyage_number='07-2026', report_date='2026-11-24',
        port_of_discharge='Callao')
    return d


def pda11():
    d = Doc('pda-11', 'port disbursement letter', 'TNR', 10.5, page=letter, margins=(64, 64, 66, 62), lead=13.5,
            ftr=('Hartmann & Voss Ship Agency NV - Entrepotkaai 14, B-2000 Antwerp - VAT BE0555.100.200', '', ''),
            furn_font='TNR', furn_size=7)
    d.h(1, 'HARTMANN & VOSS SHIP AGENCY NV', size=16, align='c', font='TNR', before=0, after=0)
    d.p("Port Agents - Antwerp / Ghent / Zeebrugge", size=9, align='c', after=2)
    d.rule(1.2, colors.black)
    d.p("17 November 2026", align='r', after=8)
    d.p("To the Owners / Managers of MV ISLAY SPIRIT", after=0)
    d.p("Attn. Accounts Department, Kinloch Shipping Services Ltd, Glasgow", after=8)
    d.p("**Re: MV ISLAY SPIRIT - Voyage 0912 - Antwerp - Proforma Disbursement Account**", after=8)
    d.p("Dear Sirs,")
    d.p("We have pleasure in enclosing our proforma disbursement account for the above vessel's forthcoming call at "
        "Antwerp, where she is due to discharge 41,000 mt of crude sunflower oil, ETA 21 November 2026. The account is "
        "based on the vessel's particulars of 28,950 GT and 11.2 m arrival draft, and tariffs in force on "
        "1 November 2026.")
    items = [("Port dues (Gross tonnage 28,950)", 17846.50), ("Pilotage inward and outward (Scheldt)", 9210.00),
             ("Towage, 2 tugs in / 2 tugs out (TUG ZEEBRUGGE and TUG HERMES)", 12840.00),
             ("Mooring and unmooring, linesmen", 2130.00), ("Boatmen / launch hire", 640.00),
             ("Customs and immigration overtime", 410.00), ("Garbage disposal, 20 m3", 550.00),
             ("Agency fee (discharge)", 3500.00), ("Cash to Master (advance)", 3000.00)]
    tot = sum(v for _, v in items)
    rows = [["Item", "Amount (USD)"]] + [[a, f"{v:,.2f}"] for a, v in items] + [["**TOTAL ESTIMATED DISBURSEMENTS**", f"**{tot:,.2f}**"]]
    d.tbl(rows, widths=[.76, .24], kind='rows', size=9.5, align=['l', 'r'], pad=3.5, font='TNR')
    d.p("We should be grateful if you would remit the above sum of USD " + f"{tot:,.2f}" + " to our bank account at least 3 working "
        "days prior to the vessel's arrival, quoting the vessel name and the reference below. Any balance will be "
        "returned with the final account.", before=4)
    wL = d.begin(.5)
    d.p("**Remit to:**", after=1)
    d.p("KBF Bank NV, Antwerp", after=0, size=9.5)
    d.p("Account 551-0000417-62 (EUR/USD)", after=0, size=9.5)
    d.p("Ref: HV-26-1187 / ISLAY SPIRIT", size=9.5)
    L = d.end(wL)
    wR = d.begin(.5)
    d.p("**Contact:**", after=1)
    d.p("Pieter Van den Berghe, Operations", after=0, size=9.5)
    d.p("ops@hartmannvoss.example", after=0, size=9.5)
    d.p("+32 3 555 0142 (24 h)", size=9.5)
    R = d.end(wR)
    d.place([L, R], pad=2)
    d.p("Yours faithfully,", before=6, after=16)
    d.p("For Hartmann & Voss Ship Agency NV", after=0)
    d.f(vessel_name='ISLAY SPIRIT', voyage_number='0912', report_date='2026-11-17', port_of_discharge='Antwerp')
    return d


def perf12():
    d = Doc('perf-12', 'weather and performance summary', 'SegoeUI', 9.5, margins=(54, 54, 68, 62), lead=12.5,
            hdr=('Avalon Marine Performance Services', 'Voyage Performance Summary'),
            ftr=('AMPS-VPS-2026-118', '', 'Page {n} of {N}'))
    I = imo(928493)
    d.bar(colors.Color(.1, .35, .5), 4)
    d.h(1, 'Voyage Weather and Performance Summary', size=16, color=colors.Color(.1, .35, .5), before=6)
    d.tbl([["Vessel", "AVALON GRACE", "IMO", I], ["Voyage", "2026/18", "Report date", "18 November 2026"],
           ["Passage", "Santos to Singapore (noon-to-noon basis)", "Analyst", "R. Jeyakumar"]],
          widths=[.12, .4, .14, .34], kind='plain', hdr=False, lcols=(0, 2), size=9.5)
    d.h(2, '1. Summary')
    daily = [(1, 3, 301.0, "SE 4", "Slight"), (2, 4, 312.5, "SE 5", "Moderate"), (3, 5, 322.8, "E 4", "Slight"),
             (4, 6, 318.0, "NE 3", "Slight"), (5, 7, 296.4, "NE 6", "Rough"), (6, 8, 288.7, "N 6", "Rough"),
             (7, 9, 309.9, "NW 5", "Moderate"), (8, 10, 321.2, "W 4", "Slight"), (9, 11, 325.0, "SW 3", "Slight"),
             (10, 12, 320.4, "SW 4", "Slight"), (11, 13, 317.6, "S 4", "Slight"), (12, 14, 305.3, "SE 5", "Moderate"),
             (13, 15, 314.8, "SE 4", "Slight"), (14, 16, 323.1, "E 3", "Smooth")]
    tot = round(sum(x[2] for x in daily), 1)
    steam = 14 * 24 - 5.5
    avg = round(tot / steam, 1)
    d.p(f"The vessel steamed a total of {n1(tot, 1, thou=True)} nm in {n1(steam)} steaming hours between pilot stations, an "
        f"average speed of {n1(avg)} knots. The charter party speed is 13.5 knots and Charterers' ordered speed was 13.0 "
        f"knots from day 5. Weather routing was used throughout and two course alterations were made on days 5 and 6 "
        f"to avoid a low-pressure system, costing an estimated 11 nm.", align='j')
    d.tbl([["Parameter", "Value"], ["Charter party speed (kn)", "13.5"], ["Ordered speed (kn)", "13.0"],
           ["Voyage average speed over ground (kn)", n1(avg)], ["Total distance steamed (nm)", n1(tot, 1, thou=True)],
           ["Steaming time (h)", n1(steam)], ["Weather factor, mean Beaufort", "4.2"]],
          widths=[.65, .35], kind='ruled', size=9.5, align=['l', 'r'])
    d.h(2, '2. Daily record')
    rows = [["Day", "Date (Nov)", "Distance (nm)", "Speed (kn)", "Wind (Bft)", "Sea state"]]
    for k, dy, ds, wd, sea in daily:
        rows.append([str(k), str(dy), n1(ds), n1(ds / 24), wd, sea])
    d.tbl(rows, widths=[.1, .16, .2, .18, .18, .18], kind='zebra', size=9, align=['c', 'c', 'r', 'r', 'c', 'l'])
    d.h(2, '3. Weather commentary')
    d.p("Days 1 to 4 were under the influence of the South Atlantic high, with light to moderate easterly winds and a "
        "slight sea. A frontal system crossed the track on days 5 and 6, producing north-easterly winds of Beaufort 6 and "
        "rough seas; speed over ground dropped by 1.2 kn against the preceding days. Conditions improved from day 7. "
        "A favourable current of 0.5 to 0.8 kn was experienced on days 9 to 11.", align='j')
    d.p("The previous voyage of this vessel (2026/17, Singapore to Santos) averaged 12.6 knots over 5,880 nm, and is "
        "not included in this summary. For comparison, sister vessel AVALON HOPE averaged 13.1 knots on the same route in "
        "October.", align='j')
    d.keep(90)
    d.h(2, '4. Recommendations')
    d.li(["Retain the weather-routing service; estimated saving of 4.1 mt fuel versus the great-circle track.",
          "Review the hull-cleaning interval; speed-power curve shows 0.3 kn degradation since last dry-dock.",
          "Provide the ordered speed in writing at fixture, so that performance claims can be settled promptly."])
    d.f(vessel_name='AVALON GRACE', imo_number=I, voyage_number='2026/18', report_date='2026-11-18',
        distance_nm=tot, average_speed_kn=avg)
    return d


# =================================================================== DOCUMENTS 13-24
def noon13():
    d = Doc('noon-13', 'noon report (bilingual)', 'Georgia', 9.5, margins=(54, 54, 64, 60),
            hdr=('NAVIERA ODALYS S.A. - Departamento de Operaciones', 'Rev. 2026-01'), pageno='Hoja {n} de {N}', pn_pos='right')
    I = imo(946120)
    d.h(1, 'INFORME DE MEDIODIA / NOON REPORT', size=14, align='c', color=NAVY, font='Georgia')
    d.tbl([["Buque (Vessel)", "SANTA ODALYS", "Nº IMO", I], ["Viaje (Voyage)", "41/26", "Fecha (Date)", "23.11.2026"],
           ["Latitud", "35,412° N", "Longitud", "009,127° W"],
           ["Rumbo / Course", "264°", "Hora local", "UTC+0 (GMT)"]],
          widths=[.22, .28, .2, .3], kind='hlines', hdr=False, lcols=(0, 2), font='Georgia', size=9.5, pad=4)
    d.sp(4)
    dist = 318.6
    avg = round(dist / 24, 1)
    d.tbl([["Distancia recorrida en 24 h (mn)", "Velocidad media (nudos)", "Velocidad C/P (nudos)", "Distancia a destino (mn)",
            "ETA destino"],
           [n1(dist, 1, comma=True), n1(avg, 1, comma=True), "14,0", n1(1642.0, 0, comma=True, thou=True), "26.11.2026 14:00 LT"]],
          widths=[.24, .19, .19, .18, .2], align=['c'] * 5, kind='hlines', font='Georgia', size=9, pad=4)
    d.sp(4)
    d.h(3, 'Combustible a bordo / Bunkers on board', font='Georgia')
    d.tbl([["Tipo", "Restante a mediodía (t)", "Consumo 24 h (t)", "Recibido (t)"],
           ["HFO", n1(1204.8, 1, True, True), "31,5", "0,0"], ["MGO", "87,3", "1,2", "0,0"]],
          widths=[.2, .32, .26, .22], align=['l', 'r', 'r', 'r'], kind='hlines', font='Georgia', size=9.5, pad=4)
    d.sp(4)
    d.h(3, 'Observaciones / Remarks', font='Georgia')
    d.p("Viento NW fuerza 4, mar combinada 3, visibilidad buena. Sin novedad en máquinas ni en puente. "
        "Se adelantó el reloj 0 horas hoy. Cruzamos con el buque pesquero ~~Virgen del Mar~~ a 2 millas. "
        "Calado: proa 8,9 m, popa 9,6 m. Estimated arrival at the pilot station Algeciras is 26th November, "
        "subject to weather and traffic.", size=9.5)
    d.p("El Capitán / The Master:  Cap. Marcelino Ibáñez Roca", size=9.5, before=6)
    d.f(vessel_name='SANTA ODALYS', imo_number=I, voyage_number='41/26', report_date='2026-11-23', latitude='35,412° N',
        longitude='009,127° W', fuel_rob={'HFO': 1204.8, 'MGO': 87.3}, distance_nm=dist, average_speed_kn=avg)
    return d


def rob14():
    d = Doc('rob-14', 'bunker ROB certificate (redelivery)', 'Calibri', 10, page=letter, margins=(58, 58, 64, 60),
            hdr=('Sargasso Chartering LLC', 'Time Charter - Bunker Statement'), pageno='Page {n}', pn_pos='right')
    I = imo(918357)
    d.h(1, 'BUNKER ROB CERTIFICATE - REDELIVERY', size=15, align='l', color=NAVY)
    d.p("Issued under Clause 9 of the Time Charter Party dated 14 January 2026 between Boreal Shipping AS (Owners) and "
        "Sargasso Chartering LLC (Charterers).", size=9.5)
    d.tbl([["Vessel", "BOREAL CREST", "IMO", I],
           ["Redelivery place", "Rotterdam, dropping outward sea pilot", "Date of redelivery", "30 November 2026"],
           ["Time of redelivery", "14:20 LT (13:20 GMT)", "Charter trip", "Trip 12"]],
          widths=[.2, .32, .2, .28], kind='box', hdr=False, lcols=(0, 2), size=9.5, pad=4)
    d.sp(8)
    d.h(2, 'Bunkers on board at redelivery', size=11)
    d.tbl([["Fuel type", "Quantity on redelivery (MT)", "Price (USD / MT)", "Value (USD)"],
           ["VLSFO", "612.8", "585.00", f"{612.8*585:,.2f}"], ["LSMGO", "71.4", "745.00", f"{71.4*745:,.2f}"]],
          widths=[.22, .3, .24, .24], kind='ruled', align=['l', 'r', 'r', 'r'], size=9.5, pad=4)
    d.sp(8)
    d.h(2, 'For reference: bunkers on delivery', size=11)
    d.tbl([["Fuel type", "Quantity on delivery (MT)", "Delivered at", "Date"],
           ["VLSFO", "1,020.0", "Singapore", "2 March 2026"], ["LSMGO", "98.0", "Singapore", "2 March 2026"]],
          widths=[.22, .3, .24, .24], kind='ruled', align=['l', 'r', 'l', 'l'], size=9.5, pad=4)
    d.p("The quantities above have been agreed by the Chief Engineer and the Charterers' bunker surveyor, "
        "Mr. A. Thorsen of ~~Nordic Marine Inspections~~, on the basis of tank soundings and temperature "
        "corrections. Any difference between the sounding-based quantity and the flow-meter record will be dealt "
        "with separately. The price used is the last bunkering price, per Clause 9(c).", before=8, size=9.5)
    d.tbl([["For Owners (Master)", "For Charterers (surveyor)"], ["Capt. G. Halvorsrud", "A. Thorsen"], ["", ""]],
          widths=[.5, .5], kind='ruled', size=9.5, pad=4, minh={2: 30})
    d.f(vessel_name='BOREAL CREST', imo_number=I, report_date='2026-11-30', fuel_rob={'VLSFO': 612.8, 'LSMGO': 71.4})
    return d


def prearr15():
    d = Doc('prearr-15', 'pre-arrival information', 'Consolas', 8.5, margins=(48, 48, 58, 54), lead=11,
            hdr=('PRE-ARRIVAL INFORMATION / MSG 1 OF 1', 'TO: HARBOUR LINK AGENCIES'), pageno='PAGE {n} OF {N}', pn_pos='right')
    I = imo(979043)
    d.h(1, 'PRE-ARRIVAL INFORMATION FOR PORT STATE / TERMINAL', size=12, font='Consolas', align='l')
    d.tbl([["1", "VESSEL NAME / IMO", f"FJORD PROVIDENCE / {I}"],
           ["2", "VOYAGE NO.", "FP-2611"],
           ["3", "MESSAGE DATE", "24 NOV 2026 (TUESDAY)"],
           ["4", "PRESENT POSITION (0800 LT)", "LAT 34°58.2'N  LONG 129°22.7'E"],
           ["5", "ETA PILOT STATION", "25 NOV 2026 0900 LT (PREV. ETA 25 NOV 0600)"],
           ["6", "LAST PORT / DEPARTED", "PORT KLANG, 15 NOV 2026"],
           ["7", "CARGO", "36,100 MT CRUDE PALM OIL (RBD), LOADED PORT KLANG, TO BE DISCHARGED BUSAN"],
           ["8", "ARRIVAL DRAFTS", "FWD 9.8 M / AFT 10.4 M"],
           ["9", "BUNKER / FW", "NOT STATED IN THIS MESSAGE"],
           ["10", "TUG REQUEST", "2 TUGS, ADVISED: TUG SEO-HAE 3 AND TUG HANRYU 11"],
           ["11", "CREW CHANGE / SHORE LEAVE", "NO CREW CHANGE; 2 CREW FOR MEDICAL (DENTAL)"],
           ["12", "NEXT PORT AFTER BUSAN", "ULSAN (BALLAST), ETA 29 NOV"]],
          widths=[.05, .3, .65], kind='plain', hdr=False, font='Consolas', size=8.5, pad=2.5, lcols=(), align=['r', 'l', 'l'])
    d.p("REMARKS: VESSEL HAS NO DEFECTS AFFECTING MANOEUVRABILITY. LAST PSC INSPECTION WAS AT KLANG ON 03 OCT 2026, "
        "ZERO DEFICIENCIES. PLEASE CONFIRM BERTH AND FIRST-LINE TIME. PREVIOUS VESSEL AT TERMINAL (MT BOSPHORUS DAWN) "
        "REPORTED UNDER DISCHARGE THROUGH 25 NOV.", font='Consolas', size=8.5, before=4)
    d.p("MASTER CAPT. E. TOLLEFSEN", font='Consolas', size=8.5, before=6)
    d.f(vessel_name='FJORD PROVIDENCE', imo_number=I, voyage_number='FP-2611', report_date='2026-11-24',
        latitude="34°58.2'N", longitude="129°22.7'E", port_of_loading='PORT KLANG', port_of_discharge='BUSAN')
    return d


def protest16():
    d = Doc('protest-16', 'letter of protest', 'TNR', 11, page=letter, margins=(72, 72, 72, 66), lead=14, align='j')
    I = imo(927316)
    d.h(1, 'M.V. TASMAN OSPREY', size=17, align='c', font='TNR', before=0, after=0)
    d.p("Master's Office - Berth 2, Carrington, Newcastle NSW 2294 - Tel +61 2 5550 0914", size=8.5, align='c', after=2)
    d.rule(0.8, colors.black)
    d.p("26 November 2026", align='r', after=8)
    d.p("Carrington Bulk Terminal Pty Ltd", align='l', after=0)
    d.p("Attention: Terminal Manager", align='l', after=0)
    d.p("Newcastle NSW", align='l', after=10)
    d.p("**LETTER OF PROTEST**", align='c', after=2)
    d.p("**Re: M.V. TASMAN OSPREY (IMO " + I + ") - Voy. 3/26 - slow loading rate**", align='c', after=8)
    d.p("Dear Sir,")
    d.p("The vessel is presently loading a cargo of 62,000 mt thermal coal at your terminal at Newcastle, for "
        "discharge at Kaohsiung, Taiwan, under a voyage charter party. We hereby protest on behalf of the Owners against "
        "the following delays and the resulting loss of time to the vessel:")
    d.li(["Loading commenced at 22:10 on 24 November, but the agreed shiploader rate of 3,000 mt per hour was not "
          "achieved; the average over the first twelve hours was 1,640 mt per hour.",
          "The shiploader stopped four times on 25 November (total 5 h 20 min) due to coal supply interruption from the "
          "stockyard, as recorded in the vessel's deck log.",
          "At 01:30 on 26 November the loading was stopped for 2 h 45 min for a conveyor belt repair.",
          "Neither the terminal nor the shipper provided prior notice of any of the above."], ordered=True, size=11, numfmt='{k}.')
    d.p("The Owners reserve all rights under the Charter Party, including the right to claim demurrage and "
        "detention, and the vessel's time shall continue to count. We request that you acknowledge receipt of this letter "
        "by signing and returning the copy attached. The vessel's previous port was Port Kembla, where she "
        "discharged a cargo of limestone aggregate on 18 November.", before=4)
    d.p("Yours faithfully,", after=20, align='l')
    d.p("Capt. Ioana Vasilescu-Quinn, Master", align='l', after=14)
    d.tbl([["Received (Terminal)", "Name", "Date / time", "Signature"], ["", "", "", ""]], widths=[.28, .26, .24, .22], kind='ruled',
          size=9, pad=5, minh={1: 30})
    d.f(vessel_name='TASMAN OSPREY', imo_number=I, voyage_number='3/26', report_date='2026-11-26',
        port_of_loading='Newcastle', port_of_discharge='Kaohsiung')
    return d


def sailing17():
    d = Doc('sailing-17', 'sailing report (e-mail)', 'CourierNew', 9, margins=(54, 54, 60, 58), lead=11.5,
            hdr=('SAILING REPORT', 'Fwd: GANGA ENDEAVOUR COSP'), ftr=('', '', 'p. {n}'), furn_font='CourierNew')
    I = imo(985220)
    d.tbl([["From:", "master@gangaendeavour.example"], ["To:", "owners@vishala-ship.example; charterers.ops@coalton.example"],
           ["Date:", "21/11/2026 19:02 (UTC+5:30)"], ["Subject:", "MV GANGA ENDEAVOUR (IMO " + I + ") - SAILING REPORT - VOY GE-26/09"]],
          widths=[.12, .88], kind='plain', hdr=False, font='CourierNew', size=9, lcols=(0,), pad=2)
    d.sp(6)
    d.p("DEAR SIRS,", font='CourierNew')
    d.p("VESSEL COMPLETED LOADING AT 14:40 LT AND SAILED FROM PARADIP ON 21 NOV 2026 AT 18:30 LT, "
        "AFTER LOADING 58,420 MT IRON ORE FINES. PORT OF LOADING: PARADIP. PORT OF DISCHARGE: QINGDAO. "
        "NEXT PORT IS QINGDAO, ETA 05 DEC 2026 ABOUT 0600 LT, SUBJECT TO WEATHER. PILOT DISEMBARKED AT 19:05 LT.",
        font='CourierNew')
    d.p("DRAFTS AT SAILING: FWD 12.51 M, AFT 12.88 M, MEAN 12.70 M. TRIM 0.37 M BY THE STERN. B/L FIGURE 58,420.000 MT; "
        "DRAFT SURVEY FIGURE 58,391.600 MT (DIFFERENCE 0.05 PCT, NO PROTEST ISSUED).", font='CourierNew')
    d.p("BUNKERS ON BOARD AT SAILING AND CONSUMPTION SINCE ARRIVAL:", font='CourierNew', after=1)
    d.tbl([["GRADE", "ROB AT SAILING (MT)", "CONS. IN PORT (MT)", "RECEIVED"],
           ["IFO 380", "788.4", "9.6", "NIL"], ["MGO", "92.0", "1.1", "NIL"]],
          widths=[.2, .32, .3, .18], kind='plain', font='CourierNew', size=9, align=['l', 'r', 'r', 'r'], pad=2)
    d.p("SPEED ORDERED BY CHARTERERS: 12.0 KTS; C/P SPEED ABT 13.0 KTS. NO DEFECTS. MAIN ENGINE ON HFO. "
        "SISTER VESSEL GANGA SENTINEL IS BERTHED AFTER US AT PARADIP.", font='CourierNew', before=6)
    d.p("BRGDS", font='CourierNew', after=0)
    d.p("CAPT RAKESH IYENGAR / MV GANGA ENDEAVOUR", font='CourierNew')
    d.f(vessel_name='GANGA ENDEAVOUR', imo_number=I, voyage_number='GE-26/09', report_date='2026-11-21',
        port_of_loading='PARADIP', port_of_discharge='QINGDAO', fuel_rob={'IFO 380': 788.4, 'MGO': 92.0})
    return d


def discharge18():
    d = Doc('discharge-18', 'discharge completion advice', 'Tahoma', 9, margins=(50, 50, 62, 60), lead=11.5,
            hdr=('Gulfstream Maritime Agencies Inc. - Houston', 'Agent circular'), pageno='{n} of {N}', pn_pos='right')
    I = imo(931858)
    d.bar(colors.Color(.15, .45, .3), 5)
    d.h(1, 'DISCHARGE COMPLETION & SAILING ADVICE', size=14, color=colors.Color(.15, .45, .3), before=6)
    d.p("To: Owners / Charterers / Receivers   -   From: Gulfstream Maritime Agencies, Houston Desk   -   Date of advice: "
        "5 December 2026", size=8.5)
    d.tbl([["Vessel", "MT RHINE LANTERN", "IMO", I], ["Voyage", "RL-1126", "Port of discharge", "Houston, Texas"],
           ["Cargo", "Light cycle oil, 38,640 MT (B/L)", "Berth", "Pasadena Terminal Dock 4"]],
          widths=[.13, .35, .2, .32], kind='ruled', hdr=False, lcols=(0, 2), size=9)
    d.h(2, 'Timeline', size=10)
    d.tbl([["Event", "Date", "Time (LT)"], ["Arrived Galveston outer anchorage (EOSP)", "1 Dec 2026", "21:30"],
           ["NOR tendered", "1 Dec 2026", "21:45"], ["Pilot on board, proceeded up Houston Ship Channel", "2 Dec 2026", "05:10"],
           ["All fast", "2 Dec 2026", "08:40"], ["Hoses connected / discharge commenced", "2 Dec 2026", "11:15"],
           ["Discharge completed / hoses disconnected", "5 Dec 2026", "02:30"], ["Pilot on board for departure", "5 Dec 2026", "05:00"],
           ["Last line let go / sailed", "5 Dec 2026", "05:48"]],
          widths=[.58, .24, .18], kind='zebra', size=9, align=['l', 'l', 'c'])
    d.h(2, 'Cargo outturn', size=10)
    d.tbl([["Item", "B/L quantity (MT)", "Shore figure (MT)", "Difference (MT)"],
           ["Light cycle oil", "38,640.2", "38,571.9", "-68.3"], ["Slops retained on board", "-", "-", "112.4"]],
          widths=[.34, .22, .22, .22], kind='zebra', size=9, align=['l', 'r', 'r', 'r'])
    d.p("The vessel sailed in ballast for Corpus Christi (next port), ETA 6 December 2026 1000 LT, to load "
        "clean petroleum products. Tugs used: TUG BAYOU QUEEN and TUG LONGHORN 3. Final disbursement account follows "
        "separately. No claims or letters of protest were lodged by the Receivers.", before=4)
    d.p("Gulfstream Maritime Agencies Inc. - 24 hr duty +1 713 555 0121", size=8)
    d.f(vessel_name='RHINE LANTERN', imo_number=I, voyage_number='RL-1126', report_date='2026-12-05',
        port_of_discharge='Houston, Texas')
    return d


def monthly19():
    d = Doc('monthly-19', 'monthly performance report', 'SegoeUI', 9, page=letter, margins=(48, 48, 64, 58), lead=11.5,
            hdr=('Oceanic Hull & Machinery Review', 'Fleet Performance - Monthly'), ftr=('', '', 'Page {n} of {N}'))
    I = imo(904617)
    d.h(1, 'Vessel Monthly Performance Report - November 2026', size=15, color=NAVY)
    d.tbl([["Vessel", "YARRA SOVEREIGN", "IMO number", I], ["Report date", "1 Dec 2026", "Period", "1 Nov - 30 Nov 2026"],
           ["Vessel type", "Handymax bulk carrier", "Technical manager", "Chesil Ship Management"]],
          widths=[.14, .34, .2, .32], kind='plain', hdr=False, lcols=(0, 2), size=9)
    d.h(2, 'Voyages in the period', size=10.5)
    d.tbl([["Voy.", "From", "To", "Distance (nm)", "Average speed (kn)", "Port days", "Fuel cons. (MT)"],
           ["17", "Brisbane", "Kaohsiung", "3,964.0", "12.4", "4.2", "394.6"],
           ["18", "Kaohsiung", "Hay Point", "3,622.5", "12.9", "5.6", "341.2"],
           ["19", "Hay Point", "Gwangyang (part)", "1,588.0", "12.7", "0.0", "142.3"]],
          widths=[.08, .17, .21, .14, .16, .11, .13], kind='ruled', size=8.5, align=['c', 'l', 'l', 'r', 'r', 'r', 'r'])
    d.h(2, 'Performance indicators', size=10.5)
    d.tbl([["Indicator", "November", "October", "Target"], ["Time at sea (days)", "23.6", "21.9", "-"],
           ["Mean speed over ground (kn)", "12.7", "12.5", "12.5"], ["Main engine load (% MCR)", "71", "69", "70"],
           ["Hull performance loss (%)", "4.8", "4.1", "5.0"], ["CII attained (g CO2 / dwt-nm)", "5.31", "5.44", "5.60"]],
          widths=[.46, .18, .18, .18], kind='zebra', size=8.5, align=['l', 'r', 'r', 'r'])
    d.p("The vessel remained on schedule during the month. Voyage 19 had not been completed at month end and is "
        "reported in the December edition. The next scheduled in-water cleaning is planned for January 2027 at Gwangyang. "
        "Fleet average speed for November was 12.4 kn (twelve vessels).", before=4, size=9, align='j')
    d.f(vessel_name='YARRA SOVEREIGN', imo_number=I, report_date='2026-12-01')
    return d


def posrep20():
    d = Doc('posrep-20', 'position report', 'Courier', 9.5, margins=(60, 60, 64, 60), lead=12,
            hdr=('INMARSAT-C  MSG REF 4417/0239', 'AUTO-FORWARDED'), furn_font='Courier')
    I = imo(955082)
    d.h(1, 'VESSEL DAILY POSITION REPORT', size=12, font='Courier', align='l', after=6)
    lines = ["VSL: EMBER SANDPIPER   IMO: " + I,
             "DTG: 241200Z NOV 26",
             "POSN: 36 12.4 N / 014 58.7 E",
             "CRS: 092 DEG   SPD NOW: 15.8 KTS",
             "DIST LAST 24 HRS: 367.2 NM   AVG SPD LAST 24 HRS: 15.3 KTS",
             "NEXT WPT: 35 40.0 N 016 30.0 E, ETA WPT 241900Z",
             "DEST ETA: PORT SAID PILOT STN 270500Z NOV",
             "WX: WIND W 5, SEA MOD, SWELL W 1.5 M, VIS 8 NM",
             "ENG: MAIN ENGINE 82 RPM, NO DEFECTS, FUEL CHANGEOVER NOT REQUIRED",
             "OTHER: MV MARIGOLD BAY PASSED STBD SIDE CPA 1.2 NM AT 0930Z. NO PIRACY REPORTS",
             "BRGDS MASTER CAPT N. PETRAKIS"]
    for ln in lines:
        d.p(ln, font='Courier', size=9.5, after=3)
    d.f(vessel_name='EMBER SANDPIPER', imo_number=I, report_date='2026-11-24', latitude='36 12.4 N', longitude='014 58.7 E',
        distance_nm=367.2, average_speed_kn=15.3)
    return d


def engine21():
    d = Doc('engine-21', 'engine department daily return', 'Calibri', 9.5, margins=(48, 48, 62, 58),
            hdr=('Terranova Maritime Services - Technical Dept.', 'ER-DR-01'), pageno='Page {n}/{N}', pn_pos='right')
    I = imo(890574)
    d.h(1, 'ENGINE DEPARTMENT - DAILY FUEL AND PERFORMANCE RETURN', size=13, color=RUST)
    d.tbl([["Ship", "TERRANOVA DUNE", "IMO", I], ["Log date", "2026-11-26", "Voy. ref.", "2611"],
           ["Position at 1200", "24°10.6'S", "", "038°46.2'W"]],
          widths=[.2, .3, .2, .3], kind='box', hdr=False, lcols=(0, 2), size=9.5, pad=4)
    d.sp(6)
    d.h(2, 'Fuel remaining and consumption (kg)', size=10.5)
    d.tbl([["Grade", "Remaining on board (kg)", "Consumed 24 h (kg)", "Received (kg)", "Density @15C"],
           ["HFO 380", "412,600", "34,900", "0", "0.9812"], ["MGO", "58,900", "1,150", "0", "0.8531"]],
          widths=[.2, .28, .22, .15, .15], kind='ruled', size=9.5, align=['l', 'r', 'r', 'r', 'r'], pad=4)
    d.sp(6)
    d.h(2, 'Main engine and speed', size=10.5)
    d.tbl([["Engine distance (nm)", "Observed distance (nm)", "Mean RPM", "Slip (%)", "Running hours (h)"],
           ["318.4", "312.0", "74.2", "-2.1", "24.0"]],
          widths=[.22, .24, .16, .14, .24], kind='ruled', size=9.5, align=['c'] * 5, pad=4)
    d.sp(6)
    d.p("Remarks: No. 3 cylinder exhaust temperature deviation noted and monitored, within limits. Scavenge air cooler "
        "differential pressure 0.021 bar. Auxiliary engines no. 1 and 2 on load alternately; no. 3 on standby. "
        "Purifier no. 2 cleaned. Daily tank sounding comparison with flow meter: +0.3%.", size=9.5)
    d.tbl([["Chief Engineer", "M. Karagiannis", "2nd Engineer", "O. Bello"]], widths=[.2, .3, .2, .3], kind='plain', hdr=False,
          lcols=(0, 2), size=9.5)
    d.f(vessel_name='TERRANOVA DUNE', imo_number=I, voyage_number='2611', report_date='2026-11-26', latitude="24°10.6'S",
        longitude="038°46.2'W", fuel_rob={'HFO 380': 412.6, 'MGO': 58.9})
    return d


def claim22():
    d = Doc('claim-22', 'speed and consumption claim letter', 'Candara', 10.5, margins=(60, 60, 70, 62), lead=14, align='l',
            hdr=('Tideline Commodities Pte Ltd', 'Performance Claims'), ftr=('Our ref. TC/PC/2611/ACP', '', 'Page {n} of {N}'))
    I = imo(950668)
    d.h(1, 'Tideline Commodities Pte Ltd', size=17, color=TEAL, before=0, after=0)
    d.p("Chartering & Operations, 18 Anson Road, Singapore", size=8.5, after=2)
    d.rule(1.0, TEAL)
    d.p("Date: 8 December 2026", after=6)
    d.p("Messrs. Kallis & Danaos Shipping S.A. (Owners)", after=0)
    d.p("By e-mail only", after=8)
    d.p("**Re: MV AEGEAN COMPASS (IMO " + I + "), voyage ACP-1126 - Speed and consumption claim**", after=8)
    d.p("Dear Sirs,")
    d.p("We refer to the above vessel's voyage from Richards Bay (loading port) to Mundra (discharge port) with a cargo of "
        "coal, completed on 7 December 2026, and to the vessel's logs and our weather routing analysis, which we enclose. "
        "On the basis of those records we hold that the vessel under-performed against the Charter Party warranty, as "
        "set out in the table below.")
    dist, avg = 4196.8, 12.1
    hours = dist / avg
    d.tbl([["", "Charter Party", "Actual", "Difference"],
           ["Speed (knots)", "14.0", n1(avg), n1(avg - 14.0)],
           ["Consumption VLSFO (mt/day)", "29.0", "27.6", "-1.4"],
           ["Distance steamed (nm)", "-", n1(dist, 1, thou=True), "-"],
           ["Steaming time (days)", "12.5", n1(hours / 24), n1(hours / 24 - 12.5)]],
          widths=[.4, .2, .2, .2], kind='ruled', size=9.5, align=['l', 'r', 'r', 'r'], pad=4)
    d.p("The vessel's performance was reviewed with the weather in mind. The logs show winds of Beaufort 4 or below for "
        "78 percent of the passage and no weather days in excess of Beaufort 6. The Master's own remarks in the "
        "noon reports attribute the lower speed to fouling of the hull; the vessel's last dry-dock was in 2024. "
        "The ordered speed was 13.0 knots for the first three days, which we have excluded from the claim.", before=6)
    d.p("We therefore claim the speed deficiency of 1.9 knots against the warranted speed, equal to about 2.0 days of "
        "additional time, valued at the daily hire rate of USD 14,250, which gives a claim of USD 28,500. Please "
        "let us have your comments within 14 days. The previous voyage ACP-1025 was settled in full on 12 October.")
    d.p("Yours faithfully,", before=4, after=16)
    d.p("Priya Nambiar, Senior Operations Analyst", after=0)
    d.p("Tideline Commodities Pte Ltd", after=0)
    d.f(vessel_name='AEGEAN COMPASS', imo_number=I, voyage_number='ACP-1126', report_date='2026-12-08',
        port_of_loading='Richards Bay', port_of_discharge='Mundra', distance_nm=dist, average_speed_kn=avg)
    return d


def weather23():
    d = Doc('weather-23', 'heavy weather report', 'Trebuchet', 9.5, margins=(54, 54, 66, 60), lead=12.5,
            hdr=('Severn Courage - Master to Owners', 'HEAVY WEATHER REPORT'), pageno='Page {n} of {N}', pn_pos='right')
    I = imo(961437)
    d.h(1, 'REPORT OF HEAVY WEATHER', size=15, before=2)
    d.tbl([["Vessel", "SEVERN COURAGE", "IMO No", I], ["Voyage", "22/2026", "Date of report", "21 November 2026"],
           ["Voyage legs", "Rotterdam (loading port) to Halifax, Nova Scotia (discharge port)", "Master", "Capt. W. Pritchard-Okafor"]],
          widths=[.14, .38, .17, .31], kind='ruled', hdr=False, lcols=(0, 2), size=9)
    d.h(2, '1. Weather encountered')
    d.p("Storm force winds from the south-west were encountered from 0200 UTC on 20 November, reaching Beaufort 10 "
        "at the peak around 0900 UTC. Significant wave height was estimated at 7 to 8 m with a confused swell from "
        "the west. The vessel was hove-to between 0610 and 1730 UTC at about 4 knots.", align='j')
    d.tbl([["Time (UTC)", "Wind", "Sea", "Position (lat / long)", "Speed (kn)"],
           ["20 Nov 0000", "SW 7", "Rough", "49°12.0'N 028°40.3'W", "13.6"],
           ["20 Nov 0600", "SW 9", "Very rough", "49°25.1'N 030°18.9'W", "9.8"],
           ["20 Nov 1200", "SW 10", "Very high", "49°30.4'N 030°52.0'W", "4.1"],
           ["20 Nov 1800", "WSW 8", "High", "49°33.0'N 031°10.6'W", "6.7"],
           ["21 Nov 0000", "W 7", "Rough", "49°38.8'N 032°05.4'W", "11.2"]],
          widths=[.2, .14, .18, .3, .18], kind='ruled', size=9, align=['l', 'c', 'l', 'l', 'r'], pad=3.5)
    d.h(2, '2. Damage and actions')
    d.li(["Lashing of three deck-stowed steel coils on hatch no. 2 worked loose; re-secured with additional wires after the weather moderated.",
          "Port lifeboat cover torn; lifeboat itself undamaged.",
          "Navigation lights and radars remained fully operational throughout.",
          "No injuries. Cargo temperature and hold bilges checked every four hours; no ingress of water."])
    d.h(2, '3. Time lost')
    d.p("Estimated time lost to the weather is 14.5 hours, based on a comparison between actual passage and the planned "
        "ETA. Revised ETA Halifax is 27 November 2026 at 1400 local time (previously 26 November 0900). A protest will be "
        "noted at the first port of call. The vessel MV ~~Kittiwake Star~~ was in company and reported similar "
        "conditions.", align='j')
    d.f(vessel_name='SEVERN COURAGE', imo_number=I, voyage_number='22/2026', report_date='2026-11-21',
        port_of_loading='Rotterdam', port_of_discharge='Halifax, Nova Scotia')
    return d


def mastermail24():
    d = Doc('mastermail-24', 'master daily e-mail', 'Arial', 10, margins=(60, 60, 60, 60), lead=13,
            hdr=('Fwd: noon', 'Printed from Outlook'), ftr=('', '', '{n}/{N}'), furn_font='Arial')
    d.tbl([["From:", "ANNE-LIES <anne-lies@coaster-mail.example>"], ["Sent:", "Friday, November 27, 2026 12:20 PM"],
           ["To:", "kees@dijkstra-coasters.example"], ["Subject:", "noon 27/11"]],
          widths=[.12, .88], kind='plain', hdr=False, lcols=(0,), size=10)
    d.sp(8)
    d.p("hi kees,", after=6)
    d.p("noon pos 54-12.3N 003-45.1E. covered 245 nm since yesterday noon, avg 10.2 kn, wind SW 6 against us for the "
        "first part but ok now. ROB GO 38.2 mt, no lube issues. we are heading to Gdansk to discharge the fertiliser, "
        "ETA sunday 29th around 0600 local, pilot ordered via the agent.", after=6)
    d.p("nothing special on board. ME running 780 rpm. the coaster ~~Marie Katrin~~ overtook us at 0800 after the "
        "Elbe approaches and the cadet cleaned the bridge windows. next report tomorrow.", after=6)
    d.p("grtz,", after=0)
    d.p("Jelle (master)", after=12)
    d.rule(0.4)
    d.p("From: Kees Dijkstra", size=9, color=colors.Color(.3, .3, .3), after=0)
    d.p("Sent: Thursday, November 26, 2026 9:12 AM", size=9, color=colors.Color(.3, .3, .3), after=0)
    d.p("Please remember to send the cargo documents for the Gdansk agent. The charterers want the arrival draft "
        "info 24 h before.", size=9, color=colors.Color(.3, .3, .3), before=2)
    d.f(vessel_name='ANNE-LIES', report_date='2026-11-27', latitude='54-12.3N', longitude='003-45.1E',
        fuel_rob={'GO': 38.2}, distance_nm=245.0, average_speed_kn=10.2, port_of_discharge='Gdansk')
    return d


DOCS = [noon01, noon02, noon03, arrival04, departure05, bunker06, sof07, nor08, voyinstr09, agentmail10, pda11, perf12,
        noon13, rob14, prearr15, protest16, sailing17, discharge18, monthly19, posrep20, engine21, claim22, weather23,
        mastermail24]
SCANS = {'noon-01': 11, 'arrival-04': 12, 'bunker-06': 13, 'sof-07': 14, 'nor-08': 15, 'protest-16': 16}
OUT = os.path.join(BASE)


def build_all():
    for fn in DOCS:
        d = fn()
        folder = os.path.join(OUT, d.id)
        os.makedirs(folder, exist_ok=True)
        pdf = os.path.join(folder, 'doc.pdf')
        d.build(pdf)
        with open(os.path.join(folder, 'truth.json'), 'w', encoding='utf-8') as f:
            json.dump(d.truth(), f, ensure_ascii=False, indent=1)
        if d.id in SCANS:
            make_scan(pdf, os.path.join(folder, 'scan.pdf'), SCANS[d.id])
        print(d.id, d.N, 'pages', 'scan' if d.id in SCANS else '')


# =================================================================== verification
def pdf_text(path):
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(path)
    txt, pages = [], []
    for i in range(len(pdf)):
        tp = pdf[i].get_textpage()
        txt.append(tp.get_text_range())
        pages.append((pdf[i], tp))
    return '\n'.join(txt), pdf


def blocks_tokens(t):
    toks, ordc = [], 0
    prev = None
    for b in t['blocks']:
        if b['type'] == 'table':
            for r in b['rows']:
                for c in r:
                    toks += c.split()
        else:
            toks += ''.join(r['t'] for r in b['runs']).split()
        if b['type'] == 'list_item':
            if b['ordered']:
                ordc = ordc + 1 if prev == 'o' else 1
                toks.append(f"{ordc}.")
                prev = 'o'
            else:
                toks.append('\u2022')
                prev = 'u'
        else:
            prev = None
    return toks


def nums_in(text):
    out = set()
    for m in re.finditer(r'\d[\d.,]*\d|\d', text):
        s = m.group(0)
        for cand in (s.replace(',', ''), s.replace('.', '').replace(',', '.'), s.replace(',', '.')):
            try:
                out.add(round(float(cand), 3))
                out.add(round(float(cand) / 1000, 3))
            except ValueError:
                pass
    return out


def verify():
    import numpy as np
    from collections import Counter
    FIELDS = ['vessel_name', 'imo_number', 'voyage_number', 'report_date', 'port_of_loading', 'port_of_discharge',
              'latitude', 'longitude', 'fuel_rob', 'distance_nm', 'average_speed_kn']
    cnt = Counter()
    total_vals = 0
    nscan = 0
    problems = 0
    ids = sorted(x for x in os.listdir(OUT) if os.path.isdir(os.path.join(OUT, x)))
    print('documents:', len(ids))
    for i in ids:
        folder = os.path.join(OUT, i)
        t = json.load(open(os.path.join(folder, 'truth.json'), encoding='utf-8'))
        txt, pdf = pdf_text(os.path.join(folder, 'doc.pdf'))
        nows = re.sub(r'\s+', '', txt)
        msgs = []
        # fields
        for k, v in t['fields'].items():
            if k not in FIELDS:
                msgs.append('unknown field ' + k)
            cnt[k] += 1
            total_vals += len(v) if k == 'fuel_rob' else 1
            if k in ('vessel_name', 'imo_number', 'voyage_number', 'port_of_loading', 'port_of_discharge', 'latitude',
                     'longitude'):
                if re.sub(r'\s+', '', v) not in nows:
                    msgs.append(f'{k}={v!r} not in text')
            if k == 'imo_number' and not imo_ok(v):
                msgs.append('bad IMO check digit ' + v)
            if k == 'report_date':
                try:
                    dt.date.fromisoformat(v)
                except ValueError:
                    msgs.append('bad date')
            if k in ('distance_nm', 'average_speed_kn'):
                if round(float(v), 3) not in nums_in(txt):
                    msgs.append(f'{k}={v} number not found')
            if k == 'fuel_rob':
                for g, q in v.items():
                    if re.sub(r'\s+', '', g) not in nows:
                        msgs.append(f'grade {g} not in text')
                    if round(float(q), 3) not in nums_in(txt):
                        msgs.append(f'fuel {g}={q} number not found')
        # all IMO numbers printed in the document (including other ships) must have valid check digits
        for m in set(re.findall(r'IMO(?:\s*(?:No\.?|number)?:?\s*)?\s*(\d{7})\b', txt)):
            if not imo_ok(m):
                msgs.append('printed IMO invalid ' + m)
        # coverage
        ftoks = []
        for fs in t['furniture']:
            fsn = re.sub(r'\s+', '', fs)
            occ = sum(1 for k in range(len(pdf)) if fsn in re.sub(r'\s+', '', pdf[k].get_textpage().get_text_range()))
            ftoks += fs.split() * occ
        exp, got = Counter(blocks_tokens(t) + ftoks), Counter(txt.split())
        miss, extra = exp - got, got - exp
        if miss:
            msgs.append('in blocks not in pdf: ' + str(dict(list(miss.items())[:8])))
        if extra:
            msgs.append('in pdf not in blocks: ' + str(dict(list(extra.items())[:8])))
        # layout: overlaps and bounds
        for pi in range(len(pdf)):
            page = pdf[pi]
            W, H = page.get_size()
            tp = page.get_textpage()
            n = tp.count_chars()
            boxes = []
            s = tp.get_text_range()
            for ci in range(n):
                ch = s[ci] if ci < len(s) else ' '
                if ch.isspace() or ch in '\r\n\ufffe':
                    continue
                l, b, r, tt = tp.get_charbox(ci)
                if r - l > 0.01 and tt - b > 0.01:
                    boxes.append((l, b, r, tt))
            a = np.array(boxes)
            if len(a):
                if a[:, 0].min() < 14 or a[:, 1].min() < 14 or a[:, 2].max() > W - 14 or a[:, 3].max() > H - 14:
                    msgs.append(f'page {pi+1}: text near/outside page edge')
                ov = np.maximum(0, np.minimum(a[:, None, 2], a[None, :, 2]) - np.maximum(a[:, None, 0], a[None, :, 0])) * \
                     np.maximum(0, np.minimum(a[:, None, 3], a[None, :, 3]) - np.maximum(a[:, None, 1], a[None, :, 1]))
                ar = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1])
                mn = np.minimum(ar[:, None], ar[None, :])
                frac = ov / np.maximum(mn, 1e-6)
                np.fill_diagonal(frac, 0)
                bad = np.argwhere(np.triu(frac > 0.35))
                if len(bad):
                    msgs.append(f'page {pi+1}: {len(bad)} overlapping char pairs')
        sc = os.path.join(folder, 'scan.pdf')
        if os.path.exists(sc):
            nscan += 1
            stxt, spdf = pdf_text(sc)
            if stxt.strip():
                msgs.append('scan has text layer')
            if len(spdf) != len(pdf):
                msgs.append('scan page count differs')
        print(('OK   ' if not msgs else 'FAIL ') + i, f'({len(pdf)}p)', '; '.join(msgs))
        problems += bool(msgs)
    print('scans:', nscan, ' field values:', total_vals, ' docs with problems:', problems)
    print('per-field document counts:', {k: cnt[k] for k in FIELDS})
    print('min per field:', min(cnt[k] for k in FIELDS))


def render_png(outdir):
    import pypdfium2 as pdfium
    from PIL import Image
    os.makedirs(outdir, exist_ok=True)
    for i in sorted(x for x in os.listdir(OUT) if os.path.isdir(os.path.join(OUT, x))):
        pdf = pdfium.PdfDocument(os.path.join(OUT, i, 'doc.pdf'))
        ims = [pdf[k].render(scale=1.15).to_pil().convert('RGB') for k in range(len(pdf))]
        for part in range(0, len(ims), 2):
            grp = ims[part:part + 2]
            W = sum(g.width for g in grp) + 6 * (len(grp) - 1)
            sheet = Image.new('RGB', (W, max(g.height for g in grp)), (120, 120, 120))
            x = 0
            for g in grp:
                sheet.paste(g, (x, 0))
                x += g.width + 6
            sheet.save(os.path.join(outdir, f'{i}_{part//2+1}.png'))


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'verify':
        verify()
    elif len(sys.argv) > 2 and sys.argv[1] == 'png':
        render_png(sys.argv[2])
    elif len(sys.argv) > 2 and sys.argv[1] == 'one':
        for fn in DOCS:
            if fn().id == sys.argv[2]:
                d = fn()
                d.build(os.path.join(OUT, d.id, 'doc.pdf'))
    else:
        build_all()
