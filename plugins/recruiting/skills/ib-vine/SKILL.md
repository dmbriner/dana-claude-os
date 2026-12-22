---
name: ib-vine
description: Turn IB Vine technical flashcards (ibvine.io/practice) into printable "Problem Set N" PDFs of 10 randomized cards each (question, topic, difficulty, firm or collection, interview details, full answer), never repeating a question Dana already has. Use when Dana says "make more IB Vine problem sets", "pull IB Vine flashcards", "do N more problem sets", or runs /ib-vine [count].
---

# IB Vine problem sets

Output goes to `<career_root>/Technicals/IB Vine Problem Sets/Problem Set N.pdf` (`career_root` is in `private/profile.json`). Every saved set's raw cards are archived in the hidden `Technicals/.data/setNN.json`; that archive is the no-repeat list. Numbering continues after the highest saved set. Sets waiting in `Technicals/` are the stock for the Daily Pack: each morning `routines/daily-pack` moves the lowest-numbered set and its answer key into that day's `Practice/` folder (Dec 6 pack = Set 1). So a missing PDF in `Technicals/` is normal; numbering comes from `.data`. Default is 10 sets unless Dana gives a count; she said "just keep clicking", so don't stop to check in between sets.

Format (notebook look since Dec 16, 2026, via `interview-prep/tools/notebook.py`: pastel graphite spiral-notebook cover with Dana's name, a blank extra-space page after each problem, Notes pages at the end, clickable shaded side tabs per problem + Answers/Notes/Contents that survive GoodNotes import; IB Vine theme is graphite, no green; set files keep plain names `Problem Set N.pdf` and old copies go to `_Earlier Versions/`). Earlier format (restyled Dec 15, 2026 to match the UVIMCO firm sets): the themed booklet printed by `interview-prep/tools/build_qset.py --theme ibvine` (IB Vine asterisk logo on the cover and every running header, sage accent, tinted full-bleed cover, a clickable Contents page and PDF sidebar bookmarks). Base layout: the MATH 383 booklet look. `Problem Set N.pdf` = serif cover page (course line, "Problem Set N", question count, difficulty mix, firms, italic note, Instructions, topic table, "Do not turn page until instructed!"), then one "Question k [Topic · Level]" per page with the running header, the source line in small italics, and ruled writing lines filling the page. The Answer Key is at the BACK of the same PDF (Dana, Dec 15, 2026: "answer keys at the back of every single problem set"); there is no separate Answer Key file any more. Never put an answer next to its question. Every answer shows a **Concise answer** box (2–4 lines to say out loud) and then the **Comprehensive answer**: before building, write a `concise` field into each card in `.data/setNN.json` (from IB Vine's own answer, nothing invented); the builder falls back to the first line only as a safety net. Keep brain teasers. To rebuild an old set: `python3 tools/build_booklet.py .data/setNN.json N <Technicals dir>`.

## Steps

1. **Chrome.** Load the Claude in Chrome tools, open `https://ibvine.io/practice` in a new tab. Dana is logged in. Make sure the switch next to "Card View" reads **Randomized** (click it if it says "Sorted"). Leave the Technicals tab and her filters as they are.
2. **Seed and inject.** Run `python3 tools/seen.py` and paste its output in place of `__SEEN__` in `tools/collector.js`, then run that in `javascript_tool`.
3. **Collect in batches of 40** (4 sets): `__ibvTools.start(40)`, then `await __ibvTools.wait()` until it says `done:true` (each call waits up to 40 s; a JS call over 45 s times out). Start the next batch right after reading this one so the page clicks while you save.
4. **Read** the batch with `get_page_text`: the JSON sits between `IBVDUMP_START` and `IBVDUMP_END`. Write it exactly to a scratchpad file (fix only broken symbols, e.g. lost superscripts → `^2`).
5. **Build:** `python3 tools/split_build.py <batch.json>`. It skips repeats, builds the PDFs and archives the JSON. Fewer than 10 leftover cards wait in `.data/leftover.json` for the next batch.
6. Close the tab and tell Dana which set numbers were added.

## Things that don't work (tried)

- Returning card text straight from `javascript_tool`: output over ~1,000 characters is truncated, and text with `=` or `?` gets blocked as "cookie/query string data". That's why the cards go into a page element and come back through `get_page_text`.
- Posting from the page to a local server: Chrome asks for local-network permission, which must not be approved for Dana. Don't retry it.
- Downloading a file from the page needs Dana's OK each time; skip it.

`tools/build_booklet.py` turns the cards into a set JSON and calls `build_qset.py` (HTML with `tools/booklet.css` + the theme, printed by headless Chrome; PyMuPDF adds the bookmarks). Behavioral sets use the same theme; reprint an old one with `tools/build_behavioral.py --rebuild N [out_dir]`. `tools/build_pdf.py` is the old sans-serif ReportLab layout; only its `classify()` helper is still used. The IB Vine folder already has its icon (black, white asterisk) and a Desktop alias.

## Behaviorals (`/ib-vine behavioral [count]`)

Same site, **Behaviorals** tab (382 questions; Dana's account has it unlocked). Output: `<career_root>/Behaviorals/IB Vine Behavioral Sets/IB Vine Behavioral Set N.pdf` (answer key at the back, concise + comprehensive), 5 questions per set, built with `interview-prep/tools/build_qset.py` (full page of lines per question, source line = firm/round reported). The answer key is IB Vine's "Sample / More Guidance" bullets. No-repeat archive: `Behaviorals/.data/setNN.json`. The Daily Pack moves one behavioral set per day (Dec 13 pack = Set 1).

1. Open the Behaviorals tab, flip "Sorted" to **Randomized**.
2. Seed `tools/collector_behavioral.js` with `python3 tools/seen.py --behavioral` (replace `__SEEN__`), run it in `javascript_tool`, then `__ibvTools.start(50)` and `await __ibvTools.wait()` until done.
3. Read the dump with `get_page_text`, save it to a scratchpad JSON, and drop cards aimed at associates, laterals or career-switchers (managing analysts, "overqualified", subordinates, mission-focused career). Dana is a sophomore recruiting for summer analyst roles.
4. `python3 tools/build_behavioral.py <batch.json>` (shuffles, skips repeats, keeps under-5 leftovers for next time).

