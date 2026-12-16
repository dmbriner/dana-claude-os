#!/bin/bash
# Render the Daily Pack prompt into a local cache and (re)install the 6:00 AM launchd job.
# Re-run after editing daily-pack.md, private/profile.json, or the guide example.
# Why a cache: launchd jobs can't read private/ (it lives in iCloud's Personal Admin folder, which macOS blocks for background jobs).
set -euo pipefail
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
CACHE="$HOME/Library/Application Support/dana-daily-pack"; mkdir -p "$CACHE"
/usr/bin/python3 -I "$REPO/routines/render.py" "$REPO/routines/daily-pack/daily-pack.md" > "$CACHE/prompt.md"
cp "$REPO/private/daily-pack-guide-example.html" "$CACHE/guide-example.html"
chmod 600 "$CACHE/prompt.md"
PLIST="$HOME/Library/LaunchAgents/com.dana.daily-pack.plist"
cat > "$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.dana.daily-pack</string>
  <key>ProgramArguments</key><array><string>/bin/bash</string><string>$REPO/routines/daily-pack/run.sh</string></array>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>6</integer><key>Minute</key><integer>0</integer></dict>
  <key>StartInterval</key><integer>1800</integer>
  <key>EnvironmentVariables</key><dict><key>PATH</key><string>$HOME/.local/bin:/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin</string></dict>
  <key>StandardErrorPath</key><string>$HOME/Library/Logs/daily-pack/launchd-error.log</string>
</dict></plist>
PL
mkdir -p "$HOME/Library/Logs/daily-pack"
launchctl bootout "gui/$(id -u)" "$PLIST" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "installed: prompt cached at $CACHE, job runs at 6:00 AM, then retries every 30 min until the pack exists (a wake at 5:25 AM needs: sudo pmset repeat wakeorpoweron MTWRFSU 05:25:00)"
