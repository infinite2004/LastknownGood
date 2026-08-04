#!/usr/bin/env bash
# Run backend (FastAPI on :8724) and frontend (Vite on :1420) together.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck disable=SC1091
source "$ROOT/.venv/bin/activate"

export LKG_ENABLE_FAKE_SERIAL="${LKG_ENABLE_FAKE_SERIAL:-1}"
export LKG_SEED_DEMO_PROJECT="${LKG_SEED_DEMO_PROJECT:-1}"

python -m uvicorn app.main:app --app-dir "$ROOT/apps/backend" --host 127.0.0.1 --port 8724 --reload &
BACKEND_PID=$!
trap 'kill "$BACKEND_PID" 2>/dev/null || true' EXIT

cd "$ROOT/apps/desktop"
npm run dev
