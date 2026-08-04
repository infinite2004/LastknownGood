#!/usr/bin/env bash
# Build the Python backend into a single-file sidecar binary for Tauri.
#
# Usage: scripts/build_sidecar.sh
# Output: apps/desktop/src-tauri/binaries/lkg-backend-<target-triple>
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND="$ROOT/apps/backend"
OUT_DIR="$ROOT/apps/desktop/src-tauri/binaries"

# Target triple in the format Tauri expects for externalBin suffixes.
TRIPLE="$(rustc --print host-tuple 2>/dev/null || rustc -vV | grep '^host:' | awk '{print $2}')"
if [ -z "$TRIPLE" ]; then
  echo "error: could not determine target triple (is rustc installed?)" >&2
  exit 1
fi

echo "==> Installing backend + PyInstaller into a build venv"
python3 -m venv "$ROOT/.sidecar-venv"
# shellcheck disable=SC1091
source "$ROOT/.sidecar-venv/bin/activate"
pip install --quiet --upgrade pip
pip install --quiet "$BACKEND" pyinstaller

echo "==> Building lkg-backend with PyInstaller"
pyinstaller \
  --onefile \
  --name lkg-backend \
  --distpath "$OUT_DIR" \
  --workpath "$ROOT/.sidecar-build" \
  --specpath "$ROOT/.sidecar-build" \
  --collect-all app \
  --hidden-import uvicorn.logging \
  --hidden-import uvicorn.loops.auto \
  --hidden-import uvicorn.protocols.http.auto \
  --hidden-import uvicorn.protocols.websockets.auto \
  --hidden-import uvicorn.lifespan.on \
  "$BACKEND/app/main.py"

mv "$OUT_DIR/lkg-backend" "$OUT_DIR/lkg-backend-$TRIPLE"
echo "==> Wrote $OUT_DIR/lkg-backend-$TRIPLE"
