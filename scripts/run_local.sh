#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

if [[ ! -d ".venv" ]]; then
  echo "Missing .venv. Create it with: python3 -m venv .venv && .venv/bin/pip install -r backend/requirements.txt"
  exit 1
fi

echo "Starting FastAPI backend on http://127.0.0.1:${PORT:-8000} ..."
exec .venv/bin/uvicorn backend.app.main:app --host 127.0.0.1 --port "${PORT:-8000}" --reload
