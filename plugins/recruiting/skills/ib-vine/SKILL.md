---
name: ib-vine
description: Keep the local IB Vine Bank (ibvine.io/practice, all ~2,520 questions saved in Career/Technicals/Question Bank/IB Vine Bank/) up to date, and (legacy) print standalone IB Vine sets. Since Dec 22, 2026 Dana's Problem Sets are built on demand by the practice-log skill (next_set.py) from this bank, not prebuilt into the Daily Pack. Use when Dana says "update the IB Vine bank", "check IB Vine for new questions", or explicitly asks for a pure IB Vine set (/ib-vine [technical|markets|behavioral] [count]).
---

# IB Vine problem sets

> **Since Dec 22, 2026:** Dana's sets are built on demand by the `practice-log` skill (`interview-prep/tools/next_set.py`: 6 technical / 2 markets / 2 behavioral, spaced repetition + new questions by priority) into `Career/Technicals/Problem Sets/`. The Daily Pack no longer carries sets, and the unused prebuilt sets were moved to `Career/Technicals/_Retired Prebuilt Sets (2026-12-22)/`. This skill's main job now is refreshing the bank (section "The local bank" below; if the question chunk's file name/hash is unchanged since the last import, nothing was added). Only build standalone IB Vine sets below if Dana explicitly asks for one.

Output goes to `<career_root>/Technicals/IB Vine Problem Sets/Problem Set N.pdf` (`career_root` is in `private/profile.json`). Every saved set's raw cards are archived in the hidden `Technicals/.data/setNN.json`; that archive is the no-repeat list. Numbering continues after the highest saved set. Sets waiting in `Technicals/` are the stock for the Daily Pack: each morning `routines/daily-pack` moves the lowest-numbered set and its answer key into that day's `Practice/` folder (Dec 6 pack = Set 1). So a missing PDF in `Technicals/` is normal; numbering comes from `.data`. Default is 10 sets unless Dana gives a count; she said "just keep clicking", so don't stop to check in between sets.

Format (notebook look since Dec 16, 2026, via `interview-prep/tools/notebook.py`: pastel graphite spiral-notebook cover with Dana's name, a blank extra-space page after each problem, Notes pages at the end, clickable shaded side tabs per problem + Answers/Notes/Contents that survive GoodNotes import; IB Vine theme is graphite, no green; set files keep plain names `Problem Set N.pdf` and old copies go to `_Earlier Versions/`). Earlier format (restyled Dec 15, 2026 to match the UVIMCO firm sets): the themed booklet printed by `interview-prep/tools/build_qset.py --theme ibvine` (IB Vine asterisk logo on the cover and every running header, sage accent, tinted full-bleed cover, a clickable Contents page and PDF sidebar bookmarks). Base layout: the MATH 383 booklet look. `Problem Set N.pdf` = serif cover page (course line, "Problem Set N", question count, difficulty mix, firms, italic note, Instructions, topic table, "Do not turn page until instructed!"), then one "Question k [Topic · Level]" per page with the running header, the source line in small italics, and ruled writing lines filling the page. The Answer Key is at the BACK of the same PDF (Dana, Dec 15, 2026: "answer keys at the back of every single problem set"); there is no separate Answer Key file any more. Never put an answer next to its question. Every answer shows a **Concise answer** box (2–4 lines to say out loud) and then the **Comprehensive answer**: before building, write a `concise` field into each card in `.data/setNN.json` (from IB Vine's own answer, nothing invented); the builder falls back to the first line only as a safety net. Keep brain teasers. To rebuild an old set: `python3 tools/build_booklet.py .data/setNN.json N <Technicals dir>`.

## The local bank (since Dec 21, 2026)

Every IB Vine question (technicals, Market Knowledge and behaviorals, with topic, difficulty, firm reported, round and the full answer) is saved in `<career_root>/Technicals/Question Bank/IB Vine Bank/` as `ibvine_bank.json` and `IB Vine Bank.xlsx`, plus the `ibvine` table in `question_bank.db`. Each card has a `track` (technical, markets, behavioral) and `in_set` (which set already used it). Sets are built from this bank, so Chrome is only needed to refresh it.

**Build sets:** `python3 tools/from_bank.py technical|markets|behavioral [count]` (default 10 sets). It draws unused cards at random and calls `split_build.py` (technical; `--markets` for markets) or `build_behavioral.py`. Before a technical or markets build, write a `concise` field into each new card in `.data/setNN.json` (2-4 lines from IB Vine's own answer, nothing invented) and rebuild with `build_booklet.py ... [--markets]`, as the format section says. Markets sets go to `Technicals/IB Vine Markets Sets/IB Vine Markets Set N.pdf` (archive `.data/` there). Technicals and markets share one no-repeat list; technical sets built from now on hold no Market Knowledge cards. When a track runs out, tell Dana and say how many are left (IB Vine had 148 Market Knowledge questions on Dec 21, 2026; 45 were already used inside Problem Sets 2-49).

**Refresh the bank (when IB Vine adds questions):**
1. Load the Claude in Chrome tools, open `https://ibvine.io/practice` in a new tab (Dana is logged in), and find the practice bundle: run `performance.getEntriesByType('resource').filter(e=>e.name.includes('/_next/static/chunks')).sort((a,b)=>b.decodedBodySize-a.decodedBodySize).slice(0,3).map(e=>e.name)` in `javascript_tool`. The biggest chunk (about 3 MB) holds every `{question, answer, type, difficulty, bank, ...}` object.
2. `curl` that chunk URL into an empty scratchpad folder. Never run it: `tools/parse_bundle.js` only parses it (acorn + acorn-walk installed with npm into a separate scratchpad folder): `node tools/parse_bundle.js <acorn dir> <chunk.js> > cards.json`.
3. `python3 tools/import_bank.py cards.json` rewrites the bank and reports what is new. Then rebuild the Question Bank.

**Old way (fallback only):** clicking cards with `tools/collector.js` / `collector_behavioral.js` + `seen.py`, then `split_build.py` / `build_behavioral.py` on the dump. Use it only if the bundle format changes.

## Things that don't work (tried)

- Returning card text straight from `javascript_tool`: output over ~1,000 characters is truncated, and text with `=` or `?` gets blocked as "cookie/query string data". That's why the cards go into a page element and come back through `get_page_text`.
- Posting from the page to a local server: Chrome asks for local-network permission, which must not be approved for Dana. Don't retry it.
- Downloading a file from the page needs Dana's OK each time; skip it.

`tools/build_booklet.py` turns the cards into a set JSON and calls `build_qset.py` (HTML with `tools/booklet.css` + the theme, printed by headless Chrome; PyMuPDF adds the bookmarks). Behavioral sets use the same theme; reprint an old one with `tools/build_behavioral.py --rebuild N [out_dir]`. `tools/build_pdf.py` is the old sans-serif ReportLab layout; only its `classify()` helper is still used. The IB Vine folder already has its icon (black, white asterisk) and a Desktop alias.

## Behaviorals (`/ib-vine behavioral [count]`): now `from_bank.py behavioral`; the click-through steps below are the fallback

Same site, **Behaviorals** tab (382 questions; Dana's account has it unlocked). Output: `<career_root>/Behaviorals/IB Vine Behavioral Sets/IB Vine Behavioral Set N.pdf` (answer key at the back, concise + comprehensive), 5 questions per set, built with `interview-prep/tools/build_qset.py` (full page of lines per question, source line = firm/round reported). The answer key is IB Vine's "Sample / More Guidance" bullets. No-repeat archive: `Behaviorals/.data/setNN.json`. The Daily Pack moves one behavioral set per day (Dec 13 pack = Set 1).

1. Open the Behaviorals tab, flip "Sorted" to **Randomized**.
2. Seed `tools/collector_behavioral.js` with `python3 tools/seen.py --behavioral` (replace `__SEEN__`), run it in `javascript_tool`, then `__ibvTools.start(50)` and `await __ibvTools.wait()` until done.
3. Read the dump with `get_page_text`, save it to a scratchpad JSON, and drop cards aimed at associates, laterals or career-switchers (managing analysts, "overqualified", subordinates, mission-focused career). Dana is a sophomore recruiting for summer analyst roles. (`from_bank.py` applies the same filter.)
4. `python3 tools/build_behavioral.py <batch.json>` (shuffles, skips repeats, keeps under-5 leftovers for next time).


## After Dana does a set

She reports what she got right, wrong and shaky; log it with the `practice-log` skill. Don't build a follow-up set unless she asks for a practice set (Dana, Dec 21, 2026).
