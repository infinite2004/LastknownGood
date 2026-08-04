#!/usr/bin/env bash
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"
cd "$LKG_ROOT"
export LC_ALL=C
export LANG=C
version="$("$LKG_VENV/bin/python" -c 'import tomllib; print(tomllib.load(open("apps/backend/pyproject.toml", "rb"))["project"]["version"])')"
dmg_source="$(find "$LKG_TAURI/target/release/bundle/dmg" -maxdepth 1 -name '*.dmg' -type f -print -quit)"
test -n "$dmg_source" || die "No DMG was produced."
assets="$LKG_ROOT/release-assets"
mkdir -p "$assets"
dmg_name="LastKnownGood-v${version}-macos-arm64.dmg"
cp "$dmg_source" "$assets/$dmg_name"
shasum -a 256 "$assets/$dmg_name" > "$assets/$dmg_name.sha256"
(cd "$assets" && shasum -a 256 "$dmg_name" > checksums.txt)
cp "$LKG_ROOT/docs/release-notes.md" "$assets/release-notes.md"
cp "$LKG_ROOT/docs/installation.md" "$assets/installation-guide.md"
cp "$LKG_ROOT/docs/known-limitations.md" "$assets/known-limitations.md"
cp "$LKG_ROOT/docs/supported-hardware.md" "$assets/supported-hardware.md"
cp "$LKG_ROOT/docs/privacy-and-data.md" "$assets/privacy-and-data.md"
cp "$LKG_ROOT/docs/upgrade-and-rollback.md" "$assets/upgrade-and-rollback.md"
