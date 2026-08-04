# Phase 2 — Reliable Startup and Recovery

Status: implemented and automated tests passing  
Completed: 2026-08-04

## Goal

Make development, test, and packaged-sidecar startup use the same fail-closed lifecycle so the API cannot report readiness before the data directory, database, migrations, reference data, and persisted watchers are usable.

## Architecture

`bootstrap_application()` is now the lifecycle owner used by the FastAPI lifespan. It produces an `ApplicationContext` that owns the selected settings, data root, instance lock, migration result, SQLAlchemy engine/session factory, firmware watcher manager, serial manager, WebSocket hub, watcher health, and shutdown coordination.

```text
validated Settings
      ↓
private data-directory layout (0700)
      ↓
single-instance lock for that data directory
      ↓
SQLite integrity check + revision discovery
      ↓
checksummed backup (existing database)
      ↓
packaged Alembic upgrade + revision verification
      ↓
SQLAlchemy engine with FK/WAL/busy-timeout pragmas
      ↓
idempotent board seeding + optional demo seed
      ↓
persisted watcher restoration and health counts
      ↓
ready
```

Any startup error updates a safe startup status with an error code, stops any partially created watcher/engine resources, releases the instance lock, and prevents FastAPI from accepting normal traffic.

Shutdown is idempotent and ordered: active serial resources and WebSocket subscribers, watcher threads, SQLAlchemy connections, the instance lock, and log handlers are handled in dependency order.

## Files implemented

- `apps/backend/app/core/bootstrap.py`: unified bootstrap, application context, watcher restoration, shutdown coordination.
- `apps/backend/app/core/instance_lock.py`: advisory per-data-directory process lock with PID/timestamp metadata.
- `apps/backend/app/core/startup.py`: thread-safe startup state and safe error reporting.
- `apps/backend/app/core/config.py`: loopback/port/path validation and bounded backup retention.
- `apps/backend/app/core/paths.py`: private data layout including backup and export roots.
- `apps/backend/app/core/logging.py`: privacy-safe JSON-lines logging with secret scrubbing.
- `apps/backend/app/db/migrations.py`: migration discovery, integrity checks, backups, retention, manifest verification, and restore.
- `apps/backend/app/db/session.py`: bootstrap-selected engine configuration and idempotent disposal.
- `apps/backend/app/migrations/env.py`: accepts the programmatically selected database URL.
- `apps/backend/app/main.py`: uses the unified lifecycle for all application starts.
- `apps/backend/app/api/routes/all_routes.py`: exposes startup/readiness state through health reporting.
- `apps/backend/app/services/serial/manager.py`: idempotent singleton shutdown and WebSocket queue cleanup.
- `apps/backend/tests/conftest.py`: integration tests now reach the database exclusively through normal bootstrap.
- `apps/backend/tests/test_startup_and_recovery.py`: Phase 2 acceptance coverage.

## Recovery behavior

For existing databases, startup produces one of two retained backup classes:

- `backups/app-start`: current-schema snapshot before ordinary startup;
- `backups/pre-migration`: snapshot before an Alembic upgrade.

Five backups of each class are retained by default. A backup directory contains:

- `database.sqlite3`, created with SQLite's online backup API and used for recovery;
- copies of the source database plus WAL/SHM components when present;
- `manifest.json` with backup type, UTC timestamp, application version, source and target revisions, recovery filename, and SHA-256 checksums.

Restore validates every declared checksum and the restored SQLite integrity before atomically replacing the database. It first creates a `pre-restore` safety backup of the current database. The current Phase 2 layer is a backend recovery service; the user-facing startup recovery screen and native actions are scheduled for Phase 4 as required by the execution order.

## Automated results

Commands executed from `apps/backend`:

```text
../../.venv/bin/ruff check app tests
All checks passed

../../.venv/bin/mypy app tests
Success: no issues found in 72 source files

../../.venv/bin/pytest -q tests/test_startup_and_recovery.py
10 passed

../../.venv/bin/pytest -q
98 passed, 1 third-party deprecation warning
```

The warning comes from FastAPI's `TestClient` compatibility shim and does not indicate an application test failure.

## Acceptance coverage

- [x] Fresh database is migrated to Alembic head.
- [x] Existing current database is backed up and retains data.
- [x] Existing unversioned database is backed up and migrated.
- [x] Simulated failed migration preserves a validated recovery backup.
- [x] Backup checksums are verified and restore round-trip preserves data.
- [x] Tampered backup is rejected before restore.
- [x] Corrupt database fails closed with a stable error code.
- [x] Startup failure releases the instance lock.
- [x] Duplicate application instance is rejected.
- [x] Required SQLite pragmas are applied on connections.
- [x] Persisted valid firmware watcher is restored.
- [x] Watcher threads are joined during shutdown.
- [x] Repeated shutdown is harmless.
- [x] Full backend suite passes through the unified bootstrap.

## Deferred by the required phase order

- Per-launch HTTP/WebSocket authentication and restrictive origin handling: Phase 3.
- Tauri startup progress/failure UI and native recovery actions: Phase 4.
- Persisted bounded job manager and job cancellation: Phase 7.
- Full export/import, missing-artifact scan, recovery mode, and confirmed reset: Phase 10.
- Clean-machine, signed, notarized, and Gatekeeper validation: Phase 12 and external/manual validation.

