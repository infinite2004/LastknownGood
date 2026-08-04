#!/usr/bin/env bash
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
app="$LKG_TAURI/target/release/bundle/macos/LastKnownGood.app"
dmg="$(find "$LKG_TAURI/target/release/bundle/dmg" -maxdepth 1 -name '*.dmg' -type f -print -quit)"
test -d "$app" || die "Signed application bundle is missing."
test -n "$dmg" || die "Signed DMG is missing."
codesign --verify --deep --strict --verbose=2 "$app"
spctl --assess --type execute --verbose=4 "$app"
xcrun stapler validate "$app"
xcrun stapler validate "$dmg"
