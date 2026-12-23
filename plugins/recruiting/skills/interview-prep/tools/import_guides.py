"""Import every interview question + answer from Dana's interview-prep PDF guides into a local Guide Bank.

usage: python3 import_guides.py              parse all guides, write the bank, print counts
       python3 import_guides.py --sample 3   also print 3 random cards per source (spot-check vs the PDF)
       python3 import_guides.py --dry        parse and print counts only, write nothing

Sources (under <career_root>/Technicals/Guides/, owned copies; content stays local, never uploaded):
  Books/The 400 Question Guide.pdf                       numbered bold questions, "Basic"/"Advanced" sections
  Mergers & Inquiries/Core Technicals/M&I - N *.pdf       same numbered-bold format (BIWS Interview Guide)
  Mergers & Inquiries/Groups & Products/*.pdf             web articles: only explicit interview questions
  Mergers & Inquiries/Interview Skills/*.pdf              web articles: QUESTION:/ANSWER:, Q:/A:, or question lists
Image-only pages get OCR'd with macOS Vision (make-pdf's pdftool helper) so nothing scanned is missed.

Output: <career_root>/Technicals/Question Bank/
  Guide Bank/guide_bank.json   list of cards: id, source, section, page, track, topic, difficulty,
                               question, answer, fp, dup_of_ibvine
  Guide Bank/Guide Bank.xlsx   All sheet + one sheet per source
  question_bank.db             `guides` table replaced (no other table touched)
"""
import argparse, collections, json, os, random, re, sqlite3, sys
from pathlib import Path

import fitz  # PyMuPDF


def repo_root():
    p = Path(__file__).resolve()
    for d in p.parents:
        if (d / '.claude-plugin' / 'marketplace.json').exists():
            return d
    sys.exit('repo root not found')


ROOT = repo_root()
sys.path.insert(0, str(ROOT / 'plugins' / 'recruiting' / 'skills' / 'ib-vine' / 'tools'))
from common import fnv, norm  # noqa: E402

CF = Path(os.path.expanduser(json.load(open(ROOT / 'private' / 'profile.json'))['career_root']))
GUIDES = CF / 'Technicals' / 'Guides'
QB = CF / 'Technicals' / 'Question Bank'
OUT = QB / 'Guide Bank'
IBVINE = QB / 'IB Vine Bank' / 'ibvine_bank.json'
DB = QB / 'question_bank.db'
COLS = ['id', 'source', 'section', 'page', 'track', 'topic', 'difficulty', 'question', 'answer', 'fp', 'dup_of_ibvine']

# ---------------------------------------------------------------- topic / track helpers
TOPIC_KW = [  # first match wins; used where the guide's section doesn't name the topic
    ('Leveraged Buyouts (LBOs)', r'\blbo|leveraged buyout|\birr\b|sponsor|pe firm'),
    ('Merger Model (M&A)', r'accreti|dilut|merger|acqui|synerg|purchase price allocation'),
    ('DCF', r'\bdcf|discounted cash flow|wacc|terminal value|cost of (equity|debt)'),
    ('Enterprise & Equity Value', r'enterprise value|equity value|treasury stock|diluted share'),
    ('Accounting', r'financial statements|income statement|balance sheet|cash flow statement|depreciation|working capital|\bfcf\b|free cash flow'),
    ('Restructuring / Distressed M&A', r'restructur|bankrupt|distress|workout'),
    ('Debt Capital Markets (DCM)', r'yield to|covenant|bond|coupon|debt and equity|equity and debt|term loan|fccr|dscr|credit'),
    ('Valuation', r'valu|multiple|comps|precedent'),
]


def guess_topic(text, default='Valuation'):
    t = text.lower()
    for name, rx in TOPIC_KW:
        if re.search(rx, t):
            return name
    return default


BEHAVIORAL_Q = re.compile(r"^(walk me through (your|the deals? (listed )?on your)|tell (me|us) about (yourself|your|a (time|unique|team))|why (our|this|do you|are you|direct|private|investment|banking|is your)|what are your strengths|what('s| is) your greatest|describe (a time|your)|how are your previous|what role do you|you have no experience|you already have|you've changed|the person in the room|can you describe a team|what feedback)", re.I)


def judge_difficulty(q, a):
    """For guides with no Basic/Advanced label: calculations and long, multi-part answers read as Advanced."""
    calc = re.search(r'\$\s?\d|\d+\s?%|\d+x\b|\b\d{2,}\b', q)
    return 'Advanced' if calc or len(a) > 1100 or len(q) > 220 else 'Basic'


# ---------------------------------------------------------------- text cleanup
def join_lines(lines):
    """lines: list of (text, y0, y1, para_break_before). Returns paragraphs joined with blank lines."""
    paras, cur = [], ''
    for text, brk in lines:
        t = text.strip()
        if not t:
            continue
        if t in ('•', '', '-') or re.fullmatch(r'[•]\s*', t):
            if cur:
                paras.append(cur)
            cur = '• '
            continue
        if re.match(r'^(•|\d{1,2}[.)]\s)', t):
            brk = True
        if brk and cur and cur != '• ':
            paras.append(cur)
            cur = ''
        if not cur or cur == '• ':
            cur += t
        elif cur.endswith('-') and not cur.endswith(' -') and not cur.endswith('--'):
            cur += t
        else:
            cur += ' ' + t
    if cur.strip() and cur != '• ':
        paras.append(cur)
    return '\n\n'.join(re.sub(r'[ \t\u00a0]+', ' ', p).strip() for p in paras).strip()


NUMERIC_JUNK = re.compile(r'^[\s$%()\-–—,.\dx×/]*$')  # table cells from spreadsheet screenshots


# ---------------------------------------------------------------- OCR (image-only pages)
def ocr_pages(pdf, doc, pages):
    """OCR the given 0-based pages with macOS Vision via make-pdf's helper. Cached by file mtime."""
    if not pages:
        return {}
    cache_f = OUT / '.ocr_cache.json'
    cache = json.load(open(cache_f)) if cache_f.exists() else {}
    key = f'{pdf.name}|{int(pdf.stat().st_mtime)}'
    if key in cache:
        return {int(k): v for k, v in cache[key].items()}
    sys.path.insert(0, str(ROOT / 'plugins' / 'personal-admin' / 'skills' / 'make-pdf'))
    try:
        import make_pdf
    except Exception as e:  # pragma: no cover
        print(f'  OCR unavailable ({e}); skipping image-only pages of {pdf.name}')
        return {}
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        pngs = []
        for i in pages:
            p = Path(tmp) / f'p{i:03d}.png'
            doc[i].get_pixmap(dpi=150).save(str(p))
            pngs.append(p)
        res = make_pdf.ocr_images(pngs)
    got = {i: [l['text'] for l in r.get('lines', [])] for i, r in zip(pages, res)}
    if any(got.values()):
        OUT.mkdir(parents=True, exist_ok=True)
        cache[key] = got
        json.dump(cache, open(cache_f, 'w'))
    else:
        print(f'  OCR returned nothing for {pdf.name} pages {[p + 1 for p in pages]}')
    return got


# ---------------------------------------------------------------- format 1: numbered bold questions (books)
BOOK_JUNK = re.compile(r'breakingintowallstreet\.com|mergersandinquisitions\.com|^Investment Banking Interview Guide$|'
                       r'^Access the Rest of the Interview Guide$|^\d+\s*/\s*\d+$|^\d{1,3}$')
QSTART = re.compile(r'^(\d{1,3})\.\s+\S')
BOLD_FONTS = {'TTE190BF18t0'}  # the 400 Q guide's bold face has no bold flag


def is_bold(span):
    return bool(span['flags'] & 16) or 'Bold' in span['font'] or span['font'].startswith(tuple(BOLD_FONTS))


def book_lines(doc):
    """Yield dict(page, x, y0, y1, size, text, bold_start, bold_all, gap) for body lines, headers/footers removed."""
    out = []
    for pn, page in enumerate(doc):
        prev_y1 = None
        for b in page.get_text('dict')['blocks']:
            for l in b.get('lines', []):
                spans = [s for s in l['spans'] if s['text'].strip()]
                text = ''.join(s['text'] for s in l['spans']).strip()
                if not spans:
                    out.append(dict(page=pn + 1, blank=True))
                    continue
                if BOOK_JUNK.search(text) or spans[0]['size'] < 9.5:
                    continue
                if re.search(r'Wingdings|Symbol', spans[0]['font']) and len(spans[0]['text'].strip()) == 1:
                    text = '• ' + ''.join(s['text'] for s in l['spans'][1:]).strip() if len(spans) > 1 else '•'
                y0, y1 = l['bbox'][1], l['bbox'][3]
                gap = (y0 - prev_y1) if prev_y1 is not None else 0
                prev_y1 = y1
                nb = sum(len(s['text']) for s in spans if is_bold(s))
                out.append(dict(page=pn + 1, x=l['bbox'][0], y0=y0, size=max(s['size'] for s in spans), text=text,
                                bold_start=is_bold(spans[0]), bold_all=nb >= 0.8 * sum(len(s['text']) for s in spans),
                                gap=gap, h=y1 - y0, blank=False))
    return out


def parse_book(pdf, source, meta):
    doc = fitz.open(pdf)
    lines = book_lines(doc)
    cards, major, sub, active = [], '', '', False
    cur = None  # dict(q_lines, a_lines, page, section, num)
    seq_warn = []
    last_num = {}

    def flush():
        nonlocal cur
        if cur:
            q = join_lines([(t, False) for t in cur['q']]).replace('\n\n', ' ')
            q = QSTART.sub(lambda m: m.group(0)[len(m.group(1)) + 1:].lstrip(), q, count=1).strip()
            a = join_lines(cur['a'])
            cards.append(dict(question=q, answer=a, page=cur['page'], section=cur['section'], major=cur['major'], sub=cur['sub']))
        cur = None

    mode = None  # 'q' while still inside the bold question lines
    pending_break = False
    for ln in lines:
        if ln['blank']:
            pending_break = True
            if cur and mode == 'q' and cur['q']:
                mode = 'a'
            continue
        t = ln['text']
        if ln['size'] >= 13.5 and not QSTART.match(t):  # section heading
            flush()
            mode = None
            if ln['size'] >= 15 or meta.get('flat_headings'):
                major, sub = t, ''
            else:
                sub = t
            active = bool(re.search(r'Questions|Transaction Experience', major + ' ' + sub)) and not re.search(r'Table of Contents', major + sub)
            pending_break = False
            continue
        if not active:
            continue
        m = QSTART.match(t)
        if m and ln['bold_start'] and ln['x'] < 100:
            flush()
            sec = f'{major} › {sub}' if sub and major and meta.get('two_level') else (sub or major)
            n = int(m.group(1))
            if n != 1 and last_num.get(sec, 0) + 1 != n:
                seq_warn.append(f'p{ln["page"]} {sec}: #{n} after #{last_num.get(sec, 0)}')
            last_num[sec] = n
            cur = dict(q=[t], a=[], page=ln['page'], section=sec, major=major, sub=sub, last_page=ln['page'])
            mode = 'q'
            pending_break = False
            continue
        if cur is None:
            continue
        if mode == 'q' and ln['bold_all'] and ln['gap'] < 1.2 * ln['h']:
            cur['q'].append(t)
            continue
        mode = 'a'
        if NUMERIC_JUNK.match(t):
            continue
        brk = pending_break or ln['gap'] > 0.9 * ln['h']
        if cur['a'] and ln['page'] != cur['last_page'] and not re.search(r'[.?!:”"]$', cur['a'][-1][0].strip()):
            brk = False  # sentence continues across the page break
        cur['last_page'] = ln['page']
        cur['a'].append((t, brk))
        pending_break = False
    flush()
    if seq_warn:
        print(f'  numbering gaps in {source}: ' + '; '.join(seq_warn[:8]) + (' …' if len(seq_warn) > 8 else ''))
    return cards


# ---------------------------------------------------------------- format 2: web articles (mergersandinquisitions.com printouts)
END_HEAD = re.compile(r'^(Want [Mm]ore\??|For Further (Reading|Learning)|Coaching and Additional Resources|What Next\?)$')


def web_lines(pdf, doc):
    """Body lines in reading order with headings (size>=17) flagged; print headers, ads, TOC, comments removed."""
    out, img_pages = [], []
    for pn, page in enumerate(doc):
        rows = []
        for b in page.get_text('dict', sort=True)['blocks']:
            for l in b.get('lines', []):
                text = ''.join(s['text'] for s in l['spans'])
                if not text.strip():
                    continue
                s0 = l['spans'][0]
                rows.append(dict(page=pn + 1, x=l['bbox'][0], x1=l['bbox'][2], y0=l['bbox'][1], y1=l['bbox'][3],
                                 size=s0['size'], font=s0['font'], text=text.strip()))
        body = [r for r in rows if r['font'] != 'Times-Roman']
        if not body and page.get_images():
            img_pages.append(pn)
        merged = []
        body = [r for r in body if not re.fullmatch(r'\d{1,2}', r['text'])]  # ordered-list numerals
        for r in body:  # glue superscripts / split runs on the same baseline back onto their line
            if merged and abs(r['y0'] - merged[-1]['y0']) < 6 and r['x'] > merged[-1]['x1'] - 1 and 13 <= r['size'] < 17:
                merged[-1]['text'] += ' ' + r['text']
                merged[-1]['x1'] = r['x1']
                continue
            merged.append(r)
        for r in merged:
            if r['size'] < 13 or r['size'] >= 24 or r['x'] >= 120 or re.fullmatch(r'\d{1,2}', r['text']):
                continue
            r['heading'] = r['size'] >= 17
            out.append(r)
    ocr = ocr_pages(pdf, doc, img_pages)
    for pn, texts in sorted(ocr.items()):  # infographic text: kept for completeness, never a heading
        out = [r for r in out if r['page'] <= pn] + [dict(page=pn + 1, x=44, x1=500, y0=i * 20, y1=i * 20 + 14, size=14.2,
                                                         font='ocr', text=t, heading=False)
                                                    for i, t in enumerate(texts)] + [r for r in out if r['page'] > pn]
    # cut the article at its end matter, then attach the current section heading to every line
    res, h2, h3, prev = [], '', '', None
    for r in out:
        if r['heading']:
            if prev is not None and prev['heading'] and prev['size'] == r['size'] and prev['page'] == r['page']:
                if r['size'] >= 20:
                    h2 = h2 + ' ' + r['text']
                else:
                    h3 = h3 + ' ' + r['text']
                prev = r
                continue
            if r['size'] >= 20:
                h2, h3 = r['text'], ''
            else:
                h3 = r['text']
            prev = r
            if END_HEAD.match(r['text']) or r['text'] in ('Comments', 'About the Author'):
                if any(x for x in res):
                    break
            continue
        prev = r
        r['h2'], r['h3'] = h2.strip(), h3.strip()
        res.append(r)
    return res


def paragraphs(rows):
    """Join web lines into paragraphs: a vertical gap over ~1.3 line heights starts a new one; across a page
    break, only if the last line ended a sentence."""
    items, last = [], None
    for r in rows:
        if last is None:
            brk = True
        elif r['page'] != last['page']:
            brk = bool(re.search(r'[.?!:”"]$', last['text']))
        else:
            brk = r['y0'] - last['y1'] > 1.3 * (r['y1'] - r['y0']) or abs(r['x'] - last['x']) > 15
        items.append((r['text'], brk))
        last = r
    return join_lines(items)


def section_of(r):
    return r['h2'] + (f' › {r["h3"]}' if r['h3'] else '')


def parse_marker_qa(rows, qmark, amark):
    """QUESTION:/ANSWER: or Q:/A: articles."""
    cards, cur, mode = [], None, None
    qrx, arx = re.compile(rf'^{qmark}\s*'), re.compile(rf'^{amark}\s*')
    for r in rows:
        t = r['text']
        if qrx.match(t):
            if cur:
                cards.append(cur)
            cur = dict(q=[r], a=[], page=r['page'], section=section_of(r), sec_key=(r['h2'], r['h3']))
            r = dict(r, text=qrx.sub('', t))
            cur['q'][0] = r
            mode = 'q'
            continue
        if cur is None:
            continue
        if (r['h2'], r['h3']) != cur['sec_key']:  # left the section: answer is over
            cards.append(cur)
            cur, mode = None, None
            continue
        if mode == 'q' and arx.match(t):
            mode = 'a'
            r = dict(r, text=arx.sub('', t))
        (cur['q'] if mode == 'q' else cur['a']).append(r)
    if cur:
        cards.append(cur)
    out = []
    for c in cards:
        q = paragraphs(c['q']).replace('\n\n', ' ').strip().strip('“”"').strip()
        out.append(dict(question=q, answer=paragraphs(c['a']), page=c['page'], section=c['section'],
                        h2=c['sec_key'][0], h3=c['sec_key'][1]))
    return out


def parse_bold_qa(rows, section_rx):
    """Direct-lending style: bold question lines (Type3 bold renders at x≈43.4 vs 44.25 body) then plain answer."""
    cards, cur = [], None
    for r in rows:
        if not re.search(section_rx, r['h2']):
            if cur:
                cards.append(cur)
                cur = None
            continue
        bold = abs(r['x'] - 43.43) < 0.3
        if bold and (cur is None or cur['a']):
            if cur:
                cards.append(cur)
            cur = dict(q=[r], a=[], page=r['page'], section=section_of(r), h2=r['h2'], h3=r['h3'])
        elif cur is not None:
            (cur['q'] if bold and not cur['a'] else cur['a']).append(r)
    if cur:
        cards.append(cur)
    return [dict(question=paragraphs(c['q']).replace('\n\n', ' '), answer=paragraphs(c['a']), page=c['page'],
                 section=c['section'], h2=c['h2'], h3=c['h3']) for c in cards]


def parse_list_qs(rows, section_rx):
    """Question lists (indented items at x≈66-67) inside the named sections; the section's own prose is the guidance."""
    by_sec = collections.OrderedDict()
    for r in rows:
        if re.search(section_rx, section_of(r)):
            by_sec.setdefault(section_of(r), []).append(r)
    cards = []
    for sec, rs in by_sec.items():
        items, prose = [], []
        for r in rs:
            if 65 < r['x'] < 69:
                if items and r['page'] == items[-1][-1]['page'] and r['y0'] - items[-1][-1]['y1'] < 14:
                    items[-1].append(r)
                else:
                    items.append([r])
            elif not r['text'].startswith(('QUESTION:', 'ANSWER:')) and r['font'] != 'ocr':
                prose.append(r)
        # prose stops at the first QUESTION: block (sample answers become their own cards)
        cut = next((i for i, r in enumerate(rs) if r['text'].startswith('QUESTION:')), None)
        if cut is not None:
            first_q = rs[cut]
            prose = [r for r in prose if (r['page'], r['y0']) < (first_q['page'], first_q['y0'])]
        guidance = paragraphs(prose)
        for it in items:
            q = ' '.join(x['text'] for x in it).strip()
            q = re.sub(r'\s+', ' ', q).strip('“”" ')
            if not ('?' in q or re.match(r'^(Walk me|Tell (me|us)|Describe|Explain)', q)):
                continue  # links and bullet points, not questions
            cards.append(dict(question=q, answer=guidance, page=it[0]['page'], section=sec, h2=it[0]['h2'], h3=it[0]['h3']))
    return cards


def parse_section_as_answer(rows, question, section_rx):
    rs = [r for r in rows if re.search(section_rx, section_of(r)) and r['font'] != 'ocr']
    if not rs:
        return []
    return [dict(question=question, answer=paragraphs(rs), page=rs[0]['page'], section=section_of(rs[0]),
                 h2=rs[0]['h2'], h3=rs[0]['h3'])]


# ---------------------------------------------------------------- per-guide specs
BOOK_TOPICS = [
    (r'Accounting', 'Accounting'), (r'Enterprise|Equity Value', 'Enterprise & Equity Value'),
    (r'Discounted Cash Flow|DCF', 'DCF'), (r'Merger', 'Merger Model (M&A)'), (r'LBO', 'Leveraged Buyouts (LBOs)'),
    (r'Restructuring', 'Restructuring / Distressed M&A'), (r'Valuation', 'Valuation'), (r'Brain Teaser', 'Finance Brain Teasers'),
]
FIT_400 = {  # 400 Q guide fit sections -> (track, topic, difficulty)
    'Understanding Banking': ('behavioral', 'General Banking Knowledge', 'Basic'),
    'Warren Buffett': ('markets', 'Market Knowledge', 'Basic'),
    'Transaction Experience': ('behavioral', 'Deal Discussion', 'Advanced'),
    'Career Changer': ('behavioral', 'Behavioral', 'Advanced'),
    'Outside the Box': ('behavioral', 'Behavioral', 'Advanced'),
}
FINANCE_WORDS = re.compile(r'stock|bond|interest|rate|price|\$|invest|return|market|compan|probability|odds|bet|dice|coin|money|percent|%', re.I)


def classify_book(c, source, file_topic):
    label = c['sub'] + ' ' + c['major']
    diff = 'Advanced' if re.search(r'Advanced', label) else 'Basic' if re.search(r'Basic', label) else None
    if c['sub'] and re.search(r'Calculation Questions', c['sub']):
        diff = 'Advanced'
    for key, (track, topic, d) in FIT_400.items():
        if key in label:
            return track, topic, diff or d
    if source == '400 Question Guide' and re.search(r'Fit / Qualitative|Suggested Answers', label):
        return 'behavioral', 'Behavioral', diff or 'Basic'
    topic = file_topic or next((t for rx, t in BOOK_TOPICS if re.search(rx, label)), 'Valuation')
    if topic == 'Finance Brain Teasers' and not FINANCE_WORDS.search(c['question']):
        topic = 'General Brain Teasers'
    if topic == 'Restructuring / Distressed M&A' and re.match(r'(Why are you interested|How are you going to use your experience)', c['question']):
        return 'behavioral', 'Behavioral', 'Basic'
    return 'technical', topic, diff or judge_difficulty(c['question'], c['answer'])


def classify_web(c, spec):
    q, sec = c['question'], c['section']
    for rx, track, topic, diff in spec.get('rules', []):
        if re.search(rx, sec, re.I) or rx.startswith('Q~') and re.search(rx[2:], q, re.I):
            if topic is None:
                topic = guess_topic(q, spec.get('default_topic', 'Valuation'))
            return track, topic, diff or judge_difficulty(q, c['answer'])
    if BEHAVIORAL_Q.search(q):
        return 'behavioral', 'Behavioral', 'Basic'
    return 'technical', guess_topic(q, spec.get('default_topic', 'Valuation')), spec.get('difficulty') or judge_difficulty(q, c['answer'])


WEB_SPECS = {
    'M&I - IB interview questions': dict(
        parsers=[('marker', 'QUESTION:', 'ANSWER:'), ('list', r'Category [123]\b')],
        rules=[(r'Category 1|Category 2', 'behavioral', 'Behavioral', 'Basic'),
               (r'Category 3', 'markets', 'Market Knowledge', 'Basic'),
               (r'"Finance"|“Finance”', 'technical', 'Finance Fundamentals', 'Advanced'),
               (r'Accounting', 'technical', 'Accounting', 'Advanced'),
               (r'Valuation', 'technical', 'Valuation', 'Advanced'),
               (r'DCF', 'technical', 'DCF', 'Advanced'),
               (r'Merger Model', 'technical', 'Merger Model (M&A)', 'Advanced'),
               (r'LBO', 'technical', 'Leveraged Buyouts (LBOs)', 'Advanced')]),
    'M&I - HireVue interviews': dict(
        parsers=[('list', r'Fit/Behavioral|Deal/Markets|Light')],
        rules=[(r'Fit/Behavioral', 'behavioral', 'Behavioral', 'Basic'),
               (r'Deal/Markets', 'markets', 'Market Knowledge', 'Basic'),
               (r'Light', 'technical', None, 'Basic')], default_topic='Accounting'),
    'M&I - Recent deal question': dict(
        parsers=[('section', 'Tell me about a recent deal.', r'Outline for Celsius'), ('list', r'Follow-Up Questions')],
        rules=[(r'.', 'markets', 'Deal Discussion', 'Basic')]),
    'M&I - Direct lending guide': dict(
        parsers=[('bold', r'Interview Questions and Answers')], default_topic='Debt Capital Markets (DCM)', difficulty=None,
        rules=[(r'Q~^(Walk me through your resume|Why direct lending)', 'behavioral', 'Behavioral', 'Basic'),
               (r'Q~^What do direct lenders do', 'technical', 'Direct Lending / Private Credit', 'Basic'),
               (r'Q~^What qualities', 'technical', 'Direct Lending / Private Credit', 'Basic')]),
    'M&I - Private credit interview questions': dict(
        parsers=[('marker', 'Q:', 'A:')], default_topic='Direct Lending / Private Credit',
        rules=[(r'Fit/Behavioral', 'behavioral', 'Behavioral', 'Basic'),
               (r'Market and Deal|Deal Discussions', 'markets', 'Market Knowledge', None),
               (r'Credit-Specific', 'technical', 'Direct Lending / Private Credit', 'Advanced'),
               (r'Generalist', 'technical', None, None)]),
}
SKIP_WEB = {  # read in full: articles with no explicit interview question to extract
    'M&I - Consumer Retail banking': 'group overview article, no explicit interview questions',
    'M&I - Consumer Retail group guide': 'duplicate of "Consumer Retail banking" (identical text, different print time)',
    'M&I - Debt Capital Markets guide': 'its "DCM Interview Questions and Answers" section is advice only (topics to know), no explicit questions',
    'M&I - Leveraged Finance guide': 'its interview section is advice only, no explicit questions',
    'M&I - New York vs Los Angeles banking': 'location/career article, no interview questions',
    'M&I - Superday guide': 'process/logistics advice, no explicit interview questions',
}


def parse_web(pdf, spec):
    doc = fitz.open(pdf)
    rows = web_lines(pdf, doc)
    cards = []
    for p in spec['parsers']:
        if p[0] == 'marker':
            cards += parse_marker_qa(rows, re.escape(p[1]), re.escape(p[2]))
        elif p[0] == 'bold':
            cards += parse_bold_qa(rows, p[1])
        elif p[0] == 'list':
            cards += parse_list_qs(rows, p[1])
        elif p[0] == 'section':
            cards += parse_section_as_answer(rows, p[1], p[2])
    return cards


# ---------------------------------------------------------------- build
def guide_files():
    yield GUIDES / 'Books' / 'The 400 Question Guide.pdf', '400 Question Guide', 'book'
    for f in sorted((GUIDES / 'Mergers & Inquiries' / 'Core Technicals').glob('*.pdf')):
        yield f, f.stem, 'book'
    for sub in ('Groups & Products', 'Interview Skills'):
        for f in sorted((GUIDES / 'Mergers & Inquiries' / sub).glob('*.pdf')):
            yield f, f.stem, 'web'


CORE_TOPIC = {'1': 'Accounting', '2': 'Enterprise & Equity Value', '3': 'Valuation', '4': 'DCF',
              '5': 'Merger Model (M&A)', '6': 'Leveraged Buyouts (LBOs)', '7': 'Restructuring / Distressed M&A'}


def tokens(s):
    return set(norm(s).split())


def build(args):
    cards, skipped = [], []
    for pdf, source, kind in guide_files():
        if kind == 'book':
            m = re.match(r'M&I - (\d)', source)
            file_topic = CORE_TOPIC.get(m.group(1)) if m else None
            meta = dict(two_level=bool(m), flat_headings=False)
            raw = parse_book(pdf, source, meta)
            for c in raw:
                track, topic, diff = classify_book(c, source, file_topic)
                cards.append(dict(source=source, section=c['section'], page=c['page'], track=track, topic=topic,
                                  difficulty=diff, question=c['question'], answer=c['answer']))
        else:
            if source in SKIP_WEB:
                skipped.append((source, SKIP_WEB[source]))
                continue
            spec = WEB_SPECS.get(source)
            if not spec:
                skipped.append((source, 'no parser spec yet (new guide?)'))
                continue
            for c in parse_web(pdf, spec):
                track, topic, diff = classify_web(c, spec)
                cards.append(dict(source=source, section=c['section'], page=c['page'], track=track, topic=topic,
                                  difficulty=diff, question=c['question'], answer=c['answer']))

    # ids: "g-" + fnv(question); a repeat of the same question gets a source-specific suffix so ids stay unique + stable
    seen = collections.Counter()
    ib = json.load(open(IBVINE)) if IBVINE.exists() else []
    ib_fp = {c.get('fp') or fnv(c['question']) for c in ib}
    ib_tok = [tokens(c['question']) for c in ib]
    index = collections.defaultdict(set)
    for i, t in enumerate(ib_tok):
        for w in t:
            index[w].add(i)
    for c in cards:
        c['question'] = re.sub(r'\s+', ' ', c['question']).strip()
        fp = fnv(c['question'])
        cid = 'g-' + fp
        seen[cid] += 1
        if seen[cid] > 1:
            cid = f'{cid}-{fnv(c["source"] + str(seen[cid]))[:4]}'
        c['id'], c['fp'] = cid, fp
        dup = fp in ib_fp
        if not dup:
            t = tokens(c['question'])
            cand = collections.Counter()
            for w in t:
                for i in index.get(w, ()):
                    cand[i] += 1
            for i, inter in cand.items():
                if inter / (len(t) + len(ib_tok[i]) - inter) >= 0.8:
                    dup = True
                    break
        c['dup_of_ibvine'] = dup
    cards = [{k: c[k] for k in COLS} for c in cards]
    return cards, skipped


def write(cards):
    OUT.mkdir(parents=True, exist_ok=True)
    json.dump(cards, open(OUT / 'guide_bank.json', 'w'), indent=1, ensure_ascii=False)

    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    wb = Workbook()
    wb.remove(wb.active)
    widths = dict(id=13, source=24, section=34, page=6, track=11, topic=24, difficulty=10, question=60, answer=90, fp=10, dup_of_ibvine=8)

    def sheet(name, rows):
        ws = wb.create_sheet(re.sub(r'[\\/*?:\[\]]', '-', name)[:31])
        ws.append(COLS)
        for c in rows:
            ws.append([c[k] if k != 'answer' else c[k][:32000] for k in COLS])
        for i, k in enumerate(COLS):
            ws.column_dimensions[chr(65 + i)].width = widths[k]
        for cell in ws[1]:
            cell.font = Font(bold=True)
        for row in ws.iter_rows(min_row=2):
            for cell in row[7:9]:
                cell.alignment = Alignment(wrap_text=True, vertical='top')
        ws.freeze_panes = 'A2'
        ws.auto_filter.ref = ws.dimensions

    sheet('All', cards)
    for src in dict.fromkeys(c['source'] for c in cards):
        sheet(src.replace('M&I - ', 'M&I '), [c for c in cards if c['source'] == src])
    wb.save(OUT / 'Guide Bank.xlsx')

    con = sqlite3.connect(DB)
    con.executescript('DROP TABLE IF EXISTS guides; CREATE TABLE guides(id TEXT PRIMARY KEY, source TEXT, section TEXT, '
                      'page INT, track TEXT, topic TEXT, difficulty TEXT, question TEXT, answer TEXT, fp TEXT, dup_of_ibvine INT);')
    con.executemany('INSERT INTO guides VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                    [tuple(int(c[k]) if k == 'dup_of_ibvine' else c[k] for k in COLS) for c in cards])
    con.commit()
    con.close()


def report(cards, skipped, sample):
    print(f'\nGuide Bank: {len(cards)} cards, {sum(c["dup_of_ibvine"] for c in cards)} duplicate an IB Vine card')
    by = collections.OrderedDict()
    for c in cards:
        by.setdefault(c['source'], []).append(c)
    for src, cs in by.items():
        print(f'  {src:45s} {len(cs):4d}   dup IB Vine {sum(c["dup_of_ibvine"] for c in cs):3d}')
    print('  by track:      ' + ', '.join(f'{k} {v}' for k, v in collections.Counter(c['track'] for c in cards).most_common()))
    print('  by difficulty: ' + ', '.join(f'{k} {v}' for k, v in collections.Counter(c['difficulty'] for c in cards).most_common()))
    print('  by topic:      ' + ', '.join(f'{k} {v}' for k, v in collections.Counter(c['topic'] for c in cards).most_common()))
    empty = [c for c in cards if len(c['answer']) < 20]
    if empty:
        print(f'  WARNING {len(empty)} cards with a missing/short answer: ' + '; '.join(f'{c["source"]} p{c["page"]}' for c in empty[:10]))
    for s, why in skipped:
        print(f'  skipped {s}: {why}')
    if sample:
        rnd = random.Random()
        for src, cs in by.items():
            for c in rnd.sample(cs, min(sample, len(cs))):
                print(f'\n----- {src} p{c["page"]} [{c["section"]}] {c["track"]}/{c["topic"]}/{c["difficulty"]}\nQ: {c["question"]}\nA: {c["answer"][:1500]}')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sample', type=int, default=0, help='print N random cards per source for spot-checking')
    ap.add_argument('--dry', action='store_true', help='parse only, write nothing')
    args = ap.parse_args()
    cards, skipped = build(args)
    if not args.dry:
        write(cards)
        print(f'wrote {OUT / "guide_bank.json"}, {OUT / "Guide Bank.xlsx"}, and the `guides` table in {DB}')
    report(cards, skipped, args.sample)


if __name__ == '__main__':
    main()
