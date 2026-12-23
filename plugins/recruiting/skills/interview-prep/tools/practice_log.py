"""Dana's practice results log and spaced-repetition queue (Dana, 2026-12-21).

Dana does a set, then says what she got right, wrong and shaky. That gets logged here. No follow-up set is built
right away; when she asks for a practice set, `review` picks what is due and which concepts are weak.

Lives in the Question Bank database (Technicals/Question Bank/question_bank.db), table `scores`, which
build_question_bank.py never drops. Questions not in the bank (asked in chat, paywalled, from a guide) go in `adhoc`.

usage:
  practice_log.py log <results.json>     log a set's results (format below)
  practice_log.py due [--track T] [--all]   questions due for a repeat today (or all open ones)
  practice_log.py weak [--track T]       weak concepts, worst first
  practice_log.py review --track T [--max 10]   JSON plan for a review set: due repeats + concepts to hit
  practice_log.py history <set name>     what was logged for one set
  practice_log.py migrate                add the new columns, backfill old rows (safe to rerun)

results.json:
  {"set": "Problem Set 24", "date": "2026-12-21",            # date defaults to today
   "rest": "right",                                          # optional: unmentioned questions in the set count as right
   "items": [{"q": 3, "result": "wrong", "concept": "LBO free cash flow", "note": "forgot mandatory amortization"},
             {"q": 5, "result": "shaky", "concept": "Beta", "note": "unsure about levering/unlevering"}],
   "adhoc": [{"question": "...", "answer": "...", "track": "markets", "result": "wrong", "concept": "...", "source": "M&I guide"}]}
  result: right | wrong | shaky.   track: technical | markets | behavioral (inferred for bank questions).

Schedule (per question): a miss comes back after 3 days, a shaky one after 4. Then each right answer pushes it out:
1st right -> 7 days, 2nd right in a row -> 14 days, 3rd right in a row -> cleared. Any new miss restarts it.
"""
import datetime as dt, json, re, sqlite3, sys, hashlib
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from build_question_bank import OUT, categorize  # noqa: E402

DB = OUT / 'question_bank.db'
GAP = {'wrong': 3, 'shaky': 4}
STEPS = [7, 14]          # after 1st and 2nd right; 3rd right clears it
COLS = {'result': 'TEXT', 'track': 'TEXT', 'concept': 'TEXT', 'set_name': 'TEXT', 'qnum': 'INT'}


def norm(q):
    return re.sub(r'[^a-z0-9]+', ' ', q.lower()).strip()


def qid(q):
    return hashlib.sha1(norm(q).encode()).hexdigest()[:12]


def con():
    c = sqlite3.connect(DB)
    c.execute('CREATE TABLE IF NOT EXISTS scores(id TEXT, date TEXT, score INT, note TEXT)')
    c.execute('CREATE TABLE IF NOT EXISTS adhoc(id TEXT PRIMARY KEY, question TEXT, answer TEXT, track TEXT, category TEXT, source TEXT)')
    have = {r[1] for r in c.execute('PRAGMA table_info(scores)')}
    for k, t in COLS.items():
        if k not in have:
            c.execute(f'ALTER TABLE scores ADD COLUMN {k} {t}')
    return c


def track_of(category, source_kind=''):
    if 'Markets' in source_kind or category in ('Markets, Macro & Indicators', 'Industry & Sector Knowledge'):
        return 'markets'
    if 'Behavioral' in source_kind or category in ('Behavioral & Fit', 'Resume Deep Dive'):
        return 'behavioral'
    return 'technical'


def lookup(c, qid_):
    r = c.execute('SELECT q.question, q.answer, q.category, q.topic, '
                  '(SELECT group_concat(source_kind) FROM appearances a WHERE a.id=q.id) FROM questions q WHERE id=?', (qid_,)).fetchone()
    if r:
        return {'question': r[0], 'answer': r[1], 'category': r[2], 'topic': r[3], 'track': track_of(r[2], r[4] or '')}
    r = c.execute('SELECT question, answer, category, track, source FROM adhoc WHERE id=?', (qid_,)).fetchone()
    if r:
        return {'question': r[0], 'answer': r[1], 'category': r[2], 'topic': r[4], 'track': r[3]}
    return None


def set_questions(c, name):
    rows = c.execute('SELECT qnum, id FROM appearances WHERE source_set=? ORDER BY qnum', (name,)).fetchall()
    return dict(rows)


def cmd_log(path):
    c = con(); R = json.load(open(path))
    date = R.get('date') or dt.date.today().isoformat()
    name = R.get('set', '')
    qs = set_questions(c, name) if name else {}
    if name and not qs and R.get('items'):
        sys.exit(f'set "{name}" is not in the Question Bank: run build_question_bank.py first, or check the name')
    done, out = set(), []
    set_tracks = {}
    for f in (OUT / '..' / 'Problem Sets' / '.data').glob('*.json'):
        S = json.load(open(f))
        if S.get('name') == name:
            set_tracks[name] = {k + 1: q.get('track') for k, q in enumerate(q for q in S['questions'] if not q.get('key_only')) if q.get('track')}
    for it in R.get('items', []):
        n = int(it['q']); i = qs.get(n)
        if not i:
            sys.exit(f'{name} has no Q{n}')
        info = lookup(c, i); res = it['result']
        prev = c.execute('SELECT track FROM scores WHERE id=? AND track IS NOT NULL ORDER BY date LIMIT 1', (i,)).fetchone()
        if prev: info['track'] = prev[0]   # a repeat keeps the track it was first logged under
        elif name in set_tracks: info['track'] = set_tracks[name].get(n, info['track'])   # new-style sets record each question's track
        c.execute('DELETE FROM scores WHERE id=? AND date=? AND set_name=? AND qnum=?', (i, date, name, n))
        c.execute('INSERT INTO scores(id,date,score,note,result,track,concept,set_name,qnum) VALUES(?,?,?,?,?,?,?,?,?)',
                  (i, date, 1 if res == 'right' else 0, it.get('note', ''), res, it.get('track') or info['track'],
                   it.get('concept', ''), name, n))
        done.add(n); out.append(f"Q{n} {res}: {info['question'][:70]}")
    if R.get('rest') == 'right':
        for n, i in qs.items():
            if n not in done:
                info = lookup(c, i)
                c.execute('DELETE FROM scores WHERE id=? AND date=? AND set_name=? AND qnum=?', (i, date, name, n))
                c.execute('INSERT INTO scores(id,date,score,note,result,track,concept,set_name,qnum) VALUES(?,?,?,?,?,?,?,?,?)',
                          (i, date, 1, '', 'right', info['track'], '', name, n))
                out.append(f'Q{n} right')
    for a in R.get('adhoc', []):
        i = qid(a['question']); cat = categorize(a.get('concept', ''), a['question'])
        c.execute('INSERT OR REPLACE INTO adhoc VALUES(?,?,?,?,?,?)',
                  (i, a['question'], a.get('answer', ''), a.get('track') or track_of(cat), cat, a.get('source', '')))
        c.execute('INSERT INTO scores(id,date,score,note,result,track,concept,set_name,qnum) VALUES(?,?,?,?,?,?,?,?,?)',
                  (i, date, 1 if a['result'] == 'right' else 0, a.get('note', ''), a['result'],
                   a.get('track') or track_of(cat), a.get('concept', ''), a.get('source', 'ad hoc'), None))
        out.append(f"ad hoc {a['result']}: {a['question'][:70]}")
    c.commit()
    print(f'logged {len(out)} results for {name or "ad hoc"} on {date}'); print('\n'.join(out))


def schedule(c, today=None):
    """One row per question that was ever missed or shaky, with its next due date (None = cleared)."""
    today = today or dt.date.today()
    ev = defaultdict(list)
    for r in c.execute('SELECT id, date, result, concept, note, track, set_name, qnum FROM scores ORDER BY date, rowid'):
        ev[r[0]].append(r)
    out = []
    for i, rs in ev.items():
        last_bad = max((k for k, r in enumerate(rs) if r[2] in GAP), default=None)
        if last_bad is None:
            continue
        bad = rs[last_bad]; after = [r for r in rs[last_bad + 1:] if r[2] == 'right']
        rights = len(after)
        if rights == 0:
            due = dt.date.fromisoformat(bad[1]) + dt.timedelta(days=GAP[bad[2]])
        elif rights <= len(STEPS):
            due = dt.date.fromisoformat(after[-1][1]) + dt.timedelta(days=STEPS[rights - 1])
        else:
            due = None
        concept = next((r[3] for r in reversed(rs) if r[3]), '')
        notes = '; '.join(dict.fromkeys(r[4] for r in rs if r[4]))
        info = lookup(c, i) or {'question': '?', 'category': '', 'track': bad[5]}
        out.append({'id': i, 'question': info['question'], 'answer': info.get('answer', ''), 'category': info['category'],
                    'track': bad[5] or info['track'], 'concept': concept, 'notes': notes, 'misses': sum(r[2] == 'wrong' for r in rs),
                    'shaky': sum(r[2] == 'shaky' for r in rs), 'last_result': rs[-1][2], 'last_seen': rs[-1][1],
                    'first_set': f'{rs[0][6]} Q{rs[0][7]}' if rs[0][7] else rs[0][6],
                    'streak': rights, 'due': due.isoformat() if due else None,
                    'overdue_days': (today - due).days if due else None})
    return out


def opt(flag, default=None):
    return sys.argv[sys.argv.index(flag) + 1] if flag in sys.argv else default


def cmd_due():
    c = con(); tr = opt('--track'); allopen = '--all' in sys.argv
    rows = [r for r in schedule(c) if r['due'] and (allopen or r['overdue_days'] >= 0) and (not tr or r['track'] == tr)]
    rows.sort(key=lambda r: r['due'])
    for r in rows:
        print(f"{r['due']}  [{r['track']}] {r['concept'] or r['category']}  ({r['first_set']}, missed {r['misses']}x, shaky {r['shaky']}x, streak {r['streak']})\n"
              f"    {r['question'][:110]}")
    print(f'{len(rows)} {"open" if allopen else "due"}')


def weak(c, tr=None):
    g = defaultdict(lambda: {'misses': 0, 'shaky': 0, 'open': 0, 'due': 0, 'questions': 0, 'track': '', 'last': ''})
    for r in schedule(c):
        if tr and r['track'] != tr:
            continue
        k = r['concept'] or r['category']; x = g[k]
        x['track'] = r['track']; x['questions'] += 1; x['misses'] += r['misses']; x['shaky'] += r['shaky']
        x['open'] += r['due'] is not None; x['due'] += bool(r['due'] and r['overdue_days'] >= 0); x['last'] = max(x['last'], r['last_seen'])
    return sorted(([k, v] for k, v in g.items() if v['open']), key=lambda kv: (-(kv[1]['misses'] * 2 + kv[1]['shaky']), kv[0]))


def cmd_weak():
    c = con()
    for k, v in weak(c, opt('--track')):
        print(f"[{v['track']}] {k}: {v['questions']} questions, {v['misses']} misses, {v['shaky']} shaky, {v['due']} due now, last seen {v['last']}")


def cmd_review():
    c = con(); tr = opt('--track', 'technical'); mx = int(opt('--max', 10))
    due = sorted([r for r in schedule(c) if r['track'] == tr and r['due'] and r['overdue_days'] >= 0],
                 key=lambda r: (-r['overdue_days'], -r['misses']))
    repeats = due[: max(mx - 3, mx // 2)] if len(due) > mx - 3 else due   # leave room for new-angle questions
    print(json.dumps({'track': tr, 'max': mx, 'repeats': repeats,
                      'new_angle_slots': mx - len(repeats),
                      'weak_concepts': [{'concept': k, **v} for k, v in weak(c, tr)[:6]],
                      'due_total': len(due)}, indent=1, ensure_ascii=False))


def cmd_history(name):
    c = con()
    for r in c.execute('SELECT date, qnum, result, concept, note FROM scores WHERE set_name=? ORDER BY date, qnum', (name,)):
        print(*r, sep=' | ')


def cmd_migrate():
    c = con(); n = 0
    for rowid, i, score, note in c.execute('SELECT rowid, id, score, note FROM scores WHERE result IS NULL').fetchall():
        m = re.match(r'(.+?) Q(\d+)(?::\s*(.*))?$', note or '')
        info = lookup(c, i) or {'track': 'technical'}
        c.execute('UPDATE scores SET result=?, track=?, set_name=?, qnum=?, concept=COALESCE(concept, ?), note=? WHERE rowid=?',
                  ('right' if score else 'wrong', info['track'], m.group(1) if m else '', int(m.group(2)) if m else None,
                   '', (m.group(3) or '') if m else note, rowid))
        n += 1
    c.commit(); print('migrated', n, 'rows')


if __name__ == '__main__':
    a = sys.argv[1:] or ['due']
    {'log': lambda: cmd_log(a[1]), 'due': cmd_due, 'weak': cmd_weak, 'review': cmd_review,
     'history': lambda: cmd_history(a[1]), 'migrate': cmd_migrate}[a[0]]()
