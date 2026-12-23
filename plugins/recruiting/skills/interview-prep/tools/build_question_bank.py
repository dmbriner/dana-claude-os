"""Build Dana's local Question Bank from every practice set ever made.

usage: python3 build_question_bank.py            (rescans everything, rewrites the bank)

Sources (all under career_root from private/profile.json):
  - IB Vine technicals   Technicals/IB Vine Problem Sets/.data/setNN.json   (question, chips, answer)
  - IB Vine markets      Technicals/IB Vine Markets Sets/.data/setNN.json
  - IB Vine behaviorals  Behaviorals/IB Vine Behavioral Sets/.data/setNN.json
  - build_qset sets      any *.json with a "questions" list (Daily Packs, Firms & Organizations, _Up Next)
  - PDF-only booklets    a booklet + "<name> Answer Key.pdf" with no JSON next to it (parsed with pypdf)

Output: Technicals/Question Bank/
  question_bank.db   SQLite: questions (one row per unique question) + appearances (every set it was in)
  Question Bank.xlsx All sheet + one sheet per category, with filters
  question_bank.csv  same as the All sheet
Rerun any time; it is idempotent. Practice results (`scores`) and ad hoc questions (`adhoc`) survive rebuilds; see practice_log.py.
"""
import csv, glob, hashlib, json, os, re, sqlite3, sys
from pathlib import Path


def repo_root():
    p = Path(__file__).resolve()
    for d in p.parents:
        if (d / '.claude-plugin' / 'marketplace.json').exists():
            return d
    sys.exit('repo root not found')


CF = Path(os.path.expanduser(json.load(open(repo_root() / 'private' / 'profile.json'))['career_root']))
OUT = CF / 'Technicals' / 'Question Bank'

# ---- categorization -------------------------------------------------------
CATS = [  # (category, regex on tag/chips/source, regex on question text) — first match wins
    ('Firm-Specific (UVIMCO / Endowment)', r'endowment|allocator|ocio|manager (selection|diligence)', r'uvimco|endowment|\bLP\b|manager selection|co-invest|policy portfolio|spending (rule|policy)'),
    ('Behavioral & Fit', r'behavior|fit|resume|background|story|career vision|motivation|teamwork|leadership|why ', r'^(tell me|walk me through your|why (do|did|should|are|this|our|ib|banking|private|uvimco|investment)|describe a time|what (is|are) your (greatest )?(strength|weakness)|where do you see|how do you handle)'),
    ('Brain Teasers', r'brain ?teaser', r''),
    ('Accounting & 3 Statements', r'accounting|three statement|3[- ]statement|lease|inventory|fifo|lifo|sbc|stock-based|compensation', r'\b(depreciation|income statement|balance sheet|cash flow statement|deferred tax|working capital|inventory|fifo|lifo|goodwill|accrued)\b'),
    ('Enterprise & Equity Value', r'enterprise|equity value', r'enterprise value|equity value|diluted shares|treasury stock method'),
    ('DCF & Valuation', r'ev/ebitda|technicals|valuation|dcf|terminal|wacc|comps|multiple', r'\b(dcf|wacc|terminal value|discount rate|comparable|precedent|multiple|beta|cost of equity|valuation)\b'),
    ('M&A / Merger Model', r'merger|m&a|accretion', r'accret|dilut|merger|acquir|synerg|purchase price allocation'),
    ('LBO & Private Equity', r'lbo|leveraged buyout|private equity|irr|moic|capital structure|covenant|dividend recap', r'\b(lbo|irr|moic|sponsor|leveraged buyout|dividend recap|carve-out)\b'),
    ('Restructuring & Credit', r'restructur|distress|credit|debt|dcm|liquidity|indenture', r'\b(restructur|distress|bankrupt|covenant|high[- ]yield|credit spread|liquidity|recovery)'),
    ('Markets, Macro & Indicators', r'market|macro|indicator|fed|yield|rates|econom|case', r'\b(fed|yield curve|inflation|cpi|pmi|rates?|treasur|s&p|vix|recession|gdp|tariff|dollar)\b'),
    ('Pitches & Cases', r'pitch|case|deal|industry', r'pitch|walk me through a deal|would you invest'),
    ('Firm-Specific (UVIMCO / Endowment)', r'^uvimco|investment team|through uvimco|form 990|your questions', r''),
    ('Resume Deep Dive', r'^(investors title|investors trust|viatris|ccag|cig|exeter|nc chamber|skills|your investment ideas|pressure-testing)', r''),
    ('Restructuring & Credit', r'dip|abl|factoring|j\.crew|serta|what happened and why', r''),
    ('LBO & Private Equity', r'search funds', r''),
    ('Industry & Sector Knowledge', r'^b · |kering|week ahead|^a · risks|group$|sector|industry|walk-through|synthesis|hedge fund|luxury|evs|copper|electrification|ai infra', r''),
    ('Accounting & 3 Statements', r'working capital|asc 842|classification|mechanics|adjusted ebitda|sars|add-backs|comp ', r''),
    ('Restructuring & Credit', r'rank the stack|sources & uses|leverage', r''),
    ('Markets, Macro & Indicators', r'sentiment|sharpe|p/e', r''),
    ('Behavioral & Fit', r'close|questions for them', r''),
    ('IB Fundamentals', r'fundamental|ib |banking|capital markets|ipo', r''),
]


def categorize(tag, q):
    t, ql = (tag or '').lower(), (q or '').lower()
    for cat, tr, qr in CATS:
        if tr and re.search(tr, t):
            return cat
    for cat, tr, qr in CATS:
        if qr and re.search(qr, ql):
            return cat
    return 'Other'


def norm(q):
    return re.sub(r'[^a-z0-9]+', ' ', q.lower()).strip()


def qid(q):
    return hashlib.sha1(norm(q).encode()).hexdigest()[:12]


# ---- collectors -----------------------------------------------------------
rows = []  # dicts: question, answer, tag, difficulty, firm, round, source_set, source_kind, path, qnum


def add(**k):
    if k.get('question', '').strip():
        rows.append(k)


def ibvine_tech():
    for f in sorted(glob.glob(str(CF / 'Technicals/IB Vine Problem Sets/.data/set*.json'))):
        n = int(re.search(r'set(\d+)', f).group(1))
        for i, c in enumerate(json.load(open(f)), 1):
            ch = c.get('chips', [])
            firm = next((re.sub(r'^Reported in | Interview$', '', x) for x in ch if x.startswith('Reported in')), '')
            diff = next((x for x in ch if x in ('Basic', 'Advanced')), '')
            rnd = next((x for x in ch if re.search(r'round|superday', x, re.I)), '')
            topic = next((x for x in ch if not x.startswith('Reported in') and x not in ('Basic', 'Advanced', 'New', 'IB Vine Select')
                          and not re.search(r'round|superday|office|SA 20', x, re.I)), '')
            add(question=c['question'], answer=c.get('answer', ''), tag=topic, difficulty=diff, firm=firm, round=rnd,
                source_set=f'Problem Set {n}', source_kind='IB Vine Technicals', path=f, qnum=i)


def ibvine_markets():
    for f in sorted(glob.glob(str(CF / 'Technicals/IB Vine Markets Sets/.data/set*.json'))):
        n = int(re.search(r'set(\d+)', f).group(1))
        for i, c in enumerate(json.load(open(f)), 1):
            ch = c.get('chips', [])
            firm = next((re.sub(r'^Reported in | Interview$', '', x) for x in ch if x.startswith('Reported in')), '')
            diff = next((x for x in ch if x in ('Basic', 'Advanced')), '')
            add(question=c['question'], answer=c.get('answer', ''), tag='Market Knowledge', difficulty=diff, firm=firm, round='',
                source_set=f'IB Vine Markets Set {n}', source_kind='IB Vine Markets', path=f, qnum=i)


def ibvine_beh():
    for f in sorted(glob.glob(str(CF / 'Behaviorals/IB Vine Behavioral Sets/.data/set*.json'))):
        n = int(re.search(r'set(\d+)', f).group(1))
        for i, c in enumerate(json.load(open(f)), 1):
            add(question=c['question'], answer=c.get('answer', ''), tag='Behavioral · ' + ', '.join(c.get('chips', [])),
                difficulty='', firm='', round='', source_set=f'IB Vine Behavioral Set {n}', source_kind='IB Vine Behaviorals', path=f, qnum=i)


SKIP_DIRS = ('_Retired', 'Resale & Rental Business', 'node_modules', 'startbootstrap', '/.data/', 'Conferences', 'Markets/', '_Earlier Versions')
qset_names = set()


def qsets():
    # glob's ** skips hidden folders, so add the review sets' .data JSONs explicitly
    for f in glob.glob(str(CF / '**/*.json'), recursive=True) + sorted(glob.glob(str(CF / 'Technicals/Review Sets/.data/*.json'))) + sorted(glob.glob(str(CF / 'Technicals/Problem Sets/.data/*.json'))):
        review = 'Technicals/Review Sets/.data/' in f or 'Technicals/Problem Sets/.data/' in f   # review set JSONs live in .data (practice-log skill)
        if (not review and any(s in f for s in SKIP_DIRS)) or os.path.basename(f).startswith('.'):
            continue
        try:
            S = json.load(open(f))
        except Exception:
            continue
        if not isinstance(S, dict) or not isinstance(S.get('questions'), list):
            continue
        name = S.get('name') or Path(f).stem
        if name in qset_names:
            continue
        qset_names.add(name)
        firm = 'UVIMCO' if 'UVIMCO' in f else ''
        kind = 'Firm Prep' if 'Firms & Organizations' in f else ('Up Next' if '_Up Next' in f else ('Review' if 'Review Sets' in f else ('Problem Set' if 'Technicals/Problem Sets/' in f else 'Daily Pack')))
        i = 0
        for q in S['questions']:
            if q.get('key_only'):
                continue
            i += 1
            add(question=q['q'], answer=q.get('answer', ''), tag=q.get('tag', ''), difficulty=q.get('level', ''), firm=firm,
                round='', source_set=name, source_kind=kind, path=f, qnum=i)


def pdf_text(p):
    import pypdf
    return [pg.extract_text() or '' for pg in pypdf.PdfReader(str(p)).pages]


HEAD = re.compile(r'Question (\d+)\s*\[([^\]]*)\]')


def pdf_only():
    import pypdf  # noqa
    for key in glob.glob(str(CF / '**/* Answer Key.pdf'), recursive=True):
        if any(s in key for s in SKIP_DIRS) or 'IB Vine' in key:
            continue
        name = os.path.basename(key)[:-len(' Answer Key.pdf')]
        name2 = re.sub(r'\s*–\s*$', '', name)
        if name in qset_names or name2 in qset_names or re.match(r'(Problem Set|IB Vine Behavioral Set) \d+$', name):
            continue
        book = None
        for cand in (key.replace(' Answer Key.pdf', '.pdf'), key.replace(' – Answer Key.pdf', ' – Problem Booklet.pdf'),
                     key.replace('Answer Key.pdf', 'Problem Booklet.pdf')):
            if os.path.exists(cand) and cand != key:
                book = cand
                break
        try:
            ktxt = '\n'.join(pdf_text(key))
        except Exception:
            continue
        qtext = {}
        if book:  # booklet: one question per page, text after the heading is the question (plus hint)
            for pg in pdf_text(book):
                m = HEAD.search(pg)
                if m:
                    body = pg[m.end():].strip()
                    body = re.split(r'\n\s*(Hint|Tip)[:.]|\s(Outline|The facts you would cite)[:(]?', body)[0]
                    qtext[int(m.group(1))] = re.sub(r'\s+', ' ', body).strip()
        parts = HEAD.split(ktxt)  # [pre, n, tag, body, n, tag, body...]
        firm = 'UVIMCO' if 'UVIMCO' in key else ''
        seen = set()
        for j in range(1, len(parts) - 2, 3):
            n, tag, body = int(parts[j]), parts[j + 1].strip(), parts[j + 2]
            if n in seen:
                continue
            seen.add(n)
            flat = re.sub(r'\s+', ' ', body).strip()
            q = qtext.get(n, '')
            if q and flat.startswith(q[:60]):
                ans = flat[len(q):].strip()
            elif q:
                ans = flat
            else:  # no booklet: question = text up to the first "?" (or first sentence)
                m = re.match(r'(.{10,400}?[?])\s', flat) or re.match(r'(.{10,300}?[.])\s', flat)
                q = m.group(1) if m else flat[:200]
                ans = flat[len(q):].strip()
            add(question=q, answer=ans, tag=tag, difficulty='', firm=firm, round='', source_set=name2,
                source_kind='Firm Prep (PDF)' if 'Firms & Organizations' in key else 'Practice (PDF)', path=key, qnum=n)


# ---- write ---------------------------------------------------------------
def main():
    ibvine_tech(); ibvine_markets(); ibvine_beh(); qsets(); pdf_only()
    OUT.mkdir(parents=True, exist_ok=True)
    db = OUT / 'question_bank.db'
    con = sqlite3.connect(db)
    con.executescript('''
      DROP TABLE IF EXISTS questions; DROP TABLE IF EXISTS appearances;
      CREATE TABLE questions(id TEXT PRIMARY KEY, category TEXT, topic TEXT, question TEXT, answer TEXT,
                             difficulty TEXT, firm TEXT, round TEXT, times_seen INT, first_set TEXT);
      CREATE TABLE appearances(id TEXT, source_set TEXT, source_kind TEXT, qnum INT, path TEXT);
      CREATE TABLE IF NOT EXISTS scores(id TEXT, date TEXT, score INT, note TEXT);
      CREATE INDEX IF NOT EXISTS ix_app ON appearances(id);''')
    uniq = {}
    for r in rows:
        k = qid(r['question'])
        if k not in uniq:
            uniq[k] = dict(r, id=k, times=0, cat=categorize(r['tag'], r['question']))
        u = uniq[k]
        u['times'] += 1
        for f in ('answer', 'difficulty', 'firm', 'round', 'tag'):
            if not u.get(f) and r.get(f):
                u[f] = r[f]
        con.execute('INSERT INTO appearances VALUES(?,?,?,?,?)', (k, r['source_set'], r['source_kind'], r['qnum'], r['path']))
    for u in uniq.values():
        con.execute('INSERT INTO questions VALUES(?,?,?,?,?,?,?,?,?,?)',
                    (u['id'], u['cat'], u['tag'], u['question'], u['answer'], u['difficulty'], u['firm'], u['round'], u['times'], u['source_set']))
    con.commit()

    srcs = {k: sorted({s for (s,) in con.execute('SELECT source_set FROM appearances WHERE id=?', (k,))}) for k in uniq}
    hdr = ['ID', 'Category', 'Topic', 'Question', 'Answer', 'Difficulty', 'Firm reported', 'Round', 'Times seen', 'Sets']
    data = sorted(([u['id'], u['cat'], u['tag'], u['question'], u['answer'], u['difficulty'], u['firm'], u['round'], u['times'], '; '.join(srcs[u['id']])]
                   for u in uniq.values()), key=lambda r: (r[1], r[2], r[3]))
    with open(OUT / 'question_bank.csv', 'w', newline='') as fh:
        w = csv.writer(fh); w.writerow(hdr); w.writerows(data)

    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    wb = Workbook(); ws = wb.active; ws.title = 'Summary'
    cats = sorted({r[1] for r in data})
    ws.append(['Question Bank', f'{len(data)} unique questions from {len({r["source_set"] for r in rows})} sets']); ws['A1'].font = Font(bold=True, size=14)
    ws.append([]); ws.append(['Category', 'Questions']); ws['A3'].font = ws['B3'].font = Font(bold=True)
    for c in cats:
        ws.append([c, sum(1 for r in data if r[1] == c)])
    ws.column_dimensions['A'].width = 40
    widths = [13, 26, 26, 70, 90, 11, 18, 18, 8, 40]

    def sheet(title, rs):
        s = wb.create_sheet(title[:31]); s.append(hdr)
        for r in rs:
            s.append(r)
        for i, wdt in enumerate(widths):
            s.column_dimensions[chr(65 + i)].width = wdt
        for c in s[1]:
            c.font = Font(bold=True, color='FFFFFF'); c.fill = PatternFill('solid', fgColor='13294B')
        for row in s.iter_rows(min_row=2):
            for c in row:
                c.alignment = Alignment(wrap_text=True, vertical='top')
        s.freeze_panes = 'D2'; s.auto_filter.ref = s.dimensions

    sheet('All', data)
    for c in cats:
        sheet(re.sub(r'[\\/*?:\[\]]', '-', c), [r for r in data if r[1] == c])
    wb.save(OUT / 'Question Bank.xlsx')
    print(f'{len(rows)} question appearances -> {len(data)} unique questions')
    for c in cats:
        print(f'  {c}: {sum(1 for r in data if r[1] == c)}')
    print(OUT)


if __name__ == '__main__':
    main()
