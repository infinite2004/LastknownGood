# Phase 4 — Packaged macOS Startup

Status: implementation and local package verification complete; clean-machine and human UI validation remain external  
Completed: 2026-08-04

## Goal

Make Tauri own the complete packaged launch handshake and keep the normal workspace closed until the authenticated frozen sidecar is ready. If startup fails, give the user recovery controls that do not require a terminal.

## Architecture

The app opens a small pre-React startup window first. Tauri then chooses a loopback port, creates the per-launch token, passes an explicit data directory and token to the bundled sidecar, and polls minimal health for at most 30 seconds. The backend atomically publishes safe startup state to `settings/startup-status.json`; Tauri reads that file and updates the startup window through these phases:

```text
starting
preparing_directories
acquiring_instance_lock
checking_database
backing_up
migrating_database
seeding_reference_data
restoring_watchers
ready | failed
```

Only an authenticated-ready response causes Tauri to construct the main webview and close the startup window. A sidecar termination short-circuits the wait and its available exit payload is shown with the backend's safe error code.

On failure, the startup window provides:

- Retry startup with a new port and token;
- Open logs in Finder;
- Open the application data directory in Finder;
- Restore the latest checksummed database backup;
- Export existing data to a checksummed recovery ZIP;
- Safe reset after exact `RESET` confirmation.

Restore, export, and reset run as offline commands in the same frozen sidecar. They acquire the same per-data-directory instance lock. Safe reset moves the full prior data directory to a timestamped sibling and creates a fresh private layout; it does not delete the previous data.

Tauri retains and terminates the child handle on retry, recovery, and application exit. Backend resource cleanup remains idempotent and is exercised by the automated lifecycle suite.

## Native filesystem selection

The New Project flow now uses a native macOS folder chooser for firmware and Git repository paths. Manual text remains as a development/accessibility fallback, but the chooser is the primary action. The backend independently rejects paths that are missing, unreadable, symlinks, files rather than directories, or dangerously broad disk/home roots. Firmware and Git paths remain independent.

## Packaged resources

- The PyInstaller sidecar is embedded at `LastKnownGood.app/Contents/MacOS/lkg-backend`.
- Alembic environment, migration template, and revision are shipped as backend package data and were executed successfully from the frozen binary.
- `startup.html`, `startup.js`, and `startup.css` are copied into Vite output and embedded by Tauri.
- The startup window is included in Tauri capabilities and can call only registered recovery/navigation commands.
- CSP limits scripts to packaged resources and network connections to self plus loopback HTTP/WebSocket endpoints.

## Verification performed

### Automated suites

At the final Phase 4 checkpoint before packaging:

```text
Backend suite: 112 passed
Focused startup/auth/recovery suite: 23 passed
Frontend suite: 21 passed
Rust fmt/check/clippy: passed
Rust unit tests: 1 passed
Frontend typecheck/lint/production build: passed
```

### Frozen-sidecar verification

The rebuilt Apple Silicon sidecar was launched from `src-tauri/binaries`, not from Python source. Observed results:

```text
Packaged Alembic migration ran: 0001
Persisted startup state: ready
Unauthenticated health: 200
Unauthenticated protected API: 401
Authenticated protected API: 200
Graceful Ctrl-C shutdown: complete
Frozen offline recovery export: succeeded
```

### macOS bundle verification

- Built `LastKnownGood.app` and `LastKnownGood_0.1.0_aarch64.dmg` successfully.
- Both the desktop executable and bundled sidecar are arm64 Mach-O executables.
- `hdiutil verify` reported the DMG checksum as valid.
- DMG SHA-256: `491478131858a781ed21edf7b3b46ff007895e139da5a57cb91a78e461f80980`.
- The app is ad-hoc/linker signed only. It is not Developer ID signed or notarized.

## Phase 4 completion checklist

- [x] Sidecar is included in the application bundle.
- [x] Migration resources work from the frozen sidecar.
- [x] Startup progress window is created before the workspace.
- [x] Normal workspace is gated on authenticated readiness.
- [x] Startup failure shows plain language, safe code, paths, and available exit state.
- [x] Retry uses a fresh port/token and replaces the previous child.
- [x] Open Logs and Open Data Folder use native Finder actions.
- [x] Latest backup restore validates checksums.
- [x] Existing-data export creates a checksummed ZIP.
- [x] Safe reset requires exact confirmation and preserves old data.
- [x] Sidecar handle is cleaned up on retry, recovery, and app exit.
- [x] Native firmware/Git directory selection is implemented.
- [x] Backend independently validates selected directories.
- [x] Unsigned Apple Silicon app and DMG build successfully.
- [x] DMG filesystem checksum is valid.
- [ ] Startup/recovery UI visually exercised by a human from Finder.
- [ ] Clean-machine launch/restart/upgrade validation performed.
- [ ] Developer ID signing and notarization performed.

The unchecked items are intentionally not claimed. See `docs/clean-machine-alpha-checklist.md`.
