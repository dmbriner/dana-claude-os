---
name: apply-online
description: Fill out an online job application (Workday, Greenhouse, Oleeo/tal.net, Lever) in Chrome for one of Dana's internship applications, using saved answers and the application packet already in the firm's folder. Use when Dana says "apply to <role>", "fill out the application", "open the browser and apply", or "continue the <firm> application".
---

# Fill an online application

Paths are relative to the repo root (this file is `plugins/recruiting/skills/apply-online/SKILL.md`; resolve symlinks to find it).

## 0. Load before touching the browser
- `private/application-answers.md`: every standard answer (contact, eligibility, education, work history), school-picker quirks, and the list of fields that are always Dana's call. **If a form asks something not in this file, ask Dana (AskUserQuestion, batched), then append the answer under "Learned answers".**
**Re-read `application-answers.md` immediately before each form, and again before asking Dana anything.** Other sessions append answers during the day (for example conflict-of-interest and family disclosures), so a copy read earlier in the session can be out of date.
- `private/profile.json`: `career_root` and Notion IDs.
- The packet: `<career_root>/Firms & Organizations/<Firm>/Applications/<Role>/` should hold the tailored resume (.pdf and .docx) and cover letter. If it's missing, run the `cover-letter` skill first.
- The Notion Opportunities row for the role (check whether it's already Submitted, so nothing gets applied to twice).

## 1. Check the resume before uploading
Follow the resume rules in memory (`resume-full-page`): one page, filled to the bottom, matching the Fidelity 11-16-26 layout (10.5 pt, about 1.2 line spacing), with no line holding only one or two words. Export with Word through AppleScript and render to PNG to check. If you change it, back up the old file to `Resumes & Cover Letters/Resumes/Versions` first.

## 2. Browser rules (learned the hard way on Workday)
- Open a new tab, decline non-essential cookies, then use the posting's **Apply** button.
- **Sign-in is Dana's.** Stop at the sign-in page and say so; continue once Dana says they're in. "Use My Last Application" only helps if this tenant has a previous application under the same email.
- **Greenhouse:** choose dropdown options with mouse clicks, not Return. Return on a closed dropdown can submit the form early. Drafts may not save, so keep the tab open.
- **Text fields:** click the field, then type. Prefer `find` refs over coordinates.
- **Dropdowns (Workday buttons):** `form_input` doesn't work, and batched coordinate clicks pick the wrong row because the page scrolls when a menu opens. Open the dropdown, take a **full-resolution** screenshot, click the option, then confirm the value. Go one dropdown at a time. If clicks keep landing on the wrong row, open the dropdown and use ArrowDown/ArrowUp + Enter instead (moves from the current value), then verify every value with JS (`button[aria-haspopup="listbox"]` text). Never press Escape on an open dropdown: on some tenants it selects the highlighted option.
- **Search pickers** (school, field of study, "how did you hear"): type a short query and press Enter. If nothing matches, try a shorter name, then "Other".
- **Dates:** type digits straight into the MM/YYYY box (e.g. `102026`). Click the **Month** spinbutton ref from `find`, not the box center: a center click lands on the Year segment and the digits come out garbled (e.g. `MM/1020`).
- **"Not listed? Click here to enter" pickers (Citadel employer/school):** type the *full* name first, then click "Not listed", then click a blank area. Clicking "Not listed" and then editing the text, or tabbing out, clears the field.
- **Word PDF export via AppleScript:** work in `~/Library/Containers/com.microsoft.Word/Data/Documents/`. Files in the scratchpad or /tmp trigger a Grant File Access prompt that hangs AppleScript.
- **Files:** use `file_upload` on the hidden file-input ref. Never click "Select files", because it opens a native picker.
- **Back on Workday** can open a "Discard Application?" dialog when the current page has unsaved edits. Click **Continue** (never Discard), **Save and Continue** first, then go back.
- **Prefilled forms (Oracle/Lazard, returning applicants):** fields and attachments carry over from the last application. Before typing, press cmd+a in each text field so you replace the value instead of appending to it. Remove the old resume and cover letter (the Remove button can need two clicks), then upload the new files. Close the "AI Work Summary" pop-up with Cancel.
- **Session timeout:** a Workday session left idle for about an hour silently expires. Save and Continue then shows a list of "Page Error / VPS|..." codes and every request returns HTTP 400. Reloading lands on Sign In, and the unsaved page is lost. Have the PDFs ready before opening the form, and save each page promptly.
- **PDF export:** if Word's AppleScript `save as` fails with -1708 (Word 16.115+), convert with LibreOffice: `/Applications/LibreOffice.app/Contents/MacOS/soffice --headless --convert-to pdf --outdir <dir> <docx>`. LibreOffice spaces lines slightly wider than Word, so render it to PNG and confirm one page with no short last lines before uploading. LibreOffice also swaps Times New Roman → Liberation Serif and Calibri → Carlito, which looks off. Before uploading any packet PDF, check its fonts (`/BaseFont` names); if you see Liberation, Carlito or OpenSymbol, re-export from Word first.
- After every page, read `get_page_text` and fix anything blank or wrong before moving on. `get_page_text` doesn't show text-input values; check those with a zoomed screenshot.
- Add every school in `application-answers.md` (including high school) and every job, with bullets from the tailored resume, even when the resume is attached.

## 3. Stop before Dana-only steps
Leave voluntary self-ID, consent and terms checkboxes, and **Submit** to Dana. Report what was entered page by page and what's left.

## 4. After Dana submits
- Notion Opportunities: Stage → Submitted, and Submitted → today.
- Append any new answers or form quirks to `private/application-answers.md` (and generic quirks to section 2 above).
- Close the tabs you opened.
