#!/usr/bin/env bash
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
cd "$LKG_ROOT"
version="$("$LKG_VENV/bin/python" -c 'import tomllib; print(tomllib.load(open("apps/backend/pyproject.toml", "rb"))["project"]["version"])')"
app="$LKG_TAURI/target/release/bundle/macos/LastKnownGood.app"
dmg="$LKG_TAURI/target/release/bundle/dmg/LastKnownGood_${version}_aarch64.dmg"
test -d "$app" || die "Signed application bundle is missing."
test -f "$dmg" || die "The exact-version signed DMG is missing."
for binary in "$app" "$app/Contents/MacOS/lkg-backend"; do
  signature="$(codesign --display --verbose=4 "$binary" 2>&1)"
  case "$signature" in
    *"Authority=Developer ID Application:"*) ;;
    *) die "Developer ID signature is required; ad-hoc signing is not release verification." ;;
  esac
  codesign --verify --strict --verbose=2 "$binary"
done
codesign --verify --deep --strict --verbose=2 "$app"
codesign --verify --strict --verbose=2 "$dmg"
spctl --assess --type execute --verbose=4 "$app"
spctl --assess --type open --context context:primary-signature --verbose=4 "$dmg"
xcrun stapler validate "$app"
xcrun stapler validate "$dmg"
hdiutil verify "$dmg"
