# Installation and trying another Mac

Updated December 14, 2026. Current candidate: **0.1.0-alpha.5, Apple-silicon macOS**. No GitHub Release is currently published. Source code, temporary CI artifacts and trusted public installers are different distribution channels.

## Get the current code or candidate

- Current development source: [agent/alpha-reliability-buildout](https://github.com/infinite2004/LastknownGood/tree/agent/alpha-reliability-buildout). Main has not been merged with this work; [draft PR #3](https://github.com/infinite2004/LastknownGood/pull/3) is the review path.
- Latest verified package at this documentation checkpoint: [successful macOS workflow](https://github.com/infinite2004/LastknownGood/actions/runs/49456702395), source `ba42df2b7e726829ca30611464b88764051f9fa3`. Download the `unsigned-macos-arm64-smoke` artifact from the run while retained. GitHub sign-in may be required; artifacts expire after seven days. Prefer its DMG over the loose app bundle.
- Existing locally verified candidate: `release-assets/LastKnownGood-v0.1.0-alpha.5-macos-arm64.dmg`. This file is not committed to Git and is not a published release asset. Transfer it directly to the other Mac if testing that exact build.
- Future trusted installation channel: [GitHub Releases](https://github.com/infinite2004/LastknownGood/releases), after a separately approved signed/notarized release. An empty Releases page is expected at present.

The local candidate above was built from `2f40d0898311b428d0dde913edf3b2965013b86a`, is 29,681,805 bytes, and has SHA-256 `7d87bf90096ba40e415f06fb5602916ea3772379f9cca1d7c60b6662f305e5e5`. This identity does not describe the independently built CI DMG. For that local file only, optional verification is:

```sh
shasum -a 256 LastKnownGood-v0.1.0-alpha.5-macos-arm64.dmg
```

Local asset staging also provides `checksums.txt` and `release-manifest.json`; do not expect a separate `.sha256` file. Compare the actual checksum with evidence for the exact artifact obtained, not a different build with the same version number.

## Install the candidate

1. Open the DMG and drag LastKnownGood to Applications.
2. Launch from Applications. The bundle includes its Python backend; Python, Node, Rust, Tauri, Terminal and a repository clone are not required to operate it.
3. This is an ad-hoc engineering build, not Developer ID/notarized distribution. macOS may block it. Record the exact message rather than treating Gatekeeper as a defect or disabling security protections. Trusted installation acceptance remains pending.
4. Try Offline Demo first; it needs no paid key or hardware. A seeded demo project's availability depends on build/runtime configuration; otherwise create a local project.
5. Use **Edit project and hardware** to record confirmed components, pins, power, serial preferences and folder links. Unknown information stays unknown.

## Owner's M4 Mac mini acceptance session

Owner-reported configuration: **Apple M4, 24 GB RAM, macOS 26.6.2**. The processor matches the arm64 candidate target and memory is not an expected obstacle. This is a proposed test machine, **not a verified compatibility result**. No exact minimum supported macOS version is certified merely by the bundle's deployment metadata.

1. Confirm app startup and Offline Demo without development tools.
2. Connect the actual ESP32/ESP32-S3 using a USB **data** cable. Record board variant, adapter, cable, power and firmware baud rate.
3. Select the correct port and baud in Serial Monitor. Some adapters can reset a board when opened; do not assume every board does.
4. Confirm real output, saved-session export and unplug/reconnect. Separately inspect device state and live transport state. Pause/Clear affect presentation, not a physical board or saved log.
5. Record wiring/components manually and link firmware/Git folders read-only. Source files on disk are not proof of firmware running on the board.
6. Record a symptom; import a JPEG/PNG; review/attach it to the correct project. Camera permission requires a separate actual test.
7. Review exact selected diagnosis context. Offline output is simulated and does not analyze image pixels. Cloud requires a configured API key, explicit approval and a separately authorized test budget.
8. Complete one supported observational action, record the actual result, mark working only after owner confirmation, and save a checkpoint.
9. Quit/restart and confirm project/evidence/history persistence. Archive integrity does not prove physical functionality.
10. Test backup/import only with disposable data first, following [recovery verification](recovery-verification.md). Full import replaces local app data after a safety backup; checkpoint extraction instead creates a separate recovery folder.

Use [ESP32-S3 protocol](validation/hardware/esp32-s3.md) and [hardware matrix](serial-hardware-matrix.md) to record actual outcomes. Do not mark this machine/board verified until the session has been performed.

## Moving existing projects

Export all data from Settings on the original Mac and use the packaged native import flow on the destination after backing up any destination data. Provider keys are excluded and need configuring separately in OS keychain. Firmware/Git paths can differ and must be relinked. Do not copy a running SQLite file as a substitute for verified export/import.

## Photograph and wearable scope

[Capture Inbox](capture-inbox.md) accepts locally transferred JPEG/PNG, normalizes metadata/orientation and requires explicit project attachment. HEIC/HEIF needs conversion. Ordinary phone photos and manually transferred Ray-Ban photos can follow this path. There is no direct glasses pairing, authenticated SDK capture, phone companion or remote gateway implemented. Import/attachment never authorizes cloud transmission. Genuine-photo and physical SDK milestones remain pending.

See [current feature status](core-feature-status.md) and [known limitations](known-limitations.md) before relying on the candidate.
