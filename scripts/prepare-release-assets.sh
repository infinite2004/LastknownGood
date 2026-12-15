#!/usr/bin/env bash
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
"$LKG_VENV/bin/python" "$LKG_ROOT/scripts/prepare-release-assets.py" "$@"
