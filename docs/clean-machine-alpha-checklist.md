# LastKnownGood Clean-Machine Alpha Checklist

Status: documented, not yet executed  
Target: supported Apple Silicon macOS machine or fresh user/VM without the repository or developer toolchains

Record the macOS version, hardware model, build version, DMG SHA-256, tester, date, and evidence path before beginning.

## Preconditions

- [ ] Machine has no repository checkout.
- [ ] Python is not installed or is unavailable to the GUI environment.
- [ ] Node/npm is not installed or is unavailable to the GUI environment.
- [ ] Rust/Cargo is not installed or is unavailable to the GUI environment.
- [ ] Previous LastKnownGood app and data are absent, or prior data is explicitly recorded for upgrade testing.
- [ ] Test build identity and checksum match the release record.

## Install and first launch

- [ ] Mount the DMG from Finder.
- [ ] Copy LastKnownGood to Applications.
- [ ] Launch from Finder, not Terminal.
- [ ] Confirm the startup window appears before the workspace.
- [ ] Confirm the workspace opens after backend readiness.
- [ ] Confirm no Python/Node/Rust prompt or missing-runtime error appears.
- [ ] Confirm the application data directory is created with expected contents.

## Core workflow and persistence

- [ ] Create a project.
- [ ] Choose firmware and Git directories with native dialogs.
- [ ] Connect fake serial and observe output.
- [ ] Record a symptom and run offline diagnosis.
- [ ] Complete an experiment.
- [ ] Mark the project working and create a checkpoint.
- [ ] Close the app while a fake serial session is active.
- [ ] Confirm no sidecar process remains.
- [ ] Reopen and confirm project, timeline, and checkpoint persistence.
- [ ] Confirm configured watcher is restored or missing path is clearly reported.

## Controlled startup failure and recovery

- [ ] Trigger an approved disposable-data startup failure.
- [ ] Confirm the normal workspace does not open.
- [ ] Confirm plain-language error, code, log path, and data path are visible.
- [ ] Open logs in Finder.
- [ ] Open the data directory in Finder.
- [ ] Export existing data and validate the ZIP exists.
- [ ] Restore the latest backup and retry successfully.
- [ ] Exercise Safe Reset only against disposable test data.
- [ ] Confirm the prior data directory is preserved under its timestamped name.

## Upgrade and migration

- [ ] Install a prior supported alpha and create representative data.
- [ ] Install the newer migration-bearing build over it.
- [ ] Confirm pre-migration backup creation.
- [ ] Confirm migration reaches the expected Alembic revision.
- [ ] Confirm projects, evidence, reports, and checkpoints remain accessible.
- [ ] Confirm a failed migration leaves the recovery screen usable.

## Distribution controls

- [ ] `codesign --verify --deep --strict --verbose=2` passes.
- [ ] `spctl --assess --type execute --verbose=4` passes.
- [ ] Notarization ticket is stapled and validates offline where supported.
- [ ] Gatekeeper first-launch behavior is recorded.
- [ ] Uninstalling the app does not silently delete user data.

## Evidence record

For each failure, record the task, timestamp, screenshot/screen recording, safe log excerpt, expected behavior, actual behavior, severity, reproduction steps, and whether user data was at risk. Do not include launch tokens, API keys, private source, or participant personal information.

