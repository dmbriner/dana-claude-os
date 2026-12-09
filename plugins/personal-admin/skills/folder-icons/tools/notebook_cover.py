"""Pastel GoodNotes notebook cover: pastel folder-style page, the org's logo
(lifted from its Finder folder icon) in a deep tint, title right under it.
usage: cover.py <icon.png> <brand hex> <title> <subtitle> <out.pdf>"""
import sys, colorsys, io
import numpy as np
from PIL import Image
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

pdfmetrics.registerFont(TTFont('Didot', '/System/Library/Fonts/Supplemental/Didot.ttc', subfontIndex=0))
pdfmetrics.registerFont(TTFont('DidotI', '/System/Library/Fonts/Supplemental/Didot.ttc', subfontIndex=1))
pdfmetrics.registerFont(TTFont('Avenir', '/System/Library/Fonts/Avenir Next.ttc', subfontIndex=7))  # Avenir Next Regular

# Pastels pack palette (sampled from FolderIconBundle/Pastels)
PASTELS = ['8cc3b2', 'c3c5e3', '94cdd0', 'c8e5e7', 'd3b3d0', 'e1c8e0', 'f0c9d3', 'efafc5',
           'b9ddd2', 'f19db5', 'f0a5ac', 'f0e0b2', 'f0cb8d', 'efc09d', 'f0af95', 'd9e6f0',
           'c5e0ef', 'a9d0f0', '8ec6ee', '95a6cf']
CREAM = 'ece4d6'

def rgb(h): return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))

def pick_pastel(brand):
    h, l, s = colorsys.rgb_to_hls(*rgb(brand))
    if s < 0.18 or l < 0.12 and s < 0.5:
        return CREAM
    best, bd = None, 9
    for p in PASTELS:
        ph, pl, ps = colorsys.rgb_to_hls(*rgb(p))
        d = min(abs(ph - h), 1 - abs(ph - h)) + (0.25 if ps < 0.25 else 0)
        if d < bd: best, bd = p, d
    return best

def shade(hexc, l_new, s_mul=0.75):
    h, l, s = colorsys.rgb_to_hls(*rgb(hexc))
    return colorsys.hls_to_rgb(h, l_new, min(1, s * s_mul))

def logo_mask(icon_path):
    a = np.asarray(Image.open(icon_path).convert('RGBA')).astype(float) / 255
    rgbp, al = a[..., :3], a[..., 3]
    H, W = al.shape
    body = rgbp[int(H * .70):int(H * .78), int(W * .2):int(W * .3)].reshape(-1, 3)
    bg = np.median(body, axis=0)
    w = np.ones(3) - bg
    t = np.einsum('ijk,k->ij', rgbp - bg, w) / max(w @ w, 1e-6)
    t = np.clip((t - 0.35) / 0.55, 0, 1) * (al > 0.9)
    t[:int(H * 0.30)] = 0  # skip tab + top highlight
    ys, xs = np.where(t > 0.15)
    t = t[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    return t

def build(icon, brand, title, subtitle, out, tab='NOTES'):
    m = logo_mask(icon)
    base = pick_pastel(brand)
    ink = shade(base, 0.30, 0.55) if base != CREAM else (0.24, 0.22, 0.21)
    img = np.zeros(m.shape + (4,), dtype=np.uint8)
    img[..., :3] = (np.array(ink) * 255).astype(np.uint8)
    img[..., 3] = (m * 255).astype(np.uint8)
    pim = Image.fromarray(img)

    Wp, Hp = 432, 576  # 6 x 8 in, 3:4 like a GoodNotes notebook
    c = canvas.Canvas(out, pagesize=(Wp, Hp))
    c.setTitle(f'{title} cover')
    top = shade(base, min(0.93, colorsys.rgb_to_hls(*rgb(base))[1] + 0.06), 1)
    bot = rgb(base)
    steps = 120
    for i in range(steps):  # soft vertical gradient, lighter at top like the pack
        f = i / (steps - 1)
        c.setFillColorRGB(*[top[k] * (1 - f) + bot[k] * f for k in range(3)])
        c.rect(0, Hp - (i + 1) * Hp / steps, Wp, Hp / steps + 1, stroke=0, fill=1)
    # folder front panel + tab outline in white
    c.setStrokeColorRGB(1, 1, 1, alpha=0.85)
    c.setLineWidth(1.2)
    c.roundRect(22, 22, Wp - 44, Hp - 84, 16, stroke=1, fill=0)
    tw = 120
    p = c.beginPath()
    p.moveTo(22, Hp - 62 - 0)
    p.lineTo(22, Hp - 46); p.curveTo(22, Hp - 38, 26, Hp - 34, 34, Hp - 34)
    p.lineTo(22 + tw - 18, Hp - 34); p.curveTo(22 + tw - 8, Hp - 34, 22 + tw - 4, Hp - 40, 22 + tw, Hp - 46)
    p.lineTo(22 + tw + 6, Hp - 62)
    c.drawPath(p, stroke=1, fill=0)
    c.setFillColorRGB(*ink)
    c.setFont('Avenir', 7.5)
    c.drawCentredString(22 + tw / 2 + 2, Hp - 52, tab, charSpace=2)

    # logo
    lh, lw = m.shape
    maxw, maxh = 230, 130 if lw / lh > 1.6 else 165
    sc = min(maxw / lw, maxh / lh)
    dw, dh = lw * sc, lh * sc
    cy = Hp * 0.56
    buf = io.BytesIO(); pim.save(buf, 'PNG'); buf.seek(0)
    c.drawImage(ImageReader(buf), (Wp - dw) / 2, cy - dh / 2 + 20, dw, dh, mask='auto')
    # title right under the logo
    y = cy - dh / 2 - 22
    if not title:
        y += 22
    size = 26
    while pdfmetrics.stringWidth(title, 'Didot', size) > Wp - 110 and size > 14: size -= 1
    c.setFont('Didot', size)
    if title: c.drawCentredString(Wp / 2, y, title)
    c.setLineWidth(0.6); c.setStrokeColorRGB(*ink)
    c.line(Wp / 2 - 24, y - 14, Wp / 2 + 24, y - 14)
    c.setFont('Avenir', 8.5)
    sub = subtitle.upper()
    c.drawCentredString(Wp / 2, y - 32, sub, charSpace=1.6)
    c.showPage(); c.save()

if __name__ == '__main__':
    a = sys.argv[1:]
    build(a[0], a[1], a[2], a[3], a[4], *(a[5:6]))
