#!/usr/bin/env bash
# Reset only the disposable Frozen E-Ink validation project.
set -euo pipefail
# shellcheck source=lib.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

lkg_require_venv
export LKG_DATA_DIR="${LKG_DATA_DIR:-$LKG_ROOT/.research-data}"
export LKG_SEED_DEMO_PROJECT=false

step "Resetting the Frozen E-Ink Display scenario in $LKG_DATA_DIR"
PYTHONPATH="$LKG_BACKEND" "$LKG_VENV/bin/python" -m app.cli reset-demo --scenario "${1:-incorrect-gpio}"
ok "Demo scenario is back at its documented initial state."
