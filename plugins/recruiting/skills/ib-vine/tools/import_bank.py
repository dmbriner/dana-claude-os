"""Save the whole IB Vine question bank locally (Dana, 2026-12-21: "record all the questions").

usage: import_bank.py <cards.json from parse_bundle.js>

Writes <career_root>/Technicals/Question Bank/IB Vine Bank/
  ibvine_bank.json    every card: id, tab (technical | behavioral), track (technical | markets | behavioral), topic,
                      difficulty, collection, bank (firm reported), round/metadata, new, question, answer, chips
  IB Vine Bank.xlsx   one sheet per track plus All, with an 'In a set' column (already used in a Problem/Markets/Behavioral set)
and the `ibvine` table in question_bank.db (dropped and rewritten each import; scores are untouched).
Re-run after IB Vine adds questions: new cards are reported, nothing is lost."""
import json, sqlite3, sys
from pathlib import Path
from common import technicals_dir, behaviorals_dir, data_dir, markets_data_dir, fnv, review_used

OUT = technicals_dir().parent / 'Question Bank' / 'IB Vine Bank'
OUT.mkdir(parents=True, exist_ok=True)
DB = technicals_dir().parent / 'Question Bank' / 'question_bank.db'


def tab_of(r):
    if r['type'] == 'Market Knowledge':
        return 'technical'
    return 'behavioral' if r.get('collection') == 'Behaviorals' or 'behavi' in (r.get('identifier') or '') else 'technical'


def chips_of(r, tab):
    c = ['New'] if r.get('new') else []
    if r.get('bank'):
        c.append(f"Reported in {r['bank']} Interview")
    elif r.get('collection') and r['collection'] not in ('Behaviorals',):
        c.append(r['collection'])
    if r.get('metadata'):
        c.append(r['metadata'])
    topic = r['type'] if r['type'] != 'Reported in Interviews' else ('Behavioral' if tab == 'behavioral' else 'Technicals')
    c.append(topic)
    if r.get('difficulty') and tab == 'technical':
        c.append(r['difficulty'])
    return c


def used():
    """fingerprint -> set name, for every card already put in a set."""
    u = {}
    for d, name in ((data_dir(), 'Problem Set'), (markets_data_dir(), 'IB Vine Markets Set'), (behaviorals_dir() / '.data', 'IB Vine Behavioral Set')):
        for f in sorted(d.glob('set*.json')):
            for c in json.load(open(f)):
                u.setdefault(fnv(c['question']), f'{name} {int(f.stem[3:])}')
    for k, v in review_used().items(): u.setdefault(k, v)
    return u


def main(src):
    raw = json.load(open(src))
    old = OUT / 'ibvine_bank.json'
    before = {r['id'] for r in json.load(open(old))} if old.exists() else set()
    u = used(); cards, seen_q = [], set()
    for r in raw:
        if r['question'] in seen_q:
            continue
        seen_q.add(r['question'])
        tab = tab_of(r)
        track = 'behavioral' if tab == 'behavioral' else ('markets' if r['type'] == 'Market Knowledge' else 'technical')
        cards.append({'id': r['id'], 'tab': tab, 'track': track,
                      'topic': r['type'] if r['type'] != 'Reported in Interviews' else 'Behavioral',
                      'difficulty': r.get('difficulty') or '', 'collection': r.get('collection') or '', 'bank': r.get('bank') or '',
                      'round': r.get('metadata') or '', 'new': bool(r.get('new')), 'question': r['question'], 'answer': r['answer'],
                      'chips': chips_of(r, tab), 'fp': fnv(r['question']), 'in_set': u.get(fnv(r['question']), '')})
    json.dump(cards, open(old, 'w'), ensure_ascii=False, indent=0)

    con = sqlite3.connect(DB)
    con.executescript('DROP TABLE IF EXISTS ibvine; CREATE TABLE ibvine(id TEXT PRIMARY KEY, tab TEXT, track TEXT, topic TEXT, difficulty TEXT, '
                      'collection TEXT, bank TEXT, round TEXT, new INT, question TEXT, answer TEXT, fp TEXT, in_set TEXT);')
    con.executemany('INSERT INTO ibvine VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                    [(c['id'], c['tab'], c['track'], c['topic'], c['difficulty'], c['collection'], c['bank'], c['round'], int(c['new']),
                      c['question'], c['answer'], c['fp'], c['in_set']) for c in cards])
    con.commit()

    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    wb = Workbook(); wb.remove(wb.active)
    hdr = ['Track', 'Topic', 'Difficulty', 'Firm reported', 'Round', 'Collection', 'New', 'In a set', 'Question', 'Answer']
    for title, rows in [('All', cards)] + [(t.title(), [c for c in cards if c['track'] == t]) for t in ('technical', 'markets', 'behavioral')]:
        ws = wb.create_sheet(title); ws.append(hdr)
        for c in sorted(rows, key=lambda c: (c['track'], c['topic'], c['difficulty'], c['question'])):
            ws.append([c['track'], c['topic'], c['difficulty'], c['bank'], c['round'], c['collection'], 'yes' if c['new'] else '', c['in_set'],
                       c['question'], c['answer']])
        for cell in ws[1]: cell.font = Font(bold=True)
        ws.freeze_panes = 'A2'; ws.auto_filter.ref = ws.dimensions
        for col, w in zip('ABCDEFGHIJ', (11, 28, 10, 18, 22, 20, 6, 22, 70, 90)): ws.column_dimensions[col].width = w
        for row in ws.iter_rows(min_row=2):
            for cell in row[8:10]: cell.alignment = Alignment(wrap_text=True, vertical='top')
    wb.save(OUT / 'IB Vine Bank.xlsx')

    from collections import Counter
    t = Counter(c['track'] for c in cards); s = Counter(c['track'] for c in cards if c['in_set'])
    print(f'{len(cards)} cards saved to {OUT}')
    for k in ('technical', 'markets', 'behavioral'):
        print(f'  {k}: {t[k]} total, {s[k]} already in a set, {t[k] - s[k]} unused')
    if before:
        print('new since last import:', len({c["id"] for c in cards} - before))


if __name__ == '__main__':
    main(sys.argv[1])
