#!/usr/bin/env bash
# Create a reproducible Python 3.12, Node, and Rust development environment.
set -euo pipefail
# shellcheck source=lib.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

lkg_require_cmd node "Node.js 20 LTS or newer is required."
lkg_require_cmd npm
lkg_require_cmd rustc "Rust stable is required for the Tauri shell."
lkg_require_cmd cargo

NODE_MAJOR="$(node -p 'process.versions.node.split(".")[0]')"
[ "$NODE_MAJOR" -ge 20 ] || die "Node.js 20 or newer is required; found $(node --version)."

PYTHON="$(lkg_find_python)" || die "Python $(lkg_required_python) was not found. Install it or set LKG_PYTHON."
if [ -x "$LKG_VENV/bin/python" ]; then
  VENV_VERSION="$("$LKG_VENV/bin/python" -c 'import sys; print("%d.%d" % sys.version_info[:2])')"
  if [ "$VENV_VERSION" != "$(lkg_required_python)" ]; then
    warn "Recreating .venv because it uses Python $VENV_VERSION."
    "$PYTHON" -m venv --clear "$LKG_VENV"
  fi
else
  step "Creating Python $(lkg_required_python) virtual environment"
  "$PYTHON" -m venv "$LKG_VENV"
fi

step "Installing backend and development dependencies"
"$LKG_VENV/bin/python" -m pip install --upgrade pip
"$LKG_VENV/bin/python" -m pip install -e "$LKG_BACKEND[dev]"

step "Installing locked frontend dependencies"
(cd "$LKG_DESKTOP" && npm ci)

export LKG_DATA_DIR="${LKG_DATA_DIR:-$LKG_ROOT/.runtime-data}"
step "Applying database migrations to $LKG_DATA_DIR"
(cd "$LKG_BACKEND" && "$LKG_VENV/bin/python" -m alembic -c alembic.ini upgrade head)

step "Seeding reference board profiles"
LKG_SEED_DEMO_PROJECT=false "$LKG_VENV/bin/python" -m app.cli seed-reference

ok "Setup complete. Run scripts/test.sh, then scripts/dev.sh."
