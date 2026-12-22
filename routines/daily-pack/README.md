# Daily Markets Pack (NotebookLM podcast)

Replaces the long Daily Recruiting Brief email. Every morning at 6:00 (or at the next wake) the Mac runs Claude headless on `daily-pack.md`, which researches markets only (prices, movers, Fed and data, rates/credit/FX, earnings, luxury and consumer, research, firm news, deals, "Then vs. now" (today's biggest macro question compared with past episodes, with a sourced call that later briefs grade), a trend, Industry 101, a concept, an IB concept, the week ahead) and saves it as a folder Dana drags into NotebookLM:

```
Career/Daily Packs/<YYYY-MM-DD Weekday>/
  00 Podcast Guide - <day>.pdf     instructions for NotebookLM's hosts + a Customize prompt to paste
  01 Daily Brief - <day>.pdf       the full brief (all sections, worked examples)
  01 Daily Brief.html              kept so the next run can apply the no-repeats rule
  Sources/NN <Section> - <title>.pdf   every article and page the brief cites (max 45)
  Practice/   not for NotebookLM: the next IB Vine Problem Set, IB Vine Markets Set and IB Vine Behavioral Set (moved in from their stock folders), and anything waiting in Daily Packs/_Up Next, each with its answer key
```

A short email says the pack is ready, with the Customize prompt, today's 60 seconds, Brand Watch, TRR, and the question text of today's three IB Vine sets. Since 2026-12-21 there is no market quiz and no news-based drill (Markets & Indicators, Daily Brief Recall); all practice is IB Vine (see `plugins/recruiting/skills/practice-log`). No recruiting, networking, or school content; job postings are covered by `posting-alerts`.

| File | What it does |
|---|---|
| `daily-pack.md` | The prompt template (placeholders filled from `private/profile.json` by `../render.py`) |
| `install.sh` | Renders the prompt into `~/Library/Application Support/dana-daily-pack/` and installs `com.dana.daily-pack` (launchd). Re-run after any edit. |
| `run.sh` | What launchd runs. `run.sh --force` rebuilds today's pack by hand. Logs: `~/Library/Logs/daily-pack/` |
| `pack_pdfs.py` | Saves each URL as a clean reader-mode PDF (headless Chrome + trafilatura: article text only, no menus/ads/popups); reports blocked pages |
| `html2pdf.sh` | Prints a local HTML file to PDF with headless Chrome |

The guide example the prompt models on lives in `private/daily-pack-guide-example.html` (it names real people), and install.sh copies it into the cache because launchd jobs can't read `private/` in iCloud.

Needs `python3 -m pip install --user trafilatura pypdf`. Sites that refuse automated access (Business Wire, some Cloudflare-protected news sites) are skipped; the brief still carries their numbers.

**Extra practice Dana asks for** (follow-ups, worksheets, club sets, a quiz, etc.): build it in the problem-set style and save it to `Career/Technicals/<topic>/`, not to the pack. Only the routine sets (IB Vine Problem Set N, IB Vine Markets Set N, IB Vine Behavioral Set N) live in the pack's `Practice/`. Review sets built from Dana's logged misses come from the `practice-log` skill. `_Up Next` is still emptied into `Practice/` each morning but should normally be empty.
