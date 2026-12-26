# Dana's Claude OS

This repo (`~/dana-claude-os`, GitHub `dmbriner/dana-claude-os`) holds every skill, agent, plugin, and MCP server Dana has built. This file is linked to `~/.claude/CLAUDE.md`, so it loads in every session.

## Which tool handles what

Check this table before doing a task by hand.

| Request | Use | Plugin |
|---|---|---|
| Cover letter, tailored resume, application packet | `cover-letter` skill | recruiting |
| Fill out an online application | `apply-online` skill | recruiting |
| Prep for a coffee chat or call | `coffee-chat-prep` skill | recruiting |
| Look up a person or their deals; where to search (Krugman Insights, BrokerCheck, EDGAR…) | `research-sources` skill | recruiting |
| Deep dive on a firm, person, panel, or deal: interactive dossier + Notion + Word + email (/deep-dive) | `deep-dive` skill → `person-`, `firm-`, `deal-`, `market-researcher`, then `interview-coach` + `fact-checker` agents | recruiting |
| Firm research: one exhaustive linked HTML on a firm + group (business model, how groups work together, who originates, deals, people, every assumption), from the firm's source folder (/firm-research) | `firm-research` skill → `firm-`, `deal-`, `person-researcher` agents | recruiting |
| Daily markets pack for NotebookLM (markets only, plus a Brand Watch section that reads and updates `Career/Resale & Rental Business/06 Brand Watch/Brand Watch.xlsx`): brief + every source as a clean PDF + podcast guide (no quiz, drills or practice sets since 2026-12-22; sets are on demand via `practice-log`), built at 6am on the Mac; short email (rebuild by hand: `routines/daily-pack/run.sh --force`) | `routines/daily-pack` (launchd `com.dana.daily-pack`) | routines |
| Daily TheRealReal check in Dana's logged-in Chrome: reads the "Secondaries: …" saved searches newest first, captures new listings word for word, rechecks every tracked listing (price / sold / removed), imports into lux2nd and rebuilds `Resale Tracker.xlsx`; 5:30 AM, read-only, 250-page cap, stops at any bot check (run by hand: `routines/trr-check/run.sh --force`) | `routines/trr-check` (launchd `com.dana.trr-check`) + `~/luxury-secondaries/tools/trr_capture` | routines |
| Pull a firm's primary sources into one folder as PDFs: 10-Ks, 10-Qs, earnings releases, proxies, press releases, reports, Form ADV, careers pages, any web page → PDF (/source-pack) | `source-pack` skill | recruiting |
| Interview prep: firm, deals, technicals, behaviorals, mock interview | `interview-prep` skill | recruiting |
| Question Bank: every question from every problem set (IB Vine, Daily Pack practice, firm prep) deduped into one local SQLite + Excel database, sorted by category (`Career/Technicals/Question Bank/`; rebuild: `python3 plugins/recruiting/skills/interview-prep/tools/build_question_bank.py`) | `interview-prep` tools | recruiting |
| IB Vine Bank: all ~2,520 IB Vine questions saved locally (`Career/Technicals/Question Bank/IB Vine Bank/`), refreshed from ibvine.io; legacy standalone IB Vine sets only on request (/ib-vine) | `ib-vine` skill | recruiting |
| "Make my next set": Problem Set N on demand (20 Qs: 14 technical / 2 math / 2 markets / 2 behavioral; primers on repeat misses; spaced repetition of misses + ≥4 new questions ranked by how often interviews ask them, core before obscure, Advanced with back-to-basics after a miss, behavioral must-knows first; pools = IB Vine Bank + Guide Bank (M&I, 400Q, WSMM 500 + group guides, WSP Red Book, Pignataro, R&P Workbook) + UNC Finance Terminal reported questions), and log results (right / wrong / shaky), weak spots, what's due, what gets asked most | `practice-log` skill (`next_set.py`, `practice_log.py`) | recruiting |
| Event email → Career & Finance calendar | `add-event` skill | recruiting |
| Networking / cold outreach email draft (Kenan-Flagler Mail) | `outreach-email` skill | recruiting |
| Daily outreach audit: what I actually sent vs. offered times, top people to email today, drafts rebuilt, list emailed to me (/outreach-audit) | `outreach-audit` skill | recruiting |
| Recruiting prep, technicals, personal finance (general) | `career-finance` agent | recruiting |
| Check email, triage, draft a reply | `email-assistant` skill | personal-admin |
| When am I free, offer times, calendar holds | `scheduling` skill | personal-admin |
| Brain dump, plan my day, focus blocks, wrap up my day | `plan-my-day` skill | personal-admin |
| Missed blocks, "I'm behind", redo my day (catch-up + replan legwork) | `day-planner` agent (draft → apply), called by `plan-my-day` | personal-admin |
| Park a tangent to come back to (/side-note) | `side-note` skill + `side-note` agent (Haiku, background) | personal-admin |
| Show all parked side notes (/open-threads) | `open-threads` skill | personal-admin |
| Make a PDF: scan photos of pages, convert Office/iWork/Markdown, merge, make searchable (/make-pdf) | `make-pdf` skill | personal-admin |
| Custom Finder folder icons: brand-color folder + the real logo in white, for firms, schools and aliases; pastel GoodNotes notebook-cover PDFs per firm and UNC course (/folder-icons) | `folder-icons` skill | personal-admin |
| Organize files, general life admin | `personal-admin` agent | personal-admin |
| ITC note, model, screen, earnings update | `itc-researcher` agent + ITC skills | itc-research |
| Review a research draft | `itc-reviewer` agent | itc-research |
| Source check: verify every number in a model/note, trace to primary sources | `source-check` skill | itc-research |
| Alpha Phi academics work | `alpha-phi` agent | involvement |
| Coursework, assignments | `academics` agent | academics |
| "What do I keep doing by hand?" | `workflow-miner` agent | workflow-miner |
| Live job postings, Fed, FRED, Treasury, news | `career-tools` MCP | mcp/career-tools |
| Quotes, price history, SEC filings | `market-tools` MCP | mcp/market-tools |

## Shared brain

All skills read the same private context, so none of them starts cold. It lives in `private/` at the repo root: `profile.json` (Notion IDs, calendar IDs, paths), `story.md` (background and talking points), and the email voice and learned-edits files. `private/` is git-ignored and actually lives in iCloud (`Personal/Claude/Assistant Private`). See `docs/BRAIN.md`.

## Rules for changing this repo

- **Every new skill, agent, or plugin goes here**, whether it was made in Claude Code or Cowork. File it under the right `plugins/<area>/` (skills in `skills/<name>/SKILL.md`, agents in `agents/<name>.md`), add a row to the table above, then commit and push.
- **Plugins by other people that Dana keeps** are linked, never copied: add an entry to `.claude-plugin/marketplace.json` with a `git-subdir` or `url` source pointing to the original repo, and a row in `docs/STACK.md`. Names starting with `claude-` aren't allowed there, so list those in STACK.md only. When Dana turns a plugin off, move it to the "Turned off" list in STACK.md.
- A new area of life gets a new plugin: make `plugins/<area>/.claude-plugin/plugin.json` and add it to `.claude-plugin/marketplace.json`.
- Skills are symlinked into `~/.claude/skills/<name>`, so edits take effect right away.
- **No personal data in tracked files**: no emails, phone numbers, Notion or calendar IDs, or other people's names. Put those in `private/profile.json` and point to them. Run `git grep -nE '@[a-z0-9-]+\.(com|edu)|[0-9a-f]{32}'` before every commit.
- Scripts find the repo root by walking up to `.claude-plugin/marketplace.json`, so they survive folder moves.
- Commit with the noreply email already set in the repo's git config.
