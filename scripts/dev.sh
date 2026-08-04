#!/usr/bin/env bash
# Run FastAPI + Vite, or the complete Tauri development shell with --tauri.
set -euo pipefail
# shellcheck source=lib.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

lkg_require_venv
lkg_require_cmd npm

export LKG_ENABLE_FAKE_SERIAL="${LKG_ENABLE_FAKE_SERIAL:-1}"
export LKG_SEED_DEMO_PROJECT="${LKG_SEED_DEMO_PROJECT:-1}"
export LKG_DATA_DIR="${LKG_DATA_DIR:-$LKG_ROOT/.runtime-data}"
if [ -z "${LKG_LAUNCH_TOKEN:-}" ]; then
  LKG_LAUNCH_TOKEN="$($LKG_VENV/bin/python -c 'import secrets; print(secrets.token_urlsafe(32))')"
fi
export LKG_LAUNCH_TOKEN
export VITE_LKG_LAUNCH_TOKEN="$LKG_LAUNCH_TOKEN"

if [ "${1:-}" = "--tauri" ]; then
  lkg_require_cmd cargo
  "$LKG_ROOT/scripts/build-sidecar.sh"
  exec npm --prefix "$LKG_DESKTOP" run tauri -- dev
fi
[ "$#" -eq 0 ] || die "Usage: scripts/dev.sh [--tauri]"

BACKEND_PID=""
cleanup() {
  if [ -n "$BACKEND_PID" ]; then
    kill "$BACKEND_PID" 2>/dev/null || true
    wait "$BACKEND_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

step "Starting FastAPI on http://127.0.0.1:8724"
"$LKG_VENV/bin/python" -m uvicorn app.main:app \
  --app-dir "$LKG_BACKEND" \
  --host 127.0.0.1 \
  --port 8724 \
  --reload \
  --reload-dir "$LKG_BACKEND/app" &
BACKEND_PID=$!

step "Starting Vite on http://127.0.0.1:1420"
cd "$LKG_DESKTOP"
npm run dev -- --host 127.0.0.1
