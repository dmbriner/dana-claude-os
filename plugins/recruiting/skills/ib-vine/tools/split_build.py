"""usage: split_build.py <batch.json> [--markets]
Drops questions already saved (technicals and markets share one no-repeat list), splits the rest into sets of 10
numbered after the last saved set, archives each set's JSON in .data and builds the booklet (answer key at the back).
  default    -> Technicals/IB Vine Problem Sets/Problem Set N.pdf        (Market Knowledge cards are diverted to the
                markets leftover pile, so technical sets hold no markets questions from 2026-12-21 on)
  --markets  -> Technicals/IB Vine Markets Sets/IB Vine Markets Set N.pdf (only Market Knowledge cards are kept)
Fewer than 10 left over are kept in .data/leftover.json and used first next time."""
import json, subprocess, sys, re
from pathlib import Path
from common import data_dir, technicals_dir, markets_data_dir, markets_dir, fnv, is_market, review_used
MK = '--markets' in sys.argv
args = [a for a in sys.argv[1:] if not a.startswith('--')]
D, T = (markets_data_dir(), markets_dir()) if MK else (data_dir(), technicals_dir())
OTHER = data_dir() if MK else markets_data_dir()
T.mkdir(parents=True, exist_ok=True)
sets = sorted(D.glob('set*.json'))
seen = {fnv(c['question']) for d in (D, OTHER) for f in d.glob('set*.json') for c in json.load(open(f))} | set(review_used())
n = max([int(re.search(r'\d+', f.stem).group()) for f in sets] or [0]) + 1
lo = D / 'leftover.json'
prev = json.load(open(lo)) if lo.exists() else []
lo.unlink(missing_ok=True)
cards, divert = [], []
for c in prev + json.load(open(args[0])):
    k = fnv(c['question'])
    if k in seen: print('repeat skipped:', c['question'][:60]); continue
    if is_market(c) != MK:
        if is_market(c): divert.append(c)  # a markets card found during a technicals run
        else: print('not a markets card, skipped:', c['question'][:60])
        continue
    seen.add(k); cards.append({'question': c['question'], 'chips': c['chips'], 'answer': c['answer']})
if divert:
    olo = markets_data_dir() / 'leftover.json'
    old = json.load(open(olo)) if olo.exists() else []
    json.dump(old + divert, open(olo, 'w'), ensure_ascii=False); print('diverted', len(divert), 'Market Knowledge cards to the markets pile')
for i in range(0, len(cards), 10):
    chunk = cards[i:i+10]
    if len(chunk) < 10:
        json.dump(chunk, open(lo, 'w'), ensure_ascii=False); print('leftover', len(chunk)); break
    jf = D / f'set{n:02d}.json'; json.dump(chunk, open(jf, 'w'), ensure_ascii=False)
    subprocess.run([sys.executable, str(Path(__file__).with_name('build_booklet.py')), str(jf), str(n), str(T)] + (['--markets'] if MK else []), check=True)
    print('built', 'IB Vine Markets Set' if MK else 'Problem Set', n); n += 1
print('next set', n, '| unique questions saved', len(seen))
