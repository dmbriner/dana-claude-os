"""Build an IB Vine problem set in the MATH 383 booklet style (HTML -> headless Chrome PDF).
usage: build_booklet.py <cards.json> <set_number> <out_dir>
Writes ONE 'Problem Set N.pdf': cover, one question per page with ruled writing space, then the
Answer Key at the back (Dana, 2026-12-15). Each answer shows a "Concise answer" box (card["concise"], written
by Claude when the set is made; falls back to the first line of IB Vine's answer) and the "Comprehensive answer"."""
import json, sys, re, html, os, subprocess, tempfile, shutil, collections
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from build_pdf import classify

CHROME = '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
CSS = Path(__file__).with_name('booklet.css').read_text()
cards = json.load(open(sys.argv[1])); n = int(sys.argv[2]); outdir = Path(sys.argv[3])
metas = [classify(c['chips']) for c in cards]

def fmt(t):
    t = html.escape(t, quote=False)
    return re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', t)

def paras(t):
    out, stack = [], []  # stack of open list indents
    def close(to=0):
        while len(stack) > to: out.append('</li></ul>'); stack.pop()
    for line in t.replace('\r', '').split('\n'):
        if not line.strip(): continue
        m = re.match(r'^(\s*)(?:[-•*]|\d+[.)])\s+(.*)$', line)
        if m:
            ind = len(m.group(1).expandtabs(4))
            if not stack or ind > stack[-1]:
                out.append('<ul><li>'); stack.append(ind)
            else:
                while stack and ind < stack[-1]: out.append('</li></ul>'); stack.pop()
                if not stack: out.append('<ul><li>'); stack.append(ind)
                else: out.append('</li><li>')
            num = re.match(r'^\s*(\d+[.)])', line)
            out.append((num.group(1) + ' ' if num else '') + fmt(m.group(2)))
            continue
        close(); out.append(f'<p>{fmt(line.strip())}</p>')
    close()
    return '\n'.join(out)

def doc(title, body):
    return (f'<!doctype html><html><head><meta charset="utf-8"><title>{html.escape(title)}</title>'
            f'<style>{CSS}\nbody{{-webkit-print-color-adjust:exact;print-color-adjust:exact}}\n{EXTRA}</style></head><body>{body}</body></html>')

EXTRA = ('.concise{border:.8pt solid #000;border-left:3pt solid #000;padding:5pt 9pt;margin:8pt 0 10pt;background:#f4f4f4;break-inside:avoid}'
         '.lbl{font-size:8.5pt;letter-spacing:1.2pt;text-transform:uppercase;font-weight:bold;margin:6pt 0 3pt!important}')

def concise(c):
    if c.get('concise'): return c['concise']
    first = next((l for l in c['answer'].replace('\r', '').split('\n') if l.strip()), '')
    return re.sub(r'^\s*(?:[-•*]|\d+[.)])\s+', '', first)

def tag(m):
    return ' · '.join(x for x in [m['topic'], m['difficulty']] if x)

def src(m):
    bits = []
    if m['source']: bits.append(f"Reported in {m['source']} interview")
    if m.get('collection'): bits.append(m['collection'])
    if m['details']: bits.append(m['details'])
    if m['new']: bits.append('New question')
    return ' · '.join(bits)

topics = collections.Counter(m['topic'] for m in metas if m['topic'])
diff = collections.Counter(m['difficulty'] for m in metas if m['difficulty'])
firms = sorted({m['source'] for m in metas if m['source'] and m['source'] != 'Unspecified'})
runhead = f'<div class="runhead"><span>IB Vine Technicals: Problem Set {n} (Claude)</span><span>December 2026</span></div>'

toc = ''.join(f'<tr><td>{i}</td><td>{fmt(m["topic"])}</td><td>{fmt(m["difficulty"])}</td></tr>' for i, m in enumerate(metas, 1))
cover = (f'<div class="cover"><h1>IB Vine Technicals: Investment Banking Interview Prep</h1><h2>Problem Set {n}</h2><div class="meta">'
         f'<p>Number of Questions: {len(cards)}</p>'
         f'<p>Difficulty: {", ".join(f"{v} {k}" for k, v in diff.items())}</p>'
         f'<p>Reported at: {fmt(", ".join(firms) or "Unspecified firms")}</p></div>'
         f'<p class="note">Questions are real interview questions reported on IB Vine (ibvine.io), drawn at random with no repeats across sets. Model answers are in the Answer Key at the back; write your own answer first.</p>'
         '<p><b>Instructions:</b></p><ul>'
         '<li>Answer every question in the space provided before looking at the key.</li>'
         '<li>Conceptual questions: one-sentence headline, then the mechanics, then a number example. Aim for 45–60 seconds out loud.</li>'
         '<li>Math and brain teasers: show your work; no calculator.</li>'
         '<li>Circle any question you stall on and redo it tomorrow.</li></ul>'
         f'<table class="toc"><tr><th>#</th><th>Topic</th><th>Level</th></tr>{toc}</table>'
         '<p class="donot">Do not turn page until instructed!</p></div>')
B = [cover]
K = ['<div class="key">', '<h1 style="break-before:page;font-size:17pt;font-weight:normal;text-align:center;margin:0 0 4pt">IB Vine Technicals: Investment Banking Interview Prep</h1>',
     f'<h2 style="font-size:15pt;text-align:center;margin:0 0 18pt">Problem Set {n}: Answer Key</h2>',
     '<p class="note">Model answers from IB Vine. Say them in your own words, not word for word.</p>']
for i, (c, m) in enumerate(zip(cards, metas), 1):
    brk = ' page'
    s = src(m)
    nl = max(10, 20 - len(c['question']) // 85 - len(s) // 110)
    B.append(f'<div class="q full{brk}">{runhead}<h3>Question {i} <span>[{fmt(tag(m))}]</span></h3>'
             f'<p>{fmt(c["question"])}</p>' + (f'<p class="hint">{fmt(s)}</p>' if s else '') +
             '<div class="work">' + '<div class="ln"></div>' * nl + '</div></div>')
    K.append(f'<div class="q"><h3>Question {i} <span>[{fmt(tag(m))}]</span></h3>'
             f'<p class="src">{fmt(c["question"])}</p>'
             f'<div class="concise"><p class="lbl">Concise answer</p>{paras(concise(c))}</div>'
             f'<p class="lbl">Comprehensive answer</p><div class="sol">{paras(c["answer"])}</div></div>')
K.append('</div>')

tmp = Path(tempfile.mkdtemp())
for name, body in [(f'Problem Set {n}', ''.join(B) + ''.join(K))]:
    hp = tmp / f'set{n}_{len(name)}.html'; hp.write_text(doc(name, body))
    pdf = outdir / f'{name}.pdf'; prof = tempfile.mkdtemp()
    subprocess.run([CHROME, '--headless=new', '--disable-gpu', f'--user-data-dir={prof}', '--no-pdf-header-footer',
                    f'--print-to-pdf={pdf}', hp.as_uri()], stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL, timeout=180, check=True)
    shutil.rmtree(prof, ignore_errors=True)
shutil.rmtree(tmp, ignore_errors=True)
print('built', n)
