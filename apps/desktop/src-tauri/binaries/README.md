# Sidecar binaries

`scripts/build_sidecar.sh` places the PyInstaller-built backend here as
`lkg-backend-<target-triple>` (e.g. `lkg-backend-x86_64-unknown-linux-gnu`),
which is the naming Tauri's `externalBin` expects.
