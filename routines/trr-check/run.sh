#!/bin/bash
# Daily TheRealReal check in Dana's logged-in Chrome (Claude in Chrome), run headless on the cached prompt (see install.sh).
# launchd runs this at 5:30 AM; run by hand any time (add --force to re-run after a completed run today).
set -uo pipefail
export PATH="$HOME/.local/bin:/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:$PATH"   # launchd and `!` shells may not include ~/.local/bin (where claude lives)
CACHE="$HOME/Library/Application Support/dana-trr-check"
LOG="$HOME/Library/Logs/trr-check"; mkdir -p "$LOG" "$CACHE"
DAY="$(TZ=America/New_York date +%F)"
LOCK="$CACHE/run.lock"
# Never two runs at once (launchd can fire again after a wake).
if ! mkdir "$LOCK" 2>/dev/null; then
  if [ -n "$(find "$LOCK" -maxdepth 0 -mmin +240 2>/dev/null)" ]; then rm -rf "$LOCK"; mkdir "$LOCK"; else echo "$(date): already running" >> "$LOG/$DAY.log"; exit 0; fi
fi
trap 'rm -rf "$LOCK"' EXIT
BIZ="$(/usr/bin/python3 -c 'import json,os;print(os.path.expanduser(json.load(open(os.path.expanduser("~/luxury-secondaries/config/paths.json")))["business_dir"]))' 2>/dev/null)"
if [ "${1:-}" != "--force" ] && grep -q '^STATUS: complete' "$BIZ/05 Daily Data/$DAY/TRR check log.txt" 2>/dev/null; then
  echo "$(date): TRR check for $DAY already complete" >> "$LOG/$DAY.log"; exit 0
fi
cd "$HOME"
TOOLS="Bash Read Write Edit Glob Grep ToolSearch
  mcp__claude-in-chrome__tabs_context_mcp mcp__claude-in-chrome__tabs_create_mcp mcp__claude-in-chrome__tabs_close_mcp
  mcp__claude-in-chrome__navigate mcp__claude-in-chrome__javascript_tool mcp__claude-in-chrome__get_page_text mcp__claude-in-chrome__computer
  mcp__claude_ai_Gmail"
# Find claude even after the VS Code extension updates (the ~/.local/bin link points at a versioned folder).
CLAUDE="$(command -v claude 2>/dev/null)"
[ -x "$CLAUDE" ] || CLAUDE="$(ls -d "$HOME"/.vscode/extensions/anthropic.claude-code-*/resources/native-binary/claude 2>/dev/null | sort -V | tail -1)"
[ -x "$CLAUDE" ] || { echo "$(date): claude binary not found" >&2; exit 127; }
"$CLAUDE" -p "$(cat "$CACHE/prompt.md")" --chrome --model claude-sonnet-5-5 --allowedTools $TOOLS >> "$LOG/$DAY.log" 2>&1
echo "exit $? at $(date)" >> "$LOG/$DAY.log"
