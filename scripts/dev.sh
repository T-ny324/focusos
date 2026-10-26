#!/usr/bin/env bash
# Development: backend with auto-reload on :8321 + Vite dev server on :5173 (proxies /api).
set -euo pipefail
cd "$(dirname "$0")/.."
PORT="${FOCUSOS_PORT:-8321}"
trap 'kill 0' EXIT INT TERM
uv run uvicorn backend.main:app --host 127.0.0.1 --port "$PORT" --reload --reload-dir backend &
(cd frontend && npm run dev) &
echo
echo "  FocusOS dev:  http://127.0.0.1:5173   (API: http://127.0.0.1:$PORT/api/docs)"
echo
wait
