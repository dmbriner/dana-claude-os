#!/bin/bash
# Build today's Daily Pack by running Claude headless on the cached prompt (see install.sh).
# launchd runs this at 6:00 AM; run it by hand any time to build today's pack.
set -uo pipefail
CACHE="$HOME/Library/Application Support/dana-daily-pack"
LOG="$HOME/Library/Logs/daily-pack"; mkdir -p "$LOG"
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
# Re-render the prompt from daily-pack.md every run so edits are never silently ignored (Dana, 2026-12-20:
# the Dec 17-18 quiz changes sat unused for days because install.sh wasn't re-run). If the render fails
# (launchd may be blocked from private/ in iCloud) and the template is newer than the cache, the run is
# told to flag it at the top of the email.
STALE=""
if /usr/bin/python3 -I "$REPO/routines/render.py" "$REPO/routines/daily-pack/daily-pack.md" > "$CACHE/prompt.new" 2>/dev/null && [ -s "$CACHE/prompt.new" ]; then
  mv "$CACHE/prompt.new" "$CACHE/prompt.md"; chmod 600 "$CACHE/prompt.md"
else
  rm -f "$CACHE/prompt.new"
  [ "$REPO/routines/daily-pack/daily-pack.md" -nt "$CACHE/prompt.md" ] && STALE="

IMPORTANT: these instructions are an OLD cached copy; daily-pack.md was edited after it and could not be re-rendered. Put this as the FIRST line of the email: 'Pack instructions are out of date: run routines/daily-pack/install.sh.'"
fi
DAY="$(TZ=America/New_York date +%F)"
# Skip if today's pack already has a guide (launchd can fire again after a wake).
ROOT="$(sed -n 's#.*PACK = `\(.*\)/<YYYY.*#\1#p' "$CACHE/prompt.md" | head -1)"
if ls "$ROOT/$DAY "*/"00 Podcast Guide"*.pdf >/dev/null 2>&1 && [ "${1:-}" != "--force" ]; then
  exit 0   # already built today (the 30-minute retry checks land here silently)
fi
# The background job can't list the iCloud folder, so the test above fails under launchd; this local marker is what stops rebuilds.
[ -f "$LOG/$DAY.done" ] && [ "${1:-}" != "--force" ] && exit 0
# Never build before 6 AM: the retry timer fires all night, but the pack needs the morning's news.
[ "$(TZ=America/New_York date +%H)" -lt 6 ] && [ "${1:-}" != "--force" ] && exit 0
# Keep the Mac awake for the whole build (-s works with the lid closed on power; -i on battery).
if [ -z "${CAFFEINATED:-}" ] && command -v caffeinate >/dev/null; then
  CAFFEINATED=1 exec caffeinate -s -i /bin/bash "$0" "$@"
fi
# One run at a time: the retry timer must not start a second build while one is going.
LOCK="$LOG/.running"
if [ -f "$LOCK" ] && kill -0 "$(cat "$LOCK")" 2>/dev/null; then exit 0; fi
echo $$ > "$LOCK"; trap 'rm -f "$LOCK"' EXIT
echo "$(date): building pack for $DAY" >> "$LOG/$DAY.log"
# A forced rebuild never deletes the earlier pack (Dana, 2026-12-16): today's folder moves to
# "_Earlier Versions/<folder> (saved HH.MM)" and the new build starts clean.
if [ "${1:-}" = "--force" ]; then
  for old in "$ROOT/$DAY "*/; do
    [ -d "$old" ] || continue
    mkdir -p "$ROOT/_Earlier Versions"
    dest="$ROOT/_Earlier Versions/$(basename "$old") (saved $(date +%H.%M))"
    mv "$old" "$dest" && echo "$(date): kept earlier version at $dest" >> "$LOG/$DAY.log"
  done
fi
cd "$HOME"
# Only these tools are allowed; anything else is refused (no prompts in headless mode).
TOOLS="Bash Read Write Edit Glob Grep Agent WebSearch WebFetch ToolSearch
  mcp__claude_ai_Notion mcp__claude_ai_Gmail mcp__claude_ai_Google_Calendar mcp__claude_ai_TinyFish
  mcp__career-tools mcp__market-tools
  mcp__claude-in-chrome__tabs_context_mcp mcp__claude-in-chrome__tabs_create_mcp mcp__claude-in-chrome__tabs_close_mcp
  mcp__claude-in-chrome__navigate mcp__claude-in-chrome__get_page_text"
# Refresh the resale listings first so the brief can report them (section 8c). Skipped if the tool is not installed.
[ -x "$HOME/luxury-secondaries/run_daily.sh" ] && bash "$HOME/luxury-secondaries/run_daily.sh" >> "$LOG/$DAY.log" 2>&1 || true
# Find claude even after the VS Code extension updates (the ~/.local/bin link points at a versioned folder).
CLAUDE="$(command -v claude 2>/dev/null)"
[ -x "$CLAUDE" ] || CLAUDE="$(ls -d "$HOME"/.vscode/extensions/anthropic.claude-code-*/resources/native-binary/claude 2>/dev/null | sort -V | tail -1)"
[ -x "$CLAUDE" ] || { echo "$(date): claude binary not found" >&2; exit 127; }
"$CLAUDE" -p "$(cat "$CACHE/prompt.md")$STALE" --chrome --model claude-sonnet-5-5 \
  --allowedTools $TOOLS --disallowedTools "mcp__claude_ai_TinyFish__run_web_automation mcp__claude_ai_TinyFish__run_web_automation_async" \
  >> "$LOG/$DAY.log" 2>&1
RC=$?
echo "exit $RC at $(date)" >> "$LOG/$DAY.log"
[ $RC -eq 0 ] && touch "$LOG/$DAY.done"
