#!/usr/bin/env bash
# Build an unsigned local macOS app and DMG. Signing/notarization is Stage 4.
set -euo pipefail
# shellcheck source=lib.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/lib.sh"

[ "$(uname -s)" = "Darwin" ] || die "macOS packages must be built on macOS."
lkg_require_cmd npm
lkg_require_cmd cargo

# Some CI/sandbox shells export C.UTF-8, which macOS does not provide. Tauri's
# DMG layout helper invokes Perl and will panic before unmounting the image
# unless it receives a locale available on every supported Mac.
export LC_ALL=C
export LANG=C
# Use create-dmg's deterministic headless path. Finder cosmetic automation can
# launch the mounted app on developer Macs, keeping the image busy and making
# an otherwise valid package fail during final compression. Release CI uses
# this same mode; signing/notarization and bundle contents are unaffected.
export CI=true
tauri_args=(--bundles app,dmg)
if [ -z "${APPLE_SIGNING_IDENTITY:-}" ]; then
  export APPLE_SIGNING_IDENTITY="-"
  # PyInstaller's one-file sidecar extracts its Python framework at runtime.
  # An ad-hoc hardened app cannot load that extracted framework because neither
  # artifact has a stable Developer ID team identity. Keep hardened runtime on
  # for real signed releases, but disable it for local ad-hoc smoke packages.
  tauri_args+=(--config '{"bundle":{"macOS":{"hardenedRuntime":false}}}')
fi

for icon in 32x32.png 128x128.png icon.icns icon.ico; do
  [ -f "$LKG_TAURI/icons/$icon" ] || die "Missing Tauri icon: $LKG_TAURI/icons/$icon"
done

"$LKG_ROOT/scripts/build-sidecar.sh"
step "Building the macOS app and DMG"
(cd "$LKG_DESKTOP" && npm run tauri -- build "${tauri_args[@]}")
ok "macOS bundles are under $LKG_TAURI/target/release/bundle."
