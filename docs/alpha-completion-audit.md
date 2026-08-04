# LastKnownGood Alpha Completion Audit

Status: Historical phases 1–7 audit. Serial, checkpoint, full recovery, and GitHub automation were implemented afterward; use [`github-alpha-completion-audit.md`](github-alpha-completion-audit.md) for current evidence. Human research, physical hardware, clean-machine, live-provider, signing, and notarization checks remain open.
Audit date: 2026-08-04
Source of truth: `LastKnownGood_Codex_Alpha_Completion_Spec.md` and its execution brief

## Executive summary

LastKnownGood is a local-first macOS desktop application for recording firmware-project state, observing source changes, collecting serial evidence, generating a diagnosis, running controlled experiments, and creating checkpoints that can be inspected or restored. The repository already contains a coherent vertical prototype and can be developed, tested, and packaged on the current Apple Silicon machine.

The prototype is not yet alpha-complete. Its implemented foundation now includes the core workflow, reliable startup/recovery, an authenticated local boundary, native directory selection, packaged startup recovery, repeatable validation tooling, bounded evidence extraction, exact outbound-context review, explicit diagnosis modes, resilient provider handling, and bounded persisted local jobs. Its material remaining gaps are robust serial state management, verified checkpoint restore, full backup/import/export, CI/security automation, clean-machine validation, and signed distribution.

The implementation must preserve the existing product principle: every diagnosis and experiment should be tied to observable evidence, and every recovery action should be understandable and reversible where practical.

## Repository architecture observed

```text
React + TypeScript desktop UI
        |
        | loopback HTTP / WebSocket
        v
FastAPI local sidecar
        |
        +-- SQLAlchemy + SQLite
        +-- firmware watcher + Git snapshots
        +-- serial adapters and manager
        +-- diagnosis providers
        +-- experiments, reports, checkpoints, timeline
        |
        v
Per-user application data directory

Tauri/Rust owns the macOS desktop process and launches the packaged sidecar.
```

The code is divided into appropriate initial boundaries:

- `apps/desktop`: Tauri shell and React application.
- `apps/backend/app/api`: HTTP and WebSocket transport.
- `apps/backend/app/services`: orchestration and integration services.
- `apps/backend/app/domain`: deterministic domain logic.
- `apps/backend/app/db`: SQLAlchemy models and session lifecycle.
- `apps/backend/app/migrations`: Alembic migration environment and revisions.
- `scripts`: setup, test, sidecar build, desktop build, packaging, and cleanup.
- `docs`: architecture, readiness, progress, and operational documentation.

## Existing workflow and functionality

The current system supports the main prototype workflow:

1. Create and list firmware projects.
2. Associate a project with a firmware directory.
3. Track firmware changes and Git-related state.
4. Capture serial output through fake or pyserial adapters.
5. Store timeline evidence and project state.
6. Generate mock or Anthropic-backed diagnostic output.
7. Create and evaluate experiments.
8. Produce reports and checkpoints.
9. Exercise the workflow through FastAPI and a React/Tauri interface.

The repository also has a working developer bootstrap and packaging foundation:

- Python is pinned to 3.12 for development and build compatibility.
- Backend package discovery and migration packaging are configured.
- macOS firmware watching uses polling because the native FSEvents path was unstable during baseline verification.
- The Python sidecar builds and responds to its health endpoint.
- The Tauri application builds into a mountable unsigned Apple Silicon DMG.

## Baseline verification evidence

The following results were observed on the current development machine before Phase 2 changes:

| Area | Result |
| --- | --- |
| Backend domain tests | 49 passed |
| Backend service/API tests | 88 passed |
| Frontend tests | 19 passed |
| Python lint | Ruff passed |
| Python type checking | mypy passed |
| Frontend lint/type checking | ESLint and TypeScript passed |
| Rust checks | passed |
| Sidecar smoke test | health response succeeded |
| macOS packaging | unsigned Apple Silicon DMG built and mounted successfully |
| DMG SHA-256 | `ab4aa575ea041334e0c2d803a40c26f75cb088e3bfc1ae1e44d77c4fcabb49c4` |

These results establish a useful baseline, not completion. A clean-machine launch, signed/notarized distribution, physical hardware tests, and human validation sessions have not been performed and must not be inferred from this audit.

## Gap assessment

### Phase 2: reliable startup and recovery — implemented

Startup now uses a unified application context, packaged migrations, checksummed retained backups, a per-data-directory lock, watcher restoration, state reporting, and idempotent shutdown. Automated evidence is recorded in `docs/phase-2-startup-and-recovery.md`.

Completed work:

- validate runtime configuration and enforce loopback binding;
- create per-user directories with restrictive permissions;
- prevent duplicate backend instances with a process lock;
- run SQLite integrity checks and Alembic migrations before readiness;
- create checksummed pre-migration backups with retention;
- represent startup state and actionable failure codes;
- restore watchers for persisted projects;
- provide idempotent graceful shutdown for watchers, serial resources, database resources, and the lock;
- add automated tests for new install, existing database, migration, backup/restore, duplicate launch, and repeated shutdown.

### Phase 3: secure local application boundary — implemented

The application now uses per-launch token authentication for HTTP, file downloads, and WebSockets; validates browser origins; binds to loopback; keeps health minimal; and verifies that the token is scrubbed from logs and absent from persisted application files. Evidence is recorded in `docs/phase-3-secure-local-boundary.md`.

Completed work:

- generate an in-memory launch token for each backend process;
- transfer it to the desktop process without command-line exposure;
- require it on protected HTTP and WebSocket requests;
- reject missing or invalid tokens and disallowed origins;
- add native directory selection and validate the selected path in the backend;
- avoid rendering or logging secrets.

### Phase 4: packaged macOS startup — implemented and locally packaged

Tauri now owns an authenticated, bounded readiness handshake; a pre-workspace startup/recovery window; child replacement/cleanup; native folder selection; and offline restore/export/reset commands. The frozen sidecar and unsigned Apple Silicon DMG were rebuilt and locally verified. Evidence and the explicit manual-validation boundary are recorded in `docs/phase-4-packaged-macos-startup.md`.

Completed work:

- choose a free loopback port safely;
- launch the sidecar with the final data directory and launch-token channel;
- wait for authenticated readiness with bounded retries;
- surface startup/recovery state in the desktop UI;
- stop the child process cleanly on exit;
- provide a checklist for launch from Finder and on a clean supported macOS account/machine; these manual checks remain unperformed.

### Phase 5: product-validation support — implementation complete

The repository now contains the complete research kit, a tested deterministic demo reset, and an optional facilitator-controlled privacy-safe event timeline. No participant sessions or findings are claimed. Evidence is recorded in `docs/phase-5-product-validation-support.md`.

### Phase 6: evidence extraction and diagnosis transparency — implemented

The app now performs bounded content-sniffed extraction, checksum/duplicate handling, authenticated local image previews, exact editable context review, redaction disclosure, cloud approval/digest enforcement, and explicit persistent offline/cloud modes. Evidence and verification are recorded in `docs/phase-6-evidence-and-transparency.md`.

### Phase 7: provider and job resilience — implemented

The Anthropic boundary now implements health, timeouts, cancellation, bounded transient/rate-limit retries, context budgeting, strict validation, one repair attempt, stable privacy-safe errors, and offline fallback. A persisted bounded local job system covers diagnosis, evidence extraction, checkpoint archives, report export, and integrity checks. Evidence is recorded in `docs/phase-7-provider-and-jobs.md`.

### Phases 8–10: hardware and recovery completion

The following product capabilities remain incomplete:

- a durable serial connection state machine with bounded buffers and reconnect behavior;
- checkpoint manifests, integrity display, restore planning, dry runs, and automated verification;
- checksummed full backups, import/export validation, retention, and a recovery-mode experience.

### Phases 11–12: engineering controls and distribution

Required completion work includes generated API contracts, CI for backend/frontend/Rust/package checks, secret and dependency scanning, log redaction tests, diagnostics bundles, accessibility/error-recovery review, release metadata, signing, notarization, and Gatekeeper validation.

## Expected implementation files

The exact structure may evolve as tests expose better boundaries, but the following areas are expected:

- backend bootstrap/startup status and shutdown lifecycle under `apps/backend/app/core`;
- database migration, integrity, backup, and recovery services under `apps/backend/app/db` or `apps/backend/app/services`;
- launch authentication and origin enforcement in backend dependencies/middleware;
- matching token/port/sidecar orchestration in `apps/desktop/src-tauri` and the frontend API client;
- native directory selection through Tauri commands or supported plugins;
- evidence extractors, outbound-context assembly, job management, serial state, and recovery services under `apps/backend/app/services`;
- migration revisions under `apps/backend/app/migrations/versions`;
- focused backend/frontend/Rust tests beside the affected code;
- CI definitions under `.github/workflows`;
- validation artifacts and updated operating documentation under `docs`.

## Required delivery order

Implementation will follow the execution brief without skipping phases:

1. Repository audit and baseline — complete in this document.
2. Reliable startup and recovery.
3. Secure local application boundary.
4. Packaged macOS startup.
5. Initial product-validation support.
6. Evidence extraction and diagnosis transparency.
7. Provider and job resilience.
8. Serial reliability.
9. Verified checkpoints and restore dry run.
10. Full backup and recovery.
11. Contracts, CI, and security.
12. Alpha packaging.

Each phase must include architecture notes, implementation, focused tests, execution results, documentation updates, and an honest completion checklist before work moves forward.

## Differences from the specification's assumed starting point

- The repository is further along in baseline build health than the specification assumes: automated test suites, lint/type checks, sidecar creation, and unsigned DMG creation are already functional on the current machine.
- Alembic files have already been moved into the packaged backend module, but normal application startup still needs to use Alembic rather than metadata creation.
- SQLite connection pragmas already enable foreign keys, WAL, and a busy timeout; startup must verify and test these behaviors rather than reimplement them blindly.
- Firmware watcher shutdown and polling-based lifecycle tests already exist, but persisted watchers are not yet restored through a unified bootstrap.
- The unsigned package has been locally mounted, but this is not equivalent to a Finder launch test, clean-machine test, signing, notarization, or Gatekeeper acceptance.

## Phase 1 completion checklist

- [x] Read the completion specification and execution brief in full.
- [x] Inspect the repository layout and major runtime boundaries.
- [x] Identify existing workflow functionality and tests.
- [x] Record the verified build/test/package baseline.
- [x] Identify missing production and alpha-completion capabilities.
- [x] Record expected implementation areas and mandatory phase order.
- [x] Distinguish observed evidence from unperformed manual or external validation.
