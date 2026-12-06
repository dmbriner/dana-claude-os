"""Save each URL in a Daily Pack JSON as a clean, reader-mode PDF in OUT (flat), named "<NN> <Section> - <label>.pdf".

Usage: python3 -I pack_pdfs.py <urls.json> <out dir>
Entries: {"sec", "secname", "url", "label"}.

Web pages are not screenshotted. Headless Chrome renders the page (so JavaScript sites work),
trafilatura pulls out just the article (title, source, author, date, text, tables), and the
result is printed as a plain, readable PDF. No menus, ads, cookie banners or video players,
which is also what NotebookLM reads best. Links that are already PDFs are saved as-is.
Pages where no real article text comes out (bot checks, paywalls, error pages) are reported
as "blocked" and nothing is saved, so the caller can find the story somewhere else.
"""
import concurrent.futures as cf, html, json, re, site, subprocess, sys, tempfile, urllib.request
from pathlib import Path
sys.path.append(site.getusersitepackages())  # trafilatura and pypdf live in user site; -I hides it
import warnings; warnings.filterwarnings("ignore")
import trafilatura

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
SECT = {"1": "Today", "4": "Markets", "5": "Fed & econ", "6": "Luxury", "7": "Coverage", "8": "Research",
        "9": "Market stories", "10": "Trend", "11": "Industry 101", "12": "Concept", "12b": "IB concept",
        "15": "Firm news", "16": "Deals"}
BOT = ("security verification", "verify you are human", "just a moment", "access denied", "page unavailable",
       "are you a robot", "enable javascript and cookies", "subscribe to continue", "to continue reading")
MIN_CHARS = 700
CSS = """body{font-family:Georgia,'Times New Roman',serif;font-size:12pt;line-height:1.55;color:#111;max-width:6.6in;margin:auto}
h1{font-family:-apple-system,Helvetica,Arial,sans-serif;font-size:20pt;line-height:1.2;margin:0 0 6px}
.meta{font-family:-apple-system,Helvetica,Arial,sans-serif;font-size:9.5pt;color:#555;border-bottom:1px solid #ccc;padding-bottom:8px;margin-bottom:14px}
.meta a{color:#555;word-break:break-all}h2,h3,h4{font-family:-apple-system,Helvetica,Arial,sans-serif;margin:18px 0 6px}
table{border-collapse:collapse;margin:10px 0;font-size:10pt}td,th{border:1px solid #bbb;padding:3px 6px}
img,video,iframe,svg{display:none}pre{white-space:pre-wrap;font-size:9.5pt;font-family:Menlo,monospace}@page{margin:0.75in}"""


def safe(s, n=110):
    s = re.sub(r'[\\/:*?"<>|\n\r\t]+', " ", s).strip()
    return re.sub(r"\s+", " ", s)[:n].strip()


def chrome_dom(url, budget=12000):
    with tempfile.TemporaryDirectory() as prof:
        r = subprocess.run([CHROME, "--headless=new", "--disable-gpu", f"--user-data-dir={prof}", f"--user-agent={UA}",
                            f"--virtual-time-budget={budget}", "--dump-dom", url],
                           capture_output=True, text=True, timeout=150)
    return r.stdout


def print_pdf(html_path, out):
    with tempfile.TemporaryDirectory() as prof:
        subprocess.run([CHROME, "--headless=new", "--disable-gpu", f"--user-data-dir={prof}", "--no-pdf-header-footer",
                        f"--print-to-pdf={out}", html_path.as_uri()],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
    return out.exists() and out.stat().st_size > 2000


def article(url, budget=12000):
    """(title, meta line, body html) or None if no real article text."""
    dom = chrome_dom(url, budget)
    if not dom:
        return None
    body = trafilatura.extract(dom, url=url, output_format="html", include_tables=True, include_links=False,
                               include_images=False, include_comments=False, favor_recall=True)
    text = trafilatura.extract(dom, url=url, include_tables=True, include_comments=False, favor_recall=True) or ""
    low = text.lower()
    if len(text) < MIN_CHARS or (len(text) < 2500 and any(k in low for k in BOT)):
        return None
    md = trafilatura.extract_metadata(dom, default_url=url)
    title = (md.title if md and md.title else "") or url
    bits = [b for b in [md.sitename if md else None, md.author if md else None, md.date if md else None] if b]
    meta = " · ".join(html.escape(b) for b in bits)
    body = re.sub(r"</?(html|body)[^>]*>", "", body or "").strip()
    body = re.sub(r"<h1>.*?</h1>", "", body or "", count=1, flags=re.S)  # title is printed above
    if len(re.sub(r"<[^>]+>", "", body).strip()) < 0.6 * len(text):  # HTML output lost text (e.g. <pre> pages)
        body = "".join(f"<p>{html.escape(line)}</p>" for line in text.split("\n") if line.strip())
    return title, meta, body


def one(i_it, out):
    i, it = i_it
    sec = SECT.get(it.get("sec", ""), (it.get("secname") or "Source")[:20])
    url = it["url"]
    final = out / (safe(f"{i + 1:02d} {sec} - {it.get('label') or url}") + ".pdf")
    if final.exists():
        return it, "kept", final.name
    try:
        if url.lower().split("?")[0].endswith(".pdf"):
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            data = urllib.request.urlopen(req, timeout=60).read()
            if not data.startswith(b"%PDF"):
                return it, "blocked (not a PDF)", None
            final.write_bytes(data)
            return it, "saved (original PDF)", final.name
        a = article(url)
        if not a:  # slow pages: one retry with a longer load time
            a = article(url, 30000)
        if not a:
            return it, "blocked (no article text: bot check, paywall or error page)", None
        title, meta, body = a
        doc = (f'<!doctype html><html><head><meta charset="utf-8"><title>{html.escape(title)}</title><style>{CSS}</style></head>'
               f'<body><h1>{html.escape(title)}</h1><div class="meta">{meta}<br><a href="{html.escape(url)}">{html.escape(url)}</a>'
               f'</div>{body}</body></html>')
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.html"
            p.write_text(doc, encoding="utf-8")
            ok = print_pdf(p, final)
        return it, ("saved" if ok else "failed (print)"), final.name if ok else None
    except Exception as e:
        return it, f"failed ({type(e).__name__}: {str(e)[:80]})", None


def main():
    items = json.load(open(sys.argv[1]))
    out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
    with cf.ThreadPoolExecutor(5) as ex:
        res = list(ex.map(lambda x: one(x, out), enumerate(items)))
    for it, st, f in res:
        print(st[:60].ljust(60), f or it["url"][:100])


if __name__ == "__main__":
    main()
