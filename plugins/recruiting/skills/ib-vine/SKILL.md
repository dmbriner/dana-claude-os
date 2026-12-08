---
name: ib-vine
description: Turn IB Vine technical flashcards (ibvine.io/practice) into printable "Problem Set N" PDFs of 10 randomized cards each (question, topic, difficulty, firm or collection, interview details, full answer), never repeating a question Dana already has. Use when Dana says "make more IB Vine problem sets", "pull IB Vine flashcards", "do N more problem sets", or runs /ib-vine [count].
---

# IB Vine problem sets

Output goes to `<career_root>/Platforms/IB Vine/Technicals/Problem Set N.pdf` (`career_root` is in `private/profile.json`). Every saved set's raw cards are archived in the hidden `Technicals/.data/setNN.json`; that archive is the no-repeat list. Numbering continues after the highest saved set. Default is 10 sets unless Dana gives a count; she said "just keep clicking", so don't stop to check in between sets.

Format (updated Dec 8, 2026): a contents table on page 1; then one question per page (question in bold, the shaded box with topic, difficulty, reported in / collection, interview details, New) with ruled lines filling the rest of the page so Dana can write her answer; then an **Answer Key** section at the back with every answer. Never put an answer next to its question. Keep brain teasers.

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

PDFs are built with reportlab (`tools/build_pdf.py`, Arial from macOS). The IB Vine folder already has its icon (black, white asterisk) and a Desktop alias.
