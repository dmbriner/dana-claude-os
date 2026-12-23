"""Import every interview question + answer from Dana's interview-prep PDF guides into a local Guide Bank.

usage: python3 import_guides.py              parse all guides, write the bank, print counts
       python3 import_guides.py --sample 3   also print 3 random cards per source (spot-check vs the PDF)
       python3 import_guides.py --dry        parse and print counts only, write nothing

Sources (under <career_root>/Technicals/Guides/, owned copies; content stays local, never uploaded):
  Books/The 400 Question Guide.pdf                       numbered bold questions, "Basic"/"Advanced" sections
  Mergers & Inquiries/Core Technicals/M&I - N *.pdf       same numbered-bold format (BIWS Interview Guide)
  Mergers & Inquiries/Groups & Products/*.pdf             web articles: only explicit interview questions
  Mergers & Inquiries/Interview Skills/*.pdf              web articles: QUESTION:/ANSWER:, Q:/A:, or question lists
  Books/WSMM - *.pdf                                      500 Question Guide (numbered cards, FOUNDATIONAL/CORE = Basic,
                                                          ADVANCED/ELITE = Advanced) + group guides ("Top ... Questions")
  Books/Wall Street Prep - The Red Book.pdf               red bold questions (the "IB Interview Questions" PDF is the same file)
  Books/Pignataro - ... .pdf                              scanned: OCR'd in full; answers paired from each chapter's key
  Books/Rosenbaum & Pearl - Investment Banking Workbook   exercises + multiple choice paired with the answer key
Image-only pages get OCR'd with macOS Vision (make-pdf's pdftool helper) so nothing scanned is missed.

Output: <career_root>/Technicals/Question Bank/
  Guide Bank/guide_bank.json   list of cards: id, source, section, page, track, topic, difficulty,
                               question, answer, fp, dup_of_ibvine, dup_of_guide (repeat of an earlier card)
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
COLS = ['id', 'source', 'section', 'page', 'track', 'topic', 'difficulty', 'question', 'answer', 'fp', 'dup_of_ibvine', 'dup_of_guide']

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


def ocr_full(pdf, dpi=200):
    """OCR every page of a scanned PDF (macOS Vision via make-pdf's helper). Returns {page_index: [line dicts with
    text + box (x, y-from-bottom, w, h, normalized)]}. Cached in Guide Bank/.ocr/<name>.json by file mtime."""
    cdir = OUT / '.ocr'
    cache_f = cdir / (pdf.stem + '.json')
    key = int(pdf.stat().st_mtime)
    if cache_f.exists():
        c = json.load(open(cache_f))
        if c.get('mtime') == key and len(c.get('pages', {})) == len(fitz.open(pdf)):
            return {int(k): v for k, v in c['pages'].items()}
    sys.path.insert(0, str(ROOT / 'plugins' / 'personal-admin' / 'skills' / 'make-pdf'))
    import make_pdf, tempfile
    doc = fitz.open(pdf)
    pages = {}
    cdir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for start in range(0, len(doc), 20):
            idx = list(range(start, min(start + 20, len(doc))))
            pngs = []
            for i in idx:
                f = Path(tmp) / f'p{i:04d}.png'
                doc[i].get_pixmap(dpi=dpi).save(str(f))
                pngs.append(f)
            for i, r in zip(idx, make_pdf.ocr_images(pngs)):
                pages[i] = r.get('lines', [])
            for f in pngs:
                f.unlink()
            print(f'  OCR {pdf.name}: {len(pages)}/{len(doc)} pages', file=sys.stderr)
    json.dump(dict(mtime=key, pages=pages), open(cache_f, 'w'))
    return pages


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


# ---------------------------------------------------------------- format 3: Wall Street Mastermind 500 Question Guide
WSMM_DIFF = {'FOUNDATIONAL': 'Basic', 'CORE': 'Basic', 'ADVANCED': 'Advanced', 'ELITE': 'Advanced'}
WSMM500_TOPIC = {1: 'Accounting', 2: 'Enterprise & Equity Value', 3: 'Valuation', 4: 'Merger Model (M&A)', 5: 'Leveraged Buyouts (LBOs)'}


def render_rows(items):
    """items: (x, y, text, is_label) answer lines. Label rows ('Income statement' | text) become 'Label: text'."""
    rows = []
    for it in items:
        if rows and abs(it[1] - rows[-1][0][1]) < 2.5:
            rows[-1].append(it)
        else:
            rows.append([it])
    out, last_y = [], None
    for row in rows:
        row.sort(key=lambda r: r[0])
        x, y = row[0][0], row[0][1]
        if row[0][3]:  # label row
            label = row[0][2].strip().rstrip(':')
            rest = ' '.join(r[2].strip() for r in row[1:])
            out.append((f'{label}: {rest}'.strip() if rest else label + ':', True))
        else:
            text = ' | '.join(r[2].strip() for r in row)
            brk = last_y is None or y - last_y > 17 or x < 100 and out and out[-1][0].endswith(('.', ':')) and y - last_y > 14
            out.append((text, brk))
        last_y = y
    # glue "Label:" rows that were alone onto the following text
    res = []
    for t, brk in out:
        if res and res[-1][0].endswith(':') and len(res[-1][0]) < 40 and not brk:
            res[-1] = (res[-1][0] + ' ' + t, res[-1][1])
        else:
            res.append((t, brk))
    return join_lines(res)


def parse_wsmm500(pdf, source):
    doc = fitz.open(pdf)
    cards, cur, expected, section, secno, mode = [], None, 1, '', 0, None

    def flush():
        nonlocal cur
        if cur and cur['q']:
            q = ' '.join(cur['q'])
            a = render_rows(cur['a'])
            diff = WSMM_DIFF.get(cur['label'], judge_difficulty(q, a))
            topic = WSMM500_TOPIC.get(secno, 'Valuation')
            if secno == 3:
                topic = 'DCF' if re.search(r'\bdcf|discounted cash|wacc|terminal value|cost of (equity|capital)|beta|free cash flow', q, re.I) else 'Valuation'
            cards.append(dict(source=source, section=section, page=cur['page'], track='technical', topic=topic,
                              difficulty=diff, question=q, answer=a))
        cur = None

    for pn, page in enumerate(doc):
        for b in page.get_text('dict', sort=True)['blocks']:
            for l in b.get('lines', []):
                sp = [s for s in l['spans'] if s['text'].strip()]
                if not sp:
                    continue
                s0 = sp[0]
                t = ''.join(s['text'] for s in l['spans']).replace(' ', ' ').strip()
                x, y = l['bbox'][0], l['bbox'][1]
                if s0['size'] <= 7.6 and (y < 45 or y > 740):
                    m = re.search(r'Section (\d): (.+)', t)
                    if m:
                        secno, section = int(m.group(1)), f'Section {m.group(1)}: {m.group(2).strip()}'
                    continue
                if s0['font'].startswith('NoeDisplay') and s0['size'] > 20:
                    flush(); mode = None
                    continue
                if 'S E C T I O N' in t or re.match(r'^([A-Z] ){5,}', t):
                    flush(); mode = None
                    m = re.search(r'S E C T I O N\s+(\d)', t)
                    if m:
                        secno = int(m.group(1))
                    continue
                if s0['font'].startswith('NoeDisplay') and 15 < s0['size'] < 17 and t.isdigit() and x < 90:
                    if int(t) == expected:
                        flush()
                        cur = dict(q=[], a=[], page=pn + 1, label='')
                        expected += 1
                        mode = 'meta'
                    continue
                if cur is None:
                    continue
                if s0['font'] == 'Poppins-SemiBold' and abs(s0['size'] - 7.0) < 0.2:
                    cur['label'] = t.split()[0]
                    continue
                if mode in ('meta', 'q') and s0['font'] == 'Poppins-SemiBold' and 10 < s0['size'] < 11:
                    cur['q'].append(t); mode = 'q'
                    continue
                if s0['size'] < 8.0 or s0['font'] == 'Poppins-Medium' and s0['size'] < 8.5:
                    continue  # asked-at banks, tags, reporting badges, video links
                mode = 'a'
                is_label = s0['font'] == 'Poppins-SemiBold' and x < 100 and s0['size'] < 9 and len(sp) == 1
                if s0['font'] == 'Poppins-SemiBold' and x < 100 and len(sp) > 1 and s0['size'] < 9:
                    # "Cash flow statement Net income ..." label and text in one line
                    t = sp[0]['text'].strip() + ': ' + ''.join(s['text'] for s in sp[1:]).strip()
                cur['a'].append((x, y + pn * 1000, t, is_label))
    flush()
    if expected != 501:
        print(f'  {source}: numbering stopped at {expected - 1}')
    return cards


# ---------------------------------------------------------------- format 4: Wall Street Mastermind group / recruiting guides
WSMM_GROUP = {  # source -> (topic for technical questions, track for technical questions)
    'WSMM - Industrials Banking': ('Industrials Group', 'technical'),
    'WSMM - Consumer and Retail Banking': ('Consumer Retail Group', 'technical'),
    'WSMM - Asset Management': ('Asset Management', 'markets'),
    'WSMM - Stock Pitch Competition': ('Stock Pitch', 'markets'),
}


def parse_wsmm_group(pdf, source):
    topic_tech, track_tech = WSMM_GROUP[source]
    doc = fitz.open(pdf)
    cards, cur, h2, h3, mode, prev_head = [], None, '', '', None, False

    def flush():
        nonlocal cur
        if cur and cur['a']:
            q = ' '.join(cur['q'])
            a = join_lines(cur['a'])
            beh = bool(re.search(r'Behavioral', cur['sec']))
            if beh:
                track, topic, diff = 'behavioral', 'Behavioral', 'Basic'
            else:
                track, topic, diff = track_tech, topic_tech, judge_difficulty(q, a)
            cards.append(dict(source=source, section=cur['sec'], page=cur['page'], track=track, topic=topic,
                              difficulty=diff, question=q, answer=a))
        cur = None

    for pn, page in enumerate(doc):
        last_y = None
        for b in page.get_text('dict', sort=True)['blocks']:
            for l in b.get('lines', []):
                sp = [s for s in l['spans'] if s['text'].strip()]
                if not sp:
                    continue
                s0 = sp[0]
                t = ''.join(s['text'] for s in l['spans']).replace(' ', ' ').strip()
                y0, y1 = l['bbox'][1], l['bbox'][3]
                if y0 < 45 or y0 > 735:
                    continue  # running header / footer
                bold = 'Bold' in s0['font']
                if bold and s0['size'] >= 15:
                    flush()
                    h2 = (h2 + ' ' + t) if prev_head else t
                    h3, mode, prev_head = '', ('q' if re.search(r'Top .*Questions', h2) else None), True
                    continue
                prev_head = False
                if bold and 12.5 <= s0['size'] < 15:
                    flush()
                    h3 = t
                    if re.search(r'Top .*Questions', h2):
                        mode = 'skip' if t == 'Interview Tips' else 'q'
                    elif re.search(r'strong interviewer will challenge', t, re.I):
                        mode = 'inline'
                    else:
                        mode = None if mode == 'inline' else mode
                    continue
                sec = h2 + (f' › {h3}' if h3 and h3 != 'Interview Tips' else '')
                if mode in ('q', 'skip') and bold and 10.8 < s0['size'] < 11.2:
                    if cur and not cur['a']:
                        cur['q'].append(t)
                    else:
                        flush()
                        cur = dict(q=[t], a=[], page=pn + 1, sec=sec)
                    mode = 'q'
                    last_y = y1
                    continue
                if mode == 'q' and cur is not None:
                    brk = last_y is None or y0 - last_y > 8
                    cur['a'].append((('• ' + t[1:].strip()) if t.startswith('•') else t, brk))
                    last_y = y1
                    continue
                if mode == 'inline':
                    brk = last_y is None or y0 - last_y > 8
                    last_y = y1
                    m = re.match(r'^([^?]{8,200}\?)\s*(.*)$', t)
                    if brk and m:
                        flush()
                        cur = dict(q=[m.group(1)], a=[(m.group(2), True)] if m.group(2) else [], page=pn + 1, sec=sec)
                    elif cur is not None:
                        if not cur['a'] and not brk:
                            cur['q'][-1] += ' ' + t  # question still running onto the next line
                            mm = re.match(r'^(.*\?)\s*(.*)$', cur['q'][-1])
                            if mm and mm.group(2):
                                cur['q'][-1] = mm.group(1); cur['a'].append((mm.group(2), True))
                        elif brk and not m:
                            flush(); mode = None
                        else:
                            cur['a'].append((t, False))
    flush()
    return cards


# ---------------------------------------------------------------- format 5: Wall Street Prep "Red Book"
RED = 16724540
RB_TOPIC = [  # subsection -> (track, topic or None for keyword guess)
    (r'Financial Statements|Financial Statement Analysis|Advanced Accounting', 'technical', 'Accounting'),
    (r'Corporate Finance Theory', 'technical', None),
    (r'Intrinsic Valuation', 'technical', 'DCF'),
    (r'Relative Valuation', 'technical', 'Valuation'),
    (r'M&A Concepts|Accretion', 'technical', 'Merger Model (M&A)'),
    (r'Private Equity Investing|LBO Modeling', 'technical', 'Leveraged Buyouts (LBOs)'),
    (r'Debt & Leveraged Finance', 'technical', 'Debt Capital Markets (DCM)'),
    (r'Equity Financing', 'technical', 'Equity Capital Markets (ECM)'),
    (r'General Market Knowledge', 'markets', 'Market Knowledge'),
    (r'Hedge Fund', 'markets', 'Hedge Fund'),
    (r'Sales & Trading', 'markets', 'Sales & Trading'),
    (r'Software as a Service', 'technical', 'Technology Banking'),
    (r'TMT', 'technical', 'TMT'),
    (r'Financial Institutions', 'technical', 'Financial Institutions Group'),
    (r'Healthcare', 'technical', 'Healthcare Group'),
    (r'Consumer Products', 'technical', 'Consumer Retail Group'),
    (r'Restructuring', 'technical', 'Restructuring / Distressed M&A'),
    (r'REIT', 'technical', 'Real Estate, Gaming, & Lodging Group'),
    (r'REPE', 'technical', 'Real Estate Private Equity (REPE)'),
    (r'Industrials', 'technical', 'Industrials Group'),
    (r'Oil & Gas', 'technical', 'Energy, Power & Renewables Group'),
    (r'Personal Background|Firm Specific|Past Experiences|Elevator', 'behavioral', 'Behavioral'),
]


def parse_redbook(pdf, source):
    doc = fitz.open(pdf)
    cards, cur, sub = [], None, ''

    def flush():
        nonlocal cur
        if cur and cur['q']:
            q = ' '.join(cur['q'])
            a = join_lines(cur['a'])
            track, topic = 'technical', None
            for rx, tr, tp in RB_TOPIC:
                if re.search(rx, cur['sub']):
                    track, topic = tr, tp
                    break
            if topic == 'TMT':
                topic = 'Media & Telecom Group' if re.search(r'media|telecom|subscriber|cable|wireless|content|advertis|stream|tower|spectrum', q, re.I) else 'Technology Banking'
            if topic is None:
                topic = guess_topic(q, 'Valuation')
            diff = 'Basic' if track == 'behavioral' else judge_difficulty(q, a)
            if a:
                cards.append(dict(source=source, section=cur['sub'], page=cur['page'], track=track, topic=topic,
                                  difficulty=diff, question=q, answer=a))
        cur = None

    for pn, page in enumerate(doc):
        if pn < 11:
            continue
        rows = []
        for b in page.get_text('dict')['blocks']:
            for l in b.get('lines', []):
                sp = [s for s in l['spans'] if s['text'].strip()]
                if not sp:
                    continue
                s0 = sp[0]
                t = ''.join(s['text'] for s in l['spans']).strip()
                x0, y0, y1 = l['bbox'][0], l['bbox'][1], l['bbox'][3]
                if y0 < 60 or y0 > 735 or x0 > 440 or s0['font'].startswith('Arial') or s0['color'] == 16777215:
                    continue  # running head, page number, video sidebar, spreadsheet screenshots, white table headers
                rows.append(dict(x=x0, y0=y0, y1=y1, t=t, font=s0['font'], size=s0['size'], color=s0['color']))
        rows.sort(key=lambda r: (round(r['y0']), r['x']))
        last = None
        for r in rows:
            if r['font'].startswith('Cambria-Bold') and r['size'] >= 15.5:
                flush(); sub = r['t']; last = None
                continue
            if r['font'] == 'Cambria-Bold' and abs(r['size'] - 11) < 0.15 and r['color'] == RED and r['x'] < 100:
                if cur and not cur['a'] and last is not None and r['y0'] - last['y1'] < 8:
                    cur['q'].append(r['t'])
                else:
                    flush()
                    cur = dict(q=[r['t']], a=[], page=pn + 1, sub=sub)
                last = r
                continue
            if cur is None:
                continue
            if last is not None and abs(r['y0'] - last['y0']) < 2 and cur['a']:
                cur['a'][-1] = (cur['a'][-1][0] + ' | ' + r['t'], cur['a'][-1][1])  # table cell on the same row
            else:
                brk = last is None or r['y0'] - last['y1'] > 5 or r['font'].startswith('Cambria-Bold') or r['x'] < 70 and last['x'] > 70
                cur['a'].append((r['t'], brk))
            last = r
        # questions never continue across pages, answers do
    flush()
    return cards


# ---------------------------------------------------------------- format 6: Pignataro (scanned, OCR'd)
PIG_PART = [(r'financial statements', 'Financial Statements', 'Accounting'), (r'valuation', 'Valuation', 'Valuation'),
            (r'mergers', 'Mergers and Acquisitions', 'Merger Model (M&A)'), (r'leveraged buyouts', 'Leveraged Buyouts', 'Leveraged Buyouts (LBOs)')]
PIG_Q = re.compile(r'^(\d{1,3}[AB]?)\)\s*(.*)$')
PIG_WORKSHEET = re.compile(r'^(Final )?(Balance Sheet|Balance Shee|Income Statement|Cash Flow|Income Statement Cash Flow)$')


def pig_lines(pdf):
    pages = ocr_full(pdf)
    out = []
    for i in sorted(pages):
        for l in sorted(pages[i], key=lambda l: (-round(l['box'][1] + l['box'][3], 3), l['box'][0])):
            x, yb, w, h = l['box']
            out.append(dict(page=i + 1, x=x, top=1 - (yb + h), text=l['text'].strip()))
    return out


def pig_answer_text(lines, question):
    """Drop a restated question from the front, then lay statement tables out by column."""
    qn = norm(question)
    acc, start = '', 0
    for i, l in enumerate(lines):
        if not qn or not qn.startswith(norm(acc + ' ' + l['text'])[:max(10, min(len(qn), 30))]):
            break
        acc += ' ' + l['text']
        start = i + 1
        if len(norm(acc)) >= len(qn) - 3:
            break
    body = lines[start:]
    heads = [l for l in body if PIG_WORKSHEET.match(l['text'])]
    if len(body) > 40:  # a spreadsheet solution (case study): keep its rows, cells joined with ' | '
        rows = []
        for l in sorted(body, key=lambda l: (l['page'], l['top'], l['x'])):
            if rows and rows[-1][0]['page'] == l['page'] and abs(l['top'] - rows[-1][0]['top']) < 0.007:
                rows[-1].append(l)
            else:
                rows.append([l])
        return join_lines([(' | '.join(c['text'] for c in sorted(r, key=lambda c: c['x'])), True) for r in rows])
    if heads:
        cols = collections.OrderedDict((('Income Statement', []), ('Cash Flow', []), ('Balance Sheet', [])))
        other, prose = [], []
        for l in body:
            if PIG_WORKSHEET.match(l['text']):
                continue
            if len(l['text']) > 55:
                prose.append((l['text'], False))
            elif l['x'] < 0.30:
                cols['Income Statement'].append(l['text'])
            elif l['x'] < 0.55:
                cols['Cash Flow'].append(l['text'])
            elif l['x'] < 0.85:
                cols['Balance Sheet'].append(l['text'])
            else:
                other.append(l['text'])
        if all(h['text'].startswith('Final') for h in heads):
            cols = collections.OrderedDict([('Final Balance Sheet', sum(cols.values(), []))])
        parts = [f'{k}: ' + '; '.join(v) for k, v in cols.items() if v]
        return '\n\n'.join(([join_lines(prose)] if prose else []) + parts + other)
    return join_lines([(l['text'], False) for l in body])


def parse_pignataro(pdf, source):
    lines = pig_lines(pdf)
    part, part_topic, mode = None, None, 'q'
    entries = collections.OrderedDict()  # (part, num) -> dict(q_lines, a_lines (q mode), ans_lines (answer mode), page)
    cur = None
    for l in lines:
        t = l['text']
        if re.fullmatch(r'[xvil]{1,4}|\d{1,3}', t, re.I):
            continue  # page numbers
        low = t.lower()
        if len(t) < 45 and (l['top'] < 0.08 or l['top'] > 0.93 or re.search(r'questions$|^answers$|^cha?r?pter', low)):
            for rx, name, tp in PIG_PART:
                if re.search(rx, low):
                    if name != part:
                        mode = 'q'  # a new part starts with its questions
                    part, part_topic = name, tp
            if low == 'answers':
                mode = 'a'
            if re.match(r'^cha?[pr]ter', low):
                mode = 'q'
            continue
        m = PIG_Q.match(t)
        if m and part:
            num = m.group(1)
            key = (part, num)
            e = entries.setdefault(key, dict(q=[], a=[], ans=[], page=l['page'], part=part, topic=part_topic, done=False))
            if mode == 'q':
                first, rest = m.group(2), None
                mm = re.match(r'^(.*?[?？])\s+(\S.*)$', first) or re.match(r'^(.*?\.)\s+((?:The|A|An|It|This) .*)$', first)
                if mm:
                    first, rest = mm.group(1), mm.group(2)
                e['q'], e['a'], e['page'], e['done'] = [first], ([dict(l, text=rest)] if rest else []), l['page'], True
                cur = (e, 'qa')
            else:
                e['ans'] = [dict(l, text=m.group(2))]
                cur = (e, 'ans')
            continue
        if cur is None:
            continue
        e, kind = cur
        if kind == 'qa':
            if PIG_WORKSHEET.match(t):
                continue
            if not e['a'] and not re.search(r'[?？.)]$', ' '.join(e['q'])) and len(e['q']) < 6:
                mm = re.match(r'^(.*?[?？.])\s+([A-Z].*)$', t)  # question ends mid-line, answer starts on it
                if mm:
                    e['q'].append(mm.group(1)); e['a'].append(dict(l, text=mm.group(2)))
                else:
                    e['q'].append(t)
            elif not e['a'] and (re.match(r'^[a-e]\.\s', t) and len(t) < 70 or t.startswith('Assume ')):
                e['q'].append(t)
            else:
                e['a'].append(l)
        else:
            e['ans'].append(l)
    cards = []
    for (part, num), e in entries.items():
        if not e['q'] and e['ans']:  # only in the answer key: it restates the question first
            k = next((i for i, l in enumerate(e['ans'][:6]) if re.search(r'[?？]$', l['text'])), None)
            if k is None:
                continue
            e['q'] = [l['text'] for l in e['ans'][:k + 1]]
            e['ans'] = e['ans'][k + 1:]
        if not e['q']:
            continue
        if not re.search(r'[?？]', ' '.join(e['q'])):  # multi-sentence case setup: pull lines up to its '?'
            k = next((i + 1 for i, l in enumerate(e['a'][:12]) if re.search(r'[?？]$', l['text'])), None)
            if k is None and e['ans'] and e['a']:
                k = len(e['a'])  # a case setup with its solution in the answer key: the whole setup is the question
            if k:
                e['q'] += [l['text'] for l in e['a'][:k]]
                e['a'] = e['a'][k:]
        q = re.sub(r'\s+', ' ', ' '.join(e['q'])).strip()
        a = join_lines([(l['text'], False) for l in e['a']]) if e['a'] else ''
        if e['ans']:
            ans = e['ans']
            if norm(ans[0]['text'])[:20] == norm(q)[:20]:
                # the answer key restates the full question (with its assumptions): use that wording
                k = next((i for i, l in enumerate(ans) if PIG_WORKSHEET.match(l['text'])), None)
                if k is None:  # case studies run several sentences: end the question at its '?' when there is one
                    k = next((i + 1 for i, l in enumerate(ans[:12]) if re.search(r'[?？]$', l['text'])), None) or \
                        next((i + 1 for i, l in enumerate(ans[:6]) if re.search(r'[.]$', l['text'])), 1)
                q = re.sub(r'(\w)- (\w)', r'\1\2', re.sub(r'\s+', ' ', ' '.join(l['text'] for l in ans[:k]))).strip()
                a = pig_answer_text(ans[k:], '')
            else:
                extra = pig_answer_text(ans, q)
                a = (a + '\n\n' + extra).strip() if a and len(a) > 40 else extra
        if len(a) < 3:
            continue
        cards.append(dict(source=source, section=f'{part} Questions', page=e['page'], track='technical', topic=e['topic'],
                          difficulty=judge_difficulty(q, a), question=f'{q}', answer=a))
    return cards


# ---------------------------------------------------------------- format 7: Rosenbaum & Pearl Workbook (questions + answer key)
WB_TOPIC = {1: 'Valuation', 2: 'Valuation', 3: 'DCF', 4: 'Leveraged Buyouts (LBOs)', 5: 'Leveraged Buyouts (LBOs)',
            6: 'Merger Model (M&A)', 7: 'Merger Model (M&A)', 8: 'Equity Capital Markets (ECM)', 9: 'Equity Capital Markets (ECM)'}
WB_NUM = re.compile(r'^(\d{1,3})\)\s+(.*)$')


def wb_render(rows):
    """rows: dicts with x, y, t, table. Body text joins normally; table text (Helvetica) becomes ' | '-joined rows."""
    out, trow, ty = [], [], None

    def flush_table():
        nonlocal trow
        if trow:
            cells = [c for c in sorted(trow, key=lambda c: c['x']) if not (len(c['t']) <= 2 and c['t'].isalpha())]
            if cells and sum(len(c['t']) <= 2 for c in cells) > len(cells) / 2:
                cells = []  # rotated column headers split into single characters
            if cells:
                out.append((' | '.join(c['t'] for c in cells), True))
            trow = []

    for r in rows:
        if r['table']:
            if trow and abs(r['y'] - ty) > 2.5:
                flush_table()
            trow.append(r); ty = r['y']
            continue
        flush_table()
        t = r['t']
        if re.fullmatch(r'_+', t):
            continue
        brk = bool(re.match(r'^([a-h]|[IVX]{1,4}|[A-E])\.\s', t)) or t.startswith('■')
        if t.startswith('■'):
            t = '• ' + t[1:].strip()
        out.append((t, brk))
    flush_table()
    return join_lines(out)


def parse_workbook(pdf, source):
    doc = fitz.open(pdf)
    chap, mode, cur = 0, None, None
    qs, ans = {}, {}
    for pn, page in enumerate(doc):
        items = []
        for b in page.get_text('dict')['blocks']:
            for l in b.get('lines', []):
                sp = [s for s in l['spans'] if s['text'].strip()]
                if not sp:
                    continue
                s0 = sp[0]
                t = ''.join(s['text'] for s in l['spans']).replace('\t', ' ').replace('­', '').strip()
                items.append(dict(x=l['bbox'][0], y=l['bbox'][1], t=re.sub(r'\s+', ' ', t), font=s0['font'], size=s0['size']))
        if any(it['font'].startswith('HelveticaLTStd-Comp') and it['size'] >= 20 for it in items):
            # chapter opener page (big title, questions start here); the intro page has a big title too
            n = next((int(m.group(1)) for it in items for m in [re.fullmatch(r'CHAPTER (\d+)', it['t'])] if m), None)
            chap, mode, cur = (n if n else chap), ('q' if n else None), None
        for it in items:
            m = re.match(r'^CHAPTER (\d+)(?: (QUESTIONS|ANSWERS))?', it['t'])
            if m and it['y'] < 60:
                chap = int(m.group(1))
                if m.group(2):
                    mode = 'q' if m.group(2) == 'QUESTIONS' else 'a'
            if re.match(r'^CHAPTER \d+ ANSWERS AND RATIONALE', it['t']):
                mode = 'a'
        hgt = page.rect.height
        body = [it for it in items if not (re.match(r'HelveticaLTStd-(Cond|Comp)', it['font']) and (it['y'] < 60 or it['y'] > hgt - 75 or it['size'] >= 20))]
        body = [it for it in body if not re.match(r'^CHAPTER \d+', it['t']) and it['t'] != '■']
        body.sort(key=lambda it: (round(it['y']), it['x']))
        for it in body:
            it['table'] = it['font'].startswith('Helvetica')
            m = WB_NUM.match(it['t']) if not it['table'] and it['x'] < 90 else None
            if m and mode in ('q', 'a') and chap:
                store = qs if mode == 'q' else ans
                cur = store[(chap, int(m.group(1)))] = dict(rows=[dict(it, t=m.group(2))], page=pn + 1)
                continue
            if cur is not None and mode in ('q', 'a'):
                cur['rows'].append(it)
        if mode is None:
            cur = None
    cards = []
    for (ch, n), q in sorted(qs.items()):
        a = ans.get((ch, n))
        if not a:
            continue
        qt, at = wb_render(q['rows']), wb_render(a['rows'])
        mc = re.match(r'^([A-E])\.\s', at)
        if mc:  # multiple choice: lead the answer with the letter
            at = f'Answer: {mc.group(1)}. ' + at[3:].strip()
        topic = WB_TOPIC.get(ch, 'Valuation')
        cards.append(dict(source=source, section=f'Chapter {ch}', page=q['page'], track='technical', topic=topic,
                          difficulty=judge_difficulty(qt, at), question=qt.replace('\n\n', '\n'), answer=at))
    return cards


NEW_BOOKS = [  # (file in Books/, source name, parser)
    ('WSMM - The Investment Banking 500 Question Guide (2026).pdf', 'WSMM - 500 Question Guide', parse_wsmm500),
    ('Wall Street Prep - The Red Book.pdf', 'Wall Street Prep - Red Book', parse_redbook),
    ('Pignataro - The Technical Interview Guide to Investment Banking.pdf', 'Pignataro - Technical Interview Guide', parse_pignataro),
    ('Rosenbaum & Pearl - Investment Banking Workbook.pdf', 'Rosenbaum & Pearl - Workbook', parse_workbook),
    ('WSMM - The Ultimate Industrials Banking Recruiting Guide (2026).pdf', 'WSMM - Industrials Banking', parse_wsmm_group),
    ('WSMM - The Ultimate Consumer and Retail Banking Recruiting Guide (2026).pdf', 'WSMM - Consumer and Retail Banking', parse_wsmm_group),
    ('WSMM - The Ultimate Asset Management Recruiting Guide (2026).pdf', 'WSMM - Asset Management', parse_wsmm_group),
    ('WSMM - The Ultimate Stock Pitch Competition Recruiting Guide (2026).pdf', 'WSMM - Stock Pitch Competition', parse_wsmm_group),
]
SKIP_BOOKS = {
    'Wall Street Prep - IB Interview Questions.pdf': 'byte-identical copy of "Wall Street Prep - The Red Book.pdf"',
}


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


def numbers(s):
    return set(re.findall(r'\d+(?:\.\d+)?', s))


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

    for fname, source, fn in NEW_BOOKS:
        pdf = GUIDES / 'Books' / fname
        if not pdf.exists():
            skipped.append((source, f'file not found: Books/{fname}'))
            continue
        cards += fn(pdf, source)
    for fname, why in SKIP_BOOKS.items():
        skipped.append((fname[:-4], why))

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
            nq = numbers(c['question'])
            for i, inter in cand.items():  # same wording with different numbers is a different problem
                if inter / (len(t) + len(ib_tok[i]) - inter) >= 0.8 and numbers(ib[i]['question']) == nq:
                    dup = True
                    break
        c['dup_of_ibvine'] = dup
    # dup_of_guide: the same (or a near-identical, Jaccard >= 0.8) question already appeared earlier in the bank
    g_fp, g_tok, g_num, g_index = set(), [], [], collections.defaultdict(set)
    for c in cards:
        t = tokens(c['question'])
        dup = c['fp'] in g_fp
        if not dup and t:
            cand = collections.Counter()
            for w in t:
                for i in g_index.get(w, ()):
                    cand[i] += 1
            nq = numbers(c['question'])
            dup = any(inter / (len(t) + len(g_tok[i]) - inter) >= 0.8 and g_num[i] == nq for i, inter in cand.items())
        c['dup_of_guide'] = dup
        if not dup:
            g_fp.add(c['fp'])
            for w in t:
                g_index[w].add(len(g_tok))
            g_tok.append(t)
            g_num.append(numbers(c['question']))
    cards = [{k: c[k] for k in COLS} for c in cards]
    return cards, skipped


def write(cards):
    OUT.mkdir(parents=True, exist_ok=True)
    json.dump(cards, open(OUT / 'guide_bank.json', 'w'), indent=1, ensure_ascii=False)

    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    wb = Workbook()
    wb.remove(wb.active)
    widths = dict(id=13, source=24, section=34, page=6, track=11, topic=24, difficulty=10, question=60, answer=90, fp=10, dup_of_ibvine=8, dup_of_guide=8)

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
                      'page INT, track TEXT, topic TEXT, difficulty TEXT, question TEXT, answer TEXT, fp TEXT, dup_of_ibvine INT, dup_of_guide INT);')
    con.executemany('INSERT INTO guides VALUES (?,?,?,?,?,?,?,?,?,?,?,?)',
                    [tuple(int(c[k]) if k.startswith('dup_of') else c[k] for k in COLS) for c in cards])
    con.commit()
    con.close()


def report(cards, skipped, sample):
    print(f'\nGuide Bank: {len(cards)} cards, {sum(c["dup_of_ibvine"] for c in cards)} duplicate an IB Vine card, '
          f'{sum(c["dup_of_guide"] for c in cards)} repeat an earlier Guide Bank card, '
          f'{sum(not c["dup_of_ibvine"] and not c["dup_of_guide"] for c in cards)} unique')
    by = collections.OrderedDict()
    for c in cards:
        by.setdefault(c['source'], []).append(c)
    for src, cs in by.items():
        print(f'  {src:45s} {len(cs):5d}   dup IB Vine {sum(c["dup_of_ibvine"] for c in cs):3d}   dup Guide Bank {sum(c["dup_of_guide"] for c in cs):4d}')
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
