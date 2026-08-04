# LastKnownGood: System Overview, Architecture, and End-to-End Roadmap

## 1. Executive summary

LastKnownGood is a local-first desktop application for debugging ESP32 and
Arduino hardware projects. It helps a user replace an informal trial-and-error
process with a controlled loop:

1. Describe the hardware and its expected behavior.
2. Record a symptom and collect evidence.
3. Generate ranked diagnostic hypotheses.
4. Run exactly one safe, reversible experiment.
5. Record the outcome.
6. Repeat until the device works.
7. Save a known-good checkpoint that can later be compared or restored.

The repository already contains most of the core product workflow: a React
interface, a FastAPI service, SQLite persistence, serial monitoring, firmware
change tracking, deterministic safety validation, mock and Anthropic diagnosis
providers, checkpoints, comparisons, and report exports.

The application is currently best described as a functional development
prototype. Its domain design is strong, but packaging, migration handling,
hardware lifecycle robustness, evidence processing, compatibility testing, and
release automation must be completed before it can operate reliably end to end
for non-developer users.

## 2. What the system does

### Project setup

A user creates a project and records:

- the microcontroller board;
- the power source and serial baud rate;
- the firmware and optional Git repository paths;
- attached components;
- signal-to-pin assignments;
- the behavior the device is expected to produce.

This becomes structured project state in SQLite. The AI does not own or mutate
this state.

### Evidence collection

The application can collect:

- symptoms and observations;
- serial output from a real or simulated device;
- wiring and component photographs;
- logs, screenshots, PDFs, JSON, ZIP files, and notes;
- Git branch, commit, dirty-state, and diff information;
- firmware file hashes and filesystem change events.

Uploaded evidence is stored under the application's data directory. Metadata
and checksums are stored in SQLite. Firmware source is read and hashed, but the
application does not edit or flash it.

### Diagnosis

The backend constructs a limited, redacted diagnostic context containing the
project configuration, symptom, pin assignments, recent serial lines, recent
changes, previous experiments, evidence summaries, and the last checkpoint.

That context is passed to one of two providers:

- `mock`: deterministic offline behavior suitable for demos and tests;
- `anthropic`: sends the redacted JSON context to the configured Anthropic
  model using a key obtained from the OS keychain or environment.

The provider must return a strict schema containing no more than five ranked
hypotheses and exactly one proposed next test. The backend validates the output
before it becomes actionable.

### Safety and controlled experiments

Safety is enforced by deterministic domain code, independently of the AI.
Examples include:

- blocking mains/high-voltage, battery-abuse, fuse-bypass, and
  interlock-bypass instructions;
- rejecting irreversible or unsupported automated actions;
- rejecting tests that change multiple unrelated variables;
- requiring expected outcomes;
- detecting board-voltage conflicts;
- requiring a power-off first step and explicit confirmation for caution-level
  tests.

The workflow permits only one active experiment. The user must record its
outcome and its effect on the hypothesis before another experiment begins.

### Known-good checkpoints

When a project is marked working, the system can save an immutable checkpoint
containing:

- board, component, pin, power, and serial configuration;
- firmware hashes and a ZIP archive of tracked source files;
- Git state and a dirty diff when available;
- a recent serial excerpt;
- references to collected evidence.

Two checkpoints can be compared by category. The system can also export
Markdown and JSON reports describing the project history and restoration
information.

## 3. Current architecture

```text
┌──────────────────────── Desktop application ────────────────────────┐
│                                                                    │
│  Tauri shell (Rust)                                                │
│  ├─ finds an unused loopback port                                  │
│  ├─ starts the packaged Python sidecar                             │
│  ├─ waits for /api/v1/health                                       │
│  ├─ injects window.__LKG_BACKEND__                                 │
│  └─ stops the sidecar when the desktop app exits                   │
│                                                                    │
│  React + TypeScript                    FastAPI + Python             │
│  ├─ screens and components             ├─ HTTP/WS API routes        │
│  ├─ TanStack Query server state  HTTP  ├─ application services     │
│  ├─ Zustand UI state             ◄────►├─ pure domain rules        │
│  ├─ React Hook Form + Zod          WS   ├─ adapters/providers       │
│  └─ shared TypeScript contracts  ◄────►└─ SQLAlchemy + SQLite      │
│                                              │                     │
└──────────────────────────────────────────────┼─────────────────────┘
                                               │
                      ┌────────────────────────┼───────────────────┐
                      │                        │                   │
                serial device           local files          AI provider
                real or fake          firmware/evidence      optional cloud
```

### Frontend layer

Location: `apps/desktop/src`

The frontend is responsible for presentation and user interaction. Its main
routes are the project list, new-project form, debugging workspace, checkpoint
comparison, settings, and help. TanStack Query owns remote/server state, while
Zustand holds temporary interface state such as the selected dock tab and
serial display options.

The frontend calls `/api/v1` through one HTTP client. Serial data arrives over
a project-specific WebSocket. The UI mirrors workflow restrictions for good
usability, but backend rules remain authoritative.

### Desktop shell layer

Location: `apps/desktop/src-tauri`

Tauri packages the web interface as a native desktop application. At startup,
the Rust shell selects a free loopback port, starts the Python backend as a
sidecar, waits for its health endpoint, and injects the selected URL before the
React bundle runs. Its Content Security Policy only permits backend connections
to loopback addresses.

### API layer

Location: `apps/backend/app/api`

FastAPI exposes REST routes for projects, hardware configuration, observations,
evidence, diagnoses, experiments, checkpoints, reports, and AI settings. It
also exposes a WebSocket endpoint for live serial messages. Routes validate
transport data and delegate business work to services.

### Service layer

Location: `apps/backend/app/services`

Services coordinate database operations, domain rules, and external adapters.
Major services include:

- project lifecycle and workflow transitions;
- serial connection/session management;
- firmware filesystem watching and Git inspection;
- diagnostic-context construction and provider execution;
- experiment execution state;
- checkpoint creation and report export;
- append-only timeline recording.

### Domain layer

Location: `apps/backend/app/domain`

The domain layer contains pure business logic and imports only the Python
standard library. It implements the workflow state machine, safety rules,
secret redaction, hashing, checkpoint comparison, mock diagnosis, and report
rendering. Keeping this layer independent makes the most important behavior
fast and easy to test.

### Persistence and filesystem layer

SQLAlchemy models persist structured state in SQLite. Larger artifacts remain
on disk:

```text
LastKnownGood/
├── database/       SQLite database
├── logs/           backend logs
├── settings/       non-secret application settings
└── projects/
    └── <project-id>/
        ├── evidence/
        ├── serial/
        ├── checkpoints/
        └── exports/
```

API keys are intentionally excluded from this tree and stored in the operating
system keychain. `ANTHROPIC_API_KEY` is supported as a fallback.

## 4. End-to-end request flow

### Application startup

```text
User opens app
  → Tauri finds a free port
  → Tauri starts lkg-backend with LKG_HOST and LKG_PORT
  → backend creates data directories and initializes the database
  → backend seeds board profiles and optional demo data
  → Tauri polls GET /api/v1/health
  → Tauri injects the backend URL
  → React loads and queries projects
```

### Diagnosis loop

```text
User records symptom
  → API persists observation and advances workflow
  → user connects serial and/or adds evidence
  → user requests diagnosis
  → context builder gathers bounded structured context
  → redactor removes secrets
  → provider returns hypotheses and one test
  → schema validation checks the response shape
  → safety validator approves or rejects the entire response
  → diagnosis and proposed experiment are persisted
  → user starts the experiment
  → backend enforces risk confirmation and one-active-test rule
  → user records outcome
  → workflow returns to diagnosis or moves to working
```

### Checkpoint flow

```text
Project reaches working state
  → user names a checkpoint
  → backend snapshots hardware, firmware, Git, serial, and evidence state
  → backend archives supported firmware files
  → snapshot and archive references are persisted immutably
  → later checkpoints can be compared
  → restoration reports can be exported
```

## 5. What is implemented today

| Capability | Status | Notes |
|---|---|---|
| Project, component, and pin management | Implemented | REST and React flows exist. |
| Workflow state machine | Implemented | Illegal transitions are rejected server-side. |
| Mock diagnosis | Implemented | Enables a complete demo without a cloud account. |
| Anthropic diagnosis | Partially ready | Provider exists; configuration and resilience need work. |
| Deterministic safety validation | Implemented | Covered by the pure-domain suite. |
| Fake and real serial adapters | Implemented | Lifecycle and recovery need broader hardware testing. |
| Live serial WebSocket | Implemented | Needs backpressure, authorization, and reconnect hardening. |
| Evidence upload | Implemented | Files are stored, but AI currently receives only titles/types. |
| Firmware hashing and watching | Implemented | macOS/Python 3.14 shutdown currently crashes in tests. |
| Git read-only inspection | Implemented | Status, log, and diff support exist. |
| Checkpoints and comparisons | Implemented | Restore validation and archive-limit visibility are missing. |
| Markdown/JSON reports | Implemented | Distribution and user-facing export UX need validation. |
| Tauri sidecar lifecycle | Implemented in source | Packaging pipeline is currently blocked. |
| Database migrations | Migration files exist | Startup currently uses `create_all`; packaged migration execution is not wired. |
| Automated test suites | Present | Full suite is not green in the current environment. |

## 6. Improvements required for reliable end-to-end operation

### P0 — Build, startup, and compatibility

These issues block a repeatable installation or packaged release.

1. **Fix Python package discovery.** `pip install -e "apps/backend[dev]"` and
   the sidecar build fail because setuptools discovers both `app` and
   `alembic` as top-level packages. Add explicit setuptools package discovery,
   include `app*`, exclude `alembic*` and `tests*`, and package required prompt
   or migration resources intentionally.

2. **Pin and enforce a supported Python toolchain.** The project targets
   Python 3.12, but its current `>=3.12` declaration also accepts unvalidated
   Python 3.14. Use Python 3.12 or 3.13 in development and CI until all native
   dependencies are verified on 3.14. Add `.python-version` or equivalent
   toolchain metadata and an upper bound if necessary.

3. **Repair firmware-watcher shutdown.** Watchdog observers are stopped but
   not joined. On this machine, backend tests abort in macOS FSEvents cleanup
   under Python 3.14. Make shutdown idempotent, call `observer.stop()` followed
   by `observer.join(timeout=...)`, and isolate/reset the global watch manager
   between tests.

4. **Run real database migrations.** `init_db()` currently calls
   `Base.metadata.create_all()`. That creates missing tables but cannot safely
   upgrade an existing user database. Run `alembic upgrade head` before the API
   accepts requests, record the schema revision, back up the database before a
   destructive migration, and fail startup with a clear recovery message.

5. **Make process startup failure visible.** The Tauri shell currently logs a
   backend health timeout but still creates the main window. It should instead
   show a native recovery screen with the sidecar exit code, log location,
   retry button, and safe reset/export options.

6. **Produce and test real installers.** Build the sidecar and Tauri app for
   each supported OS/architecture, sign and notarize where required, and test
   installation on clean machines with no Python or Node installation.

### P1 — Complete the actual diagnostic experience

1. **Process evidence content.** The diagnosis context currently includes only
   each evidence item's type and title. Add safe extractors for text, JSON,
   serial logs, PDFs, and images. Use bounded excerpts, OCR or vision only with
   explicit user consent, MIME sniffing, decompression limits, and redaction
   before content leaves the machine.

2. **Improve AI-provider resilience.** Add configurable provider/model
   selection, structured-output handling, bounded retries for transient errors,
   rate-limit responses, cancellation, token/context budgets, and a provider
   health test. Persist useful request metadata without storing keys or raw
   sensitive content in logs.

3. **Make offline and cloud modes explicit.** The UI should clearly identify
   whether diagnosis is simulated or cloud-backed, what data will be sent,
   what was excluded, and how many redactions were applied. A consent preview
   should display the exact outbound context.

4. **Harden serial lifecycle behavior.** Handle unplug/replug, port ownership,
   permission errors, invalid baud rates, reconnect attempts, application
   sleep/wake, and shutdown while reads are active. Bound WebSocket queues and
   persisted serial volume so a noisy device cannot exhaust memory or disk.

5. **Restore firmware watches after restart.** Persisted projects with valid
   firmware paths should be re-registered during backend startup. Watch errors
   and inaccessible folders should be shown in project state instead of being
   silently ignored.

6. **Add native path selection and permission handling.** Users should select
   firmware and Git directories through a Tauri file dialog. The app should
   explain macOS/Windows filesystem permissions and validate that selected
   paths are readable and appropriately scoped.

7. **Finish checkpoint restoration.** A checkpoint should report when its
   archive is incomplete because of the size budget. Add archive integrity
   verification, explicit restore instructions, a dry-run comparison against
   the current workspace, dependency capture, and tests proving that a saved
   checkpoint can be used to reconstruct the recorded state.

### P1 — Data correctness and local security

1. **Add concurrency protection.** Workflow checks and writes should occur in
   transactions that prevent two simultaneous requests from starting separate
   experiments. Add appropriate database constraints and SQLite busy-timeout or
   WAL configuration.

2. **Validate WebSocket project access.** The serial WebSocket currently
   accepts a project ID without first verifying that the project exists. Apply
   the same validation and lifecycle rules used by REST endpoints.

3. **Protect the loopback API.** Binding to `127.0.0.1` prevents remote network
   access, but another local process can still call the API. Generate a random
   per-launch bearer token in Tauri, pass it to the sidecar, inject it into the
   webview, require it for HTTP and WebSocket requests, and never persist it.

4. **Strengthen upload controls.** Verify MIME type from file content rather
   than trusting the browser header, scan archives safely, reject symlinks and
   path traversal, define retention behavior, and ensure partial files are
   removed when a database transaction fails.

5. **Add backup and recovery.** Provide automatic rotating SQLite backups,
   integrity checks, transactional export/import, and a documented recovery
   flow for corrupt databases or missing artifact files.

### P2 — Maintainability, quality, and operations

1. **Generate API types from one source.** TypeScript contracts currently
   mirror Pydantic models manually. Generate a versioned OpenAPI document and
   TypeScript client/types in CI so frontend and backend cannot drift silently.

2. **Expand automated coverage.** Add tests for startup/migration, Tauri
   sidecar discovery, real WebSocket reconnects, watcher shutdown, evidence
   extraction, large uploads, database contention, provider failures, and a
   packaged smoke test. Hardware-in-the-loop serial tests should run separately
   from deterministic CI.

3. **Add continuous integration.** On every change, run formatting, linting,
   type checking, domain tests, backend tests, frontend tests, Rust tests,
   dependency audits, and package smoke builds on supported operating systems.

4. **Resolve dependency findings.** The current npm installation reports five
   moderate, one high, and one critical vulnerability. Review `npm audit`,
   distinguish development-only findings from shipped runtime exposure, update
   safely, and commit a reviewed lockfile. Pin Python and Rust dependencies for
   reproducible builds and automate security updates.

5. **Improve observability.** Use structured rotating logs with correlation
   IDs, component names, and privacy-safe error codes. Add an in-app diagnostics
   bundle that users can review before exporting. Never include API keys or raw
   unapproved evidence.

6. **Add release operations.** Introduce semantic versioning, changelogs,
   signed update metadata, rollback instructions, data-schema compatibility
   rules, and staged release channels.

7. **Complete accessibility and UX validation.** Test keyboard navigation,
   focus management, screen readers, contrast, zoom, reduced motion, error
   recovery, empty states, and long-running operation feedback on each platform.

## 7. Recommended implementation architecture

The existing layered design should be retained. The following rules make it
scalable and testable.

### Dependency direction

```text
UI → generated API client → API routes → application services → domain
                                                ↓              ↑
                                          ports/interfaces ─ adapters
                                                ↓
                                      SQLite, filesystem, serial, AI
```

- Domain code must not import FastAPI, SQLAlchemy, HTTP clients, serial
  libraries, filesystem watchers, or Tauri.
- Services implement use cases and transaction boundaries.
- Routes translate HTTP input/output only.
- External systems are accessed through typed interfaces so real and fake
  adapters can be swapped in tests.
- The frontend never becomes the sole enforcement point for safety or workflow
  rules.

### Backend boot sequence

Implement a single backend bootstrap function used by development, tests, and
the packaged sidecar:

1. Parse and validate configuration.
2. Create the data directory with restrictive permissions.
3. Configure privacy-safe logging.
4. Acquire a single-instance lock for the selected data directory.
5. Back up the SQLite database when a migration is pending.
6. Run Alembic to the expected revision.
7. Initialize repositories and adapter registries.
8. Seed versioned reference data idempotently.
9. Restore valid firmware watchers.
10. Start the HTTP server and report readiness.
11. On shutdown, reject new work, close serial sessions, stop and join
    watchers, close WebSockets, flush logs, and dispose the database engine.

### Use-case boundaries

Each important action should have one service entry point, for example:

- `CreateProject`
- `RecordObservation`
- `ConnectSerialDevice`
- `UploadEvidence`
- `BuildDiagnosticContext`
- `RequestDiagnosis`
- `StartExperiment`
- `CompleteExperiment`
- `CreateCheckpoint`
- `CompareCheckpoints`
- `ExportRecoveryReport`

Each use case should accept typed input, execute within a clear transaction,
return typed output, and emit timeline events only after the state change is
successful.

### Long-running work

Diagnosis, evidence extraction, archive creation, and large report exports
should not block request workers. Introduce a local job abstraction backed by a
bounded in-process queue initially. Persist job state so the UI can show
queued, running, cancelled, failed, and completed states. This can remain fully
local; a distributed queue is unnecessary for a single-user desktop app.

### Contract strategy

Treat the backend OpenAPI schema as the source of truth:

1. Export and version `openapi.json` during CI.
2. Generate TypeScript request/response types and a client.
3. Fail CI when generated files differ from committed files.
4. Version breaking API changes and provide data migrations with releases.
5. Use the same fixtures for Python contract tests and frontend mock-server
   tests.

### Security boundaries

The primary trust boundary is not the internet; it is the boundary among the
webview, loopback API, user-selected files, attached hardware, and optional AI
provider.

Recommended controls are:

- a random per-launch API token;
- strict loopback binding and CSP;
- narrowly scoped filesystem access;
- content-based upload validation and bounded processing;
- secret redaction before logging or provider calls;
- explicit preview and consent before cloud transmission;
- no firmware execution, editing, flashing, or Git mutation;
- immutable audit history for completed experiments and checkpoints.

## 8. Delivery plan

### Phase 1: reproducible developer build

- Fix `pyproject.toml` package discovery.
- Standardize on Python 3.12/3.13 and supported Node/Rust versions.
- Fix watcher shutdown and global test isolation.
- Run all Python, TypeScript, and Rust checks in CI.
- Make `scripts/setup.sh`, `scripts/dev.sh`, and `scripts/test.sh` succeed on a
  clean machine.

**Exit criteria:** one documented command installs the project and one command
runs a completely green test suite on every supported development platform.

### Phase 2: reliable packaged startup

- Wire Alembic migrations into bootstrap.
- Build the PyInstaller sidecar successfully.
- Add authenticated shell-to-sidecar startup.
- Add a native startup/recovery screen.
- Package, sign, and smoke-test installers.

**Exit criteria:** a clean machine can install, launch, restart, upgrade, and
uninstall the application without Python, Node, or Rust installed.

### Phase 3: complete diagnosis and hardware loop

- Add evidence extraction and outbound-context preview.
- Harden provider retries, cancellation, and model configuration.
- Harden serial reconnect, queue limits, and sleep/wake behavior.
- Restore watchers and expose watcher health.
- Add native directory selection and permissions UX.

**Exit criteria:** a user can complete the full workflow using both the fake
device and a supported physical board, including a recoverable provider or
device interruption.

### Phase 4: trustworthy recovery

- Verify checkpoint archive completeness and integrity.
- Capture dependency/toolchain metadata.
- Add dry-run restore comparisons and recovery instructions.
- Add backup, import/export, and database recovery.

**Exit criteria:** an automated test creates a known-good checkpoint, changes
the project, and proves that the report/archive contains enough information to
return to the recorded state.

### Phase 5: production readiness

- Resolve dependency-security findings.
- Complete accessibility and platform QA.
- Add diagnostics bundles, release channels, signed updates, and rollback.
- Document privacy, data retention, supported hardware, and support policy.

**Exit criteria:** release candidates pass CI, packaged smoke tests, hardware
tests, migration tests, security review, accessibility review, and upgrade/
rollback tests.

## 9. Current verification snapshot

The following results were observed in the current workspace on August 4,
2026:

- The development frontend and backend start and respond on loopback.
- The loopback CORS mismatch for `127.0.0.1:1420` has been corrected.
- All 49 pure-domain tests pass.
- All 14 frontend component tests pass.
- The backend suite begins successfully but aborts after eight tests because
  watchdog's macOS FSEvents cleanup crashes under Python 3.14.5.
- The repository setup script cannot complete its editable backend install
  because setuptools detects multiple top-level packages.
- The npm install reports seven dependency vulnerabilities: five moderate,
  one high, and one critical. These require audit and classification before a
  production release.

These results should be treated as a local engineering snapshot, not as a
release certification.

## 10. Definition of end-to-end success

The application functions properly end to end when a non-developer can:

1. Install and launch it without a separate runtime.
2. Create a project and select readable firmware/Git folders.
3. Connect a supported device or choose the fake device.
4. Record and persist serial data, symptoms, and evidence.
5. Preview and run an offline or cloud diagnosis.
6. Receive only schema-valid and deterministically safety-checked experiments.
7. Complete one experiment at a time and preserve its immutable result.
8. Recover from device, provider, app, or computer interruptions without data
   corruption.
9. Mark the project working and create a verified checkpoint.
10. Compare later changes and export enough information to restore the
    known-good state.
11. Upgrade the app without losing projects, evidence, history, or checkpoints.
12. Understand what data stays local and what data, if any, is sent to a cloud
    provider.

Meeting this definition requires finishing the P0 and P1 items before adding
major new product features.
