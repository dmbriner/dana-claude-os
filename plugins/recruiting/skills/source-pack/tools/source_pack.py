#!/usr/bin/env python3
"""source_pack.py: download a firm's primary sources into one folder, as PDFs, with an index.

  python3 -I source_pack.py --cik 1113169 --ticker TROW --firm "T. Rowe Price" [--years 3] [--urls urls.json]
         [--web URL ...] [--out DIR] [--no-sec] [--dry-run]

SEC part (automatic, from EDGAR): 10-K (or 20-F for foreign filers; their 6-Ks are skipped), 10-Q, earnings 8-Ks with their EX-99 exhibits,
other 8-Ks (leadership, M&A, Reg FD) with exhibits, proxy statements (DEF 14A), annual
reports to shareholders (ARS). Every filing document is saved as a PDF.

Web part: urls.json is a list of {"url", "folder", "title", "date"?}. PDFs are downloaded
as they are; web pages are printed to PDF with headless Chrome (the header and footer show
the source URL and print date). --web URL adds single pages to "10 Saved Pages".

Files that already exist are skipped, so re-running only adds what's new. The script writes
"00 Index.html" (clickable, grouped by folder) and "00 Index.csv" in the output folder.
Default output: <career_root>/Firms & Organizations/<Firm>/Sources (career_root from private/profile.json).
"""
import argparse, csv, datetime as dt, html, json, os, re, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

SEC_UA = "dana-claude-os source-pack/1.0 (personal research)"
WEB_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
SEC_FOLDERS = {"10-K": "01 SEC Filings/10-K Annual Reports", "20-F": "01 SEC Filings/20-F Annual Reports", "10-Q": "01 SEC Filings/10-Q Quarterly Reports",
               "8-K earnings": "01 SEC Filings/8-K Earnings Releases", "8-K": "01 SEC Filings/8-K Other Events",
               "DEF 14A": "01 SEC Filings/Proxy Statements", "ARS": "01 SEC Filings/Annual Report to Shareholders"}
ITEM_NAMES = {"1.01": "Material Agreement", "2.01": "Acquisition", "2.02": "Earnings", "2.06": "Impairment", "5.02": "Leadership Change",
              "5.07": "Shareholder Vote", "7.01": "Reg FD", "8.01": "Other Event"}


def repo_root():
    p = Path(__file__).resolve()
    for q in [p] + list(p.parents):
        if (q / ".claude-plugin" / "marketplace.json").exists():
            return q
    return None


def get(url, ua=SEC_UA, binary=False):
    req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept-Encoding": "identity"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data, ctype = r.read(), r.headers.get("Content-Type", "")
    if "sec.gov" in url:
        time.sleep(0.15)  # stay well under SEC's 10 requests/second
    return (data, ctype) if binary else data.decode("utf-8", "replace")


def safe(s, n=90):
    s = re.sub(r'[\\/:*?"<>|\n\r\t]+', " ", s).strip()
    return re.sub(r"\s+", " ", s)[:n].strip()


def chrome_pdf(url, out, ua, budget):
    with tempfile.TemporaryDirectory() as prof:
        cmd = [CHROME, "--headless=new", "--disable-gpu", f"--user-data-dir={prof}", f"--user-agent={ua}",
               f"--virtual-time-budget={budget}", "--window-size=1280,2000", f"--print-to-pdf={out}", url]
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)
    return out.exists() and out.stat().st_size > 2000


def looks_blocked(path):
    """A printed 'Access Denied' or empty page is tiny or contains the block text."""
    try:
        import pypdf  # optional
        t = "".join(p.extract_text() or "" for p in pypdf.PdfReader(str(path)).pages[:1])
        return len(t.strip()) < 40 or "Access Denied" in t
    except Exception:
        return path.stat().st_size < 15000


# ---------------- SEC ----------------
def chrome_dom(url, ua=SEC_UA):
    """Page HTML via headless Chrome. www.sec.gov refuses plain scripts without a contact email in the
    User-Agent (SEC fair-access policy) but serves browsers; data.sec.gov JSON works with urllib."""
    with tempfile.TemporaryDirectory() as prof:
        r = subprocess.run([CHROME, "--headless=new", "--disable-gpu", f"--user-data-dir={prof}",
                            f"--user-agent={ua}", "--dump-dom", url],
                           capture_output=True, text=True, timeout=120)
    time.sleep(0.15)
    return r.stdout


def company(cik):
    sub = json.loads(get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json"))
    return sub["name"], sub.get("tickers") or []


def filings(cik):
    sub = json.loads(get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json"))
    rows = []
    blocks = [sub["filings"]["recent"]] + [json.loads(get("https://data.sec.gov/submissions/" + f["name"]))
                                          for f in sub["filings"].get("files", [])]
    for r in blocks:
        for i in range(len(r["form"])):
            rows.append({k: r[k][i] for k in ("form", "filingDate", "reportDate", "accessionNumber",
                                               "primaryDocument", "items")})
    return rows


def exhibits(cik, acc):
    """(name, type, description) for every EX-99 document in a filing, from the filing index page."""
    nod = acc.replace("-", "")
    page = chrome_dom(f"https://www.sec.gov/Archives/edgar/data/{cik}/{nod}/{acc}-index.htm")
    out = []
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S):
        cells = [re.sub(r"<[^>]+>", "", c).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
        link = re.search(r'href="([^"]+)"', row)
        if len(cells) >= 4 and link and cells[3].upper().startswith("EX-99"):
            out.append((link.group(1).split("/")[-1], cells[3].upper(), cells[1]))
    return out


def plan_sec(cik, tk, years, include_other_8k=True):
    cutoff = (dt.date.today() - dt.timedelta(days=365 * years + 45)).isoformat()
    items, rows = [], filings(cik)
    base = f"https://www.sec.gov/Archives/edgar/data/{cik}"
    n10k = 0
    for f in rows:  # newest first
        form, date, acc, doc, its = f["form"], f["filingDate"], f["accessionNumber"], f["primaryDocument"], f["items"] or ""
        nod, period = acc.replace("-", ""), f["reportDate"] or date
        if form in ("10-K", "20-F") and n10k < years:  # 20-F = annual report of a foreign filer
            n10k += 1
            items.append(dict(folder=SEC_FOLDERS[form], url=f"{base}/{nod}/{doc}", date=date,
                              name=f"{date}_{tk}_{form}_FY{period[:4]}", title=f"{form} for fiscal {period[:4]}"))
        elif date < cutoff:
            continue
        elif form == "10-Q":
            items.append(dict(folder=SEC_FOLDERS["10-Q"], url=f"{base}/{nod}/{doc}", date=date,
                              name=f"{date}_{tk}_10-Q_{period}", title=f"10-Q, quarter ended {period}"))
        elif form in ("DEF 14A", "ARS"):
            items.append(dict(folder=SEC_FOLDERS[form], url=f"{base}/{nod}/{doc}", date=date,
                              name=f"{date}_{tk}_{form.replace(' ', '')}", title=f"{form} filed {date}"))
        elif form == "8-K":
            codes = [c.strip() for c in its.split(",") if c.strip() and c.strip() != "9.01"]
            if not codes or set(codes) <= {"5.03", "3.03"}:
                continue  # exhibit-only or charter/preferred-stock housekeeping filings
            earn = "2.02" in codes
            if not earn and not include_other_8k:
                continue
            label = "Earnings" if earn else "-".join(ITEM_NAMES.get(c, c) for c in codes) or "8-K"
            folder = SEC_FOLDERS["8-K earnings" if earn else "8-K"]
            items.append(dict(folder=folder, url=f"{base}/{nod}/{doc}", date=date,
                              name=f"{date}_{tk}_8-K_{safe(label, 40)}", title=f"8-K ({', '.join(codes)}) filed {date}"))
            for name, typ, desc in exhibits(cik, acc):
                num = (re.search(r"99[.\d]*", desc + " " + typ) or re.search(r"99", "99")).group(0)
                items.append(dict(folder=folder, url=f"{base}/{nod}/{name}", date=date,
                                  name=f"{date}_{tk}_8-K_{safe(label, 40)}_Exhibit {num}",
                                  title=f"Exhibit {num} to 8-K ({label}) filed {date}"))
    return items


# ---------------- run ----------------
def fetch(item, root, dry):
    folder = root / item["folder"]
    url = item["url"]
    is_pdf_url = url.lower().split("?")[0].endswith(".pdf")
    target = folder / (safe(item["name"], 120) + ".pdf")
    if target.exists():
        return "kept", target
    if dry:
        return "planned", target
    folder.mkdir(parents=True, exist_ok=True)
    sec = "www.sec.gov" in url
    ua = SEC_UA if sec else WEB_UA
    try:
        if not is_pdf_url and not sec:  # some links serve a PDF without a .pdf name (e.g. ADV brochures)
            try:
                data, ctype = get(url, ua, binary=True)
                if data.startswith(b"%PDF") or "pdf" in ctype.lower():
                    is_pdf_url = True
            except Exception:
                pass
        if is_pdf_url:
            if sec:
                ok = chrome_pdf(url, target, ua, 3000)  # www.sec.gov serves browsers only
                return ("saved" if ok else "failed"), target
            data, ctype = get(url, ua, binary=True)
            if not data.startswith(b"%PDF"):
                return "blocked (not a PDF)", target
            target.write_bytes(data)
        else:
            ok = chrome_pdf(url, target, ua, 3000 if sec else 15000)
            if not ok:
                return "failed", target
            if not sec and looks_blocked(target):
                target.unlink()
                return "blocked (site refused automated access)", target
        return "saved", target
    except Exception as e:
        return f"failed ({type(e).__name__}: {str(e)[:80]})", target


def write_index(root, firm, log):
    rows = sorted(log, key=lambda r: (r["folder"], r["date"] or ""), reverse=False)
    with open(root / "00 Index.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["folder", "file", "title", "date", "status", "source_url"])
        for r in rows:
            w.writerow([r["folder"], r["file"], r["title"], r["date"], r["status"], r["url"]])
    parts = [f"<!doctype html><meta charset='utf-8'><title>{html.escape(firm)} sources</title>",
             "<style>body{font:15px -apple-system,Helvetica,sans-serif;max-width:900px;margin:32px auto;padding:0 16px;color:#111}"
             "h1{font-size:22px}h2{font-size:16px;margin-top:28px;border-bottom:1px solid #ddd;padding-bottom:4px}"
             "li{margin:4px 0}.d{color:#666;font-size:13px}.x{color:#a33}</style>",
             f"<h1>{html.escape(firm)}: source pack</h1><p class='d'>Updated {dt.date.today():%b %-d, %Y}. "
             f"{sum(r['status'] in ('saved', 'kept') for r in rows)} files. Each PDF's header and footer show its source URL.</p>"]
    cur = None
    for r in sorted(rows, key=lambda r: (r["folder"], "" if r["date"] is None else r["date"]), reverse=True):
        if r["folder"] != cur:
            if cur is not None:
                parts.append("</ul>")
            cur = r["folder"]
            parts.append(f"<h2>{html.escape(cur)}</h2><ul>")
        src = f" · <a href='{html.escape(r['url'])}'>source</a>"
        if r["status"] in ("saved", "kept"):
            rel = urllib.request.pathname2url(os.path.relpath(r["path"], root))
            parts.append(f"<li><a href='{rel}'>{html.escape(r['title'])}</a> <span class='d'>{r['date'] or ''}{src}</span></li>")
        else:
            parts.append(f"<li class='x'>{html.escape(r['title'])}: {html.escape(r['status'])} <span class='d'>{src}</span></li>")
    parts.append("</ul>")
    (root / "00 Index.html").write_text("\n".join(parts))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ticker", help="used in file names"); ap.add_argument("--cik", type=int, help="EDGAR CIK")
    ap.add_argument("--firm", required=True)
    ap.add_argument("--years", type=int, default=3); ap.add_argument("--urls")
    ap.add_argument("--web", action="append", default=[]); ap.add_argument("--out")
    ap.add_argument("--no-sec", action="store_true"); ap.add_argument("--no-other-8k", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    if a.out:
        root = Path(a.out).expanduser()
    else:
        prof = json.load(open(repo_root() / "private" / "profile.json"))
        root = Path(prof["career_root"]).expanduser() / "Firms & Organizations" / a.firm / "Sources"
    root.mkdir(parents=True, exist_ok=True)

    items = []
    if a.cik and not a.no_sec:
        name, tks = company(a.cik)
        tk = (a.ticker or (tks[0] if tks else "CO")).upper()
        print(f"EDGAR: {name} (CIK {a.cik})", flush=True)
        items += plan_sec(a.cik, tk, a.years, not a.no_other_8k)
    if a.urls:
        for u in json.load(open(a.urls)):
            d = u.get("date") or ""
            items.append(dict(folder=u.get("folder", "10 Saved Pages"), url=u["url"], date=d or None,
                              name=f"{d + '_' if d else ''}{safe(u.get('title') or u['url'], 100)}",
                              title=u.get("title") or u["url"]))
    for w in a.web:
        items.append(dict(folder="10 Saved Pages", url=w, date=None, name=safe(re.sub(r"^https?://", "", w), 100), title=w))

    # merge with the previous index so re-runs keep a complete list
    log, seen = [], set()
    old = root / "00 Index.csv"
    prev = {}
    if old.exists():
        for r in csv.DictReader(open(old)):
            prev[r["source_url"]] = r
    print(f"{len(items)} documents planned -> {root}", flush=True)
    for i, it in enumerate(items, 1):
        if it["url"] in seen:
            continue
        seen.add(it["url"])
        status, path = fetch(it, root, a.dry_run)
        print(f"[{i}/{len(items)}] {status:10} {it['folder']}/{path.name}", flush=True)
        log.append(dict(folder=it["folder"], file=path.name, path=path, title=it["title"], date=it["date"],
                        status=status, url=it["url"]))
    for url, r in prev.items():  # keep earlier rows that weren't re-planned this run
        if url not in seen:
            p = root / r["folder"] / r["file"]
            if r["status"] in ("saved", "kept") and not p.exists():
                continue  # file was deleted or renamed by hand since the last run: drop it from the index
            log.append(dict(folder=r["folder"], file=r["file"], path=p, title=r["title"], date=r["date"] or None,
                            status="kept" if p.exists() else r["status"], url=url))
    if not a.dry_run:
        write_index(root, a.firm, log)
    ok = sum(r["status"] in ("saved", "kept") for r in log)
    bad = [r for r in log if r["status"] not in ("saved", "kept", "planned")]
    print(f"\nDone: {ok} files in {root}" + (f"; {len(bad)} not saved:" if bad else ""))
    for r in bad:
        print(f"  - {r['title']}: {r['status']} ({r['url']})")


if __name__ == "__main__":
    main()
