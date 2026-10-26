#!/usr/bin/env bash
# Double-click in Finder (or drag to the Dock) to open FocusOS like an app.
# Starts the one-process server if it isn't already running, then opens the browser.
# Requires a built frontend: run `make build` once after pulling changes.
cd "$(dirname "$0")/.."
PORT="${FOCUSOS_PORT:-8321}"
URL="http://127.0.0.1:$PORT"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:$PATH"
mkdir -p data
if ! curl -fsS "$URL/api/health" >/dev/null 2>&1; then
  nohup uv run uvicorn backend.main:app --host 127.0.0.1 --port "$PORT" >> data/server.log 2>&1 &
  for _ in $(seq 1 60); do
    curl -fsS "$URL/api/health" >/dev/null 2>&1 && break
    sleep 0.25
  done
fi
open "$URL"
