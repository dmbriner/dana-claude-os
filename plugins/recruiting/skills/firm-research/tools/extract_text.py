import os, sys, pypdf, re
src, out = sys.argv[1], sys.argv[2]
idx = []
for root, ds, fs in os.walk(src):
    for f in sorted(fs):
        p = os.path.join(root, f); rel = os.path.relpath(p, src)
        name = re.sub(r'[^A-Za-z0-9._-]+', '_', rel)[:180] + '.txt'
        try:
            if f.lower().endswith('.pdf'):
                r = pypdf.PdfReader(p); t = '\n'.join(f'[p{i+1}] ' + (pg.extract_text() or '') for i, pg in enumerate(r.pages[:250]))
            elif f.lower().endswith(('.txt', '.csv')): t = open(p, errors='ignore').read()
            else: continue
        except Exception as e: t = f'ERROR {e}'
        open(os.path.join(out, name), 'w').write(f'FILE: {rel}\n\n' + t)
        idx.append(f'{len(t)}\t{name}\t{rel}')
open(os.path.join(out, '_index.tsv'), 'w').write('\n'.join(idx))
print(len(idx))
