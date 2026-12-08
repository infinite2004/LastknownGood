#!/usr/bin/env bash
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
triple="$(rustc --print host-tuple)"
"$LKG_VENV/bin/python" "$LKG_ROOT/scripts/smoke-sidecar.py" "$LKG_TAURI/binaries/lkg-backend-$triple"
