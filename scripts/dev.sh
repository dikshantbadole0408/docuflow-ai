#!/usr/bin/env bash
# DocuFlow AI - start backend + frontend (Linux / macOS)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [ ! -x ".venv/bin/python" ]; then
  echo "Creating virtual environment..."
  python3 -m venv .venv
  ./.venv/bin/pip install --upgrade pip >/dev/null
  ./.venv/bin/pip install -r backend/requirements.txt
fi

if [ ! -d "frontend/node_modules" ]; then
  echo "Installing frontend dependencies..."
  (cd frontend && npm ci)
fi

command -v ffmpeg >/dev/null 2>&1 || echo "WARNING: ffmpeg not on PATH - rendering unavailable."

echo "Backend  -> http://127.0.0.1:8000/docs"
echo "Frontend -> http://localhost:${PORT:-3000}"
echo

(cd backend && exec ../.venv/bin/uvicorn main:app --reload --port 8000) &
BACKEND_PID=$!
trap 'kill $BACKEND_PID 2>/dev/null || true' EXIT

(cd frontend && exec env PORT="${PORT:-3000}" npm run dev)
