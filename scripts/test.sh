#!/usr/bin/env bash
# Run all Stage 1 formatting, lint, type, test, and build quality gates.
set -euo pipefail
# shellcheck source=lib.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

lkg_require_venv
lkg_require_cmd npm
lkg_require_cmd cargo

step "Backend formatting"
"$LKG_VENV/bin/ruff" format --check "$LKG_BACKEND"

step "Backend lint"
"$LKG_VENV/bin/ruff" check "$LKG_BACKEND"

step "Backend type checking"
"$LKG_VENV/bin/mypy" "$LKG_BACKEND/app"

step "Pure domain tests"
"$LKG_VENV/bin/python" "$LKG_ROOT/scripts/run_domain_tests.py"

step "Backend integration tests"
"$LKG_VENV/bin/python" -m pytest "$LKG_BACKEND" -q

step "Frontend type checking, lint, tests, and production build"
(cd "$LKG_DESKTOP" && npm run typecheck && npm run lint && npm test -- --run && npm run build)

step "Rust formatting, lint, and tests"
# Source checks do not need the packaged sidecar. Real bundle validation is
# performed by build-sidecar.sh and package-macos.sh.
export TAURI_CONFIG='{"bundle":{"externalBin":[]}}'
(cd "$LKG_TAURI" && cargo fmt --check)
(cd "$LKG_TAURI" && cargo check)
(cd "$LKG_TAURI" && cargo clippy --all-targets --all-features -- -D warnings)
(cd "$LKG_TAURI" && cargo test)

ok "All Stage 1 quality gates passed."
