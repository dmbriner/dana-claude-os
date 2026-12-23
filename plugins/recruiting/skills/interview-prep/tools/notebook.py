"""Notebook look for every booklet (Dana, 2026-12-16): a pastel spiral-notebook cover with a cream label (her name, start
date, score), and clickable colored tabs down the right edge of every page after the cover. Tabs are shades of the theme's
notebook color (light -> dark), the tab for the page you're on sticks out, and the text is sized to fit inside each tab.
Used by build_qset.py; the theme key "nb_base" sets the notebook color (default: the theme accent)."""
import json, html, re
from pathlib import Path
import fitz


def _root():
    p = Path(__file__).resolve()
    for d in p.parents:
        if (d / '.claude-plugin' / 'marketplace.json').exists(): return d
    return None


def owner_name():
    r = _root()
    try:
        prof = json.load(open(r / 'private' / 'profile.json'))
        return prof.get('notebook_name') or prof.get('name') or ''
    except Exception:
        return ''


def mix(a, b, t):
    a = [int(a[i:i + 2], 16) for i in (1, 3, 5)]; b = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return '#' + ''.join(f'{round(x + (y - x) * t):02X}' for x, y in zip(a, b))


def rgb(h): return tuple(int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))


def lum(h):
    r, g, b = rgb(h); return 0.299 * r + 0.587 * g + 0.114 * b


def palette(TH):
    base = TH.get('nb_base') or TH['accent']
    return {'base': base, 'light': mix(base, '#FFFFFF', .80), 'paper': mix(base, '#FFFFFF', .70), 'ink': mix(base, '#000000', .45)}


def shades(TH, n):
    """Pastel to medium shades of the notebook color, light enough that one dark text color reads on every tab."""
    p = palette(TH); lo, hi = mix(p['base'], '#FFFFFF', .90), mix(p['base'], '#FFFFFF', .42)
    return [mix(lo, hi, i / max(n - 1, 1)) for i in range(n)]


def cover_html(S, TH, kind, nq, marker=''):
    """Full-bleed spiral notebook cover. kind = 'Questions' or 'Answer Key'.
    With TH['cover_uri'] (Missoni themes, Dana 2026-12-23): the print fills the cover, no rings, no words on the print,
    only a small cream tag in the corner with the set number and the date the set was made."""
    p = palette(TH); esc = lambda t: html.escape(str(t), quote=False)
    if TH.get('cover_uri'):
        n = re.search(r'(\d+)', S.get('name', '')); made = S.get('built', '')
        try:
            import datetime as _dt; made = _dt.date.fromisoformat(made).strftime('%B %-d, %Y')
        except Exception: pass
        sc = "font-family:'Helvetica Neue',Arial,sans-serif;font-size:8pt;letter-spacing:2pt;text-transform:uppercase"
        return (f'<div class="nbcover">{marker}<img src="{TH["cover_uri"]}" style="position:absolute;inset:0;width:100%;height:100%;object-fit:cover">'
                f'<div style="position:absolute;inset:0 auto 0 0;width:.42in;background:linear-gradient(90deg,rgba(0,0,0,.16),rgba(255,255,255,.08) 60%,transparent)"></div>'
                f'<div style="position:absolute;right:.75in;bottom:.7in;background:#FFFDF9;border-radius:6pt;padding:12pt 16pt;text-align:right;'
                f'box-shadow:0 1.5pt 5pt rgba(0,0,0,.2);color:{TH.get("nb_ink", "#2A2726")}">'
                f'<div style="font-family:Didot,Georgia,serif;font-size:26pt;line-height:1;color:#2A2726">No. {n.group(1) if n else ""}</div>'
                f'<div style="{sc};margin-top:6pt">{"Answer Key · " if kind != "Questions" else ""}Made {esc(made)}</div></div></div>')
    logo = f'<img src="{TH["logo_uri"]}" style="height:20pt">' if TH.get('logo_uri') else ''
    rings = ''.join(
        f'<div style="position:absolute;left:.18in;top:{0.55 + i * 0.42}in;width:.55in;height:.16in;border-radius:10pt;background:linear-gradient(#f6f6f6,#a5a5a5)"></div>'
        f'<div style="position:absolute;left:.5in;top:{0.57 + i * 0.42}in;width:.12in;height:.12in;border-radius:50%;background:#fff;box-shadow:inset 0 1pt 2pt rgba(0,0,0,.4)"></div>'
        for i in range(24))
    rows = [('Name', owner_name()), ('Started', '')] + ([('Score', f'&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;&nbsp;/ {nq}')] if kind == 'Questions' else [('Checked', '')])
    fields = ''.join(f'<div style="display:flex;gap:8pt;margin-top:12pt;font-size:11pt"><span style="width:62pt;color:#777">{l}</span>'
                     f'<span style="flex:1;border-bottom:.8pt solid #bbb;font-style:italic">{esc(v) if l == "Name" else v}</span></div>' for l, v in rows)
    meta = ''.join(f'<div style="font-size:9.5pt;color:#666;margin-top:3pt">{esc(m)}</div>' for m in (S.get('meta') or [])[:3])
    sc = "font-family:'Helvetica Neue',Arial,sans-serif;font-size:8.5pt;letter-spacing:2.5pt;text-transform:uppercase"
    return (f'<div class="nbcover">{marker}<div style="position:absolute;inset:0;background:{p["light"]};'
            f'background-image:repeating-linear-gradient(45deg,rgba(255,255,255,.28) 0 2pt,transparent 2pt 5pt)"></div>{rings}'
            f'<div style="position:absolute;left:1.9in;right:1.1in;top:2.4in;background:#FBFAF4;border-radius:10pt;padding:26pt 30pt;'
            f'box-shadow:0 2pt 6pt rgba(0,0,0,.15);color:#1d1e22">'
            f'<div style="display:flex;justify-content:space-between;align-items:center">{logo}<span style="{sc}">{esc(kind)}</span></div>'
            f'<div style="font-size:30pt;font-weight:bold;margin-top:14pt;line-height:1.1">{esc(S["title"])}</div>'
            f'<div style="{sc};color:#777;margin-top:6pt;line-height:1.5">{esc(S["course"])}</div>{meta}{fields}</div>'
            f'<div style="position:absolute;left:1.9in;bottom:.7in;{sc};color:{p["ink"]}">{esc(S.get("date", ""))}</div></div>')


COVER_CSS = """
.nbcover{page:bleed;position:relative;width:8.5in;height:10.98in;overflow:hidden;break-after:page;margin:0}
.q.xtra h3 span{font-style:italic}
"""


def _layout(lines, h, w, maxfs=7.0, minfs=4.8):
    """Fit a label inside a tab: text runs along the tab's height h; lines stack across its width w.
    Tries one line per item first, then wraps the longest item; shrinks the font; truncates with '..' only as a last resort."""
    def fits(ls, fs): return (max(fitz.get_text_length(l, 'helv', fs) for l in ls) <= h - 6) and (len(ls) * fs * 1.22 <= w - 2)
    cands = [lines]
    if len(lines) >= 1:
        flat = [lines[0]] + [' '.join(lines[1:])] if len(lines) > 1 else lines
        cands = [flat, lines] + [[lines[0]] + wrap(' '.join(lines[1:]), k, 9) for k in (2, 3)] if len(lines) > 1 else [lines, wrap(lines[0], 2, 9), wrap(lines[0], 3, 8)]
    fs = maxfs
    while fs >= minfs:
        for c in cands:
            c = [x for x in c if x]
            if fits(c, fs): return fs, c
        fs -= .2
    fs = minfs; c = [x for x in cands[0] if x]
    while len(c) * fs * 1.22 > w - 2 and len(c) > 1: c = c[:-1]
    out = []
    for l in c:
        while fitz.get_text_length(l, 'helv', fs) > h - 6 and len(l) > 3: l = l[:-3].rstrip() + '..'
        out.append(l)
    return fs, out


def wrap(label, n=2, width=16):
    words, lines, cur = label.split(), [], ''
    for w in words:
        if cur and len(cur) + 1 + len(w) > width and len(lines) < n - 1: lines.append(cur); cur = w
        else: cur = (cur + ' ' + w).strip()
    lines.append(cur); return lines


def add_tabs(doc, TH, tabs, first_page=1):
    """tabs: [(lines, start, end)] with 1-based inclusive page ranges; target = start. Drawn on every page >= first_page+1."""
    if not tabs: return
    W, H = doc[0].rect.width, doc[0].rect.height
    top, bot = 34, H - 30; n = len(tabs)
    th = min(60, (bot - top) / n - 2.5); gap = 2.5
    cols = shades(TH, n)
    glass = TH.get('nb_glass') and TH.get('nb_tabs')
    if glass:  # clear-glass tabs: the print's stripe colors, softened to pastel, see-through, with a white sheen and edge
        cols = [mix(TH['nb_tabs'][k % len(TH['nb_tabs'])], '#FFFFFF', .38) for k in range(n)]
    for pno in range(first_page, len(doc)):
        pg = doc[pno]; cur = pno + 1
        for k, (lines, s, e) in enumerate(tabs):
            on = s <= cur <= e
            x0 = W - (44 if on else 30); y0 = top + k * (th + gap)
            r = fitz.Rect(x0, y0, W + 8, y0 + th)
            if on: pg.draw_rect(r + (-1.5, 1.5, -1.5, 1.5), color=None, fill=(0, 0, 0), fill_opacity=.18, radius=.22)
            if glass:
                pg.draw_rect(r, color=None, fill=rgb(cols[k]), fill_opacity=.82 if on else .6, radius=.22)
                pg.draw_rect(fitz.Rect(r.x0 + 1.5, r.y0 + 1.5, W - 1, r.y0 + th * .42), color=None, fill=(1, 1, 1), fill_opacity=.38, radius=.3)  # sheen
                pg.draw_rect(r, color=(1, 1, 1), width=.8, stroke_opacity=.95, fill=None, radius=.22)                                          # glass edge
                pg.draw_rect(r + (0, 0, 0, 0), color=rgb(mix(cols[k], '#000000', .18)), width=.3, stroke_opacity=.35, fill=None, radius=.22)
            else:
                pg.draw_rect(r, color=None, fill=rgb(cols[k]), radius=.22)
            band = fitz.Rect(x0 + 2, y0 + 2, W - 1, y0 + th - 2)
            fs, ls = _layout(lines, th, band.width, 7.2 if on else 6.6)
            txt = rgb(mix(palette(TH)['base'], '#000000', .55))  # one text color on every tab
            while pg.insert_textbox(band, '\n'.join(ls), fontsize=fs, fontname='hebo' if on else 'helv', color=txt, rotate=270, align=1) < 0 and fs > 4:
                fs -= .3  # never leave a tab blank: shrink until PyMuPDF reports the text fit
            pg.insert_link({'kind': fitz.LINK_GOTO, 'from': fitz.Rect(x0, y0, W, y0 + th), 'page': s - 1, 'to': fitz.Point(0, 0)})


SHORT = {'Merger Model (M&A)': 'M&A', 'Leveraged Buyouts (LBOs)': 'LBO', 'Enterprise & Equity Value': 'EV / Equity',
         'General Brain Teasers': 'Brain teaser', 'Finance Brain Teasers': 'Brain teaser', 'Market Knowledge': 'Markets',
         'Accounting': 'Accounting', 'Hardware & Semiconductors': 'Semis', 'Energy, Power & Renewables': 'Power',
         'Financial Institutions': 'FIG', 'Technology, Media & Telecom': 'TMT', 'Consumer & Retail': 'Consumer',
         'Healthcare': 'Healthcare', 'Restructuring': 'RX', 'Discounted Cash Flow (DCF)': 'DCF'}


def short_topic(tag):
    t = re.sub(r'\s+Group$', '', (tag or '').split(' · ')[0].strip())
    return SHORT.get(t, re.sub(r'\s*\(.*?\)', '', t))
