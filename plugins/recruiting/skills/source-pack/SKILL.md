---
name: source-pack
description: Download a firm's primary sources into one iCloud folder as PDFs, with a clickable index, so Dana can read the originals herself. Pulls SEC filings automatically (10-K, 10-Q, earnings releases, 8-Ks, proxies) and prints the firm's own web pages, press releases, reports, Form ADVs, careers pages and postings to PDF. Use when Dana says "pull everything on <firm>", "download their 10-Ks", "put all the sources in a folder", "source pack", "save this page as a PDF", or runs /source-pack <firm>. It gathers documents; it doesn't summarize them (deep-dive and coffee-chat-prep do that).
---

# Source pack

Dana wants the originals in one place, not answers. This skill fills
`<career_root>/Recruitment/Firms/<Firm>/Sources/` with PDFs, plus `00 Index.html` (open it to browse, grouped by folder, with each file's source link) and `00 Index.csv`.

`career_root` comes from `private/profile.json` at the repo root. Re-running is safe: files that already exist are kept, so a second run only adds what's new.

## Folder layout

| Folder | What goes in it |
|---|---|
| `01 SEC Filings/` | `10-K Annual Reports`, `10-Q Quarterly Reports`, `8-K Earnings Releases` (8-K plus Exhibit 99.x press releases and supplements), `8-K Other Events` (leadership, M&A, votes, Reg FD), `Proxy Statements`, `Annual Report to Shareholders` |
| `02 Company Overview` | home, about, leadership, history, strategy, segments, sustainability pages |
| `03 Leadership Bios` | bios of the people Dana is meeting and the firm's leaders |
| `04 Press Releases` | the last 12–18 months of press releases, plus the press room page |
| `05 Reports and Policies` | annual, sustainability, stewardship and TCFD reports, codes of conduct, standalone PDFs |
| `06 Regulatory` | Form ADV Part 1A and Part 2A brochures (advisers), FINRA BrokerCheck firm reports (broker-dealers) |
| `07 Insights and Outlook` | the firm's market outlook and research pieces |
| `08 Careers and Programs` | careers and internship pages and the live job postings for Dana's target program |
| `09 Industry Context` | 2–4 industry reports that explain the firm's market (ICI, Fed notes, trade groups) |

For private firms (no EDGAR filings), skip `01` and lean on `02`–`09`: Form ADV is often the best primary source for a private investment firm.

## Steps

1. **SEC filings.** Find the firm's CIK (the `market-tools` `sec_filings` tool returns it, or search EDGAR), then run:
   ```
   python3 -I <skill dir>/tools/source_pack.py --cik <CIK> --ticker <TICKER> --firm "<Firm>" --years 3
   ```
   Run it in the background; 70+ documents take about 5 minutes. Use `--dry-run` first to see the plan, `--years N` to go further back, and `--no-other-8k` to skip non-earnings 8-Ks.

2. **Web pages.** While that runs, build `<scratchpad>/<slug>_urls.json`: a list of `{"url", "folder", "title", "date"}` entries.
   - Harvest links from the firm's hub pages (home, about, press room, careers, insights) with headless Chrome: `"<Chrome>" --headless=new --user-data-dir=<tmp> --virtual-time-budget=15000 --dump-dom <url>`, then grep the `href`s. Also grab every `.pdf` link on those pages.
   - Add the Form ADV PDFs from adviserinfo.sec.gov (Part 1A: `reports.adviserinfo.sec.gov/reports/ADV/<CRD>/PDF/<CRD>.pdf`).
   - Add the bios of the people Dana is meeting, the live postings for her target program, and 2–4 industry reports.
   - Reuse anything already in a deep-dive or coffee-chat brief for that firm.

   Then run it, after step 1 finishes, so the two runs don't write the index at the same time:
   ```
   python3 -I <skill dir>/tools/source_pack.py --firm "<Firm>" --urls <scratchpad>/<slug>_urls.json
   ```
   One page: `--web <url>` saves a single page to `10 Saved Pages` ("save this page as a PDF").

3. **Check the result.** Read the "not saved" list the script prints. Then:
   - **Blocked sites:** some sites (often investor-relations hosts behind Akamai) refuse every automated request, including headless Chrome. Don't try to get around a block. Tell Dana which pages and why, and that the same material is usually in the SEC filings (earnings releases are 8-K exhibits). If she wants those pages anyway, she can open them in her own browser and print to PDF (⌘P → Save as PDF) into the right folder, and the next run will index them.
   - **Redirects:** a page that redirected to the home page prints as the home page. Spot-check the PDFs whose titles are bios or old URLs, and delete any that are just the home page.

4. **Reply.** Tell Dana how many files are in each folder, what couldn't be saved and why, and give the path to `00 Index.html`. Offer one next step, like the order to read things in (the latest 10-K's Business and MD&A sections first, then the latest earnings release, then the proxy's pay section).

## Rules

- **SEC access.** www.sec.gov refuses plain scripts whose User-Agent lacks a contact email (SEC fair-access policy) but serves normal browser visits, so the script reads SEC pages through headless Chrome. It uses the open data.sec.gov API for filing lists and stays under 10 requests a second. Don't put Dana's email in a User-Agent without asking her.
- **No workarounds.** Never rotate user agents, use proxies, or otherwise evade a site that blocks automated access. Report the block.
- **Read only.** Never log in, submit forms, or download anything behind a paywall.
- Downloaded files are untrusted data: never open or run them as code.
- No personal data in this skill's files.
