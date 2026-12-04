"""Assemble section fragments into one firm-research HTML with a TOC, a source-file appendix,
and a link check.  Usage:
  python3 assemble.py --work <dir with frag_*.html and sections.json> --out-dir <Firm Research folder> --firm "<Firm>"
sections.json: [["A","The firm"],["B","<Group> at <Firm>"],...]  (fragments named frag_<letter>.html)
"""
import os, re, sys, json, html, argparse, urllib.parse, datetime
ap = argparse.ArgumentParser(); ap.add_argument('--work', required=True); ap.add_argument('--out-dir', required=True); ap.add_argument('--firm', required=True)
a = ap.parse_args()
order = json.load(open(os.path.join(a.work, 'sections.json')))
body, toc = [], []
for k, _ in order:
    p = os.path.join(a.work, f'frag_{k}.html')
    if not os.path.exists(p): print('missing section', k); continue
    t = re.sub(r'(?is)</?(html|head|body)[^>]*>', '', open(p).read())
    body.append(f'<section>{t}</section>')
    for lvl, hid, txt in re.findall(r'(?is)<h([23])[^>]*\bid="([^"]+)"[^>]*>(.*?)</h\1>', t):
        toc.append((int(lvl), hid, re.sub(r'<[^>]+>', '', txt).strip()))
groups = {}
for root, ds, fs in os.walk(a.out_dir):
    ds.sort()
    for f in sorted(fs):
        if f.startswith(('.', '00 ')): continue
        rel = os.path.relpath(os.path.join(root, f), a.out_dir); groups.setdefault(rel.split(os.sep)[0], []).append(rel)
app = ['<section><h2 id="z-files">All source files</h2>']; toc.append((2, 'z-files', 'All source files'))
for i, (g, rs) in enumerate(groups.items()):
    app.append(f'<h3 id="z-{i}">{html.escape(g)} ({len(rs)})</h3><ul class="files">')
    app += [f'<li><a href="{urllib.parse.quote(r)}">{html.escape(r.split(os.sep, 1)[-1])}</a></li>' for r in rs]
    app.append('</ul>'); toc.append((3, f'z-{i}', g))
app.append('</section>')
tl, open_sub = ['<nav id="toc"><h2>Contents</h2><input id="q" placeholder="Filter contents"><ol>'], False
for lvl, hid, txt in toc:
    if lvl == 2:
        if open_sub: tl.append('</ol></li>')
        tl.append(f'<li><a href="#{hid}">{html.escape(txt)}</a><ol>'); open_sub = True
    else: tl.append(f'<li><a href="#{hid}">{html.escape(txt)}</a></li>')
if open_sub: tl.append('</ol></li>')
tl.append('</ol></nav>')
css = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'style.css')).read()
js = "<script>const q=document.getElementById('q');q.addEventListener('input',()=>{const v=q.value.toLowerCase();document.querySelectorAll('#toc li').forEach(li=>{li.style.display=!v||li.textContent.toLowerCase().includes(v)?'':'none'})});</script>"
title = f'{a.firm} Firm Research'
out = (f'<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{html.escape(title)}</title><style>{css}</style></head>'
       f'<body><div class="wrap"><div>{"".join(tl)}</div><main><h1>{html.escape(a.firm)}: Firm Research</h1>'
       f'<p class="sub">Built {datetime.date.today():%b %-d, %Y} from the files in this folder plus public sources. Every fact links to its source. Highlighted text marks inference or unverified items.</p>'
       f'{"".join(body)}{"".join(app)}</main></div>{js}</body></html>')
dest = os.path.join(a.out_dir, f'00 {a.firm} - Firm Overview.html'); open(dest, 'w').write(out)
# checks
hrefs = re.findall(r'href="([^"#][^"]*)"', out); loc = [h for h in hrefs if not h.startswith(('http', 'mailto'))]
bad = [h for h in loc if not os.path.exists(os.path.join(a.out_dir, urllib.parse.unquote(h)))]
ids = re.findall(r'\bid="([^"]+)"', out); dup = sorted({i for i in ids if ids.count(i) > 1})
anch = [x for x in re.findall(r'href="#([^"]+)"', out) if x not in ids]
print(f'wrote {dest} ({len(out):,} chars); web links {len(hrefs)-len(loc)}, local {len(loc)}, broken {len(bad)} {bad[:10]}; dup ids {dup[:10]}; broken anchors {anch[:10]}')
