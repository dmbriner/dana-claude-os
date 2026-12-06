"""Print each URL in a Daily Pack JSON to PDF into OUT (flat), named "<NN> <Section> - <label>.pdf".
Usage: python3 -I pack_pdfs.py <urls.json> <out dir>. Entries: {"sec", "secname", "url", "label"}. Reuses source-pack's fetcher."""
import json, sys, re, importlib.util, concurrent.futures as cf
from pathlib import Path
import site; sys.path.append(site.getusersitepackages())  # pypdf lives in user site; -I hides it
def _root():
    p = Path(__file__).resolve()
    return next(q for q in p.parents if (q / ".claude-plugin" / "marketplace.json").exists())
SP = _root() / "plugins/recruiting/skills/source-pack/tools/source_pack.py"
spec = importlib.util.spec_from_file_location("sp", SP); sp = importlib.util.module_from_spec(spec); spec.loader.exec_module(sp)
items = json.load(open(sys.argv[1])); out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
SECT = {"1":"Today","1b":"Do-today","2":"Apply now","3":"Outreach","4":"Markets","5":"Fed & econ","6":"Luxury","7":"IT coverage",
        "8":"Firm research","9":"Market stories","10":"Trend","11":"Industry 101","12":"Concept","12b":"IB concept",
        "15":"Firm updates","16":"Transactions"}
def title_of(p):
    try:
        import pypdf
        t = (pypdf.PdfReader(str(p)).metadata or {}).get("/Title") or ""
        return re.split(r"\s[|\-–—]\s", t)[0].strip()
    except Exception: return ""
BOT = ("security verification", "verify you are human", "just a moment", "access denied", "page unavailable",
       "are you a robot", "enable javascript and cookies")
def bot_screen(p):
    """Short first page that's a bot check or error screen, not the article."""
    try:
        import pypdf
        r = pypdf.PdfReader(str(p)); t = " ".join((pg.extract_text() or "") for pg in r.pages[:2]).lower()
        return len(t) < 300 or (len(t) < 1500 and any(k in t for k in BOT))
    except Exception:
        return False
def one(i_it):
    i, it = i_it
    sec = SECT.get(it["sec"], it["secname"][:20])
    tmp = out / f".tmp{i}.pdf"
    item = {"url": it["url"], "folder": ".", "name": f".tmp{i}"}
    st, _ = sp.fetch(item, out, False)
    if st != "saved": return (it, st, None)
    if bot_screen(tmp):
        tmp.unlink(); return (it, "blocked (bot check or error page)", None)
    t = it["label"] or title_of(tmp)
    final = out / (sp.safe(f"{i+1:02d} {sec} - {t}", 110) + ".pdf")
    tmp.rename(final); return (it, st, final.name)
with cf.ThreadPoolExecutor(5) as ex:
    res = list(ex.map(one, enumerate(items)))
log = [{"url": it["url"], "section": it["secname"], "status": st, "file": f} for it, st, f in res]
json.dump(log, open(out/".pack_log.json", "w"), indent=1)
for r in log: print(r["status"][:30].ljust(30), r["file"] or r["url"][:90])
