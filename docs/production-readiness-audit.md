# LastKnownGood — Production Readiness Audit

Current December 8 update: [endpoint hardening sprint](endpoint-hardening-sprint.md). Local alpha.5 preparation is owner-approved; historical evidence below retains its original version and scope.

**Date:** 2026-08-04
**Auditor:** lead full-stack / desktop engineer pass
**Spec under audit:** `LastKnownGood_Production_Buildout_Spec.md`
**Status:** Historical audit snapshot. Sprint 1 remediation is complete; see
[`production-buildout-progress.md`](production-buildout-progress.md) for the
current verified state.

> **Update, 2026-08-04:** Disk space was recovered, Python 3.12 was installed,
> the repository received its own Git baseline, and the Stage 1 defects below
> were addressed. This document preserves the evidence that motivated those
> changes; its unchecked gap tables describe the pre-remediation state.

---

## 0. Blocking environment issue (must be resolved before any build work)

The host machine's disk is **100% full**:

```
Filesystem        Size    Used   Avail Capacity   Mounted on
/dev/disk3s1s1   228Gi    10Gi    32Mi   100%     /
/dev/disk3s5     228Gi   204Gi    32Mi   100%     /System/Volumes/Data
```

**32 MiB free.** Consequences, all verified by attempted commands:

- Shell commands now fail outright with `ENOSPC` when the harness writes command output.
- A Python 3.12 virtualenv cannot be created (~180 MiB needed; the existing 3.14 `.venv` is 181 MiB).
- `cargo check` / `cargo build` cannot run — a Tauri debug target tree is 2–5 GiB.
- The PyInstaller sidecar cannot be built (~300–600 MiB of build artifacts + output binary).
- `npm ci` on a clean clone cannot run.

Sprint 1 acceptance (`setup.sh` → `test.sh` → `dev.sh` from a clean clone) is **physically unachievable** until space is freed.

### Reclaimable, regenerable caches measured on this machine

| Path | Size | Notes |
|---|---|---|
| `~/.npm/_cacache` | 1.0 GiB | `npm cache clean --force` — fully regenerable |
| `~/.cache` | 409 MiB | tool caches |
| `~/.cargo/registry` | 191 MiB | re-downloaded on next build |
| `~/Library/Caches/Homebrew` | 157 MiB | `brew cleanup -s` |
| `~/Library/Caches/pip` | 122 MiB | `pip cache purge` |
| `~/Library/Caches` (total) | 4.1 GiB | includes the above + app caches |

Clearing package-manager caches recovers roughly **1.9 GiB**. A Tauri release build plus sidecar
realistically needs **8–12 GiB** free. This requires the user's decision — see the report
accompanying this document.

---

## 1. Architecture summary (verified against source, not the spec)

Monorepo, three deployable pieces plus a shared type package.

```
FastAPI backend (apps/backend)  ──HTTP+WS──►  React SPA (apps/desktop/src)
        ▲                                              ▲
        │ spawned as PyInstaller sidecar                │ served from ../dist
        └──────────  Tauri 2 Rust shell (apps/desktop/src-tauri)  ──────────┘
```

### Backend layering (`apps/backend/app`) — layering is genuinely respected

| Layer | Files | Verified property |
|---|---|---|
| `domain/` | `safety.py` (208 L), `workflow.py`, `comparison.py`, `mock_diagnosis.py`, `reporting.py`, `hashing.py`, `redaction.py` | **No framework imports.** Confirmed by `scripts/run_domain_tests.py`, a stdlib-only runner that imports these modules with no third-party deps installed and passes 49 tests. This is a real architectural asset. |
| `services/` | `projects.py`, `experiments.py`, `checkpoints.py`, `reports.py`, `timeline.py`, `seed.py`, `serial/`, `firmware/`, `diagnosis/` | Owns use cases; holds transaction boundaries |
| `db/` | `session.py`, `base.py`, `models/entities.py` (257 L) | SQLAlchemy 2.0 ORM |
| `schemas/` | `contracts.py` (398 L) | Pydantic v2 request/response models |
| `api/routes/` | `all_routes.py` (**534 L, single file**) | 9 routers mounted at `/api/v1` |
| `core/` | `config.py`, `paths.py`, `logging.py`, `secrets.py` | Settings, data dirs, log scrubbing, keychain |

### Frontend (`apps/desktop/src`)

React 18 + TypeScript strict + Vite 5 + React Router 6 + TanStack Query 5 + Zustand + react-hook-form/zod.
Screens: `ProjectList`, `NewProject`, `Workspace`, `Checkpoints`, `Settings`, `Help`.
Workspace panels: `SerialMonitor`, `DiagnosisPanel`, `TestDialogs`, `FirmwareTab`, `TimelinePanel`, `ProjectStatePanel`, `EvidenceTab`, `BottomDock`.
API layer: `api/client.ts` (fetch wrapper), `api/hooks.ts` (188 L of query hooks), `api/serialStream.ts` (WS hook).

### Tauri shell (`apps/desktop/src-tauri/src/main.rs`, 127 L)

Picks a free loopback port → spawns `lkg-backend` sidecar → raw-TCP health probe polls
`/api/v1/health` for up to 30 s → builds the window with `window.__LKG_BACKEND__` injected →
kills the child on `RunEvent::Exit`. Capability file correctly restricts `shell:allow-execute`
to the sidecar only.

### Shared types

`packages/shared-types/src/api.ts` (116 L) — **hand-written** TypeScript mirroring
`schemas/contracts.py` (398 L). Aliased as `@shared` in both `vite.config.ts` and `tsconfig.json`.

---

## 2. Current repository tree

```
last-known-good/
├── .env.example              .gitignore              LICENSE  README.md
├── .runtime-data/            ← dev data dir, committed-adjacent (db, logs, project files)
├── .venv/                    ← Python 3.14.5  (spec requires 3.12)
├── apps/
│   ├── backend/
│   │   ├── alembic.ini
│   │   ├── pyproject.toml
│   │   ├── alembic/
│   │   │   ├── env.py  script.py.mako
│   │   │   └── versions/0001_initial_schema.py     ← create_all(), not real DDL
│   │   ├── app/
│   │   │   ├── main.py  dependencies.py  __init__.py
│   │   │   ├── api/routes/all_routes.py
│   │   │   ├── core/{config,logging,paths,secrets}.py
│   │   │   ├── db/{base,session}.py  db/models/entities.py
│   │   │   ├── domain/{safety,workflow,comparison,mock_diagnosis,reporting,hashing,redaction}.py
│   │   │   ├── prompts/{__init__,diagnosis_v1}.py
│   │   │   ├── schemas/contracts.py
│   │   │   └── services/
│   │   │       ├── {projects,experiments,checkpoints,reports,timeline,seed}.py
│   │   │       ├── diagnosis/{service,provider,mock_provider,anthropic_provider,context_builder}.py
│   │   │       ├── firmware/{watcher,git_tracker}.py
│   │   │       └── serial/{manager,adapter,fake_adapter,pyserial_adapter}.py
│   │   └── tests/            ← 13 test modules (see §3)
│   └── desktop/
│       ├── index.html  package.json  package-lock.json  tsconfig.json  vite.config.ts
│       ├── node_modules/     ← installed
│       ├── public/
│       ├── src/              ← screens, components, api, stores, styles, test/setup.ts
│       └── src-tauri/
│           ├── Cargo.toml  build.rs  tauri.conf.json
│           ├── binaries/README.md    ← NO sidecar binary
│           ├── capabilities/default.json
│           ├── icons/README.md       ← NO icon files  (hard packaging blocker)
│           └── src/main.rs
│           (no Cargo.lock — Rust has never been built here)
├── docs/{architecture.md, system-overview-and-roadmap.md, production-readiness-audit.md}
├── packages/shared-types/src/api.ts
├── sample-data/frozen-eink-display/{README.md, serial-log.txt, firmware/eink_display.ino}
└── scripts/{setup.sh, test.sh, dev.sh, build_sidecar.sh, run_domain_tests.py}
```

### Version control finding

`git rev-parse --show-toplevel` returns **`/Users/abdulrahmanqureshi`**. This project is **not its
own git repository** — it is an untracked subdirectory of a repository rooted at the user's home
directory, whose only commit is `da1fbf0 chore: add class skeletons from UML` (an unrelated
project). `git status` at that root scans the entire home directory and takes minutes.

Consequence: there is **no per-stage commit target**. Staging LastKnownGood work would write into
the home-directory repo. This needs a decision (see report) before any stage can be "committed"
as the working method requires.

---

## 3. Current test results (measured)

Toolchain actually present: Python 3.14.5, Node 20.11.1, npm 10.2.4, rustc/cargo 1.95.0
(Homebrew). Python 3.12 was **absent** and was installed during this audit
(`brew install python@3.12` → 3.12.13); no 3.12 venv exists yet.

| Suite | Command | Result |
|---|---|---|
| Domain (stdlib runner) | `.venv/bin/python scripts/run_domain_tests.py` | **49 passed, 0 failed** |
| Backend (pytest) | `pytest apps/backend -q` | **73 passed**, 2 warnings — one of which is a real defect (below) |
| Frontend (vitest) | `npx vitest run` | **14 passed** (3 files) |
| Frontend types | `npx tsc --noEmit` | **clean** |
| Frontend lint | — | **no ESLint installed and no `lint` script** — spec §1.4/§18 require it |
| Rust fmt | `cargo fmt --check` | **FAILS** — `src/main.rs` init-script `format!` is mis-wrapped |
| Rust check/clippy/test | `cargo check` | **Could not run — ENOSPC** (§0) |

### The pytest suite is green but leaking — this is the Stage 1.3 defect, reproduced

`pytest` reports 73 passed *and* emits:

```
PytestUnhandledThreadExceptionWarning: Exception in thread Thread-9
...
sqlalchemy.exc.IntegrityError: (sqlite3.IntegrityError) FOREIGN KEY constraint failed
[SQL: INSERT INTO timeline_events (project_id, event_type, title, ...)]
[parameters: (1, 'firmware_changed', 'Firmware file created: main.ino', ...)]
```

A Watchdog observer thread from an earlier test survived that test's teardown and wrote a
`firmware_changed` timeline event into a **later** test's fresh database, where `project_id=1`
no longer exists. Root causes, all confirmed in source:

1. `FirmwareWatchManager.unwatch()` (`app/services/firmware/watcher.py:65`) calls
   `observer.stop()` but **never `observer.join()`** — it returns while the thread is still
   running its final callbacks.
2. `shutdown()` (`:71`) just loops `unwatch()`, so it inherits the same defect and is not
   idempotent in any meaningful sense.
3. The manager is a **module-level global** (`_watch_manager`, `:105`) with **no
   `reset_*_for_tests()` helper**, unlike `serial/manager.py` which does have
   `reset_manager_for_tests()`.
4. `tests/conftest.py:24-25` resets the serial manager and the DB engine but **never touches the
   watch manager**, so it holds a stale `session_factory` bound to a disposed engine across the
   whole session.

The test suite's green status is therefore misleading: state leaks between tests.

---

## 4. Current build failures

| # | Failure | Evidence | Blocks |
|---|---|---|---|
| B1 | Disk 100% full | §0 | everything |
| B2 | No Tauri icon files — `icons/` holds only `README.md` while `tauri.conf.json` lists 4 icon paths | `ls src-tauri/icons` | `tauri build` fails outright |
| B3 | No sidecar binary — `binaries/` holds only `README.md` | `ls src-tauri/binaries` | `tauri build`, packaged run |
| B4 | `cargo fmt --check` fails | diff on `src/main.rs` | Stage 18 CI |
| B5 | No `Cargo.lock` | file absent | reproducible Rust builds |
| B6 | `pyproject.toml` has **no `[tool.setuptools.packages.find]`** | file read | setuptools auto-discovery sees `app`, `alembic`, `tests` as three top-level packages; flat-layout discovery errors or silently ships `tests`/`alembic` as importable packages |
| B7 | No `[tool.setuptools.package-data]` | file read | `app/prompts/*` non-`.py` assets and Alembic migrations are **not** packaged → the PyInstaller sidecar would ship without migrations |
| B8 | No `.python-version`; `requires-python = ">=3.12"` (unbounded) | file read | dev env silently resolved to 3.14.5 |
| B9 | `scripts/` missing `clean.sh` and `package-macos.sh`; `build_sidecar.sh` is named with an underscore where the spec says `build-sidecar.sh` | `ls scripts` | Stage 1.4 |
| B10 | ESLint absent from `package.json` | file read | Stage 1.4, Stage 18 |

---

## 5. Gap analysis against the specification

Legend: **✅ present** · **⚠️ partial** · **❌ missing**

### Stage 1 — Reproducible developer build
| Item | State | Detail |
|---|---|---|
| `.python-version` = 3.12 | ❌ | absent; venv is 3.14.5 |
| `requires-python >=3.12,<3.14` | ❌ | is `>=3.12`, unbounded |
| setuptools package discovery | ❌ | B6 |
| Prompts / migrations packaged | ❌ | B7 |
| Watcher stop **and join** | ❌ | B-critical, §3 |
| Watcher shutdown idempotent | ❌ | §3 |
| Global watcher state isolated | ❌ | §3 item 3 |
| `setup.sh` | ⚠️ | works, but doesn't validate tools, doesn't pin 3.12, doesn't run migrations, doesn't seed |
| `test.sh` | ⚠️ | runs domain + pytest + vitest only. **No** ruff, mypy, tsc, ESLint, cargo fmt, clippy, cargo test |
| `dev.sh` | ⚠️ | starts uvicorn + Vite; no Tauri option; `trap` kills only the backend PID, not the process group |
| `build-sidecar.sh` | ⚠️ | exists as `build_sidecar.sh`; no `--add-data` for prompts/migrations, so it inherits B7 |
| `package-macos.sh` | ❌ | absent |
| `clean.sh` | ❌ | absent |

### Stage 2 — Reliable backend bootstrap
`app/main.py` `lifespan()` (89 L total file) does: data dirs → logging → `init_db()` → seed. Missing **7 of 11** required steps.

| Required step | State |
|---|---|
| 1 Validate configuration | ❌ no validation beyond Pydantic defaults |
| 2 Data dir with **restrictive permissions** | ⚠️ `ensure_data_dirs()` uses default umask; no `chmod 0700` |
| 3 Privacy-safe structured logging | ⚠️ `configure_logging` rotates and scrubs secrets, but format is plain text — no component, **no correlation ID**, no error code |
| 4 Single-instance lock | ❌ |
| 5 Check DB revision | ❌ |
| 6 Backup before pending migration | ❌ |
| 7 `alembic upgrade head` | ❌ uses `Base.metadata.create_all()` |
| 8 Init repositories/adapters | ⚠️ implicit via lazy globals |
| 9 Seed board profiles idempotently | ✅ `seed_board_profiles` |
| 10 Restore firmware watchers | ❌ **nothing restores watchers at startup** — a watcher only exists if the user PATCHes `firmware_path` in that process's lifetime |
| 11 Start API only after readiness | ❌ routes are mounted before/independently of lifespan success |

Shutdown: closes serial, "stops" watchers (defectively). Missing: reject-new-work gate, WebSocket close, job stop, log flush, engine dispose, lock release. Not idempotent.

### Stage 3 — Migrations and recovery
| Item | State |
|---|---|
| `alembic upgrade head` in production path | ❌ |
| Migration `0001` is real DDL | ❌ it calls `Base.metadata.create_all(op.get_bind())` and `drop_all()` on downgrade. This is a metadata snapshot, not a migration: schema drift is invisible to Alembic and `downgrade` destroys all user data |
| Pre-migration timestamped backup | ❌ |
| Revision check + verify after | ❌ |
| `PRAGMA foreign_keys = ON` | ❌ **not set** — yet the leaked-thread bug in §3 *did* raise `FOREIGN KEY constraint failed`, meaning enforcement is inconsistent across connections and untested |
| `PRAGMA journal_mode = WAL` | ⚠️ `.runtime-data/database/` contains `-wal`/`-shm` files, so WAL is on for that db file, but it is **not set in `create_engine`** — it is leftover file state, not configured behaviour |
| `PRAGMA busy_timeout = 5000` | ❌ |
| Recovery UI | ❌ |
| Migration tests | ❌ no test touches Alembic |

### Stage 4 — Tauri packaging
| Item | State |
|---|---|
| Dynamic loopback port | ✅ `free_port()` |
| Health polling | ✅ 30 s raw-TCP probe |
| Window opens only when healthy | ❌ **defect**: `main.rs:95-97` logs the failure and then builds the window anyway |
| Clean sidecar shutdown | ⚠️ `child.kill()` on exit — SIGKILL equivalent, no graceful stop, so the backend's own shutdown path never runs |
| Prompts/migrations/board profiles in sidecar | ❌ B7 |
| Native startup state | ❌ |
| Native recovery state (exit code, logs, retry, restore, export, reset) | ❌ none of it |
| Icons | ❌ B2 |
| Signing / notarization prep | ❌ |
| Clean-machine smoke test | ❌ |

### Stage 5 — Protect the local API
**Entirely missing.** `grep -rn "token|Authorization|Bearer"` across `apps/backend/app`,
`apps/desktop/src`, `src-tauri/src`, and `packages/` returns **no auth implementation**.

| Item | State |
|---|---|
| Per-launch bearer token, generated by Tauri | ❌ |
| Passed to sidecar / injected into webview | ❌ only `__LKG_BACKEND__` (the URL) is injected |
| Sent on HTTP calls | ❌ `client.ts` sets only `Content-Type` |
| Sent on WS connections | ❌ `serialStream.ts` opens a bare `WebSocket(wsUrl(...))` |
| FastAPI rejects missing/invalid tokens | ❌ no dependency, no middleware |
| Bind 127.0.0.1 only | ✅ default `host = "127.0.0.1"` |
| Restrictive CSP | ✅ present in `tauri.conf.json` |
| **Validate project exists before accepting project WS** | ❌ `serial_ws` (`all_routes.py`) calls `websocket.accept()` immediately, then `hub.subscribe(project_id)` — any integer is accepted |
| CORS | ⚠️ `allow_methods=["*"]`, `allow_headers=["*"]` on fixed origins — permissive, and unnecessary once the token exists |

**Net effect: any local process, and any web page the user visits, can drive the whole API on 127.0.0.1:8724.**

### Stage 6 — Evidence processing
| Item | State |
|---|---|
| Size limit | ✅ 25 MiB via `max_evidence_bytes` |
| Path traversal / filename safety | ✅ `sanitize_filename` + `is_within_directory` in `domain/redaction.py`, with 6 passing unit tests |
| **Content-based MIME validation** | ❌ `upload_evidence` trusts `file.content_type`, i.e. the client's own header |
| Symlink rejection | ❌ |
| Per-type bounded extraction (text / md / serial / JSON / CSV / compiler output / firmware diff) | ❌ files are stored and hashed; **no extraction layer exists** |
| PDF extraction | ❌ `application/pdf` is accepted and stored, never extracted; no PDF dependency present |
| Explicit image consent | ❌ `image/*` is accepted with no consent flag |
| Truncation disclosure | ❌ |
| Partial-file cleanup after failed transaction | ❌ file is written before the DB row is committed |
| ZIP guards | ❌ `application/zip` is **already accepted** with none of the required limits |
| Char/line caps (12 000 / 200 / 300) | ❌ only `serial_excerpt_lines = 40` exists |

### Stage 7 — Diagnosis privacy and provider resilience
| Item | State |
|---|---|
| Provider abstraction | ✅ `diagnosis/provider.py` + mock and Anthropic implementations |
| Deterministic mock output | ✅ `domain/mock_diagnosis.py`, 3 passing tests incl. a frozen e-ink fixture |
| Context builder | ✅ `diagnosis/context_builder.py` (130 L) |
| Schema-valid structured output | ✅ enforced via Pydantic |
| ≤5 hypotheses, exactly 1 test | ✅ asserted in domain tests |
| **Exact outbound context preview endpoint** | ❌ |
| Per-evidence exclusion by the user | ❌ |
| Redaction count surfaced to the user | ⚠️ `redact_secrets` returns a hit count; not exposed in any response |
| Explicit Offline-Demo vs Cloud mode labelling in UI | ⚠️ `ai_provider` setting exists; needs verification of UI labelling |
| Timeout / cancellation / bounded retry / rate-limit handling / health check / schema-repair retry / context budget | ❌ `anthropic_provider.py` is 59 lines — none of this fits in it |

### Stage 8 — Deterministic safety
Strongest area. `domain/safety.py` (208 L) with `tests/test_domain_safety.py` (144 L) —
all passing, framework-free. Needs a line-by-line conformance pass against the spec's full
block/confirm/reject lists rather than repair.

### Stage 9 — Serial lifecycle
| Item | State |
|---|---|
| Fake + real adapters | ✅ `fake_adapter.py`, `pyserial_adapter.py` behind `adapter.py` |
| One connection per project, duplicate rejected | ✅ |
| Session rows + on-disk log + timeline events | ✅ |
| Bounded WS queue (1 000) | ✅ `asyncio.Queue(maxsize=1000)`, drops on full rather than blocking reads |
| Bounded UI buffer (5 000 lines) | ✅ `MAX_LINES = 5000` in `serialStream.ts` |
| Pause without loss | ✅ buffered in `serialStream.ts` |
| **8-state machine** | ❌ only a boolean `connected` is published |
| Reconnect / `reconnecting` state | ❌ no backend reconnect at all; the frontend blindly re-opens the WS every 1.5 s |
| `permission_denied` / `port_busy` / `device_removed` distinguished | ❌ collapsed into `status="error"` |
| Serial log rotation (25 MiB) / retention | ❌ `_pump` opens the log `"a"` and appends unboundedly |
| Disconnect-during-experiment handling | ❌ |
| Search / filter / copy / export / timestamp toggle / auto-scroll / session boundaries | ⚠️ `SerialMonitor.tsx` is 147 L — needs feature-by-feature verification |

### Stage 10 — Firmware and Git
| Item | State |
|---|---|
| Git **read-only** | ✅ `git_tracker.py` is 65 L and only reads |
| Watcher hashes, never executes | ✅ explicit in the module docstring and code |
| Debounce | ✅ 1 s |
| **Native Tauri folder dialogs** | ❌ `tauri-plugin-dialog` is not in `Cargo.toml`; paths are typed into text inputs |
| Watcher restoration at startup | ❌ (Stage 2 item 10) |
| Watcher health exposed | ❌ |
| Clear errors for moved/inaccessible dirs | ❌ `watch()` returns bare `False` |

### Stage 11 — Experiment integrity
| Item | State |
|---|---|
| 5 states | ⚠️ `experiments.py` (172 L) + `domain/workflow.py` model the states; `result_required` is exercised by `test_result_required_before_new_test` |
| One active experiment | ⚠️ enforced in service logic (`get_active_experiment`); **no DB-level unique constraint** |
| **Transactional / concurrency-safe** | ❌ no partial unique index, no `SELECT … FOR UPDATE` equivalent, **no concurrency test** — two simultaneous starts can both pass the check |
| Before/after state capture | ⚠️ needs verification |
| Completed experiments immutable | ⚠️ enforced in service only |
| Amendment events | ❌ |
| Timeline append-only | ✅ `timeline.py` only inserts |

### Stage 12 — Verified checkpoints
`services/checkpoints.py` is **140 lines**; the spec asks for 14 captured categories plus integrity
display, restore dry run, and ordered restoration instructions.

| Item | State |
|---|---|
| Board / components / pins / power / serial settings / firmware hashes / git state | ⚠️ likely (needs field-level verification) |
| Firmware **archive** + archive checksum + completeness report | ❌ |
| Dependency metadata / toolchain metadata | ❌ |
| Successful serial excerpt | ⚠️ `serial_excerpt_lines` setting exists |
| Excluded-file list with reasons | ❌ |
| Restore **dry run** | ❌ |
| Ordered restoration instructions | ❌ |
| Automated recovery verification test | ❌ |
| Comparison | ✅ `domain/comparison.py` + 5 passing tests |

### Stage 13 — Backup, export, recovery
Backup/export/import/recovery: **entirely missing** (`grep` for `backup`/`recovery` in
`apps/backend/app` finds nothing). `services/reports.py` produces Markdown/JSON reports only.
Retention (5/5/3), SQLite integrity check, missing-artifact scan, evidence checksum verification,
transactional export/import with manifest, rollback, recovery mode, safe reset: **all ❌**.

### Stage 14 — Local jobs
**Entirely missing.** No job table, no queue, no states. `run_diagnosis` is synchronous inside the
request, so a slow provider call blocks the HTTP request with no progress, cancellation, or retry.

### Stage 15 — API contract generation
**Missing.** `packages/shared-types/src/api.ts` (116 L) is hand-maintained against
`schemas/contracts.py` (398 L) — a 3.4× size gap that guarantees silent drift. No versioned
`openapi.json`, no generator, no CI staleness gate, no shared fixtures.

### Stage 16 — Observability
| Item | State |
|---|---|
| Rotating file log | ✅ 2 MiB × 3 |
| Secret scrubbing on **every** record | ✅ `SecretScrubFilter` — good design |
| Structured (JSON) records | ❌ plain `%(asctime)s %(levelname)s %(name)s %(message)s` |
| Correlation ID / component / project ID / error code | ❌ |
| Diagnostics bundle | ❌ |

### Stage 17 — Dependency security
No `npm audit` has been reviewed or recorded, no Python audit (`pip-audit`), no `cargo-audit`,
no Dependabot/Renovate config. `package-lock.json` present; **no `Cargo.lock`** (B5).
Frontend is on React Router 6 emitting v7 deprecation warnings during tests.

### Stage 18 — CI
**No CI at all** — no `.github/` directory.

### Stage 19 — End-to-end test
`tests/test_e2e_happy_path.py` is **84 lines** and covers part of the loop in-process via
`TestClient`. Missing from it: outbound-context preview (endpoint doesn't exist), report export,
**app restart + persistence confirmation** (steps 16–17 — the single most important assertion in
the whole spec, since it is the release milestone). No hardware-in-the-loop suite.

### Stage 20 — Accessibility and UX
No accessibility tests, no axe integration. `ErrorBoundary.tsx` and `Toasts.tsx` exist. The
backend's global exception handler does return a `detail` + `suggestion` pair, and `client.ts`
threads `suggestion` through `ApiError` — a good foundation for the "plain language + next step"
rule, but nothing verifies contrast, focus order, or risk-without-colour.

### Stage 21 / 22 — Alpha and release
**Entirely missing.** No fault scenarios, no evaluation template, no CHANGELOG, no versioning
policy, no release/privacy/retention/hardware docs.

---

## 6. Risk register

### Packaging blockers (ordered)
1. **Disk full** (§0) — nothing can be built.
2. **No icons** — `tauri build` cannot complete.
3. **No sidecar binary + prompts/migrations not packaged** (B7) — even a successful bundle would ship a backend that cannot migrate its own database.
4. **Window opens on backend failure** (`main.rs:95`) — a packaged app whose backend dies shows a blank, broken window instead of a recovery screen.
5. **No Cargo.lock** — Rust builds are not reproducible.
6. **No signing/notarization** — macOS Gatekeeper will block the artifact for the alpha testers.

### Dependency risks
- Dev environment resolved to **Python 3.14.5** while `mypy`/`ruff` target `py312` — the suite has never run on the version the spec pins.
- `requires-python = ">=3.12"` unbounded, so this drift is silent and will recur.
- Starlette emits `StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2 instead` — the entire backend test suite depends on a deprecated path.
- No `Cargo.lock`; no audit tooling in any of the three ecosystems.
- Keyring is a hard dependency of the sidecar and needs verifying under PyInstaller on a clean Mac.

### Migration risks
- `create_all()` in both the production path **and** migration `0001` means Alembic has no real DDL history; any future model change produces a migration Alembic cannot reconcile with what shipped.
- `downgrade()` calls `drop_all()` — **destroys all user data**.
- No backup, no revision check, no integrity check, no failure path.
- `PRAGMA foreign_keys` unset, yet FK violations *do* surface (§3) — enforcement is per-connection and inconsistent.
- No `busy_timeout` while `check_same_thread=False` lets watcher and serial threads write concurrently → `database is locked` is likely under real use.

### Hardware lifecycle risks
- **The leaked Watchdog thread is not merely a test-hygiene issue.** The same non-joining `stop()` runs in production shutdown, so a watcher can write a timeline event after the engine is disposed — during app quit, on the user's real data.
- Serial log files grow without bound (25 MiB rotation unimplemented).
- No reconnect: unplugging a board ends the session permanently until the user notices and manually reconnects; `device_removed` is indistinguishable from `error`.
- Disconnect mid-experiment has no defined behaviour, which directly threatens experiment-result integrity — the product's core promise.
- macOS sleep/wake is unhandled.

### Security risks
- **Unauthenticated loopback API (Stage 5, wholly missing)** — highest-severity finding. Any local process or visited web page can create projects, read evidence, and drive experiments.
- **WebSocket accepts any `project_id`** with no existence check and no auth.
- **Client-declared MIME is trusted** on upload; ZIP is accepted with zero archive guards.
- Evidence files are written to disk **before** the DB row commits, leaving orphans on failure.
- CORS `allow_headers=["*"] / allow_methods=["*"]` is broader than needed.
- Good news, verified: secrets never touch the DB or logs (`secrets.py` keychain-only, refuses plaintext fallback; `SecretScrubFilter` on every log record; `test_domain_redaction.py` covers API keys, WiFi passwords, and private-key blocks).

---

## 7. Recommended implementation order

The spec's sprint order is sound. Two deviations, both forced by evidence:

1. **Sprint 0 (new, blocking): free disk space and settle version control.** Neither is optional
   and neither is a code change. See the accompanying report.

2. **Pull "restore firmware watchers at startup" (Stage 10) forward into Sprint 2**, where the
   unified bootstrap is built. Bolting watcher restoration onto a bootstrap sequence afterwards
   means writing the sequence twice.

Otherwise:

- **Sprint 1 — Green build.** Python 3.12 lock, package discovery, package-data, watcher
  stop+join+idempotent shutdown + test isolation, ESLint, the full `test.sh` gate, `clean.sh`,
  `package-macos.sh`, `cargo fmt`. Fix B4/B6/B7/B8/B9/B10.
- **Sprint 2 — Installable macOS build.** Bootstrap (Stage 2), real Alembic migration + PRAGMAs +
  backups (Stage 3), launch token (Stage 5 — do it here, not later; it is the top security
  finding), icons + sidecar data + recovery screen + graceful shutdown (Stage 4).
- **Sprint 3 — Complete diagnostic loop.** Evidence extraction (6), provider resilience and
  outbound preview (7), serial state machine and reconnect (9), native dialogs (10),
  job queue (14 — needed for cancellable diagnosis), OpenAPI generation (15).
- **Sprint 4 — Trustworthy recovery and alpha.** Checkpoint archives (12), backup/export/import
  (13), experiment concurrency (11), structured logs + diagnostics bundle (16), full E2E with
  restart (19), CI (18), audits (17), accessibility (20), alpha materials (21), release prep (22).

---

## 8. Files likely to require modification

### Sprint 1 (exact)
| File | Change |
|---|---|
| `.python-version` | **new** — `3.12` |
| `apps/backend/pyproject.toml` | `requires-python = ">=3.12,<3.14"`; add `[tool.setuptools.packages.find]` and `[tool.setuptools.package-data]`; add `pytest-cov`-free dev extras as needed |
| `apps/backend/app/services/firmware/watcher.py` | `stop()` **+ `join(timeout=5)`** + liveness warning; idempotent `shutdown()`; add `reset_watch_manager_for_tests()` / remove the global |
| `apps/backend/tests/conftest.py` | reset the watch manager per test, and assert no watcher threads survive |
| `apps/backend/tests/test_firmware_watcher.py` | **new** — watcher shutdown/idempotency/no-leaked-threads |
| `apps/desktop/src-tauri/src/main.rs` | `cargo fmt` fix (B4) |
| `apps/desktop/package.json` | add ESLint + `lint` script |
| `apps/desktop/.eslintrc.cjs` (or `eslint.config.js`) | **new** |
| `scripts/setup.sh` | require/locate Python 3.12, validate Node/Rust, run migrations, seed |
| `scripts/test.sh` | add ruff, mypy, tsc, ESLint, cargo fmt, clippy, cargo test |
| `scripts/dev.sh` | process-group cleanup, optional Tauri |
| `scripts/build-sidecar.sh` | rename from `build_sidecar.sh`; `--add-data` prompts + migrations |
| `scripts/clean.sh`, `scripts/package-macos.sh` | **new** |
| `.gitignore` | ensure `.runtime-data/`, `.sidecar-*`, `target/` are ignored |

### Later sprints (anticipated)
`app/main.py` and a new `app/core/bootstrap.py` · `app/db/session.py` (PRAGMAs, dispose) ·
`app/core/config.py` (validation, token) · new `app/core/auth.py` · new `app/core/migrations.py`
and `app/core/backup.py` · `alembic/versions/` (a real initial DDL migration) ·
`app/api/routes/all_routes.py` (**must be split** — 534 L violates the "avoid giant files" rule) ·
`app/services/serial/manager.py` (state machine, reconnect, log rotation) ·
new `app/services/evidence/` package · `app/services/diagnosis/anthropic_provider.py` +
`service.py` (resilience) · new `app/services/jobs/` · `app/services/checkpoints.py` (archives) ·
new `app/services/backup.py` · `app/core/logging.py` (structured + correlation IDs) ·
`src-tauri/{Cargo.toml,tauri.conf.json,src/main.rs}` + `icons/` + dialog plugin ·
`src/api/{client.ts,serialStream.ts}` (token) · `packages/shared-types/src/api.ts`
(**replace with generated output**) · new `.github/workflows/ci.yml`.

---

## 9. What is genuinely good and must be preserved

Worth stating explicitly, because the repair list is long:

1. **The framework-free domain layer is real, not aspirational.** `scripts/run_domain_tests.py`
   proves it by importing every domain module with zero third-party packages installed. Keep this
   runner — it is a load-bearing architectural test.
2. **Deterministic safety validation lives in the domain** (`safety.py`, 208 L / 144 L of tests),
   independent of the AI provider, exactly as the spec demands.
3. **Secret hygiene is already correct**: keychain-only storage that refuses a plaintext fallback,
   plus a log filter that scrubs every record, plus unit tests for the redaction patterns.
4. **The mock provider is a frozen, deterministic fixture** with an asserted top hypothesis —
   the right foundation for Offline Demo Mode.
5. **Bounded-by-default streaming**: the WS queue drops rather than blocking hardware reads, and
   the UI buffer is capped. Both already match the spec's numbers.
6. **The Tauri capability file is minimal** — sidecar execution only.
