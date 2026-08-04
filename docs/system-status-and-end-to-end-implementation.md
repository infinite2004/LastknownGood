# LastKnownGood System Status and End-to-End Architecture

Updated: August 4, 2026  
Current status: functional development alpha; **not end-to-end production complete**  
Target: dependable, signed, notarized macOS alpha

## Honest answer: is the application finished?

No.

The main debugging workflow is implemented and runs locally. The backend and frontend are currently reachable in development at `127.0.0.1:8724` and `127.0.0.1:1420`. The latest complete repository quality gate passed with:

| Gate | Verified result |
| --- | ---: |
| Pure domain tests | 49 passed |
| Backend integration tests | 151 passed |
| Frontend tests | 23 passed |
| Rust tests | 1 passed |
| Python format, lint, and types | passed |
| TypeScript typecheck, lint, and production build | passed |
| Rust format, check, and Clippy | passed |

An unsigned Apple Silicon application and DMG were also built and locally verified earlier. That does **not** prove clean-machine behavior, Developer ID signing, notarization, Gatekeeper acceptance, Intel support, or production readiness.

Phases 1–7 of the alpha completion plan are implemented. Phase 8, serial reliability, has only begun: configuration limits have been introduced, but the required reconnect state machine, batching, rotation, retention, sleep/wake handling, and physical-device validation are not finished. Phases 9–12 are still open.

## What LastKnownGood does

LastKnownGood is a local-first macOS workspace for debugging Arduino and ESP32 firmware projects. It replaces an unrecorded trial-and-error process with a controlled loop:

```text
Describe the hardware and expected behavior
                    ↓
Record a symptom and collect evidence
                    ↓
Review the exact diagnostic context
                    ↓
Generate ranked hypotheses
                    ↓
Validate one safe, reversible test
                    ↓
Run the test and record the result
                    ↓
Repeat or mark the project working
                    ↓
Save a known-good checkpoint
```

### Structured project state

The application stores the board, components, pin assignments, power source, serial configuration, firmware directory, Git directory, observations, evidence, diagnoses, experiments, checkpoints, reports, and timeline events in a local SQLite-backed model. The AI provider does not own or directly mutate this state.

### Firmware and Git inspection

The application watches a selected firmware directory, hashes supported files, and reads Git branch, commit, dirty state, and bounded diff information. It does not execute user firmware, flash a board, edit source files, make commits, reset branches, or otherwise mutate the repository.

### Evidence collection

The implemented evidence pipeline supports bounded local extraction of text, logs/compiler output, Markdown, JSON, CSV, YAML, firmware diffs, and small PDFs. PNG, JPEG, and GIF files remain local and have authenticated thumbnails and metadata.

Uploads are streamed to private staging files, checksummed, content-sniffed, extension-validated, safely named, and cleaned up on failure. ZIP archives, unsupported binaries, malformed or encrypted PDFs, traversal paths, symlink collisions, invalid UTF-8, mismatched extensions, and practical duplicates are rejected. Desktop uploads use persisted background extraction jobs.

Default limits include 10 MB per evidence file, 12,000 extracted characters per item, 20 PDF pages, and 200 serial lines in diagnostic context. Truncation and its reason are disclosed.

### Diagnosis and privacy

Two explicit modes exist:

- **Offline Demo Mode — simulated:** deterministic local mock output, no API key, and no cloud transmission.
- **Anthropic Cloud Mode:** displays provider/model and health, requires an exact context preview, and requires explicit approval for every transmission.

The preview shows the exact structured JSON, included and excluded evidence, serial inclusion, redaction count, size estimate, provider budget, and a SHA-256 digest. The backend rebuilds the context before sending and rejects approval if the digest changed. Entire repositories and full unbounded logs are not sent.

The Anthropic adapter implements timeouts, bounded transient/rate-limit retries, cancellation, context budgeting, strict schema validation, one repair attempt, stable errors, and live health checks. Real paid-provider behavior has not been validated in this workspace and must not be inferred from mocked transport tests.

### Independent safety enforcement

Safety does not rely on the AI model. Framework-independent domain rules reject mains/high-voltage work, interlock or fuse bypasses, battery abuse, irreversible actions, unsupported automation, multi-variable tests, missing outcomes, and board-voltage conflicts. Caution-level work requires a power-off step and explicit confirmation.

Only one experiment can be active per project. The result must be recorded before another test begins. Completed and cancelled experiments are immutable, and timeline history is append-only by design.

### Background work

A bounded persisted local queue supports diagnosis, evidence extraction, checkpoint archive creation, report export, and database integrity checks. It uses two workers, a capacity of 50, duplicate active-job guards, and at most three attempts. Jobs expose queued/running/completed/failed/cancelled state, coarse progress, Cancel, Retry, safe errors, and completion identifiers. Interrupted work is deterministically requeued or failed at startup.

### Startup, local security, and recovery

Development and packaged execution share one bootstrap path. It creates private directories, acquires a single-instance data lock, checks SQLite integrity, creates retained checksummed backups, runs packaged Alembic migrations, seeds reference data, restores firmware watchers, publishes safe startup state, and becomes ready only after these steps succeed.

Tauri generates a random per-launch token, starts the Python sidecar on loopback, performs an authenticated readiness handshake, and opens the workspace only when ready. Protected HTTP, WebSocket, file, and job endpoints require the token; origins are restricted; tokens and API keys are not persisted or logged.

The packaged startup screen offers Retry, Open Logs, Open Data Folder, checksummed database restore, recovery export, and a confirmation-protected safe reset. Safe reset preserves the old data directory instead of deleting it.

## Implemented architecture

```text
┌────────────────────────── macOS application ──────────────────────────┐
│                                                                      │
│  Tauri / Rust process owner                                          │
│  ├─ creates launch token and loopback port                           │
│  ├─ starts, monitors, and stops frozen Python sidecar                 │
│  ├─ displays native startup/recovery window                           │
│  └─ provides native directory selection                              │
│                                                                      │
│  React + TypeScript                                                  │
│  ├─ screens and controlled-debugging workflow                        │
│  ├─ TanStack Query server state                                      │
│  ├─ Zustand ephemeral UI state                                       │
│  └─ authenticated HTTP and WebSocket clients                         │
└──────────────────────────────┬───────────────────────────────────────┘
                               │ bearer-authenticated loopback API
                               ▼
┌──────────────────────── FastAPI sidecar ─────────────────────────────┐
│ Routes: transport and validation                                     │
│      ↓                                                               │
│ Services: use cases, jobs, transactions, external coordination       │
│      ↓                         ↑                                     │
│ Pure domain: workflow, safety, redaction, hashing, comparison         │
│      ↓                                                               │
│ Typed adapters: SQLite, files, serial, Watchdog, Git, AI provider     │
└──────────────┬──────────────────┬──────────────────────┬─────────────┘
               │                  │                      │
          SQLite/WAL       private project files    optional Anthropic
                                  │
                           serial hardware +
                           read-only firmware/Git
```

### Ownership boundaries

- `apps/desktop/src-tauri` owns the macOS process lifecycle, native operations, and sidecar supervision.
- `apps/desktop/src` owns presentation and usability, but is not the sole enforcer of workflow or safety.
- `apps/backend/app/api` translates HTTP/WebSocket transport and delegates use cases.
- `apps/backend/app/services` owns orchestration, transactions, jobs, and adapters.
- `apps/backend/app/domain` contains deterministic framework-independent rules.
- `apps/backend/app/db` and `apps/backend/app/migrations` own persistence and schema evolution.
- `packages/shared-types` mirrors API types for the desktop. Generated contracts are still required to eliminate manual drift.

### Local data layout

```text
LastKnownGood/
├── database/last-known-good.db
├── settings/
│   ├── application.lock
│   ├── preferences.json
│   └── startup-status.json
├── logs/
├── backups/
│   ├── app-start/
│   ├── pre-migration/
│   └── pre-restore/
├── exports/
└── projects/<project-id>/
    ├── evidence/
    ├── serial/
    ├── checkpoints/
    └── exports/
```

Directories are owner-only (`0700`) and sensitive local files are created owner-readable/writable (`0600`). API keys remain in the OS keychain or environment.

## What still needs improvement

### 1. Serial reliability — Phase 8, in progress

The current implementation can discover ports, connect through real or fake adapters, stream authenticated WebSocket messages, persist sessions/entries, and disconnect cleanly. The UI already limits its visible buffer to 5,000 lines and the WebSocket subscriber queue to 1,000 messages.

It is not yet robust enough for unattended physical hardware use. Required work:

- implement explicit disconnected, connecting, connected, reconnecting, permission-denied, port-busy, device-removed, and error states;
- classify pySerial errors into human-readable recovery actions;
- reconnect after unplug/replug, including when the device appears at a new path;
- handle sleep/wake and manual reconnect deterministically;
- handle disconnect during an experiment without corrupting workflow state;
- batch database writes instead of committing each received line;
- rotate logs at 25 MB and enforce session/total-byte retention;
- keep paused UI buffering bounded instead of allowing the pause buffer to grow indefinitely;
- provide copy and session export controls and clearer session boundaries;
- test malformed bytes, noisy devices, invalid baud, busy ports, shutdown during read, and failed reconnect;
- execute the documented ESP32, ESP32-S3, Arduino Uno, and Arduino Nano hardware matrix on physical devices.

Some serial limit configuration fields have been added, but these behaviors are not finished and are not claimed.

### 2. Trustworthy checkpoints and restore — Phase 9

Checkpoint creation, firmware archives, snapshots, comparisons, and downloads work. A checkpoint is not yet a proven restoration unit. It still needs:

- a versioned manifest;
- archive SHA-256 and post-write verification;
- included-file inventory and excluded-file reasons;
- archive completeness state;
- dependency and toolchain versions;
- explicit partial/missing indicators;
- integrity presentation in the desktop;
- a restore plan that never mutates user files without confirmation;
- dry-run conflict detection and space/permission checks;
- restore into a new directory followed by automated hash comparison;
- corruption, missing-file, and rollback tests.

Until those checks exist, “known good” means a recorded snapshot—not a fully verified one-click restore guarantee.

### 3. Full backup and recovery — Phase 10

Database lifecycle backups and recovery exports exist, but full application backup/import is incomplete. The system needs a versioned full-data manifest covering the database and every referenced artifact, checksums for all files, transactional import into staging, compatibility validation, duplicate/corrupt backup handling, retention across all backup classes, free-space checks, and an end-to-end restore drill.

### 4. Contracts, CI, and security — Phase 11

Required engineering controls still include:

- generate OpenAPI and a TypeScript client/types in CI, then fail on contract drift;
- add GitHub Actions for Python, frontend, Rust, sidecar, and macOS package gates;
- run secret scanning, dependency auditing, license review, and static security checks;
- add diagnostics-bundle export with mandatory redaction and explicit user review;
- expand accessibility, keyboard navigation, error recovery, and destructive-action tests;
- test malicious uploads, local-origin attacks, database corruption, interrupted jobs, and package upgrade paths;
- decide how dependencies and security advisories will be monitored after release.

### 5. Distribution and real-world validation — Phase 12

The application is currently suitable for development and controlled local evaluation, not broad installation. Remaining release work:

- rebuild the sidecar and DMG after Phases 8–11;
- test Finder launch, restart, migration, recovery, and uninstall on a clean supported Mac/account;
- test both fresh install and upgrade from an older database;
- acquire an Apple Developer ID certificate;
- sign nested binaries and the application correctly;
- submit for notarization and staple the ticket;
- verify Gatekeeper behavior on a clean machine;
- document supported macOS versions and CPU architectures;
- create release notes, checksums, rollback instructions, and known limitations;
- run five intended-user research sessions and prioritize findings;
- validate the real Anthropic path with an authorized test account;
- complete the physical hardware-in-the-loop matrix.

## Recommended completion sequence

```text
Phase 8: serial states, reconnect, batching, rotation, retention, hardware matrix
   ↓
Phase 9: checkpoint manifest, integrity UI, restore plan and verified dry run
   ↓
Phase 10: full checksummed backup/import/restore and recovery drill
   ↓
Phase 11: generated contracts, CI, security, diagnostics, accessibility
   ↓
Phase 12: clean-machine validation, signing, notarization, release evidence
```

Each phase should be considered complete only after implementation, focused failure tests, the complete repository gate, documentation, and explicit separation between automated evidence and unperformed human/external checks.

## Current end-to-end readiness matrix

| Capability | Status | Honest interpretation |
| --- | --- | --- |
| Developer setup and local service | Working | Verified on the current development Mac |
| Core debugging workflow | Working | Automated happy-path and domain tests pass |
| Local API authentication | Working | HTTP/WebSocket/file boundaries tested |
| Startup/migrations/database recovery | Working | Automated and frozen-sidecar checks pass |
| Evidence extraction/context approval | Working | Bounded formats and approval rules tested |
| Offline diagnosis | Working | Deterministic simulated output, clearly labeled |
| Anthropic diagnosis | Implemented, externally unverified | Mocked resilience tests pass; live account test remains |
| Persisted jobs | Working | Required kinds/states, cancel/retry, and bounds tested |
| Serial basic connect/read/disconnect | Working | Fake adapter tests pass; basic real adapter exists |
| Serial interruption/reconnect/retention | Incomplete | Phase 8 is only partially started |
| Checkpoint capture/comparison | Working with limitations | Restore completeness and verification are missing |
| Full backup/import/restore | Incomplete | Database recovery is not full artifact recovery |
| Unsigned Apple Silicon package | Builds locally | Not a distributable signed/notarized release |
| Clean-machine/Gatekeeper validation | Not performed | Must be executed manually |
| Physical device matrix | Not performed | Cannot be claimed from simulated tests |
| Five-user alpha validation | Not performed | Tooling exists; human evidence does not |

## Bottom line

LastKnownGood is a substantial, functioning development alpha with a secure local boundary and a usable controlled-debugging workflow. It is **not finished end to end**. The critical remaining path is serial resilience, verified checkpoint restoration, full-data recovery, engineering/security automation, and signed clean-machine distribution. Those gaps affect reliability and release trust, so they should not be described as polish or treated as optional.
