# Daily Pack (NotebookLM podcast)

Replaces the long Daily Recruiting Brief email. Every morning at 6:00 (or at the next wake) the Mac runs Claude headless on `daily-pack.md`, which does the same research as the old cloud routine and saves it as a folder Dana drags into NotebookLM:

```
Career & Finance/Daily Packs/<YYYY-MM-DD Weekday>/
  00 Podcast Guide - <day>.pdf     instructions for NotebookLM's hosts + a Customize prompt to paste
  01 Daily Brief - <day>.pdf       the full brief (all sections, worked examples, quiz + answers)
  01 Daily Brief.html              kept so the next run can apply the no-repeats rule
  Sources/NN <Section> - <title>.pdf   every article and page the brief cites (max 45)
```

A short email (same subject, so the quiz-reply coach still works) says the pack is ready, with the Customize prompt, today's 30 seconds, the do-today checklist, Apply now, and the quiz.

| File | What it does |
|---|---|
| `daily-pack.md` | The prompt template (placeholders filled from `private/profile.json` by `../render.py`) |
| `install.sh` | Renders the prompt into `~/Library/Application Support/dana-daily-pack/` and installs `com.dana.daily-pack` (launchd). Re-run after any edit. |
| `run.sh` | What launchd runs. `run.sh --force` rebuilds today's pack by hand. Logs: `~/Library/Logs/daily-pack/` |
| `pack_pdfs.py` | Prints a list of URLs to PDF (reuses source-pack's fetcher), drops bot-check pages |
| `html2pdf.sh` | Prints a local HTML file to PDF with headless Chrome |

The guide example the prompt models on lives in `private/daily-pack-guide-example.html` (it names real people), and install.sh copies it into the cache because launchd jobs can't read `private/` in iCloud.

Sites that refuse automated access (bls.gov, Business Wire, some Cloudflare-protected news sites) are skipped; the brief still carries their numbers.
