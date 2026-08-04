#!/usr/bin/env bash
# One-time developer setup: backend (editable + dev deps) and frontend deps.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "==> Backend: creating venv and installing"
python3 -m venv "$ROOT/.venv"
# shellcheck disable=SC1091
source "$ROOT/.venv/bin/activate"
pip install --upgrade pip
pip install -e "$ROOT/apps/backend[dev]"

echo "==> Frontend: installing npm dependencies"
cd "$ROOT/apps/desktop"
npm install

echo "==> Done. Next: scripts/dev.sh"
