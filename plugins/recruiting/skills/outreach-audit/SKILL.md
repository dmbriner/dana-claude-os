---
name: outreach-audit
description: Daily networking audit. Checks which outreach emails Dana actually sent against the times offered on the Reference calendar and the drafts still sitting unsent, picks the top people to email today, rebuilds their drafts with fresh times, and emails Dana a to-send list with the drafted emails. Use when Dana says "who should I reach out to today", "audit my outreach", "what did I actually send", "who did I not email", "outreach to-send", or runs /outreach-audit. Meant to run every morning.
---

# Outreach audit

Finds everyone Dana meant to email but didn't, ranks the top few for today, makes their drafts ready to send, and emails Dana one list. **Never sends anything to anyone except Dana.**

Load from the repo root (walk up to `.claude-plugin/marketplace.json`): `private/profile.json` (`calendars`, `notion.people`, `career_root`, `outreach_sender`, `outreach_mail_account`) and `private/email-voice.md`. Follow the `outreach-email` skill for format, resume, and draft mechanics.

## 1. Audit what was actually sent
Look back 3 days (7 on Mondays).
- **Mail.app sent and drafts:** for accounts Kenan-Flagler, UNC, Investors Title and iCloud, list `messages of mailbox` for every mailbox whose name contains "Sent", plus "Drafts", with `date sent > cutoff`. Record the date, recipients (name and address), subject, and attachment count. Dana replies from iCloud too.
- **Gmail:** `search_threads` with `in:sent newer_than:3d`. Ignore the Daily Recruiting Brief.
- **Reference calendar** (`calendars.reference`): every `CC: <names>` hold from today through 2 weeks out. Each name there was offered times in some draft.

## 2. Classify each person
| Bucket | Test |
|---|---|
| Sent | Appears as a recipient in a Sent folder |
| Unsent draft | Has a draft in Drafts but nothing in Sent |
| Held, never drafted | Has CC holds but no draft and nothing sent. Check Notion People for an address |
| Blocked | No usable address (blank, or an old employer's domain), so the draft can't go out |

Also catch drafts with **no recipient** (thank-you notes typed but never addressed) and look up the address in Notion People.

## 3. Pick today's top 5
**Analysts and associates only.** Read each person's title in Notion People (`Role & About`; `Level` is usually blank). Anyone VP, Director, Executive Director, MD, Partner, or Vice Chair is too senior for cold outreach. Leave them off, even if a draft exists, and list them under "Senior: held, your call." If a title is unknown, look it up before ranking.

Then rank the unsent ones by:
1. Fit with Dana's interests (read the `career-interests` memory: consumer/luxury, PE, secondaries, multi-asset credit).
2. Notion Priority = High.
3. Time-sensitivity: thank-you notes after an event go first, and stale drafts offering times that already passed.
4. **Stagger by firm:** no more than 2 people from the same firm or group per day. The rest go on the "Tomorrow" list.

## 3b. Verify each person and find their email (Apollo)
Dana is logged into Apollo.io in Chrome (there's no Apollo MCP). Open `app.apollo.io/#/people?qKeywords=<full name>`, find the row whose company matches, and click **Access email** (it didn't use credits on 11/19, but check the credit count). Read the title, company, location, email, and LinkedIn URL from the row. A small page-script loop over `[role="row"]` cells handles a batch of names fast. Cross-check against Notion. Drop anyone Apollo shows as VP or above (titles can be stale in Notion). Label each email "Apollo, verified", "Notion only", or "none found". Never guess an address. Apollo can't filter by school, so new names it finds (searched by title + keyword like "consumer retail") are cold.
When Dana asks for a big batch (e.g. "30 people"), split it into waves of about 10 a day, each wave offering times after its send day.

## 4. Rebuild their drafts
- Fresh times from the `scheduling` skill: 3 windows on different days, the soonest available after today, in ET (recipient's zone if different). Check booked meetings that only live in email, like interviews confirmed in a thread ("Let's do 10:30am").
- Rewrite in the `outreach-email` template (old drafts often use "would love to" or questions, so fix them). Newest general resume PDF with no firm in the file name.
- Save new Kenan-Flagler drafts with the `outreach-email` skill's `draft.py` (it protects Dana's signature) and verify each landed with 1 attachment.
- Deleting old drafts is blocked, so list the superseded ones in the email for Dana to trash.
- Add `CC: <names>` holds on Reference (free, no reminders, `notificationLevel: NONE`). Move any hold whose time changed.

## 5. Email Dana
Send from Gmail to Dana's iCloud address (the same address that gets the Daily Recruiting Brief). Subject: `Outreach To-Send – <Weekday>, <Month D>`. Sections:
1. What you actually sent (by day)
   - For each person: a short overview (role, group, office, background) plus how the role was checked and where the email came from
2. Send today: a table of the top 5 with one line on why, and "drafts ready in Kenan-Flagler › Drafts"
3. The drafted emails: one in full, then the interest line for each of the others
4. Tomorrow (staggered)
5. Blocked, needs you (bad addresses, LinkedIn-only, duplicates to trash)

## Rules
- Only email Dana. Never send outreach.
- Never guess an address.
- Don't change Notion Status until Dana says something was sent (then Status → Contacted, Date Contacted → today).
