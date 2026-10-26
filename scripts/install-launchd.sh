#!/usr/bin/env bash
# Install a launchd agent so FocusOS starts at login and stays running.
# After this, "opening the app" is just opening http://127.0.0.1:8321 (or double-clicking focusos.command).
# Requires a built frontend first: `make build`. Re-run this script after `git pull` + `make build`.
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
LABEL="com.tony.focusos"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
PORT="${FOCUSOS_PORT:-8321}"
UV="$(command -v uv || true)"
[ -n "$UV" ] || UV="$HOME/.local/bin/uv"
[ -x "$UV" ] || { echo "uv not found; install it first (https://docs.astral.sh/uv/)"; exit 1; }
[ -f "$REPO/frontend/dist/index.html" ] || echo "warning: frontend not built yet — run 'make build' or the UI will 404"

mkdir -p "$HOME/Library/LaunchAgents" "$REPO/data"
cat > "$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>$UV</string><string>run</string><string>uvicorn</string><string>backend.main:app</string>
    <string>--host</string><string>127.0.0.1</string><string>--port</string><string>$PORT</string>
  </array>
  <key>WorkingDirectory</key><string>$REPO</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key><string>$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin</string>
  </dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>$REPO/data/server.log</string>
  <key>StandardErrorPath</key><string>$REPO/data/server.log</string>
</dict>
</plist>
PL
launchctl unload "$PLIST" 2>/dev/null || true
launchctl load "$PLIST"
echo "Installed $PLIST"
echo "FocusOS now runs at http://127.0.0.1:$PORT at login (log: $REPO/data/server.log)."
echo "To stop and remove:  launchctl unload \"$PLIST\" && rm \"$PLIST\""
