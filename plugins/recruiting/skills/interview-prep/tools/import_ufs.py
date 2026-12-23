"""Import UNC Finance Society Terminal reported interview questions into a local "UFS Bank" (Dana, 2026-12-22).

usage: import_ufs.py <ufs-interview-questions.json>
The JSON is saved from uncfinance.com/terminal/interviews (Dana's logged-in Chrome): a list of cards, each a list of
the card's text fields: [firm, ("· group"), concept, (round), office, question]. The terminal gives no answers.

Writes <career_root>/Technicals/Question Bank/UFS Bank/ufs_bank.json (+ "UFS Bank.xlsx", and a `ufs` table in
question_bank.db; no other table is touched). Card keys: id, source, bank (firm), group, concept, topic, round,
office, track, difficulty, question, answer (empty: write one when a card is picked for a set), fp.
These are questions UNC students were actually asked, so next_set.py counts each firm like an IB Vine bank report."""
import json, re, sqlite3, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'ib-vine' / 'tools'))
from build_question_bank import OUT  # noqa: E402
from common import fnv  # noqa: E402

ROUNDS = {'Superday', 'First Round', 'Second Round', 'HireVue', 'Phone Screener'}
TOPIC = {'Accounting': 'Accounting', 'Valuation': 'Valuation', 'DCF': 'DCF', 'LBO': 'Leveraged Buyouts (LBOs)',
         'Enterprise/Equity Value': 'Enterprise & Equity Value', 'Merger Model/M&A Math': 'Merger Model (M&A)',
         'Restructuring': 'Restructuring / Distressed M&A', 'Waterfalls': 'Restructuring / Distressed M&A',
         'Brain Teasers': 'Finance Brain Teasers', 'Capital Structure Analysis': 'Debt Capital Markets (DCM)',
         'Bond Math': 'Debt Capital Markets (DCM)', 'Market Knowledge': 'Market Knowledge', 'Behavioral': 'Behavioral'}
FIRM = {'J.P. Morgan': 'JPMorgan'}


def parse(row):
    firm, rest, q = row[0], row[1:-1], row[-1].strip()
    group = rest[0].lstrip('· ').strip() if rest and rest[0].startswith('·') else ''
    if group: rest = rest[1:]
    concept = rest[0] if rest else ''
    rnd = next((r for r in rest[1:] if r in ROUNDS), '')
    office = rest[-1] if len(rest) >= 2 and rest[-1] not in ROUNDS else ''
    track = 'behavioral' if concept == 'Behavioral' else 'markets' if concept == 'Market Knowledge' else 'technical'
    hard = re.search(r'\d|calculate|walk (me )?through .{0,40}(model|statements)|accretive|dilutive|irr', q, re.I)
    return {'id': 'u-' + fnv(q), 'source': 'UNC Finance Terminal', 'bank': FIRM.get(firm, firm), 'group': group,
            'concept': concept, 'topic': TOPIC.get(concept, concept or 'Other'), 'round': rnd,
            'office': '' if office == 'Unknown' else office, 'track': track,
            'difficulty': 'Advanced' if (hard and track == 'technical') else 'Basic',
            'question': q, 'answer': '', 'fp': fnv(q)}


def main(path):
    cards, seen = [], {}
    for row in json.load(open(path)):
        if len(row) < 3 or not row[-1].strip(): continue
        c = parse(row)
        if c['id'] in seen:  # same question reported again (another firm/round): keep one card, count every report
            seen[c['id']]['reports'].append({'bank': c['bank'], 'group': c['group'], 'round': c['round']}); continue
        c['reports'] = [{'bank': c['bank'], 'group': c['group'], 'round': c['round']}]
        seen[c['id']] = c; cards.append(c)
    d = OUT / 'UFS Bank'; d.mkdir(parents=True, exist_ok=True)
    json.dump(cards, open(d / 'ufs_bank.json', 'w'), ensure_ascii=False, indent=1)
    db = sqlite3.connect(OUT / 'question_bank.db')
    db.execute('DROP TABLE IF EXISTS ufs')
    db.execute('CREATE TABLE ufs(id TEXT, bank TEXT, grp TEXT, concept TEXT, topic TEXT, round TEXT, office TEXT, track TEXT, '
               'difficulty TEXT, question TEXT, reports INT)')
    db.executemany('INSERT INTO ufs VALUES(?,?,?,?,?,?,?,?,?,?,?)', [(c['id'], c['bank'], c['group'], c['concept'], c['topic'], c['round'],
                    c['office'], c['track'], c['difficulty'], c['question'], len(c['reports'])) for c in cards])
    db.commit()
    try:
        from openpyxl import Workbook
        wb = Workbook(); ws = wb.active; ws.title = 'All'
        ws.append(['Firm', 'Group', 'Concept', 'Round', 'Office', 'Track', 'Difficulty', 'Reports', 'Question'])
        for c in cards:
            ws.append([c['bank'], c['group'], c['concept'], c['round'], c['office'], c['track'], c['difficulty'], len(c['reports']), c['question']])
        ws.freeze_panes = 'A2'; ws.auto_filter.ref = ws.dimensions
        for col, w in zip('ABCDEFGHI', (20, 18, 22, 14, 14, 11, 11, 8, 90)): ws.column_dimensions[col].width = w
        wb.save(d / 'UFS Bank.xlsx')
    except ImportError:
        pass
    from collections import Counter
    print(f'{len(cards)} unique questions from {sum(len(c["reports"]) for c in cards)} reports')
    print('track', dict(Counter(c['track'] for c in cards)))
    print('topic', Counter(c['topic'] for c in cards).most_common(12))


if __name__ == '__main__':
    main(sys.argv[1])
