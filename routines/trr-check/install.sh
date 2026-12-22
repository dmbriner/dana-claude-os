#!/bin/bash
# Render the TRR check prompt into a local cache and (re)install the 5:30 AM launchd job com.dana.trr-check.
# Re-run after editing trr-check.md or private/profile.json. Dana runs this herself.
# Why a cache: launchd jobs can't read private/ (iCloud's Personal folder is blocked for background jobs).
set -euo pipefail
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
CACHE="$HOME/Library/Application Support/dana-trr-check"; mkdir -p "$CACHE"
/usr/bin/python3 -I "$REPO/routines/render.py" "$REPO/routines/trr-check/trr-check.md" > "$CACHE/prompt.md"
chmod 600 "$CACHE/prompt.md"
PLIST="$HOME/Library/LaunchAgents/com.dana.trr-check.plist"
cat > "$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.dana.trr-check</string>
  <key>ProgramArguments</key><array><string>/bin/bash</string><string>$REPO/routines/trr-check/run.sh</string></array>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>5</integer><key>Minute</key><integer>30</integer></dict>
  <key>StartInterval</key><integer>1800</integer>
  <key>EnvironmentVariables</key><dict><key>PATH</key><string>$HOME/.local/bin:/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin</string></dict>
  <key>StandardErrorPath</key><string>$HOME/Library/Logs/trr-check/launchd-error.log</string>
</dict></plist>
PL
mkdir -p "$HOME/Library/Logs/trr-check"
launchctl bootout "gui/$(id -u)" "$PLIST" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "installed: com.dana.trr-check runs daily at 5:30 AM (or at next wake if asleep); needs Chrome open, signed in to TheRealReal, Claude extension connected. Logs: ~/Library/Logs/trr-check/"
echo "uninstall: launchctl bootout gui/\$(id -u) $PLIST && rm $PLIST"
