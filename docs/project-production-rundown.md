# LastKnownGood: production status, features, and architecture

Updated December 7, 2026. The next development sprint builds on `3e026e5`; see [the next-release audit](next-release-audit.md) for current verification, defects fixed, artifact identity and remaining gates. Current application version: `0.1.0-alpha.4`.

## 1. Where the project stands

LastKnownGood is a functional, local-first desktop debugging workspace for ESP32 and Arduino projects. Its core loop is implemented: record a problem, collect evidence, generate hypotheses, perform one reversible test, record the result, and save a known-good checkpoint.

**Assessment: approximately 70% ready for a dependable Apple-silicon macOS production release, with 30% of readiness work remaining.** Core feature implementation is closer to **85% complete** for that scope. The difference is release assurance: code exists for many safeguards, but signed distribution, real hardware, live providers, clean-machine recovery, and user validation still lack completed evidence in this checkout.

These are engineering estimates, not measured completion statistics, time estimates, or a guarantee of reliability. The scope is the current single-user macOS product; Windows, Intel Mac, Linux, collaboration, and cloud sync are outside this estimate. A blocking safety or recovery finding can prevent release regardless of the score.

| Readiness area | Weight | Estimated complete | Contribution | What remains |
| --- | ---: | ---: | ---: | --- |
| Core workflow and usable UI | 25% | 85% | 21.25 points | Complete configuration editors and validate ordinary-user journeys |
| Backend, data integrity, and recovery | 25% | 85% | 21.25 points | Packaged recovery/upgrade drills, fault testing, and fixes |
| Physical hardware and live AI | 20% | 60% | 12 points | Four-board matrix, sleep/wake, live provider and photo checks |
| Distribution and release security | 20% | 50% | 10 points | Release-commit CI/audits, Developer ID signing, notarization, clean install |
| User validation and support | 10% | 50% | 5 points | Five-user study, resolve critical findings, verify support instructions |
| **Weighted total** | **100%** | | **69.5 ≈ 70%** | **Approximately 30% remaining** |

## 2. What users can do, section by section

### Projects and new project

**User:** Open an existing project or the seeded Frozen E-Ink Display demo. Create a project with a name, description, board, power source, firmware folder, and optional Git repository. Packaged desktop builds provide native folder selection.

**Backend:** Project/board routes persist structured records in SQLite. Project services initialize workflow state and timeline history; linked firmware folders are watched. ESP32, ESP32-S3, Arduino Uno, and Arduino Nano are target profiles, not a completed compatibility certification.

**Update:** The workspace now links to **Edit project and hardware**. Its dedicated settings screen edits project/board/power/serial preferences, firmware/Git folders, components, and pins. It supports relinking, nullable fields, deletion confirmation, server error preservation, and accessible control names. Automated UI/API checks cover saving and validation; native usability and a full accessibility audit remain pending.

### Workspace: project state and symptoms

**User:** See current status, board, pin map, components, latest symptom, and last known-good checkpoint. Report a symptom with text and optional circuit photo, record notes/changes through the available observation flow, mark the project working, and save a checkpoint.

**Update:** The symptom form now separates expected behavior, observed behavior, and recent changes while retaining the existing observation entity. Project configuration/evidence changes increment a revision and cancel obsolete proposed tests; starting a test also checks firmware/configuration fingerprints.

**Backend:** Observation routes store symptoms and notes; project services apply workflow transitions. Diagnosis requires a symptom. Saving a checkpoint requires a working project. These rules are enforced server-side as well as in the UI.

### Circuit photo and camera capture

**User:** Choose a photo or use the camera, review capture-quality guidance, and confirm the board before submitting the photo-backed symptom. Diagnosis can show visual inspection, estimated board/peripherals, uncertainty, and retake guidance.

**Backend:** The photo becomes checksummed project evidence. The context builder verifies image paths/checksums and applies attachment limits. Cloud adapters can transmit approved image pixels; approval is bound to the context and image manifest. Provider responses must identify the exact inspected image IDs and satisfy the visual contract.

**Limit:** Offline Demo cannot inspect image pixels. Cloud visual identification is a model estimate and cannot establish electrical continuity, voltage, or safe wiring. Live camera/vision behavior still needs packaged-app and real-provider validation.

### Workspace: diagnosis and test controls

**User:** Choose a provider in Settings, request diagnosis, review outbound context for cloud use, and approve transmission. Read up to five ranked hypotheses and one proposed test. Start the test, explicitly confirm caution-level work, then record the result or cancel. Repeat until the project works.

**Backend:** A persisted diagnosis job builds bounded context from project state, symptom, evidence, recent serial output, and firmware/Git information. The selected provider returns structured output. A versioned typed action specifies a supported kind, owned target and project revision. The backend compiles instructions, prerequisites, risk and expected observations; model prose cannot authorize a test. Missing information returns clarification without an experiment. Start rechecks current state and claims the proposal atomically. Historical results remain readable; migration cancels unstarted legacy proposals. Experiment services capture state and enforce one active test and result recording before another test.

**Limit:** Offline output is deterministic demonstration logic, not general AI reasoning. Cloud adapters exist for Anthropic, OpenAI, and Gemini, but mocked tests do not verify current model availability, credentials, billing, or actual service behavior. Safety rules reduce risk; their keyword/category checks are not an electrical safety certification.

### Experimental Capture Inbox

**User:** Enable the optional feature, choose/drop JPEG/PNG photos transferred from a phone or glasses, or explicitly select a dedicated watched folder. Review each local photo, select a project and optional symptom/experiment, and attach it. Retry failed transfers or remove inbox copies. It works without wearable hardware.

**Backend:** A shared ingestion service verifies actual decoding, byte/pixel/storage limits, orientation, metadata stripping, checksums and duplicates before private staging. Explicit attachment reuses project Evidence and revision rules; no import action triggers cloud transmission. Inbox artifacts participate in coordinated export/import. See [Capture Inbox](capture-inbox.md) for limits and [future wearable design](wearable-roadmap.md) for deferred integrations.

### Workspace: timeline

**User:** Read a reverse-chronological history of symptoms, evidence, serial activity, firmware changes, diagnoses, tests, and checkpoints.

**Update:** Activity filtering separates tests/results, configuration/firmware, and symptoms/evidence. Experiments/results remain the existing organization model; there is no new independent debugging-session entity.

**Backend:** Services append timeline events alongside actions. The UI refreshes history periodically. This is application-level append-only history, not a tamper-proof external audit ledger.

### Bottom dock: serial monitor

**User:** Select a port and baud rate, connect, view live logs, pause display, search/filter, copy/export, control timestamps/scrolling, disconnect, or reconnect. `FAKE-ESP32` provides a hardware-free demo.

**Backend:** A serial manager uses either PySerial or a fake adapter. It persists sessions/entries, writes rotating logs, and broadcasts live lines through an authenticated WebSocket. Stable USB identity supports bounded reconnect attempts at 1/2/5/10 seconds. Queues and UI buffers are bounded; defaults include 25 MiB log rotation, 100 retained sessions, and a 500 MiB retention budget.

**Update:** Serial status exposes acquired lines, measured WebSocket message evictions, and failed database-persistence lines. Device/driver acquisition loss is explicitly unknown. Ambiguous reconnect matches require manual action. Monitoring no longer deliberately pulses reset or clears the device input buffer; actual adapter behavior still needs physical testing.

**Limit:** Display pause does not stop acquisition, but bounded buffers mean uninterrupted display of every line is not guaranteed under overload. Real unplug/replug, busy ports, adapters, sustained output, and sleep/wake remain physical validation work. The app does not send hardware commands or flash firmware.

### Bottom dock: evidence

**User:** Upload and review diagnostic files and images; manage evidence and see extraction status.

**Backend:** Upload routes stage files, validate size/type/path, calculate checksums, and queue extraction. Text-like files and small PDFs produce bounded text; images provide metadata and optional approved cloud attachments. Default limits are 10 MiB per file, 12,000 extracted characters, and 20 PDF pages. Invalid/unsupported uploads and unsafe archives are rejected.

### Bottom dock: firmware and Git

**User:** Inspect the linked folder, current Git branch/commit, dirty state, changed files, and diff summary.

**Backend:** Watchdog observes supported firmware files, hashes changes, and records history. Git integration runs read-only status/log/diff commands. Firmware content is captured for checkpoint archives. It never edits source, compiles, flashes, commits, or resets a repository.

### Checkpoints, comparison, and reports

**User:** Save a named checkpoint after marking the project working. Open Checkpoints, inspect verification/completeness, select two snapshots to compare, download an archive, preview restoration without creating files, explicitly approve extraction into a new/empty folder, and export Markdown/JSON reports.

**Backend:** Checkpoint services capture configuration, hashes, Git state, evidence references, and tracked firmware. Staged archives include manifests, inventories, exclusions, toolchain/dependency metadata, and checksums; verification reopens/extracts/checks payloads. Comparison uses domain rules. Archive/report jobs expose progress and results.

**Update:** Archive validation rejects duplicate/case-colliding paths, file/directory collisions, traversal, symlinks, encrypted entries, excessive entry counts, size, and decompression ratios. The actual ZIP checksum stays outside the archive; a legacy manifest field remains explicitly scoped to payload bytes.

**Limit:** Verified means archive integrity, not proof the physical circuit works. Restore does not automatically modify the active project or board. A checkpoint captures selected tracked firmware and metadata, not every external compiler/library installation.

### Settings, backup, and recovery

**User:** Select Offline Demo, Anthropic, OpenAI, or Gemini; store/remove provider keys; check provider health; export all app data and diagnostics. In the packaged app, import a full-data export. Startup recovery offers retry, logs/data access, backup recovery, recovery export, and a confirmation-protected reset.

**Backend:** Provider preferences persist locally; keys use the OS keychain, with supported environment-key paths. Full exports contain a consistent SQLite backup and project artifacts with manifest/checksums, excluding credentials and operational logs/caches. Import stops the sidecar, validates/stages data, creates a pre-import safety backup, activates data with rollback support, then restarts. Activation now has a durable recovery journal processed under the instance lock before migrations; interrupted activation rolls back and a committed activation is retained. Coordinated snapshot/writer tests and journal-transition crash injection now pass, including repeated rollback and staged legacy migration. Real power loss and clean-machine recovery remain unverified. Reset preserves previous data rather than deleting it outright.

**Limit:** Full import requires the packaged native lifecycle. Exporting a backup does not itself prove successful recovery on another Mac. Paid API access is separate from a ChatGPT subscription.

### Help

**User:** Read the debugging loop, one-test rationale, risk levels, and demo instructions. Repository docs provide installation, recovery, troubleshooting, privacy, and support material.

**Backend:** Help is static UI content; it does not require a remote service.

## 3. System architecture and wiring

```text
User
  └─ Tauri 2 desktop shell (Rust, macOS)
       ├─ Native dialogs, camera permission configuration, recovery actions
       ├─ Starts/monitors Python sidecar; owns launch token and shutdown
       └─ React + TypeScript interface
            ├─ Router: Projects / New Project / Workspace / Checkpoints / Settings / Help
            ├─ TanStack Query: server data, mutations, refresh, job polling
            ├─ Zustand: temporary UI state; React Hook Form + Zod: forms
            └─ Authenticated local HTTP + serial WebSocket
                 └─ FastAPI /api/v1
                      ├─ Services: projects, diagnosis, experiments, evidence,
                      │            serial, firmware, checkpoints, reports, recovery, jobs
                      ├─ Domain: safety, workflow, comparison, hashing, redaction, reporting
                      └─ Adapters/storage
                           ├─ SQLAlchemy + SQLite + Alembic
                           ├─ Private project files, archives, logs, backups
                           ├─ PySerial / fake serial; Watchdog; read-only Git
                           ├─ OS keychain
                           └─ Optional approved Anthropic / OpenAI / Gemini HTTPS requests
```

This is one desktop product with a local backend process, not a hosted microservice system. There is no required cloud database, account server, Redis, or external worker fleet. The main external dependency is optional AI inference.

**Startup:** Tauri selects a free loopback port, creates a random per-launch token, and starts the bundled Python executable. Shared bootstrap creates private directories, locks the data directory, checks the database, creates retained backups, runs packaged migrations, seeds reference/demo data, and restores valid firmware watchers. The normal workspace opens after authenticated readiness. Failure routes to recovery UI. Shutdown stops workers/devices/watchers and releases database/lock resources; parent monitoring helps avoid an orphaned backend.

**Frontend communication:** The shell injects backend connection details. The API client adds authentication; WebSocket authentication uses a negotiated subprotocol. Mutations invalidate cached queries; project state/timeline refresh about every five seconds, serial status about every second, and active jobs more frequently. Most UI state therefore refreshes through HTTP polling; serial lines stream over WebSocket. Versioned OpenAPI generates TypeScript contracts/client, with drift checks and convenience wrappers.

**Backend layers:** Routes parse requests and expose responses; services coordinate use cases and persistence; the standard-library-only domain layer defines core rules. Provider/serial/filesystem integrations sit behind adapters. Routes now live in feature modules (`projects`, `hardware`, `serial`, `diagnosis`, `experiments`, `checkpoints`, `settings`, `health`); `all_routes.py` is a stable import facade. Service failures use transport-independent `ApplicationError`, mapped to HTTP by the API boundary.

**Database and files:** SQLite stores projects, board profiles, components, pins, observations, evidence metadata, serial sessions/entries, diagnoses/hypotheses, experiments/results, checkpoints, timeline, reports, and jobs. Large artifacts live on disk with DB references. Foreign keys, WAL, and a five-second busy timeout are configured on SQLite connections. Alembic controls production schema upgrades. Migration `0005` adds project revisions, proposal fingerprints, and a partial unique index enforcing one running/result-required test per project. Existing unversioned proposals are cancelled while history is preserved. Project updates use optimistic revision checks; rejected mutations roll back their history changes.

The default macOS data root is `~/Library/Application Support/LastKnownGood/`, overridable with `LKG_DATA_DIR`. It contains `database/`, `projects/<id>/{evidence,serial,checkpoints,exports}/`, `settings/`, `logs/`, `backups/`, and `exports/`. Older README references to `~/LastKnownGood/` are stale. Private filesystem permissions and keychain storage are implemented; general at-rest encryption of the project database/files is not implemented by this app.

**Background work:** The local persisted queue handles diagnosis, extraction, checkpoint archives, report export, and integrity checks. Defaults are two workers, capacity 50, and at most three attempts. Jobs expose state, progress, errors, cancellation/retry, and result IDs. Queued work and running diagnosis can be cancelled; running file operations cannot be safely cancelled mid-write. Shutdown drains their threads, and checkpoint/report/diagnosis results commit with durable job outcomes to reduce duplicate operations after interruption. Startup handles interrupted work. This is a bounded single-machine queue, not distributed processing.

**Security and privacy:** The backend binds to `127.0.0.1`; protected HTTP/WebSocket/file endpoints require the launch token, and origins are restricted. Cloud requests require per-request approval of bounded, redacted context. The backend rebuilds context and rejects stale approval hashes. Image pixels are included when approved and eligible; do not rely on older docs saying all images stay local. Redaction is best-effort pattern matching, so users should inspect previews and avoid submitting sensitive photos/files.

## 4. What still needs to be added or completed

The approximately 30 remaining percentage points remain a conservative planning allocation. This pass closes several implementation gaps, but fresh security findings and unperformed native/external checks make a higher readiness score premature. The detailed next work is tracked in [production-readiness-checklist.md](production-readiness-checklist.md).

| Priority | Remaining work | Approximate share of overall readiness |
| --- | --- | ---: |
| P0 | Run release-commit CI and dependency/security reviews; configure protected signing credentials; produce Developer ID signed, notarized, stapled artifacts; verify Gatekeeper and release assets | 8 points |
| P0 | Clean supported Mac install, restart, upgrade/rollback, full export/import, checkpoint extraction, failure recovery, and uninstall/data-retention drills | 6 points |
| P0 | Real ESP32/ESP32-S3/Uno/Nano tests: USB identity/path changes, cable/adapters, busy/permission errors, sustained logs, disconnect during a test, sleep/wake | 5 points |
| P0 | Live Anthropic/OpenAI/Gemini checks: valid/invalid credentials, configured model availability, image payloads, output contracts, rate limits, timeouts, cancellation, approval integrity, secret hygiene | 4 points |
| P1 | Editors implemented; finish observed native usability/accessibility, packaged camera states, typed diagnostic actions, and remaining session/workflow refinements | 4 points |
| P1 | Run the planned five-user alpha, measure recovery/task success, fix P0/P1 findings, update support and release documentation from results | 3 points |
| **Total** | | **30 points** |

After these gates, reassess readiness rather than automatically declaring 100%. A broader public production release should also establish ongoing crash/support triage, supported macOS policy, backup compatibility, and repeatable release ownership. Cross-platform support, automatic updates, collaboration, and automatic flashing are separate scope decisions, not prerequisites for this macOS debugging workflow.

## 5. December 6 production-completion updates

Implemented in this working tree:

- Complete project/component/pin editors and relinking; expected/observed/recent-change capture; onboarding, activity filtering, clearer checkpoint claims, experimental provider labels.
- Revision tracking, stale-proposal cancellation/fingerprint checks, optimistic project updates, active-test database constraint, cross-project evidence/component checks, and provider/model/settings-bound approval.
- Feature route split, typed application errors, safer background cancellation/shutdown, and transactional job result recording.
- Read-only restore preview, separately approved extraction, exclusive file creation, archive ambiguity/size limits, and crash-interrupted import journal recovery.
- Serial delivery/persistence statistics, ambiguous reconnect protection, bounded serial reads, and removal of intentional reset/input flushing when monitoring starts.
- Patched frontend/Python/Rust dependencies. Development/CI now require Node 24; the system Node installation was not changed.
- Five scripted synthetic research scenarios with an automated controlled-loop dry run, plus owner-run hardware/provider/clean-install/recovery matrices.
- Prerelease-safe Releases links, a named protected release environment in workflow configuration, narrower workflow permissions, and updated installation/privacy/support guidance.

**Readiness stays approximately 70%, not production approved.** Outstanding engineering includes typed allowlisted diagnostic actions, complete concurrent export/artifact coordination, exhaustive crash/power-loss fault injection, and observed native accessibility/usability. External gates include signed distribution, clean-machine upgrades, physical hardware, authorized live providers with a spending cap, and five actual participants. No release was published or signing credentials changed. A native-test isolation bug briefly migrated the default database; it was restored from the verified backup with all existing rows unchanged. The shell isolation fix and incident record are in the completion audit.

Final measured results, artifact identity/checksum, security findings and explicit pending items are maintained in [production-completion-audit.md](production-completion-audit.md). The earlier baseline was 179 backend tests and 30 frontend tests, with 49 overlapping domain checks; final counts supersede these and must not be added to historical counts.

Useful implementation references:

- UI: [`ProjectSettings.tsx`](../apps/desktop/src/screens/ProjectSettings.tsx), [`ProjectStatePanel.tsx`](../apps/desktop/src/components/workspace/ProjectStatePanel.tsx), [`Checkpoints.tsx`](../apps/desktop/src/screens/Checkpoints.tsx).
- Backend: [`routes/`](../apps/backend/app/api/routes/), [`projects.py`](../apps/backend/app/services/projects.py), [`experiments.py`](../apps/backend/app/services/experiments.py), [`errors.py`](../apps/backend/app/core/errors.py).
- Persistence/recovery: [`0005_project_revisions.py`](../apps/backend/app/migrations/versions/0005_project_revisions.py), [`full_recovery.py`](../apps/backend/app/services/full_recovery.py), [`archive_safety.py`](../apps/backend/app/core/archive_safety.py).
- Release gates: [checklist](production-readiness-checklist.md), [hardware](hardware-test-matrix.md), [providers/camera](provider-test-matrix.md), [clean install](clean-install-validation.md), [recovery](recovery-verification.md), [security](security-review.md).


Final verification for this pass: **198 backend tests, 33 frontend tests, and 2 Rust tests passed**; the 49 standalone domain checks overlap the backend count. Format/lint/types/frontend production build, contract/version checks and final shell Clippy passed. The rebuilt local ad-hoc app/DMG passed integrity checks, and corrected supervised native startup kept the default database unchanged. The final artifact checksum and native-isolation incident/restoration record are in the completion audit. Official signing/notarization, clean-Mac use, native visual/camera flows, physical boards, paid providers and human trials remain pending.

## Next-release diagnostic and distribution updates

Hypotheses now carry validated supporting/contradicting evidence links and explicit unknowns. The existing Evidence tab handles review; scores are not presented as calibrated probabilities. Unchanged completed actions yield clarification, while fresh serial/evidence inputs permit a useful recheck. Models cannot mark a new hypothesis confirmed. All database-backed HTTP routes commit before sending success. Build stamps and supervised checks bind packaged behavior to actual source/dependencies; exact-version local assets include manifests/checksums, while trusted signing and release publication remain separate gates. See [the release audit](next-release-audit.md).
