"""Split a batch of IB Vine *behavioral* cards into 5-question "IB Vine Behavioral Set N" booklets.
usage: build_behavioral.py <batch.json>   |   build_behavioral.py --rebuild N [out_dir]
Skips questions already archived in Behaviorals/.data, shuffles the rest so topics mix, writes
Behaviorals/IB Vine Behavioral Set N.pdf + Answer Key (via interview-prep/tools/build_qset.py) and archives
each set's cards in Behaviorals/.data/setNN.json. Fewer than 5 leftover cards wait in .data/leftover.json."""
import json, random, subprocess, sys, tempfile
from pathlib import Path
from common import technicals_dir, fnv

BEH = technicals_dir().parent / 'Behaviorals'
DATA = BEH / '.data'; DATA.mkdir(parents=True, exist_ok=True)
QSET = Path(__file__).resolve().parents[2] / 'interview-prep' / 'tools' / 'build_qset.py'
PER = 5

seen = {fnv(c['question']) for f in DATA.glob('set*.json') for c in json.load(open(f))}
left = DATA / 'leftover.json'
cards = (json.load(open(left)) if left.exists() else []) + ([] if sys.argv[1] == '--rebuild' else json.load(open(sys.argv[1])))
fresh, keys = [], set()
for c in cards:
    k = fnv(c['question'])
    if k not in seen and k not in keys: keys.add(k); fresh.append(c)
random.shuffle(fresh)
n = max([int(f.stem[3:]) for f in DATA.glob('set*.json')] or [0])

def topic(c):
    cat = [x for x in c['chips'] if not x.startswith('Reported') and x != 'New' and ',' not in x and 'round' not in x.lower()]
    return cat[0] if cat else 'Behavioral'

def source(c):
    rep = [x for x in c['chips'] if x.startswith('Reported')]
    if not rep: return ''
    rest = [x for x in c['chips'] if x not in rep and x != 'New' and x != topic(c)]
    return rep[0] + (' · ' + ', '.join(rest) if rest else '')

def build(n, batch, outdir=BEH):
    S = {"name": f"IB Vine Behavioral Set {n}", "versioned": False, "course": "IB Vine Behaviorals · Fit & Story Practice",
         "title": f"IB Vine Behavioral Set {n}", "runhead": f"IB Vine Behavioral Set {n}",
         "date": "December 2026", "theme": "ibvine",
         "note": "Real behavioral questions reported from bank interviews (IB Vine). Answer out loud first, then write your version.",
         "instructions": ["Give yourself 2 minutes per question, spoken, before writing anything.",
                          "Use a real story from your resume (Investors Title, Ralph Lauren, Viatris, Alpha Phi, resale business). Never make one up.",
                          "STAR for story questions: Situation, Task, Action, Result, plus what you learned.",
                          "Check the Answer Key at the back for IB Vine's guidance only after you finish."],
         "questions": [{"q": c["question"], "tab": c.get("tab", ""), "tag": topic(c), "hint": source(c), "answer": c['answer'], "lines": 22} for c in batch]}
    with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as t: json.dump(S, t)
    subprocess.run([sys.executable, str(QSET), t.name, str(outdir)], check=True)

if sys.argv[1] == '--rebuild':  # build_behavioral.py --rebuild N [out_dir]: reprint an archived set in the current style
    k = int(sys.argv[2]); build(k, json.load(open(DATA / f'set{k:02d}.json')), Path(sys.argv[3]) if len(sys.argv) > 3 else BEH)
    sys.exit()
made = []
while len(fresh) >= PER:
    batch, fresh = fresh[:PER], fresh[PER:]; n += 1
    build(n, batch)
    json.dump(batch, open(DATA / f'set{n:02d}.json', 'w'), indent=1); made.append(n)
json.dump(fresh, open(left, 'w'), indent=1)
print('built sets', made, '| leftover', len(fresh))
