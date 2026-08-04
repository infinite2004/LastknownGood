#!/usr/bin/env bash
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

triple="$(rustc --print host-tuple)"
binary="$LKG_TAURI/binaries/lkg-backend-$triple"
test -x "$binary" || die "Sidecar is missing: $binary"
smoke_dir="$(mktemp -d)"
token="smoke-only-token-0123456789abcdef0123456789abcdef"
port=18724
LKG_DATA_DIR="$smoke_dir/data" LKG_PORT="$port" LKG_LAUNCH_TOKEN="$token" LKG_SEED_DEMO_PROJECT=false "$binary" >"$smoke_dir/sidecar.log" 2>&1 &
pid=$!
cleanup() { kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true; }
trap cleanup EXIT
for _ in {1..60}; do
  if curl --fail --silent --header "Authorization: Bearer $token" "http://127.0.0.1:$port/api/v1/health" | grep --quiet '"ready":true'; then
    kill "$pid"
    wait "$pid" || true
    trap - EXIT
    ok "Frozen sidecar authenticated readiness and shutdown passed."
    exit 0
  fi
  sleep 0.25
done
die "Frozen sidecar did not become ready. See $smoke_dir/sidecar.log"
