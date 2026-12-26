---
name: practice-log
description: Dana's practice system. Build her next Problem Set on demand (20 questions: 14 technical, 2 math, 2 markets, 2 behavioral; spaced repetition of her misses + new questions picked by what interviews ask most), and log her results after each set (right, wrong, shaky, and what she didn't understand). Use when Dana says "make my next set", "give me a problem set", "make me a practice set", "I got 3 and 7 wrong on Problem Set 24", "here are my results", "log this", "I was shaky on…", "what am I weak on", "what's due", or "what gets asked most".
---

# Practice system (since Dec 22, 2026)

Sets are built **only when Dana asks**, never ahead of time, and no longer ride in the Daily Pack. Every set mixes review and new questions based on her logged results. After a set she tells you how it went; **you log it and stop** (no follow-up set unless she asks for her next one).

Tools in `plugins/recruiting/skills/interview-prep/tools/`:
- `next_set.py`: plans and builds the next Problem Set.
- `practice_log.py`: logs results and runs the spaced-repetition schedule. Results live in the `scores` table of `Career/Technicals/Question Bank/question_bank.db`, which rebuilds never drop.

## 1. "Make my next set"

1. Run `python3 next_set.py plan`. Add `--firm X` / `--group "<IB Vine topic>"` for an interview Dana just mentioned; standing boosts live in `Career/Technicals/Question Bank/practice_config.json` (keep it current when interviews change). `--debug` shows the ranked candidates.
   - It writes `Career/Technicals/Problem Sets/.data/Problem Set N.json` (N continues from 18) and prints the 10 picks.
   - **Each set has 20 questions (Dana, 2026-12-26): 14 technical, 2 math, 2 markets, 2 behavioral**, one page each, section tabs. Technical: up to 5 repeats, up to 2 back-to-basics, up to 4 follow-ups (newest first, they keep their slots), 3+ new-territory, rest new. Always **at least 4 new ones**:
     - **Repeats:** questions she missed (back after 3 days) or was shaky on (back after 4 days). Then 7 and 14 days after each right answer; cleared after 3 rights in a row. Weak, frequently asked types go first.
     - **Back-to-basics:** at most 1 per set. After a technical miss since the last set, one Basic card on the same topic, then the topic goes back to Advanced.
     - **Follow-ups:** bank cards queued from questions Dana asked while logging (`follow_ups.json`, see step 2.4) come first among new questions, max 2 per set.
     - **New:** priority order. Dana's rules:
       - Foundational and frequently asked first: question type frequency from IB Vine reports × banks, plus near-duplicates across banks; `next_set.py freq` prints the table.
       - Core six topics before group-specific (REPE, FIG…) unless an interview boost applies.
       - Mostly Advanced (Basic only for a topic she has never practiced), and least-practiced topics get a lift.
       - Behavioral must-knows first, in this order: failure, tell me about yourself / resume walk, why banking, strengths/weaknesses, why this firm, leadership, teamwork, what bankers do. They return 21+ days after a right answer.
   - **Skips and pins (`practice_config.json`, Dana 2026-12-23):** `exclude_patterns` / `exclude_qids` are never picked (she's not recruiting for tech: no tech-banking questions). "N/A" in her results = add the qid to `exclude_qids`, don't log it. "Ask me this in K sets" = log it, then add `{"qid", "set": current+K, "note"}` to `scheduled`: it (and look-alike behaviorals) is held until that set, then forced in. `plan --debug` only prints; it never saves.
   - **New territory (Dana, 2026-12-23):** every set keeps 2 technical + 1 markets slot for questions unrelated to anything she has done or asked (TF-IDF similarity < 0.25 to every logged question and the follow-up queue), picked at random from the top-ranked. So technical = up to 2 repeats, ≤1 back-to-basics, follow-ups, 2 new territory. Reworded copies of done questions (similarity ≥ 0.6) and behavioral types done in the last 21 days are skipped.
   - **Math = 2 real questions (Dana, 2026-12-26; replaced the Math Facts page she kept skipping):** brain teasers never take a slot. Two math questions come from `Question Bank/math_facts.json` (problems with numbers only, one tied to a recent miss, none from the last 2 sets). **Rewrite each into a proper multi-part problem** with a worked answer; the drill line is only the seed. Add to that file when a formula comes up.
   - **"New" = never logged.** Questions from sets she never reported on count as new. Questions in the last 3 sets she hasn't reported yet are held back.
   - Pools:
     - IB Vine Bank: `Question Bank/IB Vine Bank/ibvine_bank.json`, all ~2,520 cards.
     - Guide Bank: `Question Bank/Guide Bank/guide_bank.json`, built by `import_guides.py`. ~3,080 unique cards from the M&I guides, the 400 Question Guide, the WSMM 500 Question Guide and its Industrials / Consumer Retail / Asset Management / Stock Pitch guides, the WSP Red Book, Pignataro, and the Rosenbaum & Pearl Workbook. Cards flagged `dup_of_ibvine` / `dup_of_guide` are skipped.
     - UFS Bank: `Question Bank/UFS Bank/ufs_bank.json`, built by `import_ufs.py`. 755 questions UNC students reported on the UNC Finance Society Terminal, with firm, group, round and office but **no answers**. Each UNC report counts like a bank report, and these cards get a small boost because they come from Dana's own pipeline.
       - To refresh: open uncfinance.com/terminal/interviews in Dana's Chrome. The cards are the children of the `div.p-4.space-y-3` list; each card's leaf texts are [firm, · group, concept, round, office, question]. Ask Dana before saving the JSON as a download, then run `import_ufs.py <file>`.
2. Sanity-check the picks. Swap a question if it's clearly off: duplicates, stale data like "what's X's stock price today", or associate-only questions. Edit the JSON and keep `qid`/`track`/`kind`.
3. **UNC Terminal cards** (`needs_answer: true`) come without an answer: write a full worked answer, and reword a terse question so it stands alone ("Which of the 3 will produce the highest valuation?" → name the 3 methods). `build` refuses empty answers.
3b. **Primers on questions she keeps missing (Dana, 2026-12-26: "if i keep getting stuff wrong ... put some more context in the question / do some explaining").** The plan flags `needs_primer: true` on any repeat or back-to-basics card whose question was missed before, or whose concept has 2+ misses, and lists her `past_notes`. Write a `primer`: 3–6 lines printed in a "Before you answer" box under the question. Teach the idea she was missing (the why, a tiny example or the framework), aimed at her notes, without giving the answer away word for word. `build` refuses an empty primer.
4. **Write a `concise` answer for every question.**
   - Technical: 2–4 lines to say out loud. Expand the `answer` when the source answer is thin or doesn't explain *why*.
   - **Behavioral and markets: write what makes a strong response, never a script for Dana (Dana, 2026-12-23).**
     - `concise`: the 3–5 things a strong answer does.
     - `answer`: what the interviewer is testing → what makes a strong answer → what makes a weak answer. For markets, add facts to have ready, sourced.
     - Lead with the bank's own guidance when it exists: the IB Vine Behaviorals checklist, the WSP Red Book or M&I criteria. Any generic sample shows the shape only.
     - Don't write her stories into it. At most one line pointing to her own guide ("Your scripted version is in Behavioral Questions to Know, Part 1").
5. Run `python3 next_set.py build "<json>"`. It builds `Problem Set N (date).pdf` in `Career/Technicals/Problem Sets/` (Missoni notebook look, answer key at the back: the cover is the next of Dana's four Missoni chevron prints, sunset → ocean → blush → woven, from `Problem Sets/.data/covers/`, with a corner tag "No. N · Made <date>"; no IB or ibvine logo; tabs are the print's colors as pastel clear glass; each question shows its source's logo in a pill and an "Asked at" row of the firms that reported it, from the logo library `Question Bank/Logos/` filled by `fetch_logos.py`. A set planned before this look: `python3 next_set.py backfill "<json>"`) and rebuilds the Question Bank.
6. Add a Notion Tasks row: "Practice: Problem Set N", Do Date = Deadline = today. See memory: practice sheets → Notion tasks.
7. Tell Dana the file and a one-line mix: repeats / back-to-basics / new, and the topics.

## 2. Logging results ("Problem Set 30: missed 3 and 7, shaky on 5")

1. Exact set name as in the Question Bank: `Problem Set N`, or an older `IB Vine Markets Set N` / `IB Vine Behavioral Set N` / `Technical Review Set N`. If it's missing, run `build_question_bank.py` first.
2. Read the questions (`sqlite3 … "select a.qnum, q.question from appearances a join questions q using(id) where source_set='<set>'"`). Tag each miss with a short **concept**, reusing names from `practice_log.py weak` so patterns group. Add a **note** on what she didn't get, in her words.
3. Write a results JSON in the scratchpad and run `python3 practice_log.py log <file>` (format in the script's docstring).
   - **right:** she got it. **wrong:** missed, blank, or only part right. **shaky:** right but unsure, or she disliked how she said it.
   - If she only reports misses, ask once whether the rest were right.
   - Questions from outside the bank go in `adhoc`.
4. **Her own questions → follow-up queue (Dana, 2026-12-23).** When she asks a question while reporting ("is there ever a time X reduces EV but not equity value?", "would you ever use levered FCF in a DCF?"):
   - Answer it in the reply.
   - Run `python3 next_set.py followup "<her question>"` to see the best-matching bank cards. Try a second, more specific wording if the matches are loose.
   - Pick the 1–3 cards that really test the idea and queue them: `python3 next_set.py followup "<her question>" --set "Problem Set N" --qid ID --qid ID`.
   - Queued cards go ahead of every other new question (max 2 per set) and drop off once she logs them. `followup list` shows the queue.
   - Tell her which cards were queued.
5. Reply briefly: what was logged, the concept per miss, and when each comes back. Explain anything she asks about. Don't build a set unless she asks.

## 3. Status questions

- "What am I weak on?" → `practice_log.py weak [--track T]`
- "What's due?" → `practice_log.py due [--track T]`
- "What did I get on Problem Set 15?" → `practice_log.py history "Problem Set 15"`
- "What gets asked most?" → `next_set.py freq`

## History

- **Dec 21, 2026:** the miss-driven follow-up booklets were retired to `Career/Technicals/_Retired Follow-Ups (2026-12-21)/`, and Dana's original misses were logged here instead.
- **Dec 22, 2026:** the prebuilt IB Vine sets (Problem Sets 18–50, Markets Sets 2–10, Behavioral Sets 11–29) were moved to `Career/Technicals/_Retired Prebuilt Sets (2026-12-22)/` and the Daily Pack stopped carrying sets. Problem Set 17 (and Markets Set 1, Behavioral Set 10) were the last pack sets. Technical Review Set 1 was the only standalone review set; review is now built into every Problem Set.
