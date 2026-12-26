"""Build Dana's next Problem Set on demand: spaced repetition + new questions, picked by what interviews ask most
(Dana, 2026-12-22). Replaces the prebuilt IB Vine sets that rode in the Daily Pack.

usage:
  next_set.py plan  [--firm Citi] [--group "Industrials Group"] [--seed N]   -> writes the set JSON, prints the plan
  next_set.py build "<set json>"                                            -> checks concise answers, builds the PDF, rebuilds the Question Bank
  next_set.py freq                                                          -> question-type frequency table (what gets asked most)
  next_set.py followup "<Dana's question>" [--set "Problem Set 18"]          -> show the bank cards that best answer it
  next_set.py followup "<Dana's question>" --qid ID [--qid ID] [--set S]    -> queue those cards: they go first among new questions
  next_set.py followup list                                                  -> show the queue (cards drop off once she logs them)

Every set = 10 questions: 6 technical, 2 markets, 2 behavioral (section order). Per track:
  1. Repeats: questions Dana missed/was shaky on that are due again (practice_log schedule), most overdue first.
     Capped (technical 4, markets 1, behavioral 1) so at least 4 questions are always new.
  2. Back-to-basics: for a technical question she missed since the last set, one Basic card on the same topic
     (max 2 per set). After that the topic goes back to Advanced.
  3. New questions, best priority first. "New" = never logged (a question she never reported on counts as new).
     Priority = how often that type of question gets asked (IB Vine reports x banks, near-duplicates across banks),
     a must-know staples list, topic tier (core six first, group-specific last unless an interview is coming),
     Advanced over Basic (Basic only for a topic she has never practiced), least-practiced topics first,
     and interview boosts (firm that reported the question, groups) from practice_config.json.
Behavioral must-knows (tell me about yourself, why banking, failure, strengths/weaknesses, ...) come first and
keep coming back 21+ days after a right answer.

Follow-ups (Dana, 2026-12-23): when Dana asks her own question while reporting results ("is there ever a time X reduces
EV but not equity value?"), find the bank questions that answer it and queue them in follow_ups.json. Queued cards
jump ahead of every other new question (at most 2 per set) until she logs a result on them.

Pools: IB Vine Bank (ibvine_bank.json) + Guide Bank (guide_bank.json: M&I guides + 400 Question Guide), when present.
Output: <career_root>/Technicals/Problem Sets/.data/Problem Set N.json -> "Problem Set N (date).pdf" in Problem Sets/.
Every question needs a hand-written "concise" before build (the plan leaves it empty)."""
import datetime as dt, json, math, random, re, subprocess, sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from build_question_bank import CF, OUT  # noqa: E402
from practice_log import con, schedule, qid, norm, lookup  # noqa: E402

PS_DIR = CF / 'Technicals' / 'Problem Sets'
DATA = PS_DIR / '.data'
IBV = OUT / 'IB Vine Bank' / 'ibvine_bank.json'
GUIDES = OUT / 'Guide Bank' / 'guide_bank.json'
CONFIG = OUT / 'practice_config.json'
FOLLOWUPS = OUT / 'follow_ups.json'   # Dana's own questions -> bank cards that answer them
FOLLOWUP_CAP = 4
UFS = OUT / 'UFS Bank' / 'ufs_bank.json'   # UNC Finance Terminal: questions UNC students were asked (no answers)
MIX = {'technical': 14, 'markets': 2, 'behavioral': 2}   # Dana (2026-12-26): 20 per set, many more technicals
MATH_Q = 2   # + 2 math questions (from math_facts.json) as real questions; replaced the Math Facts page she kept skipping
EXPLORE = {'technical': 4, 'markets': 1, 'behavioral': 0}   # slots kept for brand-new territory, unrelated to anything Dana asked or missed (Dana, 2026-12-23)
MATH_FACTS = OUT / 'math_facts.json'   # the "Math Facts" drill at the end of each set (formulas, rules of thumb, mental math); never question slots
REPEAT_CAP = {'technical': 5, 'markets': 1, 'behavioral': 1}   # technical: 2 repeats + <=1 back-to-basics + 1 follow-up + 2 new-territory
MUST_ORDER = ['Failure / mistake', 'Tell me about yourself / resume walk', 'Why banking', 'Strengths / weaknesses', 'Why this firm',
              'Leadership', 'Teamwork / conflict', 'What bankers do']
FIRST_NEW_SET = 18  # Problem Sets 1-17 were the prebuilt IB Vine ones

# ---- question types (for frequency) ----------------------------------------------------------------------------
TECH_TYPES = [
    ('3-statement walks', r'walk (me )?through (the )?(impact|effect|3|three)|three statements|3 statements|3-statement|financial statements|flow through'),
    ('Deferred taxes / NOLs', r'deferred tax|\bdtl\b|\bdta\b|\bnols?\b'),
    ('Working capital', r'working capital|\bnwc\b|receivable|inventory|payable'),
    ('Accretion / dilution', r'accret|dilutive|all-stock|all stock|p/e of'),
    ('Merger model / purchase accounting', r'merger model|purchase price allocation|goodwill|synerg|asset (purchase|deal)|stock (purchase|deal)|338'),
    ('Diluted shares', r'diluted share|treasury stock method|options|convertible|\brsus?\b'),
    ('EV vs equity value', r'enterprise value|equity value|\bev\b'),
    ('DCF / free cash flow', r'\bdcf\b|free cash flow|\bfcf\b|unlevered|levered|mid-year|stub'),
    ('WACC / beta / cost of capital', r'wacc|cost of (equity|capital|debt)|beta|capm|risk[- ]free'),
    ('Terminal value', r'terminal value|perpetuity|gordon|exit multiple'),
    ('Valuation methods & multiples', r'comparable|comps|precedent|multiple|ev/ebitda|p/e|valuation|football field|sum[- ]of[- ]the[- ]parts'),
    ('LBO / returns', r'\blbo\b|leveraged buyout|\birr\b|moic|sponsor|private equity'),
    ('Debt & credit', r'\bpik\b|covenant|yield|coupon|bond|term loan|high[- ]yield|senior|subordinat|mezz|credit|leverage'),
    ('Restructuring / distressed', r'restructur|bankrupt|distress|chapter 11|waterfall|recovery'),
    ('Brain teasers', r'angle|clock|coin|dice|probabilit|how many|square root|mental'),
]
BEH_TYPES = [  # (type, regex, must-know)
    ('Tell me about yourself / resume walk', r'about yourself|walk me through your (resume|background|story)|your background', True),
    ('Why banking', r'why (investment )?banking|why ib\b|why finance|interest(ed)? in (investment )?banking|why .{0,25}(this|the) (role|career|industry)', True),
    ('Why this firm', r'why (our|this) (firm|bank)|why (us|goldman|morgan|evercore|moelis|citi|lazard)|other (firms|banks)|top .{0,10}choice', True),
    ('Failure / mistake', r'fail|mistake|setback|regret|went wrong', True),
    ('Strengths / weaknesses', r'strength|weakness', True),
    ('Leadership', r'lead(er|ership)|took charge|stepped up|initiative', True),
    ('Teamwork / conflict', r'team|conflict|disagree|difficult (person|teammate|coworker)|persuad|convinc', True),
    ('What bankers do', r'bankers? (actually )?do|day[- ]to[- ]day|qualities of a good|analyst do', True),
    ('Pressure / deadlines', r'deadline|pressure|stress|long hours|work ethic|prioriti|overwhelm', False),
    ('Achievement', r'proud|achievement|accomplish|exceed', False),
    ('Career goals', r'(5|five|10|ten) years|long[- ]term goal|career goal|see yourself', False),
    ('Personal', r'outside of work|for fun|hobb|book|favorite|not on your resume|interesting fact', False),
    ('Deal / market interest', r'deal|stock pitch|pitch me|invest', False),
]
MKT_STAPLES = r'market right now|markets? (today|recently)|interest rates?|the fed|s&p|invest (it|\$)|\$1 million|inflation|recession|sector .{0,15}bullish|recent deal'
TECH_STAPLES = (r'walk me through (a|the) dcf|walk me through (the )?(3|three) (financial )?statements|how do the (3|three) statements|'
                r'enterprise value (vs|and|versus) equity value|difference between (enterprise|equity) value|walk me through an? lbo|'
                r'walk me through a merger model|accretive or dilutive|what is wacc|how do you calculate wacc|'
                r'(3|three) (main |major )?valuation (methods|methodologies)|how do you value a company|depreciation (goes|increases) (up )?by \$?10|'
                r'how do you calculate (unlevered )?free cash flow')
CORE = {'Accounting', 'Enterprise & Equity Value', 'Valuation', 'DCF', 'Merger Model (M&A)', 'Leveraged Buyouts (LBOs)'}
TIER2 = {'Restructuring / Distressed M&A', 'Finance Brain Teasers', 'General Brain Teasers', 'Debt Capital Markets (DCM)',
         'Equity Capital Markets (ECM)', 'Leveraged Finance', 'Market Knowledge', 'Behavioral', 'Background & Fit',
         'Team & Leadership', 'Work Ethic & Commitment', 'Conflict & Difficult Situations', 'Strengths, Weaknesses & Feedback',
         'Career Vision & Future', 'General Banking Knowledge'}


def is_staple(k):
    """A canonical must-know: short, plain wording (long case questions that merely mention 'accretive or dilutive' don't count)."""
    return len(k['question']) <= 110 and bool(re.search(TECH_STAPLES, k['question'], re.I))


def tech_type(q):
    return next((n for n, p in TECH_TYPES if re.search(p, q, re.I)), 'Other technical')


def beh_type(q):
    return next(((n, m) for n, p, m in BEH_TYPES if re.search(p, q, re.I)), ('Other behavioral', False))


def qtype(c):
    return beh_type(c['question'])[0] if c['track'] == 'behavioral' else ('Market knowledge' if c['track'] == 'markets' else tech_type(c['question']))


STOP = set('a the of and to in is what how would you your for an if on with be do does that this it are i me why or about at as by '
           'from can which tell walk through company companies time give example its when we us there have has will'.split())


def toks(q):
    return [w for w in re.findall(r'[a-z0-9&/]+', q.lower()[:400]) if w not in STOP and len(w) > 1]


def tfidf(cards):
    T = [Counter(toks(c['question'])) for c in cards]
    df = Counter(w for t in T for w in t); N = len(cards) or 1
    V = []
    for t in T:
        v = {w: (1 + math.log(n)) * math.log(N / df[w]) for w, n in t.items()}
        s = math.sqrt(sum(x * x for x in v.values())) or 1
        V.append({w: x / s for w, x in v.items()})
    return V


def sim(a, b):
    return sum(x * b.get(w, 0) for w, x in a.items())


def asked_by(cards, V, th=0.6, firms=None):
    """For each card: distinct banks that reported it or a near-identical question.
    firms: optional list, filled with each card's sorted real firm names (for the "Asked at" logo row)."""
    inv = defaultdict(list)
    for i, v in enumerate(V):
        for w in v: inv[w].append(i)
    out = []
    for i, v in enumerate(V):
        sc = defaultdict(float)
        for w, x in v.items():
            if len(inv[w]) > 200: continue
            for j in inv[w]: sc[j] += x * V[j].get(w, 0)
        near = [j for j, s in sc.items() if s >= th and cards[j]['track'] == cards[i]['track']] + [i]
        banks = set()
        for j in near:
            cj = cards[j]
            if cj['source'] == 'IB Vine': banks.add(cj['bank'])
            elif cj.get('banks'): banks |= {'unc:' + b for b in cj['banks']}   # each UNC report counts like a bank
            else: banks.add('guide:' + cj['source'])                          # each prep guide counts like a bank
        out.append(len(banks - {'', 'Unspecified', None}))
        if firms is not None:
            from fetch_logos import canon   # one spelling per firm (Greenhill / Greenhill & Co.)
            firms.append(sorted({canon(b.split(':', 1)[1] if b.startswith('unc:') else b) for b in banks
                                 if b and not b.startswith('guide:') and b != 'Unspecified'}))
    return out


# ---- pools ------------------------------------------------------------------------------------------------------
def load_cards():
    cards = []
    for c in json.load(open(IBV)):
        cards.append({**c, 'source': 'IB Vine', 'qid': qid(c['question'])})
    if GUIDES.exists():
        for c in json.load(open(GUIDES)):
            if c.get('dup_of_ibvine') or c.get('dup_of_guide'): continue
            cards.append({**c, 'bank': '', 'collection': c['source'], 'qid': qid(c['question'])})
    if UFS.exists():
        for c in json.load(open(UFS)):
            cards.append({**c, 'collection': 'UNC Finance Terminal', 'qid': qid(c['question']),
                          'banks': sorted({r['bank'] for r in c.get('reports', [])} | {c['bank']})})
    return cards


def freq_table(cards):
    rep = defaultdict(lambda: [0, set()])
    for c in cards:
        t = qtype(c); r = rep[(c['track'], t)]
        if c.get('banks'): r[0] += len(c.get('reports', [1])); r[1] |= set(c['banks'])
        elif c.get('bank') not in ('', 'Unspecified', None): r[0] += 1; r[1].add(c['bank'])
        if c['source'] not in ('IB Vine', 'UNC Finance Terminal'): r[0] += 0.5   # a prep guide covering it counts as half a report
    mx = defaultdict(float)
    for (tr, t), (n, b) in rep.items():
        if not t.startswith('Other'): mx[tr] = max(mx[tr], n * (1 + len(b)))
    # an unclassified question isn't "most asked" just because the catch-all bucket is big
    return {k: (0.15 if k[1].startswith('Other') else (n * (1 + len(b))) / (mx[k[0]] or 1)) for k, (n, b) in rep.items()}, rep


COVERS = ['sunset', 'ocean', 'blush', 'woven']   # Dana's Missoni chevrons (Problem Sets/.data/covers), Set 19 = sunset


def cover_for(n):
    """Notebook look (Dana, 2026-12-23): each set's cover is the next Missoni print; tabs and colors follow it (themes.json missoni-*)."""
    return COVERS[(n - 19) % len(COVERS)]


def backfill(path):
    """Add 'collection', 'banks' and the Missoni cover to a set JSON made before the logo rows existed."""
    S = json.load(open(path)); cards = load_cards(); V = tfidf(cards); fl = []; asked_by(cards, V, firms=fl)
    byq = {c['qid']: (c, f) for c, f in zip(cards, fl)}
    for q in S['questions']:
        c, f = byq.get(q.get('qid'), (None, []))
        q['collection'] = q.get('source', '').split(',')[0].strip() or ((c.get('collection') or c['source']) if c else '')
        q['banks'] = f[:6]
    n = int(re.search(r'(\d+)', S['name']).group(1))
    if n >= 19: S['cover'] = cover_for(n); S['theme'] = f"missoni-{S['cover']}"
    json.dump(S, open(path, 'w'), ensure_ascii=False, indent=1)
    print(f"{path.name}: cover {S.get('cover')}; " + '; '.join(f"Q{i} {q['collection']} {q['banks']}" for i, q in enumerate(S['questions'], 1)))


def name_of(n): return f'Problem Set {n}'


def pick_facts(c, N, rnd, k=8, consume=True):
    """8 drills for the Math Facts page: up to 4 tied to concepts she has missed or been shaky on lately, the rest at random,
    skipping any used in the last 2 sets."""
    if not MATH_FACTS.exists(): return []
    F = json.load(open(MATH_FACTS)); recent = set()
    for f in new_set_files()[-2:]:
        J = json.load(open(f)); recent |= {x['p'] for x in J.get('math_facts', [])} | {q['q'] for q in J['questions'] if q.get('kind') == 'math'}
    weak_c = ' '.join(r[0] or '' for r in c.execute("SELECT concept FROM scores WHERE result IN ('wrong','shaky') ORDER BY date DESC LIMIT 40")).lower()
    cfg = json.load(open(CONFIG)) if CONFIG.exists() else {}
    redo = cfg.get('math_redo')   # she skipped that set's Math Facts: give her the same ones again
    if redo and (DATA / f'{redo}.json').exists() and (DATA / f'{redo}.json') != DATA / f'{name_of(N)}.json':
        prev = json.load(open(DATA / f'{redo}.json')).get('math_facts', [])
        if prev:
            if consume: cfg.pop('math_redo'); json.dump(cfg, open(CONFIG, 'w'), indent=1, ensure_ascii=False)
            return prev
    pool = [x for x in F if x['p'] not in recent] or F
    if k <= 4:   # as real questions: only worked problems with numbers, not "WACC = ?" one-liners
        pool = [x for x in pool if re.search(r'\d', x['p']) and len(x['p']) > 25] or pool
    tied = [x for x in pool if any(t.lower() in weak_c for t in x.get('tags', []))]
    rnd.shuffle(tied); out = tied[:max(1, k // 2)]
    rest = [x for x in pool if x not in out]; rnd.shuffle(rest)
    return [{'p': x['p'], 'a': x['a']} for x in (out + rest)[:k]]


def new_set_files():
    return sorted(DATA.glob('Problem Set *.json'), key=lambda f: int(re.search(r'(\d+)', f.stem).group(1))) if DATA.exists() else []


def plan(args):
    rnd = random.Random(int(opt(args, '--seed', dt.date.today().strftime('%Y%m%d'))))
    cfg = json.load(open(CONFIG)) if CONFIG.exists() else {}
    firms = set(cfg.get('firms', [])) | set(optall(args, '--firm')); groups = set(cfg.get('groups', [])) | set(optall(args, '--group'))
    c = con(); today = dt.date.today()
    cards = load_cards(); V = tfidf(cards); fl = []; ab = asked_by(cards, V, firms=fl)
    for card, n, fs in zip(cards, ab, fl): card['asked_by'] = n; card['firms'] = fs
    freq, _ = freq_table(cards)
    byq = {card['qid']: card for card in cards}
    logged = defaultdict(list)                      # qid -> [(date, result)]
    for i, d, r in c.execute('SELECT id, date, result FROM scores ORDER BY date'): logged[i].append((d, r))
    qtext = dict(c.execute('SELECT id, question FROM questions'))
    qtext.update(dict(c.execute('SELECT id, question FROM adhoc')))
    logged_norm = {norm(qtext[i]) for i in logged if i in qtext}
    # topic practice counts (how much of each topic she has logged)
    topic_seen = Counter(byq[i]['topic'] for i in logged if i in byq)
    # cards in recent sets she hasn't reported on yet: don't repeat them right away
    recent, prev_sets = set(), new_set_files()
    for f in prev_sets[-3:]:
        S = json.load(open(f))
        recent |= {q['qid'] for q in S['questions']}
    remediated = {q.get('basic_for') for f in prev_sets for q in json.load(open(f))['questions'] if q.get('basic_for')}
    last_built = max((json.load(open(f)).get('built', '') for f in prev_sets), default='') or (today - dt.timedelta(days=3)).isoformat()

    nums = [int(re.search(r'(\d+)', f.stem).group(1)) for f in prev_sets]
    N = max(nums + [FIRST_NEW_SET - 1]) + 1
    # Dana's standing exclusions (e.g. not recruiting for tech: no "why tech banking") and "ask me this in Problem Set N" pins
    xpat = [re.compile(x, re.I) for x in cfg.get('exclude_patterns', [])]
    xids = set(cfg.get('exclude_qids', []))
    pins = cfg.get('scheduled', [])
    held = {e['qid'] for e in pins if e['set'] > N}
    held_types = {beh_type(byq[i]['question'])[0] for i in held if i in byq and byq[i]['track'] == 'behavioral'}
    def excluded(i, txt=''):
        return i in xids or i in held or any(x.search(txt or '') for x in xpat)

    fu, fu_age = {}, {}   # qid -> Dana's question it answers; queue position (newest = highest, goes first)
    for j, e in enumerate(json.load(open(FOLLOWUPS)) if FOLLOWUPS.exists() else []):
        for i in e['qids']: fu.setdefault(i, e['question']); fu_age[i] = j

    picked, used = [], set()

    def take(card, kind, hint, track, extra=None):
        used.add(card['qid']); picked.append({'card': card, 'kind': kind, 'hint': hint, 'track': track, **(extra or {})})

    # 0. questions Dana asked to see in this set
    for e in pins:
        if e['set'] == N:
            card = byq.get(e['qid'])
            if not card:
                info = lookup(c, e['qid']) or {}
                if not info: print(f"  pinned {e['qid']} not found"); continue
                card = {'question': info['question'], 'answer': info.get('answer', ''), 'topic': info.get('category', ''), 'difficulty': '',
                        'source': 'Question Bank', 'qid': e['qid'], 'bank': '', 'track': info.get('track', 'behavioral')}
            take(card, 'repeat', f"Repeat: you asked for this in {name_of(N)}" + (f" · {e['note']}" if e.get('note') else ''), card['track'])

    # 1. repeats
    sched = [r for r in schedule(c) if r['due'] and r['overdue_days'] >= 0 and not excluded(r['id'], r['question'])]
    # behavioral must-knows answered right 21+ days ago come back too
    for i, ev in logged.items():
        card = byq.get(i)
        if card and not excluded(i, card['question']) and card['track'] == 'behavioral' and beh_type(card['question'])[1] and ev[-1][1] == 'right' \
                and (today - dt.date.fromisoformat(ev[-1][0])).days >= 21 and not any(r['id'] == i for r in sched):
            sched.append({'id': i, 'question': card['question'], 'answer': card['answer'], 'track': 'behavioral', 'overdue_days': 0,
                          'misses': 0, 'first_set': 'refresh', 'concept': 'Must-know behavioral', 'last_result': 'right', 'last_seen': ev[-1][0]})
    def rprio(r):
        k = byq.get(r['id']) or {'question': r['question'], 'track': r['track']}
        return r['misses'] + r.get('shaky', 0) * 0.5 + 3 * freq.get((r['track'], qtype(k)), 0) + 0.05 * r['overdue_days']
    sched.sort(key=rprio, reverse=True)
    for tr in MIX:
        room = max(0, min(REPEAT_CAP[tr], MIX[tr] - EXPLORE[tr] - sum(p['track'] == tr for p in picked)))
        for r in [r for r in sched if r['track'] == tr and r['id'] not in used][:room]:
            card = byq.get(r['id']) or {'question': r['question'], 'answer': r['answer'], 'topic': r.get('category', ''), 'difficulty': '',
                                        'source': 'Question Bank', 'qid': r['id'], 'bank': '', 'track': tr}
            how = 'refresh of a must-know' if r['first_set'] == 'refresh' else f"{r['last_result']} on {r['last_seen']} ({r['first_set']})"
            take(card, 'repeat', f"Repeat: {how} · {r['concept'] or ''}".rstrip(' ·'), tr)

    _cix = {k['qid']: j for j, k in enumerate(cards)}
    _seen = [V[_cix[i]] for i in logged if i in _cix]
    recent_beh = {beh_type(byq[i]['question'])[0] for i, ev in logged.items() if i in byq and byq[i]['track'] == 'behavioral'
                  and (today - dt.date.fromisoformat(ev[-1][0])).days < 21}
    _dup = {}
    def near_dup(card):   # a reworded copy of something she has already done
        q = card['qid']
        if q not in _dup: _dup[q] = q in _cix and any(sim(V[_cix[q]], w) >= 0.6 for w in _seen)
        return _dup[q]

    def fresh(card):
        return card['qid'] not in used and card['qid'] not in logged and card['qid'] not in recent and norm(card['question']) not in logged_norm \
            and not excluded(card['qid'], card['question'] + ' ' + card.get('topic', '') + ' ' + card.get('group', '')) \
            and qtype(card) != 'Brain teasers' and 'Brain Teasers' not in card.get('topic', '') \
            and not (card['track'] == 'behavioral' and beh_type(card['question'])[0] in recent_beh) and (card['qid'] in fu or not near_dup(card)) \
            and not (card['track'] == 'behavioral' and beh_type(card['question'])[0] in held_types)   # a held question's look-alikes wait too

    # 2. back to basics after a technical miss since the last set
    misses = [(i, cpt) for i, d, r, cpt in c.execute("SELECT id, date, result, concept FROM scores WHERE result='wrong' AND track='technical' AND date>=? ORDER BY date DESC, rowid",
                                                     (last_built[:10],)) if i not in remediated]
    def mprio(m):   # cover the most-asked, core-topic miss first
        src = byq.get(m[0]); txt = qtext.get(m[0], '')
        return 3 * freq.get(('technical', tech_type(txt)), 0) + (2 if src and src['topic'] in CORE else 0)
    misses.sort(key=mprio, reverse=True)
    nb = 0
    for i, cpt in misses:
        if nb >= 2 or sum(p['track'] == 'technical' for p in picked) >= MIX['technical'] - EXPLORE['technical']: break
        src = byq.get(i); txt = qtext.get(i, '')
        topic = src['topic'] if src else None
        vi = tfidf([{'question': txt}] + [k for k in cards if k['track'] == 'technical'])
        pool = [k for k in cards if k['track'] == 'technical']
        mt = tech_type(txt)
        best = sorted(((sim(vi[0], vi[j + 1]), k) for j, k in enumerate(pool)
                       if fresh(k) and k.get('difficulty') == 'Basic' and (k['topic'] == topic if topic else qtype(k) == mt)), key=lambda x: -x[0])
        if best and best[0][0] > 0.3:
            take(best[0][1], 'basic', f"Back to basics: you missed \"{txt[:60]}…\" ({cpt})", 'technical', {'basic_for': i}); nb += 1

    # 3. new questions by priority
    def score(k):
        tr = k['track']; s = 0.0
        if tr == 'technical':
            s += 3 * freq.get((tr, qtype(k)), 0)
            staple = is_staple(k)
            s += 8 if staple else 0   # foundational must-knows outrank everything (with the difficulty bonus they'd miss)
            s += 2 if k['topic'] in CORE else (0.3 if k['topic'] in TIER2 else -2.5)
            seen_t = topic_seen[k['topic']]
            s += (0.8 if k.get('difficulty') == 'Advanced' else 0) if seen_t else (0.8 if k.get('difficulty') == 'Basic' else 0)
            s += 1.0 / (1 + seen_t)                                  # least-practiced topics first
        elif tr == 'behavioral':
            t, must = beh_type(k['question'])
            done_type = any(beh_type(byq[i]['question'])[0] == t for i in logged if i in byq and byq[i]['track'] == 'behavioral')
            rank = MUST_ORDER.index(t) if t in MUST_ORDER else None
            s += (9 - 2 * rank if rank is not None and not done_type else 2 if must else 2 * freq.get((tr, t), 0))
            s -= 3 if re.search(r'associate|lateral|mba|previous (firm|bank)|managing (analysts|a team)|over investment banking|instead of (investment )?banking', k['question'], re.I) else 0
            s -= 4 if re.search(r'favou?rite (book|movie|show|food|class)|least favou?rite|fun .*not on (your|the) resume|most recent book', k['question'], re.I) else 0   # low-value filler (Dana kept getting 'something fun not on your resume')
            wf = re.match(r'why (?!not|do|did|are|is|you|this|us|our|finance|banking|ib|investment)([A-Z][\w&.\- ]+)\??$', k['question'].strip(), re.I)
            s -= 4 if wf and not any(f.lower() in wf.group(1).lower() for f in firms) else 0   # "Why Evercore?" when she's interviewing elsewhere
        else:
            s += 2.5 if re.search(MKT_STAPLES, k['question'], re.I) else 0
            s += 2 if re.search(r'market right now|current (state of the )?market', k['question'], re.I) else 0
            s += 0.5 if k.get('difficulty') == 'Basic' else 0
        s += 1.2 * math.log1p(k.get('asked_by', 0))
        s += 0.4 if k['source'] not in ('IB Vine', 'UNC Finance Terminal') else 0
        s += 1.0 if k['source'] == 'UNC Finance Terminal' else 0   # asked of UNC students: same pipeline as Dana
        s += (1 if tr == 'behavioral' else 1.5) if ((set(k.get('banks') or [k.get('bank')]) & firms) or k['topic'] in groups or k.get('group', '') in groups) else 0   # don't let a boost jump the must-know order
        s += (30 + 0.5 * fu_age[k['qid']]) if k['qid'] in fu else 0   # answers a question Dana asked: goes first, newest first
        return s + rnd.random() * 0.6

    if '--debug' in args:
        for k in cards:
            if k['track'] == 'technical' and re.search(TECH_STAPLES, k['question'], re.I) and k['source'] != 'IB Vine':
                print(f'  staple fresh={fresh(k)} logged={k["qid"] in logged} norm={norm(k["question"]) in logged_norm} {score(k):5.2f} {k["question"][:50]!r}')
    nfu = 0
    cix = {k['qid']: j for j, k in enumerate(cards)}
    seen_vecs = [V[cix[i]] for i in logged if i in cix]
    fu_vecs = [V[cix[i]] for i in fu if i in cix]
    def uncovered(k):   # a topic and question type she has never logged, and nothing close to a question she's done
        if k['qid'] in fu or (k['track'] != 'technical' and topic_seen[k['topic']]): return False   # technical topics are too coarse (all 6 core ones are done): use similarity
        v = V[cix[k['qid']]]
        return all(sim(v, w) < 0.25 for w in seen_vecs + fu_vecs)
    for tr, n in MIX.items():
        have = sum(p['track'] == tr for p in picked)
        types_now = Counter(qtype(p['card']) for p in picked if p['track'] == tr); staples_now = 0
        ranked = sorted(((score(k), k) for k in cards if k['track'] == tr and fresh(k)), key=lambda x: -x[0])
        pool = [k for _, k in ranked[:400] if uncovered(k) and not (tr == 'technical' and is_staple(k))][:25]
        if '--debug' in args: print(f'  explore pool [{tr}]: {len(pool)}', [p['question'][:40] for p in pool[:6]])
        fu_ready = sum(1 for _, k in ranked if k['qid'] in fu)
        for k in rnd.sample(pool, max(0, min(EXPLORE[tr], len(pool), n - have - min(FOLLOWUP_CAP, fu_ready)))):   # follow-ups keep their slots
            take(k, 'new', '', tr, {'explore': True}); have += 1; types_now[qtype(k)] += 1
        if '--debug' in args:
            for s_, k in ranked[:12] + [x for x in ranked if x[1]['source'] != 'IB Vine'][:4]: print(f'  [{tr}] {s_:5.2f} {qtype(k)[:24]:24s} {k.get("difficulty",""):8s} ab={k.get("asked_by")} {k["question"][:70]!r}')
        for _, k in ranked:
            if have >= n: break
            t = qtype(k)
            isfu = k['qid'] in fu
            if isfu and nfu >= FOLLOWUP_CAP: continue
            if types_now[t] >= (2 if tr == 'technical' else 1) and not isfu: continue   # spread types within a set
            if tr == 'technical' and is_staple(k):
                if staples_now: continue                                      # at most 1 staple per set, so the rest stay Advanced
                staples_now += 1
            take(k, 'new', '', tr, {'followup': fu[k['qid']]} if isfu else None); have += 1; types_now[t] += 1; nfu += isfu
        for _, k in ranked:   # not enough distinct types (markets cards are mostly one type): fill without the spread rule
            if have >= n: break
            if k['qid'] in used or (k['qid'] in fu and nfu >= FOLLOWUP_CAP) or (tr == 'technical' and is_staple(k) and staples_now): continue
            take(k, 'new', '', tr); have += 1

    order = {'technical': 0, 'markets': 1, 'behavioral': 2}
    picked.sort(key=lambda p: (order[p['track']], {'repeat': 0, 'basic': 1, 'new': 2}[p['kind']]))
    name = name_of(N)
    label = {'technical': 'Technical', 'markets': 'Markets', 'behavioral': 'Behavioral'}
    Q = []
    for p in picked:
        k = p['card']
        if p['kind'] == 'new':
            who = f"asked in {k['asked_by']} source{'s' if k['asked_by'] != 1 else ''} (banks + guides)" if k.get('asked_by') else k.get('source', 'IB Vine')
            p['hint'] = f"{'New territory' if p.get('explore') else 'New'} · {qtype(k)} · {k.get('difficulty') or '—'} · {who}"
            if p.get('followup'): p['hint'] = f"Follow-up to your question: \"{p['followup'][:70]}\" · {qtype(k)} · {k.get('difficulty') or '—'}"
        src = k['source'] + (f", {k['section']} p. {k['page']}" if k.get('page') else '')
        Q.append({'q': k['question'], 'tag': f"{label[p['track']]} · {k.get('topic') or qtype(k)}", 'level': k.get('difficulty', ''),
                  'hint': p['hint'], 'concise': '', 'needs_answer': not k['answer'].strip(), 'answer': k['answer'] + f"\n\nSource: {src}", 'track': p['track'],
                  'kind': p['kind'], 'qtype': qtype(k), 'qid': k['qid'], 'source': src, 'collection': 'IB Vine' if k['source'] == 'IB Vine' else (k.get('collection') or k['source']), 'banks': k.get('firms', [])[:6],
                  'ibvine_question': k['question'] if k['source'] == 'IB Vine' else None,
                  **({'basic_for': p['basic_for']} if p.get('basic_for') else {})})
    # Dana (2026-12-26): "if i keep getting stuff wrong ... put some more context in the question / do some explaining".
    # A repeat or back-to-basics card whose question has missed before, or whose concept has 2+ misses, gets a primer:
    # a short explainer printed under the question BEFORE she answers. Claude writes it at build time from her notes.
    for q in Q:
        if q['kind'] not in ('repeat', 'basic'): continue
        rows = c.execute("SELECT result, concept, note FROM scores WHERE id=? ORDER BY date", (q['qid'],)).fetchall()
        concept = next((r[1] for r in reversed(rows) if r[1]), None) or (c.execute("SELECT concept FROM scores WHERE id=? AND concept IS NOT NULL ORDER BY date DESC", (q['basic_for'],)).fetchone() or [None])[0] if q.get('basic_for') else next((r[1] for r in reversed(rows) if r[1]), None)
        cmiss = c.execute("SELECT COUNT(*) FROM scores WHERE concept=? AND result IN ('wrong','shaky')", (concept,)).fetchone()[0] if concept else 0
        if any(r[0] == 'wrong' for r in rows) or cmiss >= 2 or q['kind'] == 'basic':
            q['needs_primer'] = True; q['primer'] = ''
            q['past_notes'] = [r[2] for r in rows if r[2]] + ([f'concept "{concept}" missed {cmiss}x'] if concept else [])
    facts = pick_facts(c, N, rnd, k=MATH_Q, consume='--debug' not in args)
    nt = sum(q['track'] == 'technical' for q in Q)
    for j, x in enumerate(facts):   # math questions sit right after the technicals; Claude writes the worked answer at build time
        Q.insert(nt + j, {'q': x['p'], 'tag': 'Math · Quick math', 'level': '', 'hint': 'Math · work it out on paper, then say it out loud', 'concise': '',
                          'answer': x['a'], 'short_answer': x['a'], 'track': 'technical', 'kind': 'math', 'qtype': 'Math', 'qid': None, 'source': 'Math drill',
                          'collection': 'Math drill', 'banks': [], 'ibvine_question': None})
    facts = []
    S = {'name': name, 'math_facts': facts, 'course': 'Problem Set · Spaced Repetition', 'title': name, 'runhead': name, 'date': 'Made ' + today.strftime('%B %-d, %Y'),
         'theme': f'missoni-{cover_for(N)}', 'cover': cover_for(N), 'built': today.isoformat(), 'page_per_q': True,
         'note': f"{sum(q['kind'] == 'repeat' for q in Q)} repeats, {sum(q['kind'] == 'basic' for q in Q)} back-to-basics, "
                 f"{sum(q['kind'] == 'new' for q in Q)} new, {sum(q['kind'] == 'math' for q in Q)} math · {sum(q['track'] == 'technical' and q['kind'] != 'math' for q in Q)} technical, {sum(q['kind'] == 'math' for q in Q)} math, 2 markets, 2 behavioral.",
         'instructions': ['Answer every question by hand before turning to the answer key.', 'Mark each one right, wrong or shaky, then tell Claude.'],
         'questions': Q}
    if '--debug' in args:   # a debug run only shows the picks; it never saves a plan (that would bump the set number)
        for i, q in enumerate(Q, 1): print(f"Q{i} [{q['track']}/{q['kind']}]{' [needs primer]' if q.get('needs_primer') else ''} {q['q'][:100]!r}")
        return
    DATA.mkdir(parents=True, exist_ok=True)
    f = DATA / f'{name}.json'
    json.dump(S, open(f, 'w'), ensure_ascii=False, indent=1)
    print(f'{name}: {S["note"]}\n{f}')
    for i, q in enumerate(Q, 1):
        print(f"Q{i} [{q['track']}/{q['kind']}]{' [needs primer]' if q.get('needs_primer') else ''} {q['hint'][:90]}\n    {q['q'][:110]!r}")


def build(path):
    S = json.load(open(path))
    miss = [i + 1 for i, q in enumerate(S['questions']) if not q.get('concise', '').strip()]
    if miss: sys.exit(f'write the concise answer for Q{miss} first')
    noprim = [i + 1 for i, q in enumerate(S['questions']) if q.get('needs_primer') and not q.get('primer', '').strip()]
    if noprim: sys.exit(f'write the primer (context shown before she answers) for Q{noprim} first')
    noans = [i + 1 for i, q in enumerate(S['questions']) if not re.sub(r'Source:.*', '', q.get('answer', '')).strip()]
    if noans: sys.exit(f'Q{noans} have no answer (UNC Finance Terminal cards come without one): write a full answer first')
    PS_DIR.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, str(HERE / 'build_qset.py'), str(path), str(PS_DIR), '--theme', S.get('theme', 'ibvine')], check=True)
    subprocess.run([sys.executable, str(HERE / 'build_question_bank.py')], check=True, stdout=subprocess.DEVNULL)
    print('built + Question Bank rebuilt')


def show_freq():
    cards = load_cards(); V = tfidf(cards)
    for card, n in zip(cards, asked_by(cards, V)): card['asked_by'] = n
    f, rep = freq_table(cards)
    for (tr, t), w in sorted(f.items(), key=lambda x: (x[0][0], -x[1])):
        print(f'{tr:10s} {w:5.2f}  reports {rep[(tr, t)][0]:6.1f}  banks {len(rep[(tr, t)][1]):2d}  {t}')


def followup(a):
    q = a[1] if len(a) > 1 else 'list'
    queue = json.load(open(FOLLOWUPS)) if FOLLOWUPS.exists() else []
    logged = {i for (i,) in con().execute('SELECT DISTINCT id FROM scores')}
    if q == 'list':
        for e in queue:
            left = [i for i in e['qids'] if i not in logged]
            print(f"{e['date']} ({e.get('set') or '-'}) {e['question']!r}: {len(left)} of {len(e['qids'])} still queued {left}")
        return
    cards = load_cards(); byq = {k['qid']: k for k in cards}
    qids = optall(a, '--qid')
    if qids:
        bad = [i for i in qids if i not in byq]
        if bad: sys.exit(f'unknown qid {bad}')
        queue.append({'question': q, 'set': opt(a, '--set'), 'date': dt.date.today().isoformat(), 'qids': qids})
        json.dump(queue, open(FOLLOWUPS, 'w'), ensure_ascii=False, indent=1)
        for i in qids: print(f'queued {i}: {byq[i]["question"][:100]!r}')
        return
    V = tfidf([{'question': q}] + cards)
    ranked = sorted(((sim(V[0], V[j + 1]), k) for j, k in enumerate(cards) if k['qid'] not in logged and k['answer'].strip()), key=lambda x: -x[0])
    seen = set()
    for s_, k in ranked:
        if norm(k['question']) in seen: continue
        seen.add(norm(k['question']))
        print(f"{s_:.2f} {k['qid']} [{k['track']}/{k.get('difficulty','')}] {k['source'][:18]:18s} {k['question'][:110]!r}")
        if len(seen) >= 15: break
    print('\npick the cards that really answer it, then rerun with --qid ID [--qid ID] to queue them')


def opt(a, k, d=None):
    return a[a.index(k) + 1] if k in a else d


def optall(a, k):
    return [a[i + 1] for i, x in enumerate(a) if x == k]


if __name__ == '__main__':
    a = sys.argv[1:]
    if not a: sys.exit(__doc__)
    {'plan': lambda: plan(a), 'build': lambda: build(a[1]), 'freq': show_freq, 'backfill': lambda: backfill(Path(a[1])), 'followup': lambda: followup(a)}[a[0]]()
