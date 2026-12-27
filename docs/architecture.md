# LastKnownGood — current system architecture and operation

**Updated:** December 26, 2026
**Repository baseline:** `929941e054e2dab4f3a4a5b17e99381835dfa80d`
**Application version:** `0.1.0-alpha.5`
**Database migration head:** `0010_frozen_dispatch_receipt`
**Scope:** what the repository implements now, before the proposed Benchstate/Pencil redesign.

Benchstate is the exploratory product direction. Technical packages, application data, bundle identifiers and the current product remain LastKnownGood. This document does not claim that the Pencil screens, persistent engineering conversations, instruments or direct wearable integration are already implemented.

## 1. What the application does

LastKnownGood is a local-first desktop workbench for debugging physical computing projects. Its central loop is:

**Create/open project → record configuration and symptom → collect evidence → review diagnosis context → receive explanations → perform one supported observation → record the outcome → report working behavior → save and compare checkpoints.**

It combines owner-recorded hardware information, serial output, photographs/documents and read-only firmware/Git information. It does not automatically measure the circuit, identify all wiring, prove continuity, know what firmware is actually running, flash firmware or repair hardware.

The application can be explored without an account, hardware or paid AI key using a deterministic Offline Demo. Offline Demo does not analyze image pixels and its explanations are simulated. Cloud adapters exist for Anthropic, OpenAI and Gemini, but real account/model behavior and usefulness still require separately authorized live testing.

## 2. Overall architecture

The application is a **desktop shell plus one local backend**, not a hosted web service or distributed cloud platform.

```mermaid
flowchart TB
    User[User] --> Shell[Tauri desktop shell / Rust]
    Shell --> UI[React TypeScript WebView]
    Shell --> Backend[Bundled Python FastAPI sidecar]
    UI -->|Authenticated HTTP /api/v1| Backend
    Backend -->|Authenticated project WebSocket| UI
    UI -->|Scoped native commands| Shell
    Backend --> Services[Application services]
    Services --> Domain[Workflow safety comparison and redaction rules]
    Services --> DB[(Local SQLite database)]
    Services --> Files[Private evidence logs snapshots and exports]
    Services --> Serial[Serial manager and adapters]
    Serial --> Board[USB serial device or simulated adapter]
    Services --> Watch[Read-only firmware and Git tracking]
    Services --> Jobs[Persistent records with in-process job workers]
    Jobs --> AI[Mock or approved cloud provider adapter]
    Services --> Keys[OS keychain / configured environment]
```

| Layer | Technology | Responsibility |
| --- | --- | --- |
| Desktop host | Tauri / Rust | Launch and supervise backend, native file/folder pickers, startup/recovery surface, Quit and offline recovery. |
| User interface | React / TypeScript / Vite | Screens, forms, navigation, evidence/context review, result presentation and explicit user actions. |
| Remote-data cache | TanStack React Query | Fetch backend state, poll jobs/status and invalidate queries after mutations. |
| Display state | Zustand | Selected instrument tab, serial display preferences, evidence selection and notifications. Not authoritative project data. |
| Form validation | React Hook Form / Zod plus backend schemas | Immediate input feedback; backend remains final validator. |
| Local API | Python / FastAPI / Pydantic | Authenticated HTTP/WebSocket boundary, typed requests/responses and error translation. |
| Application services | Python services | Coordinate transactions, files, providers, jobs, snapshots and device sessions. |
| Domain | Pure Python rules | Workflow transitions, supported actions, safety, hashing, comparison and redaction. |
| Persistence | SQLAlchemy / SQLite / Alembic | Project records, immutable history, jobs, schema migration and constraints. |
| File artifacts | Private local directories | Images, uploaded files, logs, archives, reports and backups. |

Business rules are not trusted to the UI. Disabling a button is a convenience; the backend independently rejects invalid workflow transitions, wrong-project resources, stale approvals and unsupported observations.

## 3. What happens when the app starts and closes

### Startup

1. The packaged Tauri executable resolves the application data directory and creates a per-launch authentication token.
2. It selects a local backend port, starts the bundled backend and supervises readiness. The user does not separately start Python.
3. Backend bootstrap prepares private directories and preferences, acquires the data-directory instance lock and checks any interrupted import journal.
4. It verifies/prepares the SQLite database, applies supported migrations and prepares retained backup/integrity information.
5. Board reference profiles are seeded. The existing simulated Frozen E-Ink sample is seeded when configured; the proposed Greenhouse Node 04 experience is not implemented.
6. It restores firmware watchers for persisted projects, starts job workers and the optional Capture Inbox watcher, and records startup state.
7. Tauri waits for readiness before showing the normal workspace and injects the backend address/token into WebView memory.

If startup fails, the native startup/recovery interface provides retry, logs/data access and supported recovery commands rather than treating an unavailable backend as an empty project list. Missing firmware folders require relinking; the application does not invent their contents.

### Shutdown

Quit uses the native lifecycle rather than simply hiding the window. The backend stops watchers and jobs, closes serial sessions, drains coordinated work, releases its database/resources and instance lock, and clears launch authentication. Tauri supervises child termination; the backend also monitors its desktop owner to avoid orphaned sidecars. Exact interruption behavior is covered by isolated tests; real power-loss durability remains a separate validation gate.

A single data root is owned by its running backend. Full import runs with that backend stopped. Native destructive tests use independently verified disposable roots, never ordinary user data.

## 4. User interface and backend connections

The current UI uses HashRouter: a route such as `/projects/7` appears after `#` in the WebView URL.

| Screen | User interaction | Connection to the system |
| --- | --- | --- |
| Projects `/` | Open or create project | Project list/create API and persisted Project records. |
| New project `/projects/new` | Name, optional board/power/firmware/Git information | Creates a local project, then opens its workspace. Unknown fields can remain unset. |
| Workspace `/projects/:id` | Review state, report symptom, review diagnosis, start/complete observation | Aggregated project state, observations, diagnoses, hypotheses, experiment/result services and timeline. |
| Instrument dock | Serial Monitor, Evidence, Firmware tabs | Serial manager/stream, evidence service and read-only firmware/Git services. |
| Project settings `/projects/:id/settings` | Edit hardware, components, pins, folders and serial preferences | Configuration mutations create relevant revisions and invalidate obsolete proposals. |
| Capture Inbox `/capture-inbox` | Import/review photographs and explicitly attach | Global staging/review records, then project evidence association. |
| Checkpoints `/projects/:id/checkpoints` | Compare, export reports, preview/extract archive | Snapshot/comparison, report jobs and canonical recovery routes. |
| Settings `/settings` | Offline/cloud mode, keychain key, backup/import and diagnostics | Preferences, secure key handling, local exports and native recovery. |
| Help `/help` | Read workflow guidance | Static interface guidance; not authoritative safety enforcement. |

The HTTP client attaches the launch token. Generated OpenAPI/TypeScript contracts define transport types, and hooks refresh project data after successful mutations. Project state and timeline are polled; serial live output uses WebSocket plus persisted-history reconciliation. Job state is polled independently.

Device state, WebSocket transport state, workflow state, AI mode and background-job status are different concepts. A connected WebSocket does not mean an ESP32 is attached; a paused display does not stop acquisition; a green archive status does not establish physical functionality.

The complete control-level handoff is in [PEN_DEV_INTERFACE_HANDOFF.md](PEN_DEV_INTERFACE_HANDOFF.md). Its proposed improvements are not all implemented.

## 5. Data model and ownership

SQLite holds structured records and references to private artifacts. It is the source of truth for persisted application state.

| Record | Purpose and relationships |
| --- | --- |
| Project | Identity, owner-recorded configuration, workflow/status, revision, serial preferences and folder links. |
| BoardProfile | Reference board information; selecting a profile does not physically identify the device. |
| Component / PinAssignment | Project-owned parts and wiring records; checked/verified values reflect owner assertions. |
| Observation | Symptoms and other recorded observations for a project. |
| Evidence | Project attachment, type/title, checksum, extraction state, inclusion preference and content reference. |
| CaptureItem | Inbox photograph before/after explicit attachment; normalization hashes, source/provenance and processing/association state. |
| SerialSession / SerialEntry | Project acquisition sessions and persisted timestamped output. |
| Diagnosis / Hypothesis | Structured explanations, provider/model/request context information, grounding and hypothesis state. |
| Experiment / ExperimentResult | Backend-supported observation proposal, lifecycle and explicit owner-recorded result/effect. |
| Checkpoint | Immutable recorded snapshot, archive manifest, verification/completeness and artifact reference. |
| TimelineEvent | Append-only project activity. |
| Report | Generated project report artifact and checksum. |
| Job | Persisted operation status, progress, attempts, cancellation, error and result metadata. |
| DiagnosisRequestReceipt | Durable request identity preventing duplicate cloud dispatch for a consumed request. |

Services check that referenced records belong to the selected project. The database also enforces the one-active-experiment constraint. Configuration changes increment relevant revisions so outdated proposals cannot silently operate against a new setup.

Migration 0009 adds project-owned Conversation, append-only local user Message notes/drafts, and immutable canonical-JSON ContextVersion snapshots with owned evidence references/checksums. Conversation/message/version listings use cursor pagination; version lists return only metadata, and frozen payloads are capped at 1 MiB. A local snapshot is not provider approval. The project route `/projects/{id}/assistant` exposes local conversation, note/draft, explicit evidence/message selection, frozen-context digest/full snapshot review, newer-unselected indicators, and preview-only consumption of the local frozen-context diagnosis-review bridge from an explicit existing project symptom with serial opt-in defaulting off; there are no simulated model replies or send/approve actions in that local review, and no provider/cloud request from the local review itself, and the existing exact diagnosis consent boundary is unchanged. The scoped local-only POST `/projects/{id}/conversations/{conversation_id}/context-versions/{context_version_id}/diagnosis-review` reuses the existing preview builder with explicit frozen evidence IDs and `include_serial=false` default, requires an explicit project symptom, verifies the stored canonical snapshot digest plus current message/evidence identity and eligibility and selected file-backed evidence bytes (including images), and includes redacted user notes/drafts only as provenance-tagged non-authoritative review input. Its response is explicitly local/not consent and its domain-separated preview digest cannot approve normal cloud diagnosis; it creates no job, receipt, provider request or workflow mutation. UI 409 feedback exposes stale/unflagged/deleted/tampered evidence without silently dropping or re-flagging items, and preview results are scoped and never treated as a live AI reply.

## 6. Local storage and migrations

Default macOS storage is `~/Library/Application Support/LastKnownGood`. Development/test settings can select a different root. Core directories are private; permissions and scoped artifact access reduce accidental exposure. This is not a claim of application-managed encryption at rest.

```text
LastKnownGood/
  database/last-known-good.db
  projects/<project-id>/
    evidence/
    serial/
    checkpoints/
    exports/
  settings/
  logs/
  backups/
    app-start/
    pre-migration/
    pre-restore/
    pre-import/
  exports/
```

Capture staging and additional operation-specific artifacts are managed by their services; the tree above describes the main layout, not an exhaustive file listing. Linked firmware/Git folders live outside this private artifact tree and are read without automatically modifying the user's source.

Alembic migrations run through head 0010. Earlier migrations added evidence extraction, jobs, visual inspection, project revisions, typed actions/captures and hypothesis grounding. Migration 0008 adds evidence tombstones, report checksums, capture provenance and request receipts. Migration 0009 adds project-owned conversations, append-only local user messages and immutable frozen context versions without provider calls. Recognized older full exports migrate in staging; incompatible inputs are rejected. A schema downgrade is not the recommended rollback path—use a matching application/verified backup according to the recovery guide.

## 7. Evidence and photograph pipeline

There are three entry paths:

- Direct Evidence upload to a project, classified as photo/log/diff/screenshot/document.
- Symptom form, optionally including a selected or locally captured camera photo.
- Experimental Capture Inbox for transferred photos and its optional dedicated folder watcher.

Services enforce file/content bounds and appropriate decoding/extraction. Capture Inbox accepts JPEG/PNG, strips metadata, normalizes orientation, hashes normalized output, detects duplicates, enforces quotas and requires review plus explicit project attachment. HEIC/HEIF needs conversion. Direct evidence and symptom-photo paths have their own accepted formats; do not assume identical rules across all entry points.

Evidence processing may run as a background job. Uploaded, processing, ready and failed are different states. Image quality checks concern readability, not electrical truth. Source labels distinguish manual import, phone transfer, desktop camera and unverified wearable claims. A client-selected label never proves authenticated wearable origin.

These permissions remain separate:

**Local import → project attachment → eligibility for diagnosis → selected preview content → approved cloud transmission.**

Toggling eligibility does not send anything. Evidence content is served through authenticated routes. Removal preserves a historical metadata/checksum tombstone while content is unavailable and excluded from future context. The Workspace state produces a project-scoped, metadata-only diagnosis provenance projection using the persisted reviewed IDs and current scoped records. Current citations focus the evidence dock; removed citations focus historical identity only; missing and unreviewed IDs expose no other-project metadata or navigation. Revision drift is explicit; bound completed frozen receipt/job/context IDs are shown only after project and conversation ownership checks. Old citations report missing/removed content rather than pretend it is still inspectable. Removing an inbox copy does not remove already attached project evidence.

## 8. Serial and passive board context

The optional per-project Board Context Setup wizard records board/power, component and pin metadata with explicit local save operations, then shows saved and unresolved context. It never connects serial, opens a camera, infers electrical measurements, or transmits data. An optional positive strict expected_revision on project update and component/pin creation rejects a stale draft against the versioned project row; unchanged legacy callers remain supported. A project change requires explicitly loading current saved context before resubmission. New pin verification defaults false and is only an owner assertion, not a measurement. Existing configuration is preserved when steps are skipped, and the settings dropdown keeps its previous board while profile options load.


The serial manager uses an adapter interface with PySerial for real devices and a simulated adapter for deterministic demonstrations/tests. The owner selects a device and baud; the app does not automatically assign an ambiguous first device.

Acquired lines are timestamped, persisted in bounded batches and project session logs, and published through bounded subscriber queues. Defaults include 100-line/0.25-second batching, a 5000-line visible/paused display bound, per-project/global subscriber limits, and retention/rotation settings. These are configurable defaults, not promises that every physical byte is captured.

WebSockets validate authentication and active project before subscribing, detect disconnects and clean up listeners. The frontend distinguishes transport from physical connection, clears project buffers when switching, guards stale callbacks, uses bounded reconnect backoff and reconciles persisted history after reconnect. History queries have explicit lower/upper bounds and cursors. Queue/drop, persistence-failure and truncation indicators explain observed loss; unknown device/driver loss remains unknown.

A physical adapter connection followed by a metadata failure is compensated by disconnecting so no unreported live session is left behind. Real unplug/reconnect, busy ports, changed device paths and sleep/wake still require physical testing. Opening some adapters can reset the board; serial connection does not authorize firmware upload.

Passive board context combines reference profiles, owner records, existing serial output and linked files. It does not discover all wiring, measure power/current/continuity or establish that source files match the running firmware. Context Probe and independent instruments are not implemented.

## 9. Firmware and Git tracking

Firmware watchers inspect configured folders and hash tracked files to detect changes. Git tracking reads branch/commit/dirty status, changed files and diff information. These observations appear in project state, timeline, context and snapshots as appropriate.

No automatic code editing, compilation, flashing, commit, reset or revert is provided. Source on disk, repository state, compiled artifacts and firmware running on a board must remain distinct. Moving a folder requires relinking; project backups do not magically reconnect external paths on another Mac.

## 10. Diagnosis, context approval and paid-request protection

```mermaid
sequenceDiagram
    participant U as User
    participant UI as Desktop UI
    participant API as Local backend
    participant DB as SQLite
    participant P as Provider adapter
    U->>UI: Review context
    UI->>API: Request preview and selected evidence
    API-->>UI: Redacted bounded context, image list, provider/model, digest
    U->>UI: Explicit approval or simulated local run
    UI->>API: Queue diagnosis with digest, scope and request ID
    API->>API: Validate ownership, freshness, scope and approval
    API->>DB: Persist consumed request receipt
    API->>P: Run approved request or deterministic mock
    P-->>API: Structured candidate response
    API->>API: Validate structure, grounding, safety and freshness
    API->>DB: Persist accepted diagnosis and supported proposal
    UI->>API: Poll job/project state
    API-->>UI: Completed result or actionable failure
```

The context builder gathers bounded project/symptom/configuration/evidence/serial information, performs redaction and produces the reviewable preview. The approval digest binds the chosen content and relevant request settings, including provider/model and image references. Changes can invalidate approval; live data must not silently enter an approved request. The expanded Pencil policy for immutable serial ranges/context versions is not implemented and does not weaken existing stricter freshness checks.

Synchronous diagnosis, queued diagnosis and regeneration share orchestration rather than competing AI engines. Single-flight handling and durable request receipts prevent accidental duplicate dispatch. Reusing a consumed request is rejected; an interrupted queued or active diagnosis (including local mock and cloud) requires a new explicit request rather than being replayed. App-wide database integrity jobs are separately visible in System recovery; interrupted checks require a fresh check, not an automatic retry. Cancellation does not guarantee recall or refund of a request already received by a provider. Explicit offline fallback produces a simulation; no silent provider failover is authorized.

Providers return structured output, validated by Pydantic and application rules. Supporting/contradicting references must resolve to the approved context. New hypotheses remain unconfirmed; model ranking is not a calibrated probability. Generated prose is untrusted explanatory data, never authority to execute hardware operations. A response can be rejected when malformed, ungrounded, stale or unsafe, even if the network request succeeded.

Provider key storage uses the backend/OS keychain or explicitly configured environment sources. The UI accepts a typed key for saving but does not retrieve stored secret values for display. No new provider/account compatibility claim is made by this document.

## 11. Controlled observation lifecycle

The UI may call the activity a test or observation, but the persisted entities remain Experiment and ExperimentResult. There is one system, not separate competing workflows.

1. A supported typed action identifies an observational kind and owned parameters.
2. The backend compiles/revalidates instructions, risk, prerequisites, allowed scope and current project fingerprint/revision.
3. The user explicitly starts; caution prerequisites require explicit confirmation.
4. Starting records a before-state. This preserves information; it cannot undo physical wiring or restore firmware automatically.
5. The owner performs the supported observation outside the app's control.
6. The owner records outcome, optional notes and supports/contradicts/inconclusive effect, or explicitly cancels.
7. Results/history are retained and the backend determines the next legal workflow event. Closing a dialog does not itself complete or cancel a running observation.

The workflow includes ready, observing, diagnosing, proposed, running, result-required, working and checkpoint-saved states. Consult `domain/workflow.py` for the authoritative transition table rather than treating this description as a linear transition list. After a known-good checkpoint, a new symptom can reopen investigation.

The backend rejects unsupported, stale, unsafe and repeated unchanged proposals. It can ask for clarification instead of forcing an action. A model cannot declare the physical project working; working status is owner-reported.

## 12. Jobs, transactions and file coordination

Long-running work uses a persisted Job table with bounded **in-process** asyncio workers, not Redis/Celery or an external queue. Implemented job kinds cover diagnosis, evidence extraction, checkpoint archive, report export and integrity checking. Default worker count is two and queue capacity is 50, both configurable.

Jobs expose status, progress/stage, attempt count, cancellation request, result and stable error information. Restart recovery distinguishes safe recoverable work from cloud requests that need fresh approval. Retry is not a universal permission to repeat external effects. Existing screens expose jobs in several places; the complete Pencil Job/Recovery Center has not been built.

HTTP database dependencies use function scope so a successful response is not sent before commit. Failed transactions roll back; database constraints protect concurrency-sensitive invariants. Artifact writers and ORM transactions coordinate through a per-root barrier for consistent snapshots. Newly created files are registered for rollback cleanup where required; database and filesystem are not assumed to be one automatically atomic storage engine.

## 13. Checkpoints, backup and recovery

| Operation | What actually happens |
| --- | --- |
| Save checkpoint | Records an immutable snapshot of selected project/configuration/files and archive manifest/completeness after owner-reported working state. |
| Compare checkpoints | Categorizes recorded differences in pins, components, firmware, dependencies, evidence, power/board/serial and Git. Does not measure the physical circuit. |
| Export report | Creates Markdown/JSON project narrative; not a restorable full application backup. |
| Restore preview | Validates checkpoint archive and intended destination without extraction. |
| Restore extract | With explicit approval and archive checksum, extracts into a new/empty folder; does not flash hardware or automatically change the active firmware link. |
| Export all data | Coordinates a SQLite backup and matching private artifacts, produces manifest/checksums and excludes credentials, tokens and unrelated runtime/cache material. |
| Import full-data export | Native offline operation: stop backend, validate archive/references, stage/migrate, create pre-import safety backup, activate via journal, restart. Replaces app data rather than merely extracting a folder. |
| Export diagnostics | Creates a local redacted support bundle; does not automatically send it anywhere. Review before sharing. |

Import activation uses a durable journal and restart recovery/rollback paths. Fault-injection tests exercise interruptions, but they do not certify every filesystem or actual power-loss scenario.

Downloads use authenticated endpoints and bounded private copies. Path traversal/symlinks are rejected; available checksums and ZIP integrity are checked before streaming. The prepared copy survives concurrent source deletion and closes staging resources after completion/interruption. Older downloads without an expected source hash expose a weaker assurance class rather than pretending checksum binding exists.

## 14. Security and trust boundaries

- Backend binds to `127.0.0.1`; no unrestricted LAN API is provided.
- Per-launch credentials protect HTTP, files and WebSocket access. The public health/readiness boundary is deliberately minimal.
- Origin/host validation and WebView restrictions constrain callers. Localhost alone is not treated as authentication.
- Launch address/token are supplied in WebView memory, not persisted as browser settings or handed to a phone.
- Resource ownership, upload/archive bounds, content validation and safe paths are checked on the backend.
- Evidence and provider prose remain untrusted input. They cannot override safety or consent.
- Secrets are excluded from normal API output and exports; redaction reduces leakage but is not a guarantee that arbitrary user content contains no sensitive information.
- Full-data replacement, checkpoint extraction, cloud transmission, evidence eligibility and local attachment are separate actions.
- Device observations and images do not prove electrical safety. Physical work remains the owner's responsibility.

The separate future phone gateway must have scoped encrypted pairing/revocation and cannot expose the launch token/full API. That gateway does not exist today.

## 15. Packaging, releases and another Mac

PyInstaller freezes the Python backend; Tauri packages the frontend, Rust executable and sidecar into an arm64 macOS app/DMG. Source/dependency build stamps let isolated smoke/native tests compare the running bundle with the intended source. An app version string alone is not enough to identify a binary.

Quality, Security and macOS packaging workflows run on candidate pushes/PRs. Signed candidate build/verification and final manual publication are separate workflows. The publication verifier checks exact tag/source identity, clean source/backend stamps, expected payload and checksums; Apple trust additionally requires real signing/notarization/stapling/Gatekeeper evidence. No manifest flag substitutes for that evidence.

Current source is on the development branch; PR #3 is the reconciliation path. There is no published GitHub Release yet. A local ad-hoc DMG and temporary hosted smoke artifacts are development candidates, not trusted public installers. See [installation.md](installation.md) for exact channels, artifact identity and expiry limits.

The owner's M4 Mac mini, 24 GB RAM and reported macOS 26.6.2 match the candidate's arm64 target, but actual startup/USB/camera/recovery on that configuration remains unverified. Moving projects uses full export/import; keychain credentials are configured separately and external source paths may need relinking. No development tools are needed to run a complete packaged bundle.

## 16. Verification and remaining product scope

The latest local core review passed **338 backend tests**. Existing frontend evidence is **42 tests** and Rust evidence **three tests**; 49 domain checks overlap the backend count. Current-source hosted Quality/Security/packaging evidence and exact source/DMG records are linked from [core-feature-status.md](core-feature-status.md). These counts are recorded evidence, not new test runs caused by this documentation update.

Synthetic packaged acceptance covers guarded startup, source/root identity, capture/evidence/context, mock diagnosis, observation/result, checkpoint/export, normal Quit, offline import/restart and separate forced-stop cleanup with ordinary-data fingerprints unchanged. It now also exercises guarded guided board records, a redacted frozen context and public image manifest, rejection of missing or mismatched approval, replay refusal, completed one-attempt mock job provenance, persisted history after export/import/relaunch, and metadata-only citations after evidence removal. It does not prove real ESP32 compatibility, live AI quality, camera permissions or a clean-Mac installation.

| Requested area | Current boundary |
| --- | --- |
| Pencil shell, sidebar and Greenhouse sample | Missing; canvas has not been inspectable through the available connection. No visual-fidelity claim. |
| Persistent project conversations/messages | Partial local-only slice: backend storage/API, local frozen-context diagnosis-review preview bridge and visible project route `/projects/{id}/assistant` (Conversation, append-only user Message notes/drafts, immutable local ContextVersion review, preview-only selected-snapshot diagnosis review); no model replies, approval/send action or provider/cloud request. Diagnosis history remains separate. |
| First-class immutable context versions and selectable serial-range policy | Partial: local immutable JSON ContextVersion snapshots of selected messages/evidence references exist without provider calls, with visible digest/full-snapshot review on `/projects/{id}/assistant`, preview-only frontend consumption of the local diagnosis-review bridge that validates current references and source file bytes and returns a domain-separated non-consent preview; serial-range selection policy, exact review/approval UI and any model send/consent flow remain missing. Existing exact preview/digest/revision protection remains authoritative for diagnosis. |
| Complete Job/Recovery Center and designed resume UX | Partial underlying records/services; full new interface missing. |
| Context Probe and verified instrument adapters | Future-gated; no reported value should be mislabeled as an independent measurement. |
| Direct authenticated Ray-Ban capture, phone companion and secure gateway | Future-gated on physical SDK capture and approved architecture. Manual photo import exists. |
| Web Evidence Vault/accounts/synchronization | Future-gated on privacy, retention and tenancy decisions; no required hosted dependency. |
| Production distribution and human acceptance | Signing credentials, trusted final DMG, real hardware/photos/live providers, clean/cross-Mac tests and actual participants pending. |

No readiness percentage replaces acceptance evidence. A large UI change should preserve the existing authoritative records/services and connect new screens to them, not replace working backend rules with mock panels.

## 17. Repository map

| Location | Responsibility |
| --- | --- |
| `apps/desktop/src/screens/`, `components/workspace/` | Current user journeys and workbench panels. |
| `apps/desktop/src/api/`, `stores/ui.ts` | Authenticated transport, query hooks, native bridge, serial display lifecycle and local UI state. |
| `apps/desktop/src-tauri/src/main.rs` | Process supervision, startup/recovery and seven registered native commands: retry backend, open logs/data, directory/import selection, recovery and Quit. |
| `apps/backend/app/main.py`, `core/bootstrap.py` | API composition and unified application lifecycle. |
| `apps/backend/app/api/routes/`, `schemas/` | HTTP/WebSocket handlers and typed boundary contracts. |
| `apps/backend/app/services/` | Project, evidence, capture, diagnosis, serial, firmware, jobs, reports and recovery orchestration. |
| `apps/backend/app/domain/` | Transport-independent workflow/action/safety/comparison/redaction rules. |
| `apps/backend/app/db/`, `migrations/versions/` | ORM entities, sessions, integrity/migration preparation and schema history. |
| `apps/backend/app/core/` | Authentication, configuration, private paths, artifact coordination, archive safety, startup and native isolation. |
| `packages/shared-types/` | Generated OpenAPI/TypeScript contracts and shared interface types. |
| `scripts/`, `.github/workflows/` | Development gates, contract checks, audits, build/provenance, packaging, isolated native tests and release controls. |
| `docs/validation/` | Dated source-specific test records and owner-operated physical protocols. |

For per-operation authorization, inputs, side effects, callers and test references, use [api-endpoint-audit.md](api-endpoint-audit.md) and [api-endpoint-inventory.json](api-endpoint-inventory.json). The inventory currently records 99 HTTP/WebSocket operations and seven native commands; static test references are not branch coverage.


### Frozen-context exact outbound candidate preview

The separate scoped `diagnosis-outbound-preview` endpoint reuses frozen snapshot validation and current explicit evidence, with redacted note/draft data in a typed diagnostic context subclass. Legacy ordinary context serialization is unchanged. The candidate digest is domain separated from ordinary diagnosis and local review, and binds exact serialized provider context, metadata-only image manifest, explicit symptom/serial and scope/revision, provider/model settings, prompt and output schema hashes, and combined context budget. Preview-only flags are false for approval/submission/dispatch; an internal verifier checks the digest and budget but does not submit. Future submission must revalidate immediately before dispatch, obtain separate explicit approval and persist a durable receipt, and prevent automatic replay. No real provider calls are made by preview.


### Separately approved frozen diagnosis jobs

Migration 0010 adds optional receipt job binding and dispatch claim timestamps to preserve old receipts and prevent replay. Unlike the read-only review/candidate endpoints, the scoped `diagnosis-jobs` POST requires strict explicit approval, a new request ID, candidate digest, symptom and serial setting. The queue admission revalidates the candidate and atomically reserves the receipt with the job. The worker checks ownership, one attempt and receipt binding, atomically commits the dispatch claim, revalidates the exact payload again, invokes only the bound provider, and uses existing safety/grounding and durable job-result transaction. It rechecks freshness before persistence. No automatic restart or manual retry of frozen approval is permitted; review and a new request ID are necessary. The separate FrozenDiagnosisApproval UI now exposes the scoped endpoint behind exact local candidate review, explicit checkbox and one-use submit. It presents exact context, image manifest and combined budget, distinguishes mock from cloud, invalidates approval on scope changes and directs ambiguous outcomes to Jobs & Recovery. Job completion links to Workspace; no automatic submission or replay. Offline mock tests and a live isolated mock smoke passed; actual cloud traffic remains unverified.

### Manual observation receipts

Workspace displays before-state capture and recorded caution acknowledgment separately from physical power/measurement verification. The latest finished project-scoped observation includes the owner-reported outcome, notes, hypothesis effect and after-state existence, not raw snapshot paths or fabricated measurements. A blank outcome is rejected server-side; cancellation is distinct from closing and does not reverse physical work.
