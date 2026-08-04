# LastKnownGood Production Buildout Progress

**Updated:** 2026-08-04  
**Specification:** `LastKnownGood_Production_Buildout_Spec.md`  
**Current milestone:** Sprint 1 complete; Sprint 2 is next.

## Completed: Sprint 1 — Green Build

- Python is pinned to 3.12 with `.python-version` and
  `requires-python = ">=3.12,<3.14"`.
- Setuptools explicitly includes `app*` and excludes the old Alembic and test
  trees.
- Alembic resources and diagnosis prompts are included in built wheels and the
  PyInstaller archive.
- The migration tree lives under `app/migrations` so it can ship with the
  sidecar.
- Watchdog observers stop and join idempotently, process-global watcher state
  is reset between tests, and lifecycle/race tests cover the previous leak.
- macOS uses `PollingObserver` because watchdog 6.0's native FSEvents extension
  crashes during stream invalidation on this host even with correct stop/join
  teardown.
- Backend shutdown closes serial sessions, watchers, the SQLAlchemy engine,
  and log handlers in dependency order.
- Strict Ruff and mypy gates pass, including pySerial type information.
- ESLint 9 with type-aware TypeScript rules is installed and passing.
- Rust formatting, compilation, Clippy with warnings denied, and tests pass.
- Tauri icons and `Cargo.lock` exist.
- Standard scripts are implemented:
  - `scripts/setup.sh`
  - `scripts/test.sh`
  - `scripts/dev.sh`
  - `scripts/build-sidecar.sh`
  - `scripts/package-macos.sh`
  - `scripts/clean.sh`
- The old `scripts/build_sidecar.sh` name remains as a compatibility wrapper.
- The PyInstaller sidecar builds, starts, answers `/api/v1/health`, and shuts
  down cleanly.
- Tauri builds an unsigned Apple-silicon DMG successfully.

## Verification record

| Check | Result |
|---|---|
| `scripts/setup.sh` | Pass; editable install, `npm ci`, migration, seed |
| Ruff format | 68 files formatted |
| Ruff lint | Pass |
| mypy strict | 52 source files pass |
| Pure domain tests | 49 pass |
| Backend tests | 88 pass; 1 upstream deprecation warning |
| TypeScript | Pass |
| ESLint | Pass with zero warnings |
| Frontend tests | 19 pass |
| Vite production build | Pass |
| Rust fmt/check/Clippy/test | Pass |
| Frozen sidecar smoke test | Pass |
| `scripts/dev.sh` | Backend health 200; frontend 200 |
| DMG verification | Valid HFS disk image |

Generated artifact:

```text
apps/desktop/src-tauri/target/release/bundle/dmg/
LastKnownGood_0.1.0_aarch64.dmg
```

SHA-256:

```text
ab4aa575ea041334e0c2d803a40c26f75cb088e3bfc1ae1e44d77c4fcabb49c4
```

The artifact is intentionally unsigned and unnotarized. It is a local
engineering build, not an Alpha distribution.

## Known non-blocking findings

- FastAPI/Starlette emits one upstream TestClient deprecation warning about a
  future `httpx2` transition.
- The installed Node 20.11.1 is older than the preferred current Node LTS and
  triggers an engine warning from one ESLint transitive dependency, although
  install, lint, tests, and builds pass. Upgrade the build host before release
  CI is declared reproducible.
- npm reports seven dependency advisories. They still require the Stage 17
  exploitability review; no forced audit upgrade was applied.
- The macOS build is not signed or notarized.

## Next: Sprint 2 — Installable macOS Build

Implement Stages 2 through 5 in this order:

1. Create one backend bootstrap used by development and the frozen sidecar.
2. Add validated configuration and restrictive data-directory permissions.
3. Add a single-instance data-directory lock.
4. Configure SQLite foreign keys, WAL, and busy timeout on every connection.
5. Replace production `create_all()` with packaged Alembic migrations.
6. Run integrity checks and timestamped backups before pending migrations.
7. Verify the migration revision after upgrade and fail readiness clearly.
8. Restore valid firmware watchers after startup.
9. Generate a random per-launch token in Tauri and require it for HTTP and
   WebSocket requests.
10. Open the main window only after authenticated readiness succeeds.
11. Add a native startup recovery screen with retry, logs, backup/export, and
    reset paths.
12. Add signed/notarized clean-machine install, restart, upgrade, uninstall,
    and persistence tests.

## Sprint 2 exit criteria

- Development and packaged builds execute the same bootstrap and shutdown
  sequence.
- A pre-existing database migrates only after integrity check and backup.
- Failed migrations never expose a partially ready API.
- A second process cannot open the same data directory.
- Requests without the launch token are rejected, including WebSockets.
- Sidecar failure produces recovery UI instead of the normal application.
- The signed/notarized application launches on a clean supported Mac and
  preserves state across restart and upgrade.
