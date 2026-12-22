---
name: practice-log
description: Log Dana's results after a practice set (what she got right, wrong, and shaky, and what she didn't understand) and, only when she asks, build a review set from her weak spots with spaced repetition. Use when Dana says "I got 3 and 7 wrong on Problem Set 24", "here are my results", "log this", "I was shaky on…", "what am I weak on", "what's due", or "make me a practice set" / "give me another set" / "quiz me on what I've missed". Covers all three tracks: technical, markets, behavioral.
---

# Practice log and review sets

Dana's system since Dec 21, 2026: every Daily Pack carries three fresh IB Vine sets (Problem Set N, IB Vine Markets Set N, IB Vine Behavioral Set N; see the `ib-vine` skill). After a set she tells you how it went. **You log it and stop.** No follow-up set unless she asks for a practice set. Daily sets stay 100% fresh IB Vine; repeats only appear in review sets she asks for.

Tool: `plugins/recruiting/skills/interview-prep/tools/practice_log.py` (results live in the `scores` table of `Career/Technicals/Question Bank/question_bank.db`, which rebuilds never drop).

## 1. Logging results ("Problem Set 24: missed 3 and 7, shaky on 5")

1. Work out the exact set name as it appears in the Question Bank: `Problem Set N`, `IB Vine Markets Set N`, `IB Vine Behavioral Set N`, or a review set's name. If the set isn't in the bank yet, run `build_question_bank.py` first.
2. Read the questions she named (`sqlite3 ... "select a.qnum, q.question, q.answer from appearances a join questions q using(id) where source_set='<set>'"`) so you can tag each miss with a short **concept** (e.g. "LBO free cash flow", "Deferred taxes: NOLs", "Beta limitations") and a **note** on what she actually didn't get, in her words where she gave them. Reuse concept names already in the log (`practice_log.py weak`) so patterns group.
3. Write a results JSON in the scratchpad and run `python3 practice_log.py log <file>`. Format is in the script's docstring. Use `"rest": "right"` when she says the others were right; if she only reports misses and doesn't say, ask once whether the rest were right.
   - **right:** she got it. **wrong:** missed or blank. **shaky:** right but unsure, or she says it felt uncomfortable.
   - Questions from outside the bank (asked in chat, a paywalled IB Vine card she pastes, a guide) go in `adhoc` with the question, the answer, the track and the source.
4. Reply in 2-4 lines: what was logged, the concept for each miss, and when each comes back (`practice_log.py due --all`). Do **not** build anything else, and don't offer a follow-up set.

## 2. "Make me a practice set"

Ask which track if it isn't clear (technical, markets, behavioral). One track per set, at most 10 questions; if one concept dominates, keep the set on that topic (see memory: max 10, one topic each).

1. `python3 practice_log.py review --track <track>` gives:
   - `repeats`: questions due again (exact repeats; a miss returns after 3 days, shaky after 4; then 7 and 14 days after each right answer; cleared after 3 rights in a row). Use them word for word.
   - `weak_concepts`: concepts with the most misses. Fill the `new_angle_slots` with **new** questions on those concepts, in this order:
     1. Unused IB Vine cards on the same topic: `Career/Technicals/Question Bank/IB Vine Bank/ibvine_bank.json` (cards with an empty `in_set`; match on `topic` and on keywords in the question). Using one in a review set is fine: save the review set's JSON in `Technicals/Review Sets/.data/<set name>.json` (keep the card's exact text in `q`, or in `ibvine_question` if you reword `q`), and `from_bank.py`, `split_build.py` and `seen.py` skip it via `common.review_used()`. Problem Sets already built before the review set aren't affected, since review cards are drawn only from unused ones.
     2. Dana's Mergers & Inquisitions guides in `Career/Technicals/Guides/Mergers & Inquiries/` (and the other `Guides/` folders): take a question from the guide or build one from its worked example. Cite the guide and page.
     3. The web, if the first two don't cover it: a reputable source (WSP, M&I site, Investopedia for definitions, company filings for numbers). Save each cited page as a PDF in `Sources/<set name>/` next to the booklet, per the problem-set style.
2. Name it `<Track> Review Set N` (first one: Technical Review Set 1, Dec 21, 2026) (N = 1 + the highest existing review set of that track) and build it with `interview-prep/tools/build_qset.py <json> "<career_root>/Technicals/Review Sets" --theme daily` (answer key at the back; each answer has a concise box plus the full answer; a repeat keeps IB Vine's answer, a new-angle question gets a full worked answer that explains *why*). Each question's `hint` says where it came from: "Repeat: missed in Problem Set 15 Q8 on Dec 20" or "New angle on LBO free cash flow · M&I LBO guide p. 14".
3. Run `build_question_bank.py`, then add a Notion task for the set (see memory: practice sheets → Notion tasks).
4. Tell Dana the file, how many repeats vs. new-angle questions, and which concepts it targets. When she reports results on it, log them like any other set: the repeats count toward their original questions.

## 3. Status questions

- "What am I weak on?" → `practice_log.py weak [--track T]`, summarize the top 5 concepts with counts.
- "What's due?" → `practice_log.py due [--track T]`.
- "What did I get on Problem Set 15?" → `practice_log.py history "Problem Set 15"`.

## History

On Dec 21, 2026 the old miss-driven follow-up booklets (PS11, PS14, PS15, Accounting Concepts, Loan Yield/DTL/DTA, Markets & Indicators 9 follow-ups) were moved to `Career/Technicals/_Retired Follow-Ups (2026-12-21)/`, and the misses Dana originally reported (PS11 and both worksheets on Dec 16, PS14 on Dec 19, PS15 on Dec 20) were logged here instead, so they come back through review sets.
