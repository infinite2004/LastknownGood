# macOS packaging

`scripts/package-macos.sh` builds the Python 3.12 backend as an Apple-silicon PyInstaller sidecar, builds the React frontend, compiles the Tauri shell, and creates unsigned `.app` and `.dmg` smoke artifacts. These local artifacts are not official releases.

```bash
scripts/package-macos.sh
scripts/smoke-sidecar.sh
```

Official packages are produced only by the tag-triggered release workflow. It imports a Developer ID certificate from protected secrets, signs the sidecar with hardened runtime, lets Tauri sign/notarize the application, validates the stapled ticket, renames assets deterministically, calculates SHA-256 checksums, and creates a GitHub prerelease.
