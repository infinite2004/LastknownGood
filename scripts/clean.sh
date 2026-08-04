#!/usr/bin/env bash
# Remove generated build/test artifacts while preserving source and app data.
set -euo pipefail
# shellcheck source=lib.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

INCLUDE_DEPS=false
if [ "${1:-}" = "--dependencies" ]; then
  INCLUDE_DEPS=true
elif [ "$#" -ne 0 ]; then
  die "Usage: scripts/clean.sh [--dependencies]"
fi

step "Removing generated build and test artifacts"
rm -rf \
  "$LKG_ROOT/.sidecar-build" \
  "$LKG_BACKEND/.mypy_cache" \
  "$LKG_BACKEND/.pytest_cache" \
  "$LKG_BACKEND/.ruff_cache" \
  "$LKG_DESKTOP/dist" \
  "$LKG_TAURI/gen" \
  "$LKG_TAURI/target"
find "$LKG_BACKEND" -type d -name __pycache__ -prune -exec rm -rf {} +
find "$LKG_BACKEND" -type f -name '*.pyc' -delete

if [ "$INCLUDE_DEPS" = true ]; then
  step "Removing reproducible dependency environments"
  rm -rf "$LKG_VENV" "$LKG_ROOT/.sidecar-venv" "$LKG_DESKTOP/node_modules"
fi

ok "Clean complete. Runtime data in $LKG_ROOT/.runtime-data was preserved."
