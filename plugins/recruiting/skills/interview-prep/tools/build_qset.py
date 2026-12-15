"""Build an interview problem set in the MATH 383 booklet style (HTML -> headless Chrome PDF).
usage: build_qset.py <set.json> <out_dir> [--theme <name>]
ONE PDF per set: cover, questions with ruled writing space, then the Answer Key at the back.
Every answer shows a short "Concise answer" box (q["concise"]) and the full "Comprehensive answer" (q["answer"]).
Themes (themes/themes.json, or "theme" in the set JSON) add a firm logo and color, e.g. --theme uvimco.
set.json: {"name": "file stem", "course": "cover line", "title": "...", "runhead": "...", "date": "December 2026",
           "note": "...", "instructions": ["..."],
           "questions": [{"q": "...", "tag": "Resume · ITC", "level": "optional", "hint": "optional", "why": "optional (what they test)",
                          "concise": "2-4 lines, say it out loud", "answer": "comprehensive, markdown-ish", "lines": 22, "key_only": false}],
           "theme": "uvimco" (optional),
           "key_intro": {"title": "...", "body": "markdown-ish"}  (optional primer at the start of the answer key)}
Writes '<name>.pdf' only (answer key included at the back)."""
import json, sys, html, subprocess, tempfile, shutil, importlib.util
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[2] / 'ib-vine' / 'tools'
CSS = (TOOLS / 'booklet.css').read_text()
CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
import re

def fmt(t):
    t = html.escape(t, quote=False)
    t = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', t)
    return re.sub(r'(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])', r'<i>\1</i>', t)

def paras(t):
    out, open_ = [], False
    for line in t.split('\n'):
        if not line.strip(): continue
        m = re.match(r'^\s*(?:[-•]|\d+[.)])\s+(.*)$', line)
        if m:
            if not open_: out.append('<ul>'); open_ = True
            num = re.match(r'^\s*(\d+[.)])', line)
            sub = ' style="margin-left:18pt;list-style-type:circle"' if re.match(r'^\s{2,}', line) else ''
            out.append(f'<li{sub}>{(num.group(1) + " ") if num else ""}{fmt(m.group(1))}</li>')
        else:
            if open_: out.append('</ul>'); open_ = False
            out.append(f'<p>{fmt(line.strip())}</p>')
    if open_: out.append('</ul>')
    return '\n'.join(out)

def doc(title, body):
    return (f'<!doctype html><html><head><meta charset="utf-8"><title>{html.escape(title)}</title>'
            f'<style>{CSS}\nbody{{-webkit-print-color-adjust:exact;print-color-adjust:exact}}\n.cover table.toc.long{{font-size:8pt;line-height:1.15;margin:4pt 0}}.cover table.toc.long td,.cover table.toc.long th{{padding:1pt 3pt}}</style></head><body>{body}</body></html>')


args = [a for a in sys.argv[1:] if not a.startswith('--')]
S = json.load(open(args[0])); out = Path(args[1])
theme_name = sys.argv[sys.argv.index('--theme') + 1] if '--theme' in sys.argv else S.get('theme')
if theme_name in args: args.remove(theme_name)
TH = None
if theme_name:
    TD = Path(__file__).resolve().parent / 'themes'
    TH = json.loads((TD / 'themes.json').read_text())[theme_name]
    TH['logo_uri'] = (TD / TH['logo']).as_uri()

S.setdefault('course', S.get('name', ''))
S.setdefault('title', S.get('name', ''))
S.setdefault('runhead', S.get('name', ''))
S.setdefault('note', '')
S.setdefault('instructions', ['Answer on the lines, out loud first, then on paper.', 'The answer key is at the back: concise answer first, then the comprehensive one.'])
KO = [q for q in S['questions'] if q.get('key_only')]  # e.g. source lists: answer key only, no question page
Q = [q for q in S['questions'] if not q.get('key_only')]
missing = [i for i, q in enumerate(Q, 1) if not q.get('concise')]
if missing:
    print(f'WARN {S["name"]}: no "concise" answer for questions {missing}', file=sys.stderr)

logo = f'<img class="logo" src="{TH["logo_uri"]}" alt="">' if TH else ''
mini = f'<img class="minilogo" src="{TH["logo_uri"]}" alt="">' if TH else ''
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
         + TOC +
         '<p class="donot">Do not turn page until instructed!</p></div>')
B = [cover]
for i, q in enumerate(Q, 1):
    hint = q.get('hint') or (f'What they are testing: {q["why"]}' if q.get('why') else '')
    nl = q.get('lines', max(12, 22 - len(q['q']) // 85 - len(hint) // 110 - (2 if hint else 0)))
    B.append(f'<div class="q full page">{run}<h3>Question {i} <span>[{fmt(q.get("tag", ""))}]</span></h3><p>{fmt(q["q"])}</p>'
             + (f'<p class="hint">{fmt(hint)}</p>' if hint else '')
             + '<div class="work">' + '<div class="ln"></div>' * nl + '</div></div>')

# answer key at the back
K = ['<div class="key">',
     f'<div class="keycover">{logo}<p class="kicker">{fmt(S["course"])}</p><h2>Answer Key</h2><p class="kt">{fmt(S["title"])}</p>'
     f'<p class="note">{fmt(S.get("key_note", "Model answers. Say them in your own words, not word for word."))}</p>'
     '<p class="legend"><span class="tag c">Concise</span> what to say in 20 seconds &nbsp;·&nbsp; '
     '<span class="tag f">Comprehensive</span> the full answer and the reasoning behind it</p></div>']
if S.get('key_intro'):
    K.append(f'<div class="q"><h3>{fmt(S["key_intro"]["title"])}</h3><div class="sol">{paras(S["key_intro"]["body"])}</div></div>')
for i, q in enumerate(Q, 1):
    K.append(f'<div class="q akey">{run}<h3>Question {i} <span>[{fmt(q.get("tag", ""))}]</span></h3><p class="src">{fmt(q["q"])}</p>'
             + (f'<div class="concise"><p class="lbl">Concise answer</p>{paras(q["concise"])}</div>' if q.get('concise') else '')
             + f'<div class="comp"><p class="lbl">Comprehensive answer</p><div class="sol">{paras(q["answer"])}</div></div></div>')
for q in KO:
    K.append(f'<div class="q"><h3>{fmt(q.get("tag", ""))}</h3><div class="sol">{paras(q["answer"])}</div></div>')
K.append('</div>')

BASE_EXTRA = """
body{margin:0}
.keycover{break-before:page;text-align:center;padding-top:2.2in}
.keycover h2{font-size:26pt;margin:6pt 0 4pt}.keycover .kicker{font-size:11pt;letter-spacing:2pt;text-transform:uppercase;margin:0}
.keycover .kt{font-size:13pt;margin:0 0 18pt}.legend{font-size:10pt;margin-top:24pt}
.tag{display:inline-block;padding:1pt 6pt;border-radius:3pt;font-size:8.5pt;letter-spacing:.6pt;text-transform:uppercase;border:.6pt solid #000}
.key .q.akey{break-before:page;margin:0}
.concise{border:.8pt solid #000;border-left:3pt solid #000;padding:5pt 9pt;margin:8pt 0 10pt;background:#f4f4f4;break-inside:avoid}
.lbl{font-size:8.5pt;letter-spacing:1.2pt;text-transform:uppercase;font-weight:bold;margin:0 0 3pt!important}
.comp .lbl{margin-top:4pt!important}
.cover .logo,.keycover .logo{display:block;margin:0 auto 18pt;height:44pt}
.runhead span{display:flex;align-items:center}.minilogo{height:13pt;margin-right:8pt;padding-right:8pt;border-right:.6pt solid #ccc}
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
.hint{{color:#7a4a1c}}
.keycover{{page:bleed;background:{t['tint']};margin:0;padding:2.6in 0.9in 0;height:10.95in;overflow:hidden;box-sizing:border-box;border-top:12pt solid {t['accent']};break-after:page}}
.keycover h2{{color:{t['accent']}}}
.tag{{border-color:{t['accent']}}}.tag.c{{background:{t['tint2']}}}
.concise{{background:{t['tint']};border:.8pt solid {t['rule']};border-left:3.5pt solid {t['accent']}}}
.lbl{{color:{t['accent']}}}
.src{{color:#5a6278}}
"""
css_extra = BASE_EXTRA + (theme_css(TH) if TH else '')
tmp = Path(tempfile.mkdtemp())
name = S['name']
hp = tmp / 'set.html'; hp.write_text(doc(name, ''.join(B) + ''.join(K)).replace('</style>', css_extra + '</style>', 1))
prof = tempfile.mkdtemp()
subprocess.run([CHROME, '--headless=new', '--disable-gpu', f'--user-data-dir={prof}', '--no-pdf-header-footer', '--allow-file-access-from-files',
                f'--print-to-pdf={out / (name + ".pdf")}', hp.as_uri()], stderr=subprocess.DEVNULL,
               stdout=subprocess.DEVNULL, timeout=180, check=True)
shutil.rmtree(prof, ignore_errors=True)
shutil.rmtree(tmp, ignore_errors=True)
print('built', name, '(answer key at the back)')
