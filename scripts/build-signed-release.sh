#!/usr/bin/env bash
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
: "${APPLE_SIGNING_IDENTITY:?APPLE_SIGNING_IDENTITY is required}"
: "${APPLE_ID:?APPLE_ID is required}"
: "${APPLE_PASSWORD:?APPLE_PASSWORD is required}"
: "${APPLE_TEAM_ID:?APPLE_TEAM_ID is required}"
triple="$(rustc --print host-tuple)"
sidecar="$LKG_TAURI/binaries/lkg-backend-$triple"
codesign --force --options runtime --timestamp --sign "$APPLE_SIGNING_IDENTITY" "$sidecar"
codesign --verify --strict --verbose=2 "$sidecar"
export LC_ALL=C LANG=C
(cd "$LKG_DESKTOP" && npm run tauri -- build --bundles app,dmg)
