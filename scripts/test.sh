#!/usr/bin/env bash
# Run every test suite: stdlib domain runner, pytest, vitest.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

echo "==> Domain tests (stdlib runner, no dependencies needed)"
python3 "$ROOT/scripts/run_domain_tests.py"

echo "==> Backend tests (pytest)"
# shellcheck disable=SC1091
source "$ROOT/.venv/bin/activate"
python -m pytest "$ROOT/apps/backend" -q

echo "==> Frontend tests (vitest)"
cd "$ROOT/apps/desktop"
npm test -- --run
