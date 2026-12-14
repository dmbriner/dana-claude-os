"""Build a 5-question interview problem set in the MATH 383 booklet style (HTML -> headless Chrome PDF).
usage: build_qset.py <set.json> <out_dir>
set.json: {"name": "file stem", "course": "cover line", "title": "...", "runhead": "...", "date": "December 2026",
           "note": "...", "instructions": ["..."],
           "questions": [{"q": "...", "tag": "Resume · ITC", "level": "optional", "hint": "optional", "answer": "markdown-ish", "lines": 22, "key_only": false}],
           "key_intro": {"title": "...", "body": "markdown-ish"}  (optional primer at the start of the answer key)}
Writes '<name>.pdf' (cover + one question per page, ruled writing space) and '<name> Answer Key.pdf'."""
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
            out.append(f'<li>{(num.group(1) + " ") if num else ""}{fmt(m.group(1))}</li>')
        else:
            if open_: out.append('</ul>'); open_ = False
            out.append(f'<p>{fmt(line.strip())}</p>')
    if open_: out.append('</ul>')
    return '\n'.join(out)

def doc(title, body):
    return (f'<!doctype html><html><head><meta charset="utf-8"><title>{html.escape(title)}</title>'
            f'<style>{CSS}\nbody{{-webkit-print-color-adjust:exact;print-color-adjust:exact}}</style></head><body>{body}</body></html>')

S = json.load(open(sys.argv[1])); out = Path(sys.argv[2])
KO = [q for q in S['questions'] if q.get('key_only')]  # e.g. source lists: answer key only, no question page
Q = [q for q in S['questions'] if not q.get('key_only')]
run = f'<div class="runhead"><span>{fmt(S["runhead"])}</span><span>{fmt(S.get("date", ""))}</span></div>'
toc = ''.join(f'<tr><td>{i}</td><td>{fmt(q["tag"])}</td><td>{fmt(q.get("level", ""))}</td></tr>' for i, q in enumerate(Q, 1))
cover = (f'<div class="cover"><h1>{fmt(S["course"])}</h1><h2>{fmt(S["title"])}</h2><div class="meta">'
         f'<p>Number of Questions: {len(Q)}</p>' + ''.join(f'<p>{fmt(m)}</p>' for m in S.get('meta', [])) + '</div>'
         f'<p class="note">{fmt(S["note"])}</p><p><b>Instructions:</b></p><ul>'
         + ''.join(f'<li>{fmt(x)}</li>' for x in S['instructions']) + '</ul>'
         f'<table class="toc"><tr><th>#</th><th>Topic</th><th>Level</th></tr>{toc}</table>'
         '<p class="donot">Do not turn page until instructed!</p></div>')
B = [cover]
K = ['<div class="key">', f'<h1 style="font-size:17pt;font-weight:normal;text-align:center;margin:0 0 4pt">{fmt(S["course"])}</h1>',
     f'<h2 style="font-size:15pt;text-align:center;margin:0 0 18pt">{fmt(S["title"])}: Answer Key</h2>',
     f'<p class="note">{fmt(S.get("key_note", "Model answers. Say them in your own words, not word for word."))}</p>']
if S.get('key_intro'):  # optional primer page(s) before the answers: {"title": "...", "body": "markdown-ish"}
    K.append(f'<div class="q"><h3>{fmt(S["key_intro"]["title"])}</h3><div class="sol">{paras(S["key_intro"]["body"])}</div></div>'
             '<div class="pb"></div>')
for i, q in enumerate(Q, 1):
    nl = q.get('lines', max(12, 22 - len(q['q']) // 85 - len(q.get('hint', '')) // 110))
    B.append(f'<div class="q full page">{run}<h3>Question {i} <span>[{fmt(q["tag"])}]</span></h3><p>{fmt(q["q"])}</p>'
             + (f'<p class="hint">{fmt(q["hint"])}</p>' if q.get('hint') else '')
             + '<div class="work">' + '<div class="ln"></div>' * nl + '</div></div>')
    K.append(f'<div class="q"><h3>Question {i} <span>[{fmt(q["tag"])}]</span></h3><p class="src">{fmt(q["q"])}</p>'
             f'<div class="sol">{paras(q["answer"])}</div></div>')
for q in KO:
    K.append(f'<div class="q"><h3>{fmt(q["tag"])}</h3><div class="sol">{paras(q["answer"])}</div></div>')
K.append('</div>')
tmp = Path(tempfile.mkdtemp())
for name, body in [(S['name'], ''.join(B)), (S['name'] + ' Answer Key', ''.join(K))]:
    hp = tmp / f'{abs(hash(name))}.html'; hp.write_text(doc(name, body))
    prof = tempfile.mkdtemp()
    subprocess.run([CHROME, '--headless=new', '--disable-gpu', f'--user-data-dir={prof}', '--no-pdf-header-footer',
                    f'--print-to-pdf={out / (name + ".pdf")}', hp.as_uri()], stderr=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, timeout=180, check=True)
    shutil.rmtree(prof, ignore_errors=True)
shutil.rmtree(tmp, ignore_errors=True)
print('built', S['name'])
