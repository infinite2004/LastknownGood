#!/usr/bin/env bash
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
cd "$LKG_ROOT"
: "${APPLE_SIGNING_IDENTITY:?APPLE_SIGNING_IDENTITY is required}"
: "${APPLE_ID:?APPLE_ID is required}"
: "${APPLE_PASSWORD:?APPLE_PASSWORD is required}"
: "${APPLE_TEAM_ID:?APPLE_TEAM_ID is required}"
case "$APPLE_SIGNING_IDENTITY" in
  "Developer ID Application:"*) ;;
  *) die "A Developer ID Application identity is required; ad-hoc identity is not accepted." ;;
esac
triple="$(rustc --print host-tuple)"
sidecar="$LKG_TAURI/binaries/lkg-backend-$triple"
codesign --force --options runtime --timestamp --sign "$APPLE_SIGNING_IDENTITY" "$sidecar"
codesign --verify --strict --verbose=2 "$sidecar"
export LC_ALL=C LANG=C CI=true
(cd "$LKG_DESKTOP" && npm run tauri -- build --bundles app,dmg)

# Tauri signs/notarizes the app. Verify its ticket before sealing the container.
app="$LKG_TAURI/target/release/bundle/macos/LastKnownGood.app"
xcrun stapler validate "$app"
version="$("$LKG_VENV/bin/python" -c 'import tomllib; print(tomllib.load(open("apps/backend/pyproject.toml", "rb"))["project"]["version"])')"
dmg="$LKG_TAURI/target/release/bundle/dmg/LastKnownGood_${version}_aarch64.dmg"
codesign --force --timestamp --sign "$APPLE_SIGNING_IDENTITY" "$dmg"
xcrun notarytool submit "$dmg" --apple-id "$APPLE_ID" --password "$APPLE_PASSWORD" --team-id "$APPLE_TEAM_ID" --wait
xcrun stapler staple "$dmg"
"$LKG_ROOT/scripts/verify-signed-release.sh"
