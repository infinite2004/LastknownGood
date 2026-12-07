#!/usr/bin/env bash
# Build the Python backend as the target-suffixed Tauri sidecar binary.
set -euo pipefail
# shellcheck source=lib.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

lkg_require_cmd rustc
PYTHON="$(lkg_find_python)" || die "Python $(lkg_required_python) was not found."
OUT_DIR="$LKG_TAURI/binaries"
BUILD_VENV="$LKG_ROOT/.sidecar-venv"

TRIPLE="$(rustc --print host-tuple 2>/dev/null || rustc -vV | awk '/^host:/ {print $2}')"
[ -n "$TRIPLE" ] || die "Could not determine the Rust target triple."

if [ -x "$BUILD_VENV/bin/python" ]; then
  BUILD_VERSION="$("$BUILD_VENV/bin/python" -c 'import sys; print("%d.%d" % sys.version_info[:2])')"
  if [ "$BUILD_VERSION" != "$(lkg_required_python)" ]; then
    "$PYTHON" -m venv --clear "$BUILD_VENV"
  fi
else
  "$PYTHON" -m venv "$BUILD_VENV"
fi

step "Installing the backend and PyInstaller into the sidecar environment"
"$BUILD_VENV/bin/python" -m pip install --upgrade pip
"$BUILD_VENV/bin/python" -m pip install "$LKG_BACKEND" pyinstaller

"$BUILD_VENV/bin/python" "$LKG_ROOT/scripts/build-provenance.py"

"$BUILD_VENV/bin/python" -c 'import app, pathlib, shutil, sys; shutil.copy2(sys.argv[1], pathlib.Path(app.__file__).parent / "build-info.json")' "$LKG_BACKEND/app/build-info.json"
signing_args=()
if [[ "${APPLE_SIGNING_IDENTITY:-}" == "Developer ID Application:"* ]]; then
  signing_args+=(--codesign-identity "$APPLE_SIGNING_IDENTITY")
fi

step "Building lkg-backend-$TRIPLE"
mkdir -p "$OUT_DIR" "$LKG_ROOT/.sidecar-build"
"$BUILD_VENV/bin/pyinstaller" \
  --clean \
  --noconfirm \
  --onefile \
  --name "lkg-backend-$TRIPLE" \
  --distpath "$OUT_DIR" \
  --workpath "$LKG_ROOT/.sidecar-build/work" \
  --specpath "$LKG_ROOT/.sidecar-build" \
  --collect-all app \
  ${signing_args[@]+"${signing_args[@]}"} \
  --hidden-import uvicorn.logging \
  --hidden-import uvicorn.loops.auto \
  --hidden-import uvicorn.protocols.http.auto \
  --hidden-import uvicorn.protocols.websockets.auto \
  --hidden-import uvicorn.lifespan.on \
  "$LKG_BACKEND/app/main.py"

test -x "$OUT_DIR/lkg-backend-$TRIPLE" || die "PyInstaller did not produce the expected sidecar."
ok "Built $OUT_DIR/lkg-backend-$TRIPLE"
