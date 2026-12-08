# Production completion audit

Reviewed December 6, 2026. Baseline commit: `7080490e0e574e0ea8fa87fcdf0d5ece5c280bf6`; manifests: `0.1.0-alpha.4`. The pre-existing untracked `project-production-rundown.md` is preserved. The supplied directive and that rundown were read; no separate complete production implementation review was attached or found under that name.

## Fresh baseline evidence

- Full `scripts/test.sh`: passed Python format/lint/strict mypy, 179 backend tests, frontend type/lint/build, 30 frontend tests, Rust fmt/check/Clippy/test (1). The 49 standalone domain checks overlap the 179 backend tests and are not additive.
- Generated OpenAPI drift check and version consistency: passed.
- GitHub connector: releases collection returned `[]`; push runs for baseline SHA returned `[]`. No download-ready release exists in this evidence. No remote writes performed.
- Initial packaging attempt failed under restricted DNS. A network-enabled baseline ad-hoc app/DMG build then passed. A final rebuild of the changed source is recorded below; historical artifacts are not treated as current evidence.
- Security tools were installed/downloaded into isolated `/tmp` locations. Initial findings and final results are recorded below; no system Node installation or signing credentials were changed.
- Full logs are temporary at `/tmp/lkg-production-{quality,package}.log`; final results below supersede in-progress entries.

## Capability classification at baseline

| Capability | Classification | Evidence / qualification |
| --- | --- | --- |
| Projects, observations, workflow, timeline | Implemented and automatically verified | API/domain/integration suites |
| Pin/component CRUD backend | Implemented and automatically verified | Routes/models/tests; cross-project reference and input validation need hardening |
| Complete configuration/hardware editor UI | Partially implemented | Creation exists; workspace lacks complete editors |
| Project revisions and obsolete proposal invalidation | Missing | No revision fields or freshness guard |
| Offline diagnosis, cloud adapters and structured output | Implemented and automatically verified | Mocked adapter and domain tests only |
| Live provider correctness and model availability | Blocked by external access or credentials | Needs authorized accounts and explicit spending limits |
| Exact-context approval | Partially implemented | Digest binds context/images but not provider/model/request configuration |
| Camera capture and photo quality guidance | Implemented but manually unverified | UI and automated quality checks; packaged permissions not exercised |
| Deterministic safety and one-test workflow | Implemented and automatically verified | Safety/domain/API tests; DB active-experiment constraint missing |
| Serial bounds/reconnect/rotation/retention | Implemented and automatically verified | Fake-adapter resilience tests; physical behavior unverified |
| Physical four-board compatibility/sleep-wake | Blocked by external access or credentials | Hardware availability required; no physical test performed |
| Checkpoints, archive verification, comparisons/reports | Implemented and automatically verified | Integration/failure tests; preview currently extracts and needs separation |
| Full export/import/rollback | Partially implemented | Automated recovery tests; crash journal and cross-machine path portability need inspection/hardening |
| Packaged clean install/recovery/upgrade | Implemented but manually unverified | Fresh artifact build and isolated native/clean Mac tests required |
| Typed business errors and feature route modules | Missing | Services import HTTPException; routes centralized |
| Persisted local jobs | Partially implemented | Tests pass; retry/interruption/idempotency require further inspection |
| Generated API contracts | Implemented and automatically verified | Drift gate passes |
| CI/release definitions | Implemented but manually unverified | Definitions inspected; no baseline push-run evidence |
| Signed/notarized DMG distribution | Blocked by external access or credentials | No releases; credentials not inspected/changed |
| Human research | Partially implemented | Protocol/templates exist, scenario reset commands are placeholders; no participant results |

## Ordered sprint plan and long-term fixes

1. **Baseline and tracking:** fresh gates, security/package evidence, explicit external matrices. Preserve this evidence rather than reuse historical artifacts.
2. **Product configuration and freshness:** reuse existing entities/hooks; add accessible project/component/pin editors and relinking, structured expected/observed capture, revision tracking, stale proposal rejection, onboarding/checkpoint clarification. Test validation, cross-project links, transactional history, revision changes, and UI persistence/errors.
3. **Application boundaries:** split routes by feature preserving paths/operation IDs; replace service HTTP exceptions with typed application errors mapped at the transport boundary. Add DB active-test constraint, explicit mutation ownership and job recovery improvements with failure tests.
4. **Diagnosis and safety:** bind approval to provider/model/request parameters/images/revision; validate evidence/visual references; revalidate proposals before start and reject stale/unsupported actions.
5. **Serial:** inspect existing implementation; expose separate display/acquisition losses; test ambiguous identity, byte decode, queue limits, reconnect and experiment interruptions; leave physical rows pending.
6. **Recovery:** read-only preview separate from extraction, archive boundary tests, external archive checksum, portable paths, coordinated snapshots and crash-recovery journal; disposable directories only.
7. **Provider/camera:** explicit unverified capability labels and owner-run live/native matrices; no paid calls without budget authorization.
8. **Distribution:** protected release environment, least privilege, prerelease-safe download link, package and signing gates; no credentials changed and no release publication.
9. **Artifact validation:** fresh checksum/architecture/macOS evidence and native/clean-install matrix; never equate browser tests with native verification.
10. **Research:** reproducible safe simulated faults, owner materials and simulated dry run; require 4/5 independent loop completion and 4/5 comparison/recovery understanding; never fabricate participants.

## External release blockers

Developer ID/notarization credentials and protected environment configuration; actual clean Mac/upgrade fixture; physical target boards/cables; approved live-provider credentials with spending limits; five actual participants. Continue independent implementation while these remain pending. Production readiness remains unproven.


## Implementation completed in this pass

- Added `ProjectSettings` with reusable existing entities/hooks for project, board, power, firmware/Git relinking, serial preferences, component and pin CRUD. Forms preserve edits on errors, expose named controls and confirmation for removal. Added expected/observed/recent-change capture, onboarding, activity filtering, and explicit archive/physical-functionality distinction.
- Migration `0005`: project revisions, proposal revision/fingerprint, SQLite partial unique active-test index. Old proposals without trusted revisions are cancelled; completed history is retained. Optimistic project revisions detect concurrent updates. Configuration/evidence/symptom changes invalidate proposed tests; firmware/configuration fingerprints are rechecked before start. Active tests retain their result requirement.
- Split `all_routes.py` into feature modules with a stable router import facade and unchanged existing paths/operation IDs. Services no longer import FastAPI exceptions; typed application failures map at the boundary. Invalid hardware/result evidence references are rejected in the owning project. Mutation/history changes share the request transaction; job operation/result rows commit together.
- Diagnosis approval now binds provider, model, timeout/retry/context settings, project revision, serial inclusion and image checksums. Provider I/O releases the DB transaction, then checks freshness before accepting results. Evidence is explicitly described as untrusted in prompts. Full typed action allowlisting and comprehensive model/electrical-safety assurance remain open.
- Running file jobs drain their threads during shutdown and cannot be falsely labelled cancelled mid-write; diagnosis remains cancellable. Retries check capacity/duplicates. Interrupted non-idempotent file jobs fail for review rather than automatically repeating unknown writes.
- Serial status reports acquired lines, WebSocket message evictions and persistence failures; unknown device/driver acquisition loss is not presented as zero. Ambiguous reconnect candidates require manual intervention. Reads are bounded; deliberate reset pulses and input clearing were removed from connection setup. Physical behavior is still unverified.
- ZIP member validation now bounds entries/bytes/compression and rejects traversal/symlink/encryption/duplicate/case/file-directory ambiguity. Read-only preview is separate from explicit checksum-bound extraction. Actual archive checksum stays external; legacy manifest payload digest remains compatibility-labelled. Full import has a durable activation journal with rollback/commit recovery before migrations; empty-data import is covered. Exhaustive crash/power-loss tests and concurrent artifact/export coordination remain open.
- All five synthetic research scenarios are resettable and scripted Offline Demo output is labelled. Automated dry run completes controlled tests and checkpoints across all five; this is not five participants or physical research. Protocol now requires 4/5 independent loop and 4/5 comparison/recovery understanding.
- Patched dependencies and moved developer/CI tooling to Node 24, Vite 8, Vitest 5, React Router 7 and Zod 4. Camera CSP allows local blob previews/media and the native bundle declares its camera entitlement. Native permission states remain untested.
- Release workflow now names `macos-release` and narrows write permissions; prerelease links use Releases instead of `/releases/latest`. Protected-environment reviewers/secrets/tags are still owner configuration. Installation explicitly states no official release was present in the audit. No remote mutation/publication occurred.

## Final measured source checks

| Gate | Result |
| --- | --- |
| Full `scripts/test.sh` | Passed with isolated Node 24, offline fetched Rust dependencies, debug info/incremental compilation disabled to fit host disk |
| Python format/lint/strict mypy | Passed; 81 application source files typed |
| Backend pytest | **198 passed**, one development-only Starlette TestClient deprecation warning |
| Standalone domain runner | **49 passed**, overlapping the 198 backend tests |
| Frontend type/lint/Vitest/build | Passed; **33 tests across 8 files** |
| Rust fmt/check/Clippy/test | Full script passed before native-isolation fix; follow-up release Clippy and **2 Rust tests** passed after that fix |
| Generated contracts/version/diff whitespace | Passed; version remains `0.1.0-alpha.4` |
| Synthetic research dry run | All five fixtures completed diagnosis → test → result → working → verified archive/checkpoint in isolated test data |

Baseline and final counts are separate snapshots, not additive. New tests cover revision invalidation, transactional failed changes, cross-project links, firmware freshness, DB uniqueness, approval identity, evidence references, unsafe archive layouts, import journal rollback/commit, empty export/import, read-only preview and editor submissions/error preservation.

## Fresh security results

| Scan | Baseline | Final result |
| --- | --- | --- |
| npm full tree | 22 findings | **0 advisories** after compatible and tested major toolchain/runtime dependency updates |
| pip-audit installed environment | 36 advisories in certifi/pypdf | **0 advisories**; dev and sidecar use pypdf 7.3.0 and certifi 2026.11.20 |
| RustSec lockfile | cookie/url vulnerabilities, Tokio unsoundness, yanked pin-project-lite | **0 vulnerability-class findings**; cookie 0.18.3, url 2.5.9, Tokio 1.53.3, pin-project-lite 0.2.19 |
| Gitleaks history | Two synthetic test-fixture findings | **No unexcepted findings** using exact historical fingerprints in `.gitleaksignore` |
| Gitleaks application source | Current backend/frontend scanned | **No findings**; no live credentials inspected |

RustSec still reports seven upstream unmaintained crates and a glib unsoundness warning. `cargo tree --target aarch64-apple-darwin -i glib` and `-i chrono` show neither in the supported macOS dependency graph; other warnings still require release-commit applicability review. They were not silently suppressed. Gitleaks exceptions are only the exact known synthetic redaction fixtures, not a blanket production-directory allowlist.

Host: Apple-silicon arm64, macOS 15.3.1 (24D70). Low disk space interrupted one intermediate test run and an isolated tool install; only regenerable build intermediates were removed. The final source gate was rerun successfully afterward. Restricted-network attempts are not reported as passes; required packages/advisories were fetched through network-enabled tool execution. No user data reset/import occurred. A later native inspection attempt exposed a separate isolation defect; its correction and exact restoration are documented below.

## Remaining work and release decision

The next sprint should complete typed diagnostic actions, broad project/session UX evaluation, concurrency-safe snapshot coordination across all artifact writers, exhaustive journal crash/fault injection, native accessibility/camera checks, and release-commit hosted CI evidence. The feature editors and route split are complete locally; they no longer belong on the missing-feature list.

Physical boards, paid providers with explicit spending limits, real clean-machine/Finder/upgrade testing, Developer ID/notarization credentials and actual human sessions remain external blockers. No claims of clean-machine safety, electrically verified wiring, signed distribution, or participant success are made. Keep the conservative ~70% readiness estimate until these gates and remaining engineering are closed.


## Native test isolation incident and correction

The first direct native launch requested a disposable `LKG_DATA_DIR`, but the existing Rust shell hardcoded the default Application Support directory and replaced that override. The CUA native inspection timed out and also started an additional artifact instance. Startup migrated the default database from 0004 to 0005; this was an unintended test-side effect, not authorized user-data testing. No visual/native user-flow pass is claimed.

Both exact test-artifact instances and their lock-holding backends were stopped. Read-only comparison found only the schema version change among pre-existing row fields; every existing data-table row was unchanged. Under the instance lock, the checksummed pre-migration backup was restored, after first preserving the upgraded database in a separate `backups/native-validation-preserved-*` folder. Integrity check passed and revision 0004 was confirmed. No user rows were deleted or reset. The verified pre-migration backup and the preserved upgraded copy remain available; the incident is not concealed as an isolated-test pass.

The shell now honors explicit absolute `LKG_DATA_DIR`, rejects empty/relative overrides without default fallback, and retains the ordinary default when no override is supplied. A pure Rust regression test covers all four cases. Further native automation uses a supervised direct launch with explicit disposable data and independently verify that the default database remains byte-identical; CUA must not auto-launch the ordinary app during this validation.


## Final distributable artifact and native isolation evidence

The final app/DMG was rebuilt **after** the shell isolation fix. It uses the already rebuilt unchanged Python sidecar, patched dependencies and the completed frontend. This is an uncommitted working-tree engineering artifact based on `7080490`, not an official release.

| Item | Observed result |
| --- | --- |
| Version / architecture / host | `0.1.0-alpha.4` / arm64 / macOS 15.3.1 (24D70) |
| DMG | `apps/desktop/src-tauri/target/release/bundle/dmg/LastKnownGood_0.1.0-alpha.4_aarch64.dmg` |
| Size | 25,464,297 bytes (about 24.3 MiB) |
| SHA-256 | `a0fdde4f897c658eaf72fecb0679e3b28ef4113bd0fa0772e2bb6c706457f4fc` |
| Checksum file | Same directory, `.dmg.sha256` |
| App integrity | `codesign --verify --deep --strict --verbose=2`: passed, **ad-hoc identity only** |
| Disk-image integrity | `hdiutil verify`: VALID |
| Frozen sidecar | Authenticated readiness and termination smoke passed against disposable data |
| Final shell checks | Release Clippy with warnings denied passed; both Rust tests passed; plist syntax and Rust format passed |
| Supervised native startup | Explicit temporary data/database, backend ready, zero seeded projects: passed |
| Default data isolation | Default database SHA-256 unchanged during the corrected supervised test: **passed** |
| Process cleanup | Temporary data lock released after supervisor termination: **passed** |
| Graceful native UI quit | Not observed; signal termination did not publish a stopped startup marker, so no graceful-Finder-quit claim is made |
| Visual/native/camera user flows | Not verified; the native inspection tool timed out |
| Developer ID / notarization / staple / Gatekeeper | **Not performed**; this artifact is not an official downloadable signed release |

The earlier native-test migration was restored from `/Users/abdulrahmanqureshi/Library/Application Support/LastKnownGood/backups/pre-migration/20261206T192823.497004Z/database.sqlite3`. All pre-existing table rows were compared and verified unchanged. The upgraded file was additionally preserved at `/Users/abdulrahmanqureshi/Library/Application Support/LastKnownGood/backups/native-validation-preserved-984b771dfdef4fb9bdcdee652724375b/database.sqlite3`. Restored database revision: `0004`; corrected disposable-test database revision: `0005`. Do not use the historical default-data test as evidence of clean-machine or isolated validation.

No release, tag, push, signing-credential change or paid-provider request was made. The repository Releases collection was empty when checked. Next work remains the engineering and external gates listed above and in the readiness checklist; this pass does not declare production completion.

## December 7 next development sprint

The current implementation and authoritative verification record are in [next-development-sprint.md](next-development-sprint.md). This sprint adds backend-compiled typed actions v1, coordinated database/artifact exports, repeatable journal fault recovery and staged legacy upgrade, optional local Capture Inbox, independent native isolation guards and a supervised workflow harness. Backend tests increased to 262 and frontend tests to 36; standalone domain 49 overlaps the backend count. The conservative readiness estimate remains approximately 70%, subject to the unchanged external production gates.

The native harness first refused while the ordinary application held its lock. After the user closed it, both supervised cases passed: normal UI-command shutdown/offline import/restart and separate forced termination, with effective-root verification, released sidecar locks and unchanged real-data fingerprints. See the sanitized results linked from the sprint report. The previous isolation incident and corrective evidence above remain part of this audit. No SDK/device, live paid-provider, actual participant, clean-Mac or notarized-release evidence is implied by synthetic tests. New Rust advisories discovered in the refreshed scan were patched by updating serde_json to 1.0.157; upstream warning review remains explicit in the sprint report.

## Next-release validation round — December 7

[The release audit](next-release-audit.md) is authoritative for this round: 288 backend, 38 frontend and 3 Rust tests pass; 49 domain checks overlap. Both final source-verified packaged cases pass after fixing a real commit-before-response race. Migration 0007 preserves hypothesis provenance; explanatory grounding, repeat detection, redaction and modal focus are improved. Local assets/manifests/checksums are prepared at alpha.4 with ad-hoc integrity only. Physical/genuine-photo/live-provider/camera/clean-Mac/participant/signing/hosted gates remain open; readiness stays approximately 70%. No alpha.5 bump, tag or release was authorized or published.
