#!/usr/bin/env bash
# Make FocusOS reachable from your own iPad/iPhone through Tailscale (docs/REMOTE_ACCESS.md).
#
# `tailscale serve` gives this Mac an HTTPS address inside your tailnet
# (https://<mac>.<tailnet>.ts.net) and forwards it to the server on 127.0.0.1. The server itself
# keeps listening on 127.0.0.1 only: nothing on your Wi-Fi or the internet can reach it, only
# devices signed in to your Tailscale account. Never use `tailscale funnel` here: that publishes
# to the whole internet, and FocusOS has no login.
#
#   scripts/setup-tailscale.sh          set up (idempotent; the setting survives reboots)
#   scripts/setup-tailscale.sh --off    stop serving FocusOS on the tailnet
set -euo pipefail
PORT="${FOCUSOS_PORT:-8321}"

TS="$(command -v tailscale || true)"
for c in /Applications/Tailscale.app/Contents/MacOS/Tailscale /opt/homebrew/bin/tailscale /usr/local/bin/tailscale; do
  [ -n "$TS" ] && break
  [ -x "$c" ] && TS="$c"
done
if [ -z "$TS" ]; then
  echo "Tailscale is not installed. Install it on this Mac (https://tailscale.com/download/mac),"
  echo "sign in, then run this script again. Install it on the iPad/iPhone too, same account."
  exit 1
fi

TARGET="http://127.0.0.1:$PORT"
CURRENT="$("$TS" serve status 2>/dev/null || true)"
ours() { printf '%s\n' "$CURRENT" | grep -q "127.0.0.1:$PORT"; }
empty() { [ -z "$CURRENT" ] || printf '%s\n' "$CURRENT" | grep -qi "no serve config"; }

if [ "${1:-}" = "--off" ]; then
  if ! ours; then
    echo "FocusOS is not being served on this tailnet; nothing to turn off."
    exit 0
  fi
  "$TS" serve --https=443 off
  echo "FocusOS is no longer served on your tailnet."
  exit 0
fi

if ! "$TS" status >/dev/null 2>&1; then
  echo "Tailscale is installed but not connected. Open the Tailscale app, sign in, then re-run."
  exit 1
fi

if ! curl -fsS -m 3 "http://127.0.0.1:$PORT/api/health" >/dev/null; then
  echo "warning: FocusOS is not answering on 127.0.0.1:$PORT."
  echo "         For always-on access: make build && scripts/install-launchd.sh"
fi

# Funnel publishes a port to the whole internet, and `serve` keeps a port's funnel flag. FocusOS
# has no login, so refuse to serve while anything on this machine is funnelled.
if "$TS" funnel status 2>/dev/null | grep -qi "funnel on"; then
  echo "refusing: Tailscale Funnel (public internet) is on for this Mac:"
  "$TS" funnel status
  echo "Turn it off first (e.g. 'tailscale funnel --https=443 off'), then re-run."
  exit 1
fi

# Don't silently replace something else this Mac already serves on HTTPS.
if ! empty && ! ours; then
  echo "refusing: this Mac already serves something else on the tailnet:"
  printf '%s\n' "$CURRENT"
  echo "Remove it ('tailscale serve reset' clears everything) or serve FocusOS by hand on another"
  echo "port, e.g. 'tailscale serve --bg --https=8443 $TARGET'."
  exit 1
fi

# If HTTPS certificates are not enabled for the tailnet yet, this prints a link to enable them
# and waits until you have done so.
"$TS" serve --bg "$TARGET"
echo
"$TS" serve status
echo
echo "Open the https://…ts.net address above on the iPad/iPhone (Tailscale connected), then"
echo "Share → Add to Home Screen. Keep this Mac awake (see docs/REMOTE_ACCESS.md)."
