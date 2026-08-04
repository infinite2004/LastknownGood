# GitHub closed-alpha completion audit

**Audit date:** 2026-08-04
**Specification:** `LastKnownGood_Codex_GitHub_Closed_Alpha_Spec.md`
**Repository baseline:** commit `6626436` on `agent/alpha-reliability-buildout`
**Conclusion:** repository implementation is materially advanced, but the closed alpha is **not finished** until signed/notarized release, clean-machine, physical-hardware, live-provider, upgrade, and five-user evidence exist.

## Current architecture

```text
Tauri 2 macOS shell
  ├─ owns sidecar lifecycle, random launch token, startup/recovery, native choosers
  └─ hosts React/TypeScript UI
         ↓ authenticated loopback HTTP/WebSocket
FastAPI routes (transport)
         ↓
Application services (use cases, jobs, transactions)
         ↓
Framework-independent domain rules
         ↓
Typed SQLite/filesystem/serial/Watchdog/Git/provider adapters
```

The domain layer has no framework dependencies. Safety/workflow enforcement is backend-authoritative. Completed experiments/checkpoints and timeline history remain immutable/append-only. Firmware and Git are read-only; cloud diagnosis cannot mutate state.

## Repository tree

```text
.github/workflows/           quality, security, macOS packaging, tagged release
.github/ISSUE_TEMPLATE/      bug, hardware, installation, recovery, feature forms
apps/backend/app/            API, services, domain, DB, migrations, startup/recovery
apps/backend/tests/          domain/integration/failure/recovery/security coverage
apps/desktop/src/            React screens, workspace, authenticated API/WS clients
apps/desktop/src-tauri/      Rust sidecar owner and offline recovery actions
packages/shared-types/       versioned OpenAPI and generated TypeScript contracts
sample-data/                 simulated Frozen E-Ink project
scripts/                     setup, quality, sidecar, package, contracts, release
docs/                        architecture, operations, recovery, release, research
```

Ignored local virtual environments, caches, runtime databases, generated sidecars, frontend output, and Rust targets are not release source.

## Measured baseline before this implementation

`./scripts/test.sh` passed: 49 domain tests, 151 backend tests, 23 frontend tests, frontend type/lint/build, Python format/lint/strict mypy, and Rust format/check/clippy/test (1 Rust test). One Starlette test-client deprecation warning was present.

`./scripts/package-macos.sh` built the Python 3.12 Apple-silicon sidecar and `LastKnownGood.app`, but the Tauri DMG helper failed. Inspection found two stale mounted read/write DMG images from previous failed packaging attempts. Therefore the baseline did **not** prove a current DMG, and older documentation claiming a working unsigned DMG was stale.

## Verified working functionality after inspection

- Structured projects, hardware, evidence, diagnosis, safety, experiments, checkpoints, comparison, reports, jobs, startup, migrations, and recovery foundation.
- Per-launch authenticated local HTTP/WebSocket/file boundary.
- Offline simulated diagnosis and bounded approved Anthropic context.
- Serial state contract, stable USB identity matching, exact 1/2/5/10-second bounded reconnect policy, stable error codes/actions, batch persistence, rotating files, count/byte retention, bounded subscriber/display/pause buffers, session export, and experiment-preserving interruption behavior.
- Manifest-v1 checkpoint archives built in staging, payload/checksum verification, inventory/exclusions/completeness/toolchain metadata, integrity UI, and non-overwriting verified extraction into a new directory.
- Versioned full-data export with consistent SQLite backup, project artifacts, preferences, manifest/checksums/reference verification, secret exclusions, three-export retention, and offline transactional import with five pre-import safety packages and rollback.
- Generated OpenAPI JSON, TypeScript models/client, drift check, and version consistency script.
- GitHub quality, security, macOS smoke-package, and signed/notarized tag-release workflows plus stable release asset preparation.
- Required repository/community/release/research documentation and privacy-safe issue forms.

## Missing or externally blocked verification

### Serial and hardware

Automated interruption/reconnect/batching/rotation/retention/bounds tests exist. Physical ESP32, ESP32-S3, Arduino Uno, and Arduino Nano results, cable/adapter variants, sleep/wake, and sustained real-device output remain pending in `serial-hardware-matrix.md`.

### Checkpoints and full recovery

Automated manifest, extraction, corrupt-export, traversal, non-overwrite, full export/import, safety-backup, and restart-oriented paths exist. A clean-machine recovery drill using the packaged signed build and a real upgrade remains pending.

### CI and security

Workflow definitions exist locally, but GitHub-hosted executions and reviewed dependency/security artifacts must pass on the published commit. The frontend's stable wrapper delegates authenticated JSON transport and error handling to the generated client while retaining convenience domain aliases and special multipart/download handling.

### GitHub distribution and signing

README/download flow, scripts, workflow, asset naming, and documentation exist. No Developer ID credential was supplied or changed; no signed/notarized DMG or GitHub Release was published. Gatekeeper and stapling are unverified. Publishing requires explicit confirmation.

### External and human validation

No clean supported Mac test, live Anthropic account test, physical hardware matrix, or five-user study was performed. The research protocol/templates/scenarios exist, but all success thresholds remain pending. These cannot honestly be replaced by mocked tests.

## Files changed by this plan

- Serial: `core/config.py`, schemas/routes, serial adapters/manager, UI stream/monitor/types, resilience tests.
- Checkpoints/recovery: checkpoint service/routes/UI/tests, full recovery service/CLI/Tauri/Settings/tests, private data layout.
- Contracts/automation: OpenAPI and generated TS, version checker, four workflows, sidecar/signing/release scripts.
- Distribution: README, repository policy files, issue forms, installation/release/privacy/hardware/recovery/research docs.

## Implementation order used

1. Read both attached documents and audit the actual tree/docs.
2. Run full baseline quality gates and package baseline.
3. Implement/test resilient serial.
4. Implement/test verified checkpoint manifests and restore dry run.
5. Implement/test full export and offline transactional import.
6. Generate contracts; add CI/security/package/release automation.
7. Add diagnostics, accessibility/release documentation, issue/research material.
8. Run the complete gate, rebuild/package, and record exact results.
9. Leave credentials/hardware/provider/human/release actions pending until authorized and available.

## Differences from the specification

- The real baseline had 151 backend and 23 frontend tests, not the older counts in historical docs.
- The baseline package attempt did not reproduce the earlier unsigned DMG claim because stale mounted DMG working images were present. The mounts were cleaned and the final headless package build and integrity checks passed.
- `archive_sha256` inside checkpoint `manifest.json` is explicitly the deterministic digest of every listed payload entry, excluding the manifest; the final ZIP file SHA-256 is separate. A final archive cannot contain its own byte-for-byte hash without self-reference.
- Full import is intentionally an offline sidecar recovery action because atomically replacing an open SQLite database from a live request is unsafe.
- Generated transport contracts coexist with frontend convenience/domain types; OpenAPI remains the generated boundary source.
- Signing credentials, GitHub environment configuration, publication, physical hardware, clean-machine use, live provider use, and human research are real external work—not code checkboxes.

## Completion decision

Do not publish or call the closed alpha complete yet. The repository implementation and local package gates are complete; distribution readiness additionally requires every external item above.

## Final local verification

Measured after implementation on the development Apple-silicon Mac:

| Gate | Command | Result |
|---|---|---|
| Python format/lint/types | `scripts/test.sh` | 92 files formatted; Ruff clean; strict mypy clean across 66 source files |
| Pure domain | `scripts/run_domain_tests.py` | 49 passed |
| Backend integration/failure/recovery | pytest through `scripts/test.sh` | 162 passed; one development-only Starlette deprecation warning |
| Frontend | typecheck, ESLint, Vitest, Vite | 24 passed across 6 files; production build passed |
| Rust shell | fmt, check, Clippy `-D warnings`, test | passed; 1 Rust test passed |
| Contracts/version/diff | generator `--check`, version checker, `git diff --check` | passed; `0.1.0-alpha.1` consistent |
| Frozen sidecar | build plus `scripts/smoke-sidecar.sh` | Apple-silicon sidecar built; authenticated readiness and clean shutdown passed |
| Unsigned/ad-hoc app and DMG | headless Tauri app/DMG build | passed after fixing Finder automation race |
| App signature integrity | `codesign --verify --deep --strict --verbose=2` | passed with a local ad-hoc identity; hardened runtime is reserved for Developer ID builds |
| DMG integrity | `hdiutil verify` | valid |

Smoke DMG: `apps/desktop/src-tauri/target/release/bundle/dmg/LastKnownGood_0.1.0-alpha.1_aarch64.dmg`
Size: approximately 24 MB
SHA-256: `06a07b01d33061b40c75860ab25fb8ce2396d3c7a9144d11abcabc2daa92f995`

This local artifact is intentionally not uploaded as an official release. It is ad-hoc signed, not Developer ID signed, notarized, stapled, Gatekeeper-approved, or clean-machine tested.
