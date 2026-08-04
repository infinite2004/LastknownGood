#!/usr/bin/env bash
# Compatibility wrapper; the spec-standard entrypoint uses a hyphen.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
exec "$ROOT/scripts/build-sidecar.sh" "$@"
