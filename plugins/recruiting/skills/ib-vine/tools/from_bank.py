"""Build IB Vine sets straight from the local bank, no Chrome needed (Dana, 2026-12-21).

usage: from_bank.py technical|markets|behavioral [count]
  technical   -> 10-card Problem Set N        (split_build.py)
  markets     -> 10-card IB Vine Markets Set N (split_build.py --markets; IB Vine 'Market Knowledge' cards)
  behavioral  -> 5-card IB Vine Behavioral Set N (build_behavioral.py)
Draws cards at random from Technicals/Question Bank/IB Vine Bank/ibvine_bank.json that are not in any set yet
(same no-repeat fingerprints as before). count = number of sets (default 10). Re-import the bank first if IB Vine
has added questions (see SKILL.md)."""
import json, random, re, subprocess, sys, tempfile
from pathlib import Path
from common import technicals_dir, behaviorals_dir, data_dir, markets_data_dir, fnv, review_used

BANK = technicals_dir().parent / 'Question Bank' / 'IB Vine Bank' / 'ibvine_bank.json'
HERE = Path(__file__).parent
# Dana is a sophomore recruiting for summer analyst roles: skip behaviorals aimed at associates, laterals, career-switchers.
NOT_FOR_DANA = re.compile(r'manag(e|ing) (analysts|a team of)|overqualified|subordinate|lateral|career switch|mba|previous (firm|bank)|why (are you )?leaving', re.I)

track = sys.argv[1]; count = int(sys.argv[2]) if len(sys.argv) > 2 else 10
per = 5 if track == 'behavioral' else 10
dirs = [behaviorals_dir() / '.data'] if track == 'behavioral' else [data_dir(), markets_data_dir()]
seen = {fnv(c['question']) for d in dirs for f in d.glob('set*.json') for c in json.load(open(f))}
if track != 'behavioral': seen |= set(review_used())  # cards used in a review set
for d in dirs:  # cards already waiting in a leftover pile
    lo = d / 'leftover.json'
    if lo.exists(): seen |= {fnv(c['question']) for c in json.load(open(lo))}
pool = [c for c in json.load(open(BANK)) if c['track'] == track and c['fp'] not in seen
        and not (track == 'behavioral' and NOT_FOR_DANA.search(c['question']))]
random.shuffle(pool)
need = count * per
batch = [{'question': c['question'], 'chips': c['chips'], 'answer': c['answer']} for c in pool[:need]]
print(f'{len(pool)} unused {track} cards; using {len(batch)}')
if not batch:
    sys.exit('nothing left to build')
with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as t:
    json.dump(batch, t, ensure_ascii=False)
cmd = {'technical': ['split_build.py', t.name], 'markets': ['split_build.py', t.name, '--markets'],
       'behavioral': ['build_behavioral.py', t.name]}[track]
subprocess.run([sys.executable, str(HERE / cmd[0])] + cmd[1:], check=True)
Path(t.name).unlink(missing_ok=True)
