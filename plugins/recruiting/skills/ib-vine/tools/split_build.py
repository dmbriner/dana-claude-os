"""usage: split_build.py <batch.json>
Drops questions already saved, splits the rest into sets of 10 numbered after the last saved set,
archives each set's JSON in Technicals/.data and builds 'Problem Set N.pdf' + 'Problem Set N Answer Key.pdf'. Fewer than 10 left over are
kept in .data/leftover.json and used first next time."""
import json, subprocess, sys, re
from pathlib import Path
from common import data_dir, technicals_dir, fnv
D, T = data_dir(), technicals_dir()
sets = sorted(D.glob('set*.json'))
seen = {fnv(c['question']) for f in sets for c in json.load(open(f))}
n = max([int(re.search(r'\d+', f.stem).group()) for f in sets] or [0]) + 1
lo = D / 'leftover.json'
prev = json.load(open(lo)) if lo.exists() else []
lo.unlink(missing_ok=True)
cards = []
for c in prev + json.load(open(sys.argv[1])):
    k = fnv(c['question'])
    if k in seen: print('repeat skipped:', c['question'][:60]); continue
    seen.add(k); cards.append({'question': c['question'], 'chips': c['chips'], 'answer': c['answer']})
for i in range(0, len(cards), 10):
    chunk = cards[i:i+10]
    if len(chunk) < 10:
        json.dump(chunk, open(lo, 'w'), ensure_ascii=False); print('leftover', len(chunk)); break
    jf = D / f'set{n:02d}.json'; json.dump(chunk, open(jf, 'w'), ensure_ascii=False)
    subprocess.run([sys.executable, str(Path(__file__).with_name('build_booklet.py')), str(jf), str(n), str(T)], check=True)
    print('built Problem Set', n); n += 1
print('next set', n, '| unique questions saved', len(seen))
