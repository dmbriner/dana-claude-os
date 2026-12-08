"""Build an IB Vine problem-set PDF from a JSON list of cards.
usage: build_pdf.py <cards.json> <set_number> <out.pdf>"""
import json, sys, re, datetime
from xml.sax.saxutils import escape
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (BaseDocTemplate, PageTemplate, Frame, Paragraph, Spacer,
                                Table, TableStyle, KeepTogether, CondPageBreak, PageBreak)
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

SUP = '/System/Library/Fonts/Supplemental/'
pdfmetrics.registerFont(TTFont('Arial', SUP + 'Arial.ttf'))
pdfmetrics.registerFont(TTFont('Arial-Bold', SUP + 'Arial Bold.ttf'))
pdfmetrics.registerFont(TTFont('Arial-Italic', SUP + 'Arial Italic.ttf'))
pdfmetrics.registerFont(TTFont('Arial-BoldItalic', SUP + 'Arial Bold Italic.ttf'))
from reportlab.lib.fonts import addMapping
addMapping('Arial', 0, 0, 'Arial'); addMapping('Arial', 1, 0, 'Arial-Bold')
addMapping('Arial', 0, 1, 'Arial-Italic'); addMapping('Arial', 1, 1, 'Arial-BoldItalic')

GREEN = colors.HexColor('#1F6F43'); INK = colors.HexColor('#1A1A1A')
MUTED = colors.HexColor('#6B6B6B'); RULE = colors.HexColor('#D9D9D9'); TINT = colors.HexColor('#F3F7F4')

S = {
 'title': ParagraphStyle('t', fontName='Arial-Bold', fontSize=20, leading=24, textColor=INK),
 'sub': ParagraphStyle('s', fontName='Arial', fontSize=9.5, leading=13, textColor=MUTED),
 'num': ParagraphStyle('n', fontName='Arial-Bold', fontSize=9, leading=11, textColor=GREEN),
 'q': ParagraphStyle('q', fontName='Arial-Bold', fontSize=11.5, leading=15, textColor=INK, spaceAfter=2),
 'meta_k': ParagraphStyle('mk', fontName='Arial-Bold', fontSize=8, leading=10, textColor=MUTED),
 'meta_v': ParagraphStyle('mv', fontName='Arial', fontSize=8.5, leading=10.5, textColor=INK),
 'alabel': ParagraphStyle('al', fontName='Arial-Bold', fontSize=8, leading=10, textColor=GREEN, spaceBefore=6, spaceAfter=2),
 'a': ParagraphStyle('a', fontName='Arial', fontSize=10, leading=13.5, textColor=INK, spaceAfter=4),
 'li': ParagraphStyle('li', fontName='Arial', fontSize=10, leading=13.5, textColor=INK, leftIndent=14, bulletIndent=3, spaceAfter=2),
 'li2': ParagraphStyle('li2', fontName='Arial', fontSize=10, leading=13.5, textColor=INK, leftIndent=28, bulletIndent=17, spaceAfter=2),
 'aq': ParagraphStyle('aq', fontName='Arial-Bold', fontSize=10, leading=13, textColor=MUTED),
 'idx': ParagraphStyle('ix', fontName='Arial', fontSize=9, leading=12, textColor=INK),
}
LINE_GAP = 0.3*inch  # ruled answer space: one question per page, lines fill the page
DIFF = {'Basic', 'Advanced', 'Mastery'}

def inline(t):
    t = escape(t)
    t = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', t)
    t = re.sub(r'(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])', r'<i>\1</i>', t)
    return t

def classify(chips):
    c = list(chips); m = {'new': False, 'source': '', 'collection': '', 'details': '', 'topic': '', 'difficulty': ''}
    if c and c[0] == 'New': m['new'] = True; c = c[1:]
    if c and c[-1] in DIFF: m['difficulty'] = c.pop()
    if c: m['topic'] = c.pop()
    if c:
        first = c.pop(0)
        r = re.match(r'Reported in (.+?) Interview$', first)
        if r: m['source'] = r.group(1)
        else: m['collection'] = first
    if c: m['details'] = ', '.join(c)
    return m

def answer_flow(text):
    out = []
    for block in re.split(r'\n\s*\n', text.strip()):
        for line in block.split('\n'):
            if not line.strip(): continue
            mm = re.match(r'^(\s*)(-|\d+\.)\s+(.*)$', line)
            if mm:
                lvl2 = len(mm.group(1)) >= 2
                bullet = '•' if mm.group(2) == '-' else mm.group(2)
                out.append(Paragraph(inline(mm.group(3)), S['li2' if lvl2 else 'li'], bulletText=bullet))
            elif re.match(r'^\|.*\|$', line.strip()):
                out.append(Paragraph(inline(line.strip().strip('|').replace('|', '   |   ')), S['a']))
            else:
                out.append(Paragraph(inline(line.strip()), S['a']))
    return out

def meta_table(m):
    rows = [('Topic', m['topic'] or '—'), ('Difficulty', m['difficulty'] or '—')]
    if m['source']: rows.append(('Reported in', m['source'] + ' interview'))
    if m['collection']: rows.append(('Collection', m['collection']))
    if m['details']: rows.append(('Interview details', m['details']))
    if m['new']: rows.append(('Status', 'New question'))
    cells, row = [], []
    for k, v in rows:
        row += [Paragraph(k.upper(), S['meta_k']), Paragraph(escape(v), S['meta_v'])]
        if len(row) == 4: cells.append(row); row = []
    if row: cells.append(row + [''] * (4 - len(row)))
    t = Table(cells, colWidths=[0.95*inch, 2.4*inch, 1.05*inch, 2.6*inch])
    t.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, -1), TINT), ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('LEFTPADDING', (0, 0), (-1, -1), 6), ('RIGHTPADDING', (0, 0), (-1, -1), 4),
        ('TOPPADDING', (0, 0), (-1, -1), 3), ('BOTTOMPADDING', (0, 0), (-1, -1), 3)]))
    return t

def build(cards, n, out):
    today = datetime.date.today().strftime('%B %-d, %Y')
    def footer(c, d):
        c.saveState(); c.setFont('Arial', 8); c.setFillColor(MUTED)
        c.drawString(0.75*inch, 0.5*inch, f'IB Vine · Problem Set {n} · Technicals')
        c.drawRightString(letter[0]-0.75*inch, 0.5*inch, f'Page {d.page}')
        c.setStrokeColor(GREEN); c.setLineWidth(2); c.line(0.75*inch, letter[1]-0.55*inch, letter[0]-0.75*inch, letter[1]-0.55*inch)
        c.restoreState()
    doc = BaseDocTemplate(out, pagesize=letter, title=f'IB Vine Problem Set {n}', author='IB Vine practice export',
                          leftMargin=0.75*inch, rightMargin=0.75*inch, topMargin=0.75*inch, bottomMargin=0.8*inch)
    doc.addPageTemplates([PageTemplate('p', [Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id='f')], onPage=footer)])
    st = [Paragraph(f'Problem Set {n}', S['title']), Spacer(1, 3),
          Paragraph(f'IB Vine Technicals · {len(cards)} randomized flashcards · pulled {today} from ibvine.io/practice', S['sub']), Spacer(1, 10)]
    metas = [classify(c['chips']) for c in cards]
    idx = [[Paragraph('<b>#</b>', S['idx']), Paragraph('<b>Question</b>', S['idx']), Paragraph('<b>Topic</b>', S['idx']), Paragraph('<b>Level</b>', S['idx'])]]
    for i, (c, m) in enumerate(zip(cards, metas), 1):
        q = c['question'].replace('\n', ' ')
        idx.append([Paragraph(str(i), S['idx']), Paragraph(escape(q[:110] + ('…' if len(q) > 110 else '')), S['idx']),
                    Paragraph(escape(m['topic']), S['idx']), Paragraph(escape(m['difficulty']), S['idx'])])
    t = Table(idx, colWidths=[0.35*inch, 4.1*inch, 1.65*inch, 0.9*inch], repeatRows=1)
    t.setStyle(TableStyle([('LINEBELOW', (0, 0), (-1, 0), 1, GREEN), ('LINEBELOW', (0, 1), (-1, -1), 0.4, RULE),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'), ('TOPPADDING', (0, 0), (-1, -1), 3), ('BOTTOMPADDING', (0, 0), (-1, -1), 3)]))
    st += [t, Spacer(1, 16)]
    # Part 1: questions, each followed by ruled space to work the answer by hand.
    for i, (c, m) in enumerate(zip(cards, metas), 1):
        head = [Paragraph(f'QUESTION {i} OF {len(cards)}', S['num']), Spacer(1, 2)]
        for qp in [p for p in c['question'].split('\n') if p.strip()]:
            head.append(Paragraph(inline(qp.strip()), S['q']))
        head += [Spacer(1, 3), meta_table(m), Spacer(1, 4)]
        used = sum(f.wrap(doc.width, doc.height)[1] for f in head) + 12 + 12  # +frame padding
        nl = max(8, int((doc.height - used) // LINE_GAP) - 1)  # fill the rest of the page with lines
        lines = Table([['']] * nl, colWidths=[doc.width], rowHeights=[LINE_GAP] * nl,
                      style=[('LINEBELOW', (0, 0), (-1, -1), 0.4, RULE)])
        st += [PageBreak(), KeepTogether(head + [lines])]
    # Part 2: answer key at the back.
    st += [PageBreak(), Paragraph('Answer Key', S['title']), Spacer(1, 3),
           Paragraph(f'Problem Set {n} · answers to all {len(cards)} questions', S['sub']), Spacer(1, 12)]
    for i, c in enumerate(cards, 1):
        q = c['question'].replace('\n', ' ')
        head = [Paragraph(f'ANSWER {i} OF {len(cards)}', S['num']), Spacer(1, 2),
                Paragraph(inline(q), S['aq']), Spacer(1, 3)]
        body = answer_flow(c['answer'])
        st += [CondPageBreak(1.2*inch), KeepTogether(head + body[:2])] + body[2:]
        st += [Spacer(1, 6), Table([['']], colWidths=[doc.width], style=[('LINEABOVE', (0, 0), (-1, -1), 0.5, RULE)]), Spacer(1, 6)]
    doc.build(st)

if __name__ == '__main__':
    build(json.load(open(sys.argv[1])), int(sys.argv[2]), sys.argv[3])
