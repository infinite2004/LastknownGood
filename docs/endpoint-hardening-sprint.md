# Endpoint hardening sprint — December 8, 2026

## Current decision

The owner approved preparing **0.1.0-alpha.5 locally**. Hardware and glasses are not available yet. Readiness remains approximately **70% complete / 30% remaining**, an engineering estimate rather than certification. Publication, tags, protected-branch merges and repository settings changes remain unauthorized. No paid provider calls were made.

## Architecture and interaction

The React/TypeScript desktop screens call a generated HTTP client and a project-scoped serial WebSocket. Tauri launches the bundled Python/FastAPI sidecar on loopback and supplies its per-launch authentication token. SQLite stores projects, revisions, observations, evidence metadata, hypotheses, experiments and jobs. Private files hold photographs, serial logs, reports, snapshots and exports. Backend services enforce ownership, context approval, typed observational actions and transaction boundaries; the phone does not have the unrestricted desktop token.

Projects and hardware editors establish the recorded configuration. Evidence and Capture Inbox normalize photographs, remove metadata and let the user review quality and project association. Serial Monitor requires a manually selected port, distinguishes transport from device connection, and reconciles persisted logs after reconnect. Diagnosis previews the exact context before cloud approval, then produces unconfirmed hypotheses and supported observational actions. Experiments record explicit user outcomes. Checkpoints provide read-only preview followed by separately requested extraction; full application import uses staged migration and activation recovery. Settings manages providers, diagnostics and backup/import. Offline Demo uses deterministic mock results and does not inspect image pixels.

## Completed engineering work

- Generated [operation-by-operation audit](api-endpoint-audit.md) and [machine-readable inventory](api-endpoint-inventory.json): 89 HTTP/WebSocket operations, seven native commands, schemas, callers, conservative static test references and explicit missing-coverage recommendations. Static references are not branch coverage. Compatibility routes remain supported.
- Serial history rejects zero, negative and excessive limits and supports bounded cursors. WebSockets validate active project, enforce per-project/global subscriber caps, detect idle disconnect and clean up subscribers. Metadata-save failures compensate the physical connection. Opening some USB adapters can still electrically reset a board; confirm the adapter before connecting.
- Desktop serial buffers reset by project, stale callbacks and timers are cancelled, reconnect uses capped backoff, authentication failures terminate retries, and dropped/history-truncated output is visible.
- Synchronous, queued and regenerated diagnosis share orchestration. Durable request receipts prevent duplicate paid dispatch; exact context/provider/model/revision checks persist. Interrupted cloud jobs require fresh approval. Explicit offline fallback clears prior cloud approval. Regeneration supersedes the old result only after success.
- Evidence deletion retains historical identity/checksum as a tombstone while removing content and excluding it from future context. Historical reports label removed evidence. Capture provenance separates manual, phone-transfer, desktop-camera and unverified wearable claims. Historical labels never become authenticated wearable proof.
- Downloads snapshot a bounded private file before responding, reject traversal/symlinks, verify available checksums and archive CRCs, survive concurrent deletion, and close temporary storage on interruption. Export/diagnostics callers bind downloads to the returned SHA. Legacy unbound archives honestly report CRC-only assurance.
- Migration 0008 adds tombstones, report hashes, provenance and request receipts without destructive history loss. Contracts and version checks include runtime/npm/Cargo identities.
- Workflow syntax and endpoint drift checks added. Candidate pushes receive Quality, Security and macOS packaging. Rust audit runs without issue creation. Exact documented synthetic fixture exclusions are retained. macOS jobs use the current macos-15 arm64 runner; macos-14 was retired November 2, 2026.
- Signed candidate verification is separate from manual publication. Publication verifies an existing tag, successful candidate workflow, exact source commit, manifest and trusted-build stamp. This workflow preparation is not publication authorization.

## Repository reconciliation and release gates

Starting development HEAD was `34e4b309da7589eccf64edc763bbfabd2cb1806c`; main was `70cdef1f80145ee8cfa973a9bfec30d8a660c802`: eight development-only commits and one main-only owner commit. A read-only merge-tree preview was clean. Preserve the owner commit through a reviewed PR into main; do not force push or merge automatically.

Main has an active ruleset requiring PRs, resolution, up-to-date checks and the existing five quality/security/package checks. Classic branch-protection 404 does not mean unprotected. Repository environment inspection found only `copilot`; protected `macos-release` and `macos-publish` environments and secure signing credentials remain owner setup tasks. Never paste credentials into chat.

The observed main Security failures were the two precisely excluded synthetic fixtures and Rust audit issue-creation permission, not evidence of a successful current candidate scan. Hosted results must be tied to the pushed commit. Local tests do not establish hosted success.

## Owner-operated next sessions

Use [hardware protocols](validation/hardware/) after confirming the actual firmware directory, ESP32-S3 board/revision, pins, power, libraries, baud, USB adapter and cable. Record discovery/connect/read, unplug/reconnect, busy/changed/ambiguous ports, sleep/wake, sustained output, interrupted experiment, shutdown and restart. No firmware flashing or wiring changes are automated.

Follow [Capture Inbox validation](capture-inbox-validation.md) with ten genuine photographs and real timings. Pair the actual glasses through the supported Meta phone application using the owner's exact model instructions, import photos to the phone, transfer selected JPEG/PNG files to the Mac, import into Capture Inbox, review and associate with a project. HEIC needs conversion. LastKnownGood currently does not pair directly to the glasses.

After genuine ingestion is demonstrated, confirm model, firmware, phone OS, companion-app version, developer registration and an actual supported official SDK commit. Then run the isolated one-photo feasibility protocol. Official sources: [Meta toolkit](https://developers.meta.com/wearables/device-access-toolkit/), [iOS sample](https://github.com/meta/meta-wearables-dat-ios), [Android sample](https://github.com/meta/meta-wearables-dat-android). No SDK release or physical compatibility is claimed. Companion and encrypted scoped gateway implementation remain gated on successful physical SDK capture; the existing desktop API stays on 127.0.0.1.

## Verification and remaining work

Frontend: 42 tests passed. Download/provenance regressions: 16 passed, including interrupted response cleanup. Strict mypy passed on 92 application files. Version, OpenAPI, endpoint inventory and five workflow checks passed. The full backend suite passed 321 tests (one development-only Starlette TestClient deprecation warning). Source-package and hosted results are recorded in subsequent updates when complete.

Python and production JavaScript dependency audits report no known vulnerabilities; Rust audit retains documented warnings. These findings do not establish hardware or distribution readiness. Human native screenshot review remains pending because the previous native automation session stalled. Physical hardware, genuine captures, SDK capture, paid-provider budgeted evaluation, Developer ID signing/notarization, clean/cross-Mac installation and five actual user sessions remain unverified.

Run from source with `./scripts/dev.sh` after the documented setup. Use `./scripts/test.sh` for the full development gate (Python 3.12, Node 24 and Rust required). A new alpha.5 DMG must be built and validated before treating any previous alpha.4 artifact as current. Local ad-hoc builds are developer candidates and do not meet trusted public distribution requirements.

### Hosted discovery and reconciliation review

Implementation commit `3b0d9d377e23b9e9c0498c83d524793e6228316c` was pushed and [draft PR #3](https://github.com/infinite2004/LastknownGood/pull/3) preserves the main-only commit for review. Its first hosted Quality run caught a newer Ruff SIM102 rule in existing experiment cancellation; the nested condition was combined without changing behavior. Security is `disabled_inactivity` in GitHub and therefore did not run on push or PR. Re-enabling it is a repository setting change requiring owner authorization; no hosted Security pass is claimed. The existing exact fixture allowlist passed a local full-history gitleaks scan (17 commits, no leaks). Three Rust release tests, frontend build and lint also passed.
