"""Build an interview problem set in the MATH 383 booklet style (HTML -> headless Chrome PDF).
usage: build_qset.py <set.json> <out_dir> [--theme <name>]
ONE PDF per set: cover, questions with ruled writing space, then the Answer Key at the back.
Every answer shows a short "Concise answer" box (q["concise"]) and the full "Comprehensive answer" (q["answer"]).
Themes (themes/themes.json, or "theme" in the set JSON) set the logo and colors: uvimco (firm sets), ibvine (IB Vine),
daily (Daily Pack drills); no theme = "house" (same look, no logo). A missing "concise" is auto-built from the answer.
Sources: a question may carry "sources": [{"title": "...", "path": "x.pdf"}]. Default: each answer lists its sources (titles link
to the files) and every cited PDF is copied into <out_dir>/Sources/<name>/ with an index of which answer cites which file.
With "attach_sources": true (or --attach-sources) the PDFs are instead inserted after each answer and bookmarked under it.
set.json: {"name": "file stem", "course": "cover line", "title": "...", "runhead": "...", "date": "December 2026",
           "note": "...", "instructions": ["..."],
           "questions": [{"q": "...", "tag": "Resume · ITC", "level": "optional", "hint": "optional", "why": "optional (what they test)",
                          "concise": "2-4 lines, say it out loud", "answer": "comprehensive, markdown-ish", "lines": 22, "key_only": false}],
           "theme": "uvimco" (optional),
           "key_intro": {"title": "...", "body": "markdown-ish"}  (optional primer at the start of the answer key)}
Output (Dana, 2026-12-16): ONE PDF, answers at the end (she briefly wanted a separate key; "split_key": true or --split-key
still makes '<name> – Questions (<date>).pdf' + '<name> – Answer Key (<date>).pdf'), tight line spacing ("compact"), and the
NOTEBOOK look (notebook.py): pastel spiral-notebook cover with her name, a blank "extra space" page after every problem, lined Notes
pages at the end, and clickable colored tabs on the right edge of every page (one per problem when a set has <= 12 problems, else one
per section, plus Answers / Notes / Contents). Tabs are drawn into the page and link to page numbers, so they survive GoodNotes import.
"notebook": false turns the notebook look off. Old versions are never deleted: each build is stamped with its date ("version_date" or today), a
rebuild the same day replaces that day's files, and --new-version adds ' v2', ' v3'... instead. Opt out per set with
"split_key": false (one PDF, key at the back), "compact": false (roomy one-question-per-page layout), "versioned": false (plain '<name>.pdf')."""
import json, sys, html, subprocess, tempfile, shutil, importlib.util, os, datetime
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[2] / 'ib-vine' / 'tools'
CSS = (TOOLS / 'booklet.css').read_text() + '''
table.fs{border-collapse:collapse;margin:6pt 0 8pt;font-size:9pt;border:1pt solid #333;min-width:60%;max-width:100%;break-inside:avoid}
table.fs th{border-bottom:1pt solid #333;padding:3pt 6pt;background:#f2f2f2;font-weight:bold;white-space:normal;font-size:8.5pt;vertical-align:bottom}
table.fs td{word-break:normal;overflow-wrap:anywhere}table.fs.wide{font-size:8pt;width:100%}table.fs.wide td.n{white-space:normal}table.fs.wide th,table.fs.wide td{padding:2pt 4pt}img{max-width:100%}table{max-width:100%}p,li,td,th,figcaption{overflow-wrap:anywhere}
table.fs td{padding:2pt 8pt}table.fs .n{text-align:right;font-variant-numeric:tabular-nums}table.fs td.n{white-space:nowrap}table.fs td.t{text-align:left;white-space:normal}table.fs .l{text-align:left}
table.fs tr.tot td{font-weight:bold;border-top:.8pt solid #333}table.fs tr.fsec td{font-style:italic;font-weight:normal;font-size:9.5pt;padding-top:5pt;color:#333;border:none;text-align:left}
div.formula{border:1pt solid #333;padding:4pt 9pt;margin:5pt 0;display:inline-block;font-family:Georgia,serif;font-style:italic;background:#fafafa}
figure.chart{margin:6pt 0 10pt;break-inside:avoid}figure.chart img{width:100%;max-width:6.2in;border:.5pt solid #ddd}
figure.chart figcaption{font-size:8pt;color:#555;margin-top:2pt}'''
CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
import re

def fmt(t):
    t = html.escape(t, quote=False)
    t = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', t)
    return re.sub(r'(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])', r'<i>\1</i>', t)

def _cell(c):
    c = c.strip(); b = c.startswith('**') and c.endswith('**') and len(c) > 4
    c = c[2:-2] if b else c
    num = bool(re.match(r'^[(\-−+$]?[\d,.]+%?\)?$|^[(\-−]?\$[\d,.]+\)?$|^[—–-]$', c.replace(' ', '')))
    return c, b, num

def fs_table(rows):
    """Markdown-style '|' rows -> a boxed financial statement. First row = header. A row whose label is wrapped in ** is a
    total (bold, rule above); a row with only a label is a section heading; '|---|' rows are ignored."""
    rows = [r for r in rows if not re.match(r'^\s*\|?[\s:|-]+\|?\s*$', r)]
    cells = [[c for c in r.strip().strip('|').split('|')] for r in rows]
    h, body = cells[0], cells[1:]
    numcol = [i > 0 and sum(_cell(r[i])[2] for r in body if len(r) > i and r[i].strip()) >= max(1, len([r for r in body if len(r) > i and r[i].strip()])) * 0.6
              for i in range(len(h))]   # a column is numeric when most of its filled cells are numbers
    o = [f'<table class="fs{" wide" if len(h) > 5 else ""}"><thead><tr>' + ''.join(f'<th class="{"n" if numcol[i] else "l"}">{fmt(c.strip())}</th>' for i, c in enumerate(h)) + '</tr></thead><tbody>']
    for r in body:
        lab, tot, _ = _cell(r[0]); rest = [x for x in r[1:]]
        if not any(x.strip() for x in rest):
            o.append(f'<tr class="fsec"><td colspan="{len(h)}">{fmt(lab)}</td></tr>'); continue
        tds = ''.join(f'<td class="{"n" if (k + 1 < len(numcol) and numcol[k + 1]) or _cell(x)[2] else "t"}">{fmt(_cell(x)[0])}</td>' for k, x in enumerate(rest))
        o.append(f'<tr class="{"tot" if tot else ""}"><td class="l">{fmt(lab)}</td>{tds}</tr>')
    return ''.join(o) + '</tbody></table>'

def figure(path, cap):
    import base64, mimetypes
    p = Path(path).expanduser()
    if not p.is_absolute(): p = Path(globals().get('SETDIR_EARLY', '.')) / p
    if not p.exists(): return f'<p><i>[missing chart: {html.escape(str(p))}]</i></p>'
    uri = f'data:{mimetypes.guess_type(str(p))[0] or "image/png"};base64,' + base64.b64encode(p.read_bytes()).decode()
    return f'<figure class="chart"><img src="{uri}" alt=""><figcaption>{fmt(cap)}</figcaption></figure>'

def paras(t):
    """Markdown-ish answers. Also: '![caption](chart.png)' on its own line = a chart (path relative to the set JSON);
    consecutive lines starting with '|' = a boxed financial statement (see fs_table); a line starting with '$$' = a
    boxed formula ('$$ Tax expense = Taxable income x rate')."""
    out, open_ = [], False
    lines = t.split('\n'); i = 0
    while i < len(lines):
        line = lines[i]
        if line.strip().startswith('|'):
            blk = []
            while i < len(lines) and lines[i].strip().startswith('|'): blk.append(lines[i]); i += 1
            if open_: out.append('</ul>'); open_ = False
            out.append(fs_table(blk)); continue
        m = re.match(r'^\s*!\[(.*?)\]\((.+?)\)\s*$', line)
        if m:
            if open_: out.append('</ul>'); open_ = False
            out.append(figure(m.group(2), m.group(1))); i += 1; continue
        if line.strip().startswith('$$'):
            if open_: out.append('</ul>'); open_ = False
            out.append(f'<div class="formula">{fmt(line.strip()[2:].strip())}</div>'); i += 1; continue
        i += 1
        if not line.strip(): continue
        m = re.match(r'^\s*(?:[-•]|\d+[.)])\s+(.*)$', line)
        if m:
            if not open_: out.append('<ul>'); open_ = True
            num = re.match(r'^\s*(\d+[.)])', line)
            sub = ' style="margin-left:18pt;list-style-type:circle"' if re.match(r'^\s{2,}', line) else ''
            if num: sub = ' class="nl"'  # numbered: show the number only, no bullet
            out.append(f'<li{sub}>{(num.group(1) + " ") if num else ""}{fmt(m.group(1))}</li>')
        else:
            if open_: out.append('</ul>'); open_ = False
            out.append(f'<p>{fmt(line.strip())}</p>')
    if open_: out.append('</ul>')
    return '\n'.join(out)


def qtext(t, cls=''):
    """Question text: plain one-liners stay a <p>; text with line breaks, '$$' formulas or '|' tables is rendered like an answer."""
    if '\n' in t or '$$' in t:
        h = paras(t)
        return f'<div class="{cls}">{h}</div>' if cls else h
    return f'<p class="{cls}">{fmt(t)}</p>' if cls else f'<p>{fmt(t)}</p>'

def doc(title, body):
    return (f'<!doctype html><html><head><meta charset="utf-8"><title>{html.escape(title)}</title>'
            f'<style>{CSS}\nbody{{-webkit-print-color-adjust:exact;print-color-adjust:exact}}\n.cover table.toc.long{{font-size:8pt;line-height:1.15;margin:4pt 0}}.cover table.toc.long td,.cover table.toc.long th{{padding:1pt 3pt}}</style></head><body>{body}</body></html>')


args = [a for a in sys.argv[1:] if not a.startswith('--')]
S = json.load(open(args[0])); out = Path(args[1])
SETDIR_EARLY = Path(args[0]).resolve().parent
theme_name = sys.argv[sys.argv.index('--theme') + 1] if '--theme' in sys.argv else S.get('theme')
if theme_name in args: args.remove(theme_name)
theme_name = theme_name or 'house'  # every set gets the themed look; 'house' = Daily palette without a logo
TD = Path(__file__).resolve().parent / 'themes'
TH = json.loads((TD / 'themes.json').read_text())[theme_name]
TH['logo_uri'] = (TD / TH['logo']).as_uri() if TH.get('logo') else None
# Missoni cover (Dana 2026-12-23): the print lives next to the set JSONs in .data/covers/missoni-<name>.jpg
_cov = SETDIR_EARLY / 'covers' / f"missoni-{S.get('cover') or TH.get('cover', '')}.jpg"
TH['cover_uri'] = _cov.as_uri() if (S.get('cover') or TH.get('cover')) and _cov.exists() else None


def _logo_lib():
    """Logo library from fetch_logos.py: {name: file uri}. Empty if it hasn't been fetched yet."""
    try:
        from build_question_bank import OUT as _QB
        d = _QB / 'Logos'; m = json.load(open(d / 'logos.json'))
        return {k: (d / v).as_uri() for k, v in m.items() if (d / v).exists()}
    except Exception:
        return {}


LOGOS = _logo_lib()
SRC_SHORT = {'UNC Finance Terminal': 'UNC Finance Terminal', 'Question Bank': '', '400 Question Guide': '400 Question Guide'}


def src_chip(q):
    """Source pill by the question heading: the source's logo (+ name, except IB Vine whose logo is its wordmark)."""
    c = (q.get('collection') or (q.get('source') or '').split(',')[0]).strip()
    if not c or c == 'Question Bank': return ''
    u = LOGOS.get(c)
    if c.startswith(('M&I', 'BIWS')) and not u: u = LOGOS.get('Mergers & Inquisitions')
    if c.startswith(('WSP', 'Wall Street Prep')) and not u: u = LOGOS.get('Wall Street Prep')
    if c.startswith('WSMM') and not u: u = LOGOS.get('Wall Street Mastermind')
    img = f'<img src="{u}" alt="">' if u else ''
    if c == 'IB Vine' and TH.get('logo_ibv') is not False:
        ibv = (TD / 'ibvine-chip.svg').as_uri(); return f'<span class="chip ibv"><img src="{ibv}" alt="IB Vine"></span>'
    return f'<span class="chip">{img}{html.escape(c)}</span>'


def asked_row(q):
    bs = [b for b in (q.get('banks') or []) if b]
    if not bs: return ''
    items = ''.join(f'<img src="{LOGOS[b]}" alt="{html.escape(b)}" title="{html.escape(b)}">' if b in LOGOS else f'<span class="bn">{html.escape(b)}</span>' for b in bs)
    return f'<div class="asked"><span class="al">Asked at</span>{items}</div>'

S.setdefault('course', S.get('name', ''))
S.setdefault('title', S.get('name', ''))
S.setdefault('runhead', S.get('name', ''))
S.setdefault('note', '')
S.setdefault('instructions', ['Answer on the lines, out loud first, then on paper.', 'The answer key is at the back: concise answer first, then the comprehensive one.'])
KO = [q for q in S['questions'] if q.get('key_only')]  # e.g. source lists: answer key only, no question page
Q = [q for q in S['questions'] if not q.get('key_only')]
SPLIT = (S.get('split_key', False) or '--split-key' in sys.argv) and '--one-pdf' not in sys.argv   # default: answers at the end
NOTEBOOK = S.get('notebook', True)
import notebook as nb
PERQ = NOTEBOOK and sum(1 for q in Q if q.get('kind') != 'follow-up') <= 12   # one tab + one extra page per problem
LAYOUT_PERQ = S.get('page_per_q', PERQ)   # Problem Sets: a page per question even at 20 questions; tabs switch to sections past 12
COMPACT = S.get('compact', True)                                    # tight lines, questions flow (no page per question)
BUL = r'^\s*(?:[-•*]|\d+[.)])\s+'
def auto_concise(t):
    """Safety net when a question has no written 'concise': built only from the answer's own words.
    Heading + bullets -> 'Heading: lead 1; lead 2; ...'; prose -> its first two sentences."""
    lines = [l.rstrip() for l in t.replace('\r', '').split('\n') if l.strip()]
    if not lines: return ''
    top = [l for l in lines if re.match(r'^(?:[-•*]|\d+[.)])\s+', l)]  # top-level bullets only
    head = lines[0].strip() if not re.match(BUL, lines[0]) else ''
    if len(top) >= 2 and len(head) < 140:
        leads = []
        for b in top[:6]:
            b = re.sub(BUL, '', b).strip()
            m = re.match(r'^\**([^:*]{2,70}?)\**\s*[:–—]\s', b)
            x = m.group(1) if m else re.split(r'(?<=[.!?])\s', b)[0]
            leads.append(x if len(x) <= 110 else x[:107].rsplit(' ', 1)[0] + '…')
        out = '; '.join(l.rstrip('.;') for l in leads) + ('; …' if len(top) > 6 else '.')
        return (head.rstrip(':.') + ': ' + out) if head else out
    prose = ' '.join(re.sub(BUL, '', l).strip() for l in lines[:4])
    sent = re.split(r'(?<=[.!?])\s+', prose)
    out = ' '.join(sent[:2])
    return out if len(out) <= 360 else out[:357].rsplit(' ', 1)[0] + '…'
missing = [i for i, q in enumerate(Q, 1) if not q.get('concise')]
for q in Q:
    if not q.get('concise'): q['concise'] = auto_concise(q.get('answer', ''))
if missing:
    print(f'note {S["name"]}: concise answers auto-built from the answer for questions {missing}', file=sys.stderr)

logo = f'<img class="logo" src="{TH["logo_uri"]}" alt="">' if TH['logo_uri'] else ''
mini = f'<img class="minilogo" src="{TH["logo_uri"]}" alt="">' if TH['logo_uri'] else ''
if TH.get('cover_uri'): mini = ''   # Dana 2026-12-23: no print swatch in the page header
run = (f'<div class="runhead"><span>{mini}{fmt(S["runhead"])}</span><span>{fmt(S.get("date", ""))}</span></div>')
rows = [f'<tr><td>{i}</td><td>{fmt(q.get("tag", ""))}</td><td>{fmt(q.get("level", ""))}</td></tr>' for i, q in enumerate(Q, 1)]
HEAD = '<tr><th>#</th><th>Topic</th><th>Level</th></tr>'
if len(Q) > 10:  # long sets: two side-by-side tables so the cover stays one page
    h = (len(rows) + 1) // 2
    TOC = ('<div>' + ''.join(f'<table class="toc long" style="display:inline-table;width:48.5%;vertical-align:top;margin-right:{m}">{HEAD}{"".join(part)}</table>'
           for part, m in ((rows[:h], '2.5%'), (rows[h:], '0'))) + '</div>')
else:
    TOC = f'<table class="toc">{HEAD}{"".join(rows)}</table>'
cover = (f'<div class="cover">{logo}<h1>{fmt(S["course"])}</h1><h2>{fmt(S["title"])}</h2><div class="meta">'
         f'<p>Number of Questions: {len(Q)}</p>' + ''.join(f'<p>{fmt(m)}</p>' for m in S.get('meta', [])) + '</div>'
         + (f'<p class="note">{fmt(S["note"])}</p>' if S['note'] else '') + '<p><b>Instructions:</b></p><ul>'
         + ''.join(f'<li>{fmt(x)}</li>' for x in S['instructions']) + '</ul>'
         + '<p class="donot">Do not turn page until instructed!</p></div>')
if NOTEBOOK:
    cover = nb.cover_html(S, TH, 'Questions', len(Q))
def sec_of(q):
    return q.get('section') or (q.get('tag', '').split(' · ')[0] if q.get('tag') else '')
def contents(pages):
    pg = lambda k: str(pages.get(k, '')) if pages is not None else '000'
    rows, last = [], None
    for i, q in enumerate(Q, 1):
        if q.get('kind') == 'follow-up': continue
        sc = sec_of(q)
        if sc != last:
            rows.append(f'<tr class="fsec"><td colspan="2">{fmt(sc)}</td><td></td></tr>'); last = sc
        nfu = 0
        for x in Q[i:]:
            if x.get('kind') != 'follow-up': break
            nfu += 1
        txt = q['q'] if len(q['q']) <= 95 else q['q'][:92].rsplit(' ', 1)[0] + '…'
        fuc = f' <span class="fuc">+{nfu} follow-ups</span>' if nfu else ''
        rows.append(f'<tr><td class="n">Q{i}</td><td>{fmt(txt)}{fuc}</td><td class="p">{pg("q"+str(i))}</td></tr>')
    rows.append(f'<tr class="fsec"><td colspan="2">Answer Key: separate PDF ({html.escape(KEYPDF.name)})</td><td></td></tr>' if SPLIT
                else f'<tr class="fsec"><td colspan="2">Answer Key (concise + comprehensive)</td><td class="p">{pg("key")}</td></tr>')
    ins = ('<p style="margin:0 0 4pt"><b>Instructions:</b> ' + ' '.join(fmt(x) for x in S['instructions']) + '</p>'
           + (f'<p class="hint" style="margin:0 0 8pt">{fmt(S["note"])}</p>' if S['note'] else '')) if NOTEBOOK else ''
    return f'<div class="contents"><h2>Contents</h2>{ins}<table class="ctoc">{"".join(rows)}</table></div>'
B = [cover, '@@CONTENTS@@']
XL = 34 if COMPACT else 23
def xtra(label):
    return (f'<div class="q full page xtra">{run}<h3>{label} <span>[extra space]</span></h3>'
            + '<div class="work">' + '<div class="ln"></div>' * XL + '</div></div>')
lastmain = None
main_no = {}  # question index in Q -> printed number of its main question
for i, q in enumerate(Q, 1):
    fu = q.get('kind') == 'follow-up'
    if not fu: main_no[i] = i
    hint = q.get('hint') or (f'What they are testing: {q["why"]}' if q.get('why') else '')
    if not fu and NOTEBOOK:
        if PERQ and lastmain: B.append(xtra(f'Question {lastmain}'))
        elif not PERQ and lastmain and sec_of(q) != sec_of(Q[lastmain - 1]): B.append(xtra(fmt(sec_of(Q[lastmain - 1]))))
    if not fu: lastmain = i
    if fu:  # follow-ups flow under their main question with a smaller writing block
        par = q.get('parent_no')
        nl = q.get('lines', 3 if COMPACT else 6)
        B.append(f'<div class="q fu"><h3>↳ Follow-up {i}{(" to Q" + str(par)) if par else ""} <span>[{fmt(q.get("tag", ""))}]</span></h3>{qtext(q["q"])}'
                 + (f'<p class="hint">{fmt(hint)}</p>' if hint else '')
                 + '<div class="work">' + '<div class="ln"></div>' * nl + '</div></div>')
        continue
    nl = q.get('lines', max(12, 22 - len(q['q']) // 85 - len(hint) // 110 - (2 if hint else 0)))
    import math  # never let the writing lines spill onto a blank page: cap to what fits under the text
    nl = min(nl, int(23.5 - 0.75 * (math.ceil(len(q['q']) / 88) + (math.ceil(len(hint) / 105) if hint else 0)) - 1.5))
    if any(x.get('kind') == 'follow-up' for x in Q[i:i+1]): nl = q.get('lines', 10)
    if q.get('primer'): nl = max(6, nl - 2 - math.ceil(len(q['primer']) / 95))
    if COMPACT: nl = q.get('lines', round(nl * 25 / 17) if LAYOUT_PERQ else 4)
    newsec = sec_of(q) != (sec_of(Q[i - 2]) if i > 1 else None)
    cls, rh = ('q full' + (' newsec' if newsec else ''), run if newsec else '') if (COMPACT and not LAYOUT_PERQ) else ('q full page', run)
    B.append(f'<div class="{cls}">{rh}<h3><span class="mk">[[q{i}]]</span>Question {i} <span>[{fmt(q.get("tag", ""))}]</span> {src_chip(q)}</h3>{qtext(q["q"])}'
             + asked_row(q) + (f'<p class="hint">{fmt(hint)}</p>' if hint else '')
             + (f'<div class="primer"><b>Before you answer</b>{paras(q["primer"])}</div>' if q.get('primer') else '')
             + '<div class="work">' + '<div class="ln"></div>' * nl + '</div></div>')

if NOTEBOOK and lastmain:
    B.append(xtra(f'Question {lastmain}' if PERQ else fmt(sec_of(Q[lastmain - 1]))))

# Sources: q["sources"] = [{"title": "...", "path": "file.pdf"}] (path absolute, or relative to the set JSON).
# Each PDF is inserted right after that question's answer and bookmarked under it ("A3 > Source: ...").
SETDIR = Path(args[0]).resolve().parent
def src_items(q, quiet=False):
    out = []
    for s in q.get('sources') or []:
        s = {'title': s, 'path': s} if isinstance(s, str) else s
        p = Path(s.get('path', '')).expanduser()
        p = p if p.is_absolute() else SETDIR / p
        out.append((s.get('title') or p.stem, p if p.suffix.lower() == '.pdf' and p.exists() else None))
    for t, p in ([] if quiet else out):
        if p is None: print(f'warning {S["name"]}: source PDF missing, listed but not attached: {t}', file=sys.stderr)
    return out
FIRST = {}  # resolved PDF path -> number of the first answer that cites it (each PDF is attached once, there)
def first_cites():
    for i, q in enumerate(Q, 1):
        for t, p in src_items(q, quiet=True):
            if p: FIRST.setdefault(str(p), i)
ATTACH = bool(S.get('attach_sources')) or '--attach-sources' in sys.argv  # default: sources go in a folder, not inside the PDF
SRCDIR = out / 'Sources' / S['name']
def src_dest(p):  # where a cited PDF lives in the set's Sources folder (files already there stay put)
    p = Path(p)
    if p.parent.resolve() == SRCDIR.resolve(): return p
    d = SRCDIR / p.name
    if d.exists() and d.stat().st_size != p.stat().st_size:  # same name, different file: tag with its source folder
        d = SRCDIR / f'{p.stem} ({p.parent.name}){p.suffix}'
    return d
def srclist(q, i=None):
    items = src_items(q, quiet=True)
    if not items: return ''
    def li(t, p):
        if not p: return f'<li>{fmt(t)} <i>(file not found)</i></li>'
        if ATTACH:
            f = FIRST.get(str(p))
            return f'<li>{fmt(t)}' + (f' <i>(attached after Answer {f})</i>' if f and i and f != i else '') + '</li>'
        d = src_dest(p)
        return f'<li><a href="{d.as_uri()}">{fmt(t)}</a> <span style="color:#777">— {html.escape(d.name)}</span></li>'
    lbl = ('Sources (full PDFs follow this answer; a source already attached earlier is bookmarked here and points to that copy)' if ATTACH
           else f'Sources (PDFs in the folder Sources/{html.escape(S["name"])}/ next to this booklet; titles are links)')
    return f'<div class="srcs"><p class="lbl">{lbl}</p><ol>{"".join(li(t, p) for t, p in items)}</ol></div>'

first_cites()
for q in Q: src_items(q)  # warn once about missing files
# answer key at the back
K = ['<div class="key">',
     f'<div class="keycover"><span class="mk">[[key]]</span>{logo}<p class="kicker">{fmt(S["course"])}</p><h2>Answer Key</h2><p class="kt">{fmt(S["title"])}</p>'
     f'<p class="note">{fmt(S.get("key_note", "Model answers. Say them in your own words, not word for word."))}</p>'
     '<p class="legend"><span class="tag c">Concise</span> what to say in 20 seconds &nbsp;·&nbsp; '
     '<span class="tag f">Comprehensive</span> the full answer and the reasoning behind it</p></div>']
if S.get('key_intro'):
    K.append(f'<div class="q"><h3>{fmt(S["key_intro"]["title"])}</h3><div class="sol">{paras(S["key_intro"]["body"])}</div></div>')
for i, q in enumerate(Q, 1):
    fu = q.get('kind') == 'follow-up'
    head = (f'↳ Follow-up {i}' + (f' to Q{q["parent_no"]}' if q.get('parent_no') else '')) if fu else f'Question {i}'
    if COMPACT and not fu and sec_of(q) != (sec_of(Q[i - 2]) if i > 1 else None):
        K.append(f'<div class="q akey newsec">{run}<h2 class="ksec">{fmt(sec_of(q))}</h2></div>')
    K.append(f'<div class="q {"akfu" if fu else "akey"}">{"" if (fu or COMPACT) else run}<h3><span class="mk">[[k{i}]]</span>{head} <span>[{fmt(q.get("tag", ""))}]</span></h3>{qtext(q["q"], "src")}'
             + (f'<div class="concise"><p class="lbl">Concise answer</p>{paras(q["concise"])}</div>' if q.get('concise') else '')
             + f'<div class="comp"><p class="lbl">Comprehensive answer</p><div class="sol">{paras(q["answer"])}</div></div>'
             + srclist(q, i) + f'<span class="mk">[[e{i}]]</span></div>')
for j, q in enumerate(KO):
    K.append(f'<div class="q"><span class="mk">[[ko{j}]]</span><h3>{fmt(q.get("tag", ""))}</h3><div class="sol">{paras(q["answer"])}</div></div>')
MF = S.get('math_facts') or []   # Math Facts drill (Dana, 2026-12-23): formulas, rules of thumb, mental math; not question slots
if MF:
    K.append(f'<div class="q full page mf"><span class="mk">[[math]]</span>{run}<h3>Math Facts <span>[answer in the right column, then check the next page]</span></h3>'
             '<table class="mft">' + ''.join(f'<tr><td class="n">{j}</td><td class="p">{fmt(x["p"])}</td><td class="w"></td></tr>' for j, x in enumerate(MF, 1)) + '</table></div>')
    K.append(f'<div class="q full page mf">{run}<h3>Math Facts <span>[answers]</span></h3>'
             '<table class="mft">' + ''.join(f'<tr><td class="n">{j}</td><td class="p">{fmt(x["p"])}</td><td class="a">{fmt(x["a"])}</td></tr>' for j, x in enumerate(MF, 1)) + '</table></div>')
if NOTEBOOK:
    K[1] = nb.cover_html(S, TH, 'Answer Key', len(Q), '<span class="mk">[[key]]</span>') if SPLIT else f'<div class="keycover"><span class="mk">[[key]]</span>{logo}<p class="kicker">{fmt(S["course"])}</p><h2>Answers</h2><p class="kt">{fmt(S["title"])}</p></div>'
    K.append(f'<div class="q full page"><span class="mk">[[notes]]</span>{run}<h3>Notes</h3><div class="work">' + '<div class="ln"></div>' * XL + '</div></div>')
    K.append(f'<div class="q full page">{run}<h3>Notes</h3><div class="work">' + '<div class="ln"></div>' * XL + '</div></div>')
K.append('</div>')

BASE_EXTRA = """
body{margin:0}
li.nl{list-style:none;margin-left:-12pt}
.mk{font-size:1px;color:transparent;position:absolute}
.contents{break-before:page;break-after:page}.contents h2{font-size:18pt;margin:0 0 10pt}
table.ctoc{width:100%;border-collapse:collapse;font-size:9.5pt}table.ctoc td{padding:2pt 4pt;vertical-align:top;border-bottom:.4pt solid #ddd}
table.ctoc td.n{width:34pt;white-space:nowrap}table.ctoc td.p{width:30pt;text-align:right;font-variant-numeric:tabular-nums}
table.ctoc td{text-align:left}table.ctoc tr.sec td{font-weight:bold;font-size:10.5pt;padding-top:9pt;border-bottom:.8pt solid #000}.fuc{font-size:8pt;color:#777}
.keycover{break-before:page;text-align:center;padding-top:2.2in}
.keycover h2{font-size:26pt;margin:6pt 0 4pt}.keycover .kicker{font-size:11pt;letter-spacing:2pt;text-transform:uppercase;margin:0}
.keycover .kt{font-size:13pt;margin:0 0 18pt}.legend{font-size:10pt;margin-top:24pt}
.tag{display:inline-block;padding:1pt 6pt;border-radius:3pt;font-size:8.5pt;letter-spacing:.6pt;text-transform:uppercase;border:.6pt solid #000}
.key .q.akey{break-before:page;margin:0}
.q.fu{margin:14pt 0 0;break-inside:avoid}.q.fu h3{font-size:11pt}.q.fu .work .ln{height:22pt}
.key .q.akfu{margin:14pt 0 0;padding-top:8pt;border-top:.5pt dashed #bbb}
.concise{border:.8pt solid #000;border-left:3pt solid #000;padding:5pt 9pt;margin:8pt 0 10pt;background:#f4f4f4;break-inside:avoid}
.lbl{font-size:8.5pt;letter-spacing:1.2pt;text-transform:uppercase;font-weight:bold;margin:0 0 3pt!important}
.comp .lbl{margin-top:4pt!important}
.cover .logo,.keycover .logo{display:block;margin:0 auto 18pt;height:44pt}
.q.mf{break-before:page}table.mft{width:100%;border-collapse:collapse;font-size:10pt;margin-top:8pt}table.mft td{padding:9pt 5pt;border-bottom:.5pt solid #ddd;vertical-align:top}
table.mft td.n{width:16pt;color:#999}table.mft td.p{width:52%}table.mft td.w{border-left:.5pt dashed #ccc}table.mft td.a{font-weight:600}
.srcs{margin:10pt 0 0;padding-top:6pt;border-top:.5pt solid #ccc;font-size:9pt}.srcs ol{margin:2pt 0 0 14pt;padding:0}
.runhead span{display:flex;align-items:center}.minilogo{height:13pt;margin-right:8pt;padding-right:8pt;border-right:.6pt solid #ccc}
.minilogo.sw{display:inline-block;width:30pt;height:11pt;padding:0;border:none;border-radius:2pt;background-size:cover;background-position:center}
.chip{display:inline-flex;align-items:center;gap:3pt;vertical-align:2pt;margin-left:4pt;background:#fff;border:.7pt solid #ddd;border-radius:20pt;padding:1.5pt 7pt 1.5pt 2.5pt;font:600 6.5pt 'Helvetica Neue',Arial,sans-serif;letter-spacing:.6pt;text-transform:uppercase}
.chip img{height:11pt;width:11pt;border-radius:50%;object-fit:contain}.chip.ibv{padding:2pt 7pt}.chip.ibv img{width:auto;height:8.5pt;border-radius:0}
.asked{display:flex;align-items:center;flex-wrap:wrap;gap:3.5pt;margin:3pt 0 2pt}.asked .al{font:600 6pt 'Helvetica Neue',Arial,sans-serif;letter-spacing:1.2pt;text-transform:uppercase;color:#999;margin-right:2pt}
.asked img{height:14pt;max-width:44pt;object-fit:contain;background:#fff;border-radius:3pt;padding:1pt 2pt;border:.5pt solid #e3e3e3}
.asked .bn{font:500 6.5pt 'Helvetica Neue',Arial,sans-serif;color:#777;border:.5pt solid #e3e3e3;border-radius:3pt;padding:2pt 4pt}
"""
def theme_css(t):
    return f"""
body{{color:{t['ink']}}}
@page bleed{{margin:0}}
.cover{{page:bleed;background:{t['tint']};margin:0;padding:0.8in 0.9in 0.7in;height:10.95in;overflow:hidden;box-sizing:border-box;border-top:12pt solid {t['accent']};break-after:page}}
.cover h1{{color:{t['accent']};letter-spacing:1pt}}.cover h2{{color:{t['ink']}}}
.cover table.toc th{{color:{t['accent']};border-bottom:1pt solid {t['accent']}}}.cover table.toc td{{border-bottom:.5pt solid {t['rule']}}}
.donot{{color:{t['accent']}}}
.runhead{{border-bottom:1.2pt solid {t['accent']};color:{t['ink']}}}
.q h3{{color:{t['accent']}}}.q h3 span{{color:{t['ink']}}}
.work .ln{{border-bottom:.6pt solid {t['rule']}}}
.hint{{color:{t.get('hint', '#7a4a1c')}}}
.primer{{margin:5pt 0 4pt;padding:5pt 8pt;border-left:2.5pt solid {t.get('rule', '#c9b8a8')};background:rgba(0,0,0,.025);font-size:.93em}}.primer>b{{display:block;font-size:.85em;letter-spacing:.08em;text-transform:uppercase;margin-bottom:2pt}}
.keycover{{page:bleed;background:{t['tint']};margin:0;padding:2.6in 0.9in 0;height:10.95in;overflow:hidden;box-sizing:border-box;border-top:12pt solid {t['accent']};break-after:page}}
.keycover h2{{color:{t['accent']}}}
.tag{{border-color:{t['accent']}}}.tag.c{{background:{t['tint2']}}}
.concise{{background:{t['tint']};border:.8pt solid {t['rule']};border-left:3.5pt solid {t['accent']}}}
.lbl{{color:{t['accent']}}}
.q h3 .chip{{border-color:{t['rule']};color:{t['accent']}}}.asked img{{border-color:{t['rule']}}}
.src{{color:#5a6278}}
.contents h2{{color:{t['accent']}}}table.ctoc tr.sec td{{color:{t['accent']};border-bottom-color:{t['accent']}}}table.ctoc td.n{{color:{t['accent']}}}
"""
COMPACT_CSS = """
body{line-height:1.22;font-size:11pt}
p{margin:2pt 0}.q h3{margin:0 0 3pt}.hint{margin:1pt 0 0}
.q{margin:0 0 9pt}.q.full{margin:0 0 10pt;break-inside:avoid}.q.full.newsec{break-before:page}
.work{margin-top:3pt}.work .ln,.q.full .work .ln,.q.fu .work .ln{height:17pt}
.q.fu{margin:6pt 0 0}
.key .q.akey{break-before:auto;margin:10pt 0 0;padding-top:6pt;border-top:.6pt solid #bbb}
.key .q.akey.newsec{break-before:page;border-top:0;padding-top:0;margin:0}
.ksec{font-size:15pt;margin:0 0 4pt}
.key .q.akfu{margin:8pt 0 0;padding-top:5pt}
.sol p,.key p{margin:2pt 0}.key li{margin:.5pt 0}.key ul{margin:1pt 0}
.concise{padding:3pt 8pt;margin:4pt 0 6pt}.srcs{margin:6pt 0 0;padding-top:4pt}
table.ctoc td{padding:1pt 4pt}
"""
css_extra = BASE_EXTRA + theme_css(TH) + (COMPACT_CSS + f'.ksec{{color:{TH["accent"]}}}' if COMPACT else '') + (nb.COVER_CSS if NOTEBOOK else '')
import fitz  # PyMuPDF (pip install --user pymupdf)
def render(html_text, pdf_path):
    tmp = Path(tempfile.mkdtemp()); hp = tmp / 'set.html'; hp.write_text(html_text)
    if os.environ.get('KEEP_HTML'): Path(os.environ['KEEP_HTML']).write_text(html_text)
    prof = tempfile.mkdtemp()
    subprocess.run([CHROME, '--headless=new', '--disable-gpu', f'--user-data-dir={prof}', '--no-pdf-header-footer', '--allow-file-access-from-files',
                    f'--print-to-pdf={pdf_path}', hp.as_uri()], stderr=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, timeout=300, check=True)
    shutil.rmtree(prof, ignore_errors=True); shutil.rmtree(tmp, ignore_errors=True)
name = S['name']
def outname(kind):  # dated versions; never overwrite an earlier day's file
    if S.get('versioned', True) is False:
        return out / (f'{name} – {kind}.pdf' if SPLIT else f'{name}.pdf')
    stamp = str(S.get('version_date') or datetime.date.today().isoformat())
    return out / (f'{name} – {kind} ({stamp}{VSUF}).pdf' if SPLIT else f'{name} ({stamp}{VSUF}).pdf')
VSUF = ''
if '--new-version' in sys.argv and S.get('versioned', True) is not False:
    k = 2
    while outname('Questions').exists() or outname('Answer Key').exists(): VSUF = f' v{k}'; k += 1
pdf = outname('Questions'); KEYPDF = outname('Answer Key') if SPLIT else pdf
withcss = lambda h: h.replace('</style>', css_extra + '</style>', 1)
if SPLIT:
    page_html = lambda pages: withcss(doc(name + ' – Questions', ''.join(B).replace('@@CONTENTS@@', contents(pages))))
    key_html = withcss(doc(name + ' – Answer Key', ''.join(K)))
else:
    page_html = lambda pages: withcss(doc(name, ''.join(B).replace('@@CONTENTS@@', contents(pages)) + ''.join(K)))
def markers(path):
    pg = {}; dd = fitz.open(path)
    for pno in range(len(dd)):
        for m in re.findall(r'\[\[(q\d+|k\d+|e\d+|ko\d+|key|notes|math)\]\]', dd[pno].get_text()):
            pg.setdefault(m, pno + 1)
    dd.close(); return pg
render(page_html(None), pdf)
pages = markers(pdf)
render(page_html(pages), pdf)
MAINS = [q for q in Q if q.get('kind') != 'follow-up']
SAME_TOPIC = len({nb.short_topic(q.get('tag', '')) for q in MAINS}) <= 1 and len(MAINS) > 1
def sec_short(x):  # drop a prefix every section shares ("Investors Title · Role" -> "Role"), and any "(...)" aside
    secs = [sec_of(q) for q in MAINS]; parts = [s_.split(' · ') for s_ in secs]
    k = 0
    while all(len(pp) > k + 1 for pp in parts) and len({pp[k] for pp in parts}) == 1: k += 1
    t = re.sub(r'\s*\(.*?\)', '', ' · '.join(x.split(' · ')[k:])).strip()
    return re.split(r'[:,]| — | – ', t)[0].strip()  # 'Every metric, pillar by pillar' -> 'Every metric'
def tab_label(q):
    if q.get('tab'): return q['tab']
    return sec_short(sec_of(q)) if SAME_TOPIC else nb.short_topic(q.get('tag', ''))
def tabs_for(pages, npages, keydoc=False):
    if not NOTEBOOK or ATTACH: return []
    pre = 'k' if keydoc else 'q'
    units = []
    for i, q in enumerate(Q, 1):
        if q.get('kind') == 'follow-up' or (pre + str(i)) not in pages: continue
        if PERQ: units.append(([f'{"A" if keydoc else "Q"}{i}', tab_label(q)], pages[pre + str(i)]))
        elif not units or units[-1][2] != sec_of(q): units.append((nb.wrap(q.get('tab') or sec_short(sec_of(q)), 3, 16), pages[pre + str(i)], sec_of(q)))
    units = [(u[0], u[1]) for u in units]
    ends = sorted({u[1] for u in units} | ({pages['key']} if 'key' in pages and not keydoc and not SPLIT else set()) | ({pages['notes']} if 'notes' in pages else set()) | ({pages['math']} if 'math' in pages else set()) | {npages + 1})
    nxt = lambda s: min(x for x in ends if x > s) - 1
    tabs = [(l, st, nxt(st)) for l, st in units]
    if 'key' in pages and not SPLIT and not keydoc: tabs.append((['Answers'], pages['key'], nxt(pages['key'])))
    if 'math' in pages: tabs.append((['Math'], pages['math'], nxt(pages['math'])))
    if 'notes' in pages: tabs.append((['Notes'], pages['notes'], npages))
    if not keydoc: tabs.append((['Contents'], 2, (units[0][1] - 1) if units else 2))
    return tabs
if SPLIT:  # questions PDF: outline of sections + questions, saved now; the code below finishes the answer key PDF
    d = fitz.open(pdf); toc = [[1, 'Cover', 1], [1, 'Contents', 2]]; last = None
    for i, q in enumerate(Q, 1):
        if q.get('kind') == 'follow-up' or ('q' + str(i)) not in pages: continue
        sc = sec_of(q)
        if sc != last: toc.append([1, sc or 'Questions', pages['q' + str(i)]]); last = sc
        toc.append([2, f'Q{i}. ' + re.sub(r'[*_]', '', q['q'])[:80], pages['q' + str(i)]])
    nb.add_tabs(d, TH, tabs_for(pages, len(d)))
    d.set_toc(toc); tmpq = str(pdf) + '.tmp.pdf'; d.save(tmpq, garbage=3, deflate=True); d.close(); Path(tmpq).replace(pdf)
    print('built', pdf.name, f'({len(fitz.open(pdf))} pages)')
    render(key_html, KEYPDF); pages = markers(KEYPDF); pdf = KEYPDF
d = fitz.open(pdf); toc = [] if SPLIT else [[1, 'Cover', 1], [1, 'Contents', 2]]; last = None
for i, q in enumerate([] if SPLIT else Q, 1):
    if q.get('kind') == 'follow-up' or ('q' + str(i)) not in pages: continue
    sc = sec_of(q)
    if sc != last: toc.append([1, sc or 'Questions', pages['q' + str(i)]]); last = sc
    toc.append([2, f'Q{i}. ' + re.sub(r'[*_]', '', q['q'])[:80], pages['q' + str(i)]])
if 'key' in pages:
    toc.append([1, 'Answer Key', pages['key']])
    for i, q in enumerate(Q, 1):
        if q.get('kind') != 'follow-up' and ('k' + str(i)) in pages: toc.append([2, f'A{i}. ' + re.sub(r'[*_]', '', q['q'])[:80], pages['k' + str(i)]])
if 'math' in pages: toc.append([1, 'Math Facts', pages['math']])
# attach source PDFs after each answer (last page of answer i = page holding its [[e{i}]] end marker)
ends = {}  # answer index -> 1-based page after which its sources go (only with attach_sources)
for i, q in enumerate(Q, 1):
    pdfs = [(t, p) for t, p in src_items(q) if p]
    if ATTACH and pdfs and ('e' + str(i)) in pages: ends[i] = (pages['e' + str(i)], pdfs)
nsrc = 0
if ends:
    N = fitz.open(); newpg = {}; srcpg = {}  # old page -> new page; i -> [(title, new start page)]
    after = {}; seen = {}  # path -> (start page, answer no.)
    for i, (pg, pdfs) in ends.items(): after.setdefault(pg, []).append((i, pdfs))
    for old in range(1, len(d) + 1):
        N.insert_pdf(d, from_page=old - 1, to_page=old - 1); newpg[old] = len(N)
        for i, pdfs in after.get(old, []):
            for t, p in pdfs:
                if str(p) in seen:  # already attached after an earlier answer: bookmark points there
                    srcpg.setdefault(i, []).append((t + f' (attached after A{seen[str(p)][1]})', seen[str(p)][0])); continue
                try:
                    sd = fitz.open(p); start = len(N) + 1; N.insert_pdf(sd); sd.close()
                    seen[str(p)] = (start, i); srcpg.setdefault(i, []).append((t, start)); nsrc += 1
                except Exception as ex:
                    print(f'warning {S["name"]}: could not attach {p}: {ex}', file=sys.stderr)
    toc2 = []
    for lvl, title, pg in toc:
        toc2.append([lvl, title, newpg.get(pg, pg)])
        m = re.match(r'A(\d+)\. ', title)
        if lvl == 2 and m and int(m.group(1)) in srcpg:
            toc2 += [[3, 'Source: ' + t[:90], sp] for t, sp in srcpg[int(m.group(1))]]
    d.close(); d = N; toc = toc2
ncopied = 0; srcfile = {}  # answer no. -> [(title, path in Sources folder)]
if not ATTACH and any(q.get('sources') for q in Q):
    SRCDIR.mkdir(parents=True, exist_ok=True); idx = []
    for i, q in enumerate(Q, 1):
        items = [(t, p) for t, p in src_items(q, quiet=True) if p]
        if not items: continue
        idx.append(f'Q{i}. {re.sub(r"[*_]", "", q["q"])}')
        for t, p in items:
            dst = src_dest(p)
            if not dst.exists(): shutil.copy2(p, dst); ncopied += 1
            idx.append(f'    {dst.name}'); srcfile.setdefault(i, []).append((t, dst))
    (SRCDIR / '_Index - which answer cites which source.txt').write_text('\n'.join(idx) + '\n')
    nsrc = len(list(SRCDIR.glob('*.pdf')))
# outline: under each answer, one bookmark per source that opens the file in the Sources folder (file:// link; Preview ignores Launch actions)
if srcfile:
    toc3 = []
    for e in toc:
        toc3.append(e)
        m = re.match(r'A(\d+)\. ', e[1])
        if e[0] == 2 and m and int(m.group(1)) in srcfile:
            for t, f in srcfile[int(m.group(1))]:
                toc3.append([3, 'Source: ' + t[:90], -1, {'kind': fitz.LINK_URI, 'uri': Path(f).resolve().as_uri()}])
    toc = toc3
if NOTEBOOK and not ATTACH:
    nb.add_tabs(d, TH, tabs_for(pages, len(d), keydoc=SPLIT))
d.set_toc(toc)
tmpf = str(pdf) + '.tmp.pdf'; d.save(tmpf, garbage=3, deflate=True); d.close(); Path(tmpf).replace(pdf)
print('built', pdf.name if SPLIT else name, f'({len(fitz.open(pdf))} pages; ' + ('answer key' if SPLIT else 'contents + bookmarks; answer key at the back')
      + ((f'; {nsrc} source PDFs attached after their answers' if ATTACH else f'; sources in Sources/{name}/ ({nsrc} PDFs, {ncopied} newly copied)') if nsrc else '') + ')')
