#!/bin/bash
# Build today's Daily Pack by running Claude headless on the cached prompt (see install.sh).
# launchd runs this at 6:00 AM; run it by hand any time to build today's pack.
set -uo pipefail
CACHE="$HOME/Library/Application Support/dana-daily-pack"
LOG="$HOME/Library/Logs/daily-pack"; mkdir -p "$LOG"
DAY="$(TZ=America/New_York date +%F)"
# Skip if today's pack already has a guide (launchd can fire again after a wake).
ROOT="$(sed -n 's#.*PACK = `\(.*\)/<YYYY.*#\1#p' "$CACHE/prompt.md" | head -1)"
if ls "$ROOT/$DAY "*/"00 Podcast Guide"*.pdf >/dev/null 2>&1 && [ "${1:-}" != "--force" ]; then
  echo "$(date): pack for $DAY already built" >> "$LOG/$DAY.log"; exit 0
fi
cd "$HOME"
# Only these tools are allowed; anything else is refused (no prompts in headless mode).
TOOLS="Bash Read Write Edit Glob Grep Agent WebSearch WebFetch ToolSearch
  mcp__claude_ai_Notion mcp__claude_ai_Gmail mcp__claude_ai_Google_Calendar mcp__claude_ai_TinyFish
  mcp__career-tools mcp__market-tools"
# Refresh the resale listings first so the brief can report them (section 8c). Skipped if the tool is not installed.
[ -x "$HOME/luxury-secondaries/run_daily.sh" ] && bash "$HOME/luxury-secondaries/run_daily.sh" >> "$LOG/$DAY.log" 2>&1 || true
# Find claude even after the VS Code extension updates (the ~/.local/bin link points at a versioned folder).
CLAUDE="$(command -v claude 2>/dev/null)"
[ -x "$CLAUDE" ] || CLAUDE="$(ls -d "$HOME"/.vscode/extensions/anthropic.claude-code-*/resources/native-binary/claude 2>/dev/null | sort -V | tail -1)"
[ -x "$CLAUDE" ] || { echo "$(date): claude binary not found" >&2; exit 127; }
"$CLAUDE" -p "$(cat "$CACHE/prompt.md")" --model claude-sonnet-5-5 \
  --allowedTools $TOOLS --disallowedTools "mcp__claude_ai_TinyFish__run_web_automation mcp__claude_ai_TinyFish__run_web_automation_async" \
  >> "$LOG/$DAY.log" 2>&1
echo "exit $? at $(date)" >> "$LOG/$DAY.log"
