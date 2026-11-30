#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if [[ ! -d .venv ]]; then
  python3 -m venv .venv
  .venv/bin/pip install -r backend/requirements.txt
fi
if [[ ! -d frontend/node_modules ]]; then
  (cd frontend && npm install)
fi

.venv/bin/uvicorn backend.app.main:app --reload --port 8000 &
BACK_PID=$!
trap 'kill "$BACK_PID"' EXIT

cd frontend
npm run dev
