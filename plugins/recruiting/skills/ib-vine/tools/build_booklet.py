"""Build an IB Vine technicals problem set in the same themed booklet as the firm sets (Dana, 2026-12-15:
"make the ibvine problem sets aesthetic like the uva ones").
usage: build_booklet.py <cards.json> <set_number> <out_dir> [--markets]
Turns the cards into a set JSON and prints it with interview-prep/tools/build_qset.py --theme ibvine:
IB Vine logo + sage theme, cover, clickable Contents page and PDF bookmarks, one question per page with ruled
writing space, and the Answer Key at the back of the same 'Problem Set N.pdf'. Each answer shows a
"Concise answer" box (card["concise"], written when the set is made; otherwise auto-built from IB Vine's own
answer) and the "Comprehensive answer"."""
import json, sys, subprocess, tempfile, collections
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from build_pdf import classify

QSET = Path(__file__).resolve().parents[2] / 'interview-prep' / 'tools' / 'build_qset.py'
cards = json.load(open(sys.argv[1])); n = int(sys.argv[2]); outdir = Path(sys.argv[3])
MK = '--markets' in sys.argv
NAME = f"IB Vine Markets Set {n}" if MK else f"Problem Set {n}"
KIND = 'IB Vine Market Knowledge' if MK else 'IB Vine Technicals'
metas = [classify(c['chips']) for c in cards]


def src(m):
    bits = []
    if m['source']: bits.append(f"Reported in {m['source']} interview")
    if m.get('collection'): bits.append(m['collection'])
    if m['details']: bits.append(m['details'])
    if m['new']: bits.append('New question')
    return ' · '.join(bits)


diff = collections.Counter(m['difficulty'] for m in metas if m['difficulty'])
firms = sorted({m['source'] for m in metas if m['source'] and m['source'] != 'Unspecified'})
S = {
    "name": NAME, "theme": "ibvine", "versioned": False,  # plain name: the Daily Pack picks up "<NAME>.pdf"
    "course": f"{KIND} · Investment Banking Interview Prep",
    "title": NAME, "runhead": f"{KIND} · {NAME}", "date": "December 2026",
    "meta": [f"Difficulty: {', '.join(f'{v} {k}' for k, v in diff.items())}",
             f"Reported at: {', '.join(firms) or 'Unspecified firms'}"],
    "note": "Real interview questions reported on IB Vine (ibvine.io), drawn at random with no repeats across sets. "
            "Write your own answer first; model answers are in the Answer Key at the back.",
    "instructions": ["Answer every question in the space provided before looking at the key.",
                     "Conceptual questions: one-sentence headline, then the mechanics, then a number example. Aim for 45–60 seconds out loud.",
                     "Math and brain teasers: show your work; no calculator.",
                     "Circle any question you stall on and redo it tomorrow."],
    "key_note": "Model answers from IB Vine. Say them in your own words, not word for word.",
    "questions": [{"q": c['question'], "section": m['topic'] or ('Market Knowledge' if MK else 'Technicals'),
                   "tag": ' · '.join(x for x in [m['topic'], m['difficulty']] if x), "level": m['difficulty'] or '',
                   "hint": src(m), "concise": c.get('concise', ''), "answer": c['answer']}
                  for c, m in zip(cards, metas)],
}
with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False) as t:
    json.dump(S, t, ensure_ascii=False)
subprocess.run([sys.executable, str(QSET), t.name, str(outdir)], check=True)
Path(t.name).unlink(missing_ok=True)
print('built', n)
