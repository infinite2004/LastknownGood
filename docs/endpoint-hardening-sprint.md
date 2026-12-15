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

Implementation commit `3b0d9d377e23b9e9c0498c83d524793e6228316c` was pushed and [draft PR #3](https://github.com/infinite2004/LastknownGood/pull/3) preserves the main-only commit for review. Its first hosted Quality run caught a newer Ruff SIM102 rule in existing experiment cancellation; the nested condition was combined without changing behavior. Security is `disabled_inactivity` in GitHub and therefore did not run on push or PR. The owner subsequently approved re-enabling Security; it is now enabled and dispatched for the frozen candidate. No hosted Security pass is claimed before completion. The existing exact fixture allowlist passed a local full-history gitleaks scan (17 commits, no leaks). Three Rust release tests, frontend build and lint also passed.

### Local alpha.5 artifact

Final rebuild from clean source `2f40d0898311b428d0dde913edf3b2965013b86a`. DMG: `release-assets/LastKnownGood-v0.1.0-alpha.5-macos-arm64.dmg`, 29,681,805 bytes, SHA-256 `7d87bf90096ba40e415f06fb5602916ea3772379f9cca1d7c60b6662f305e5e5`. Backend source SHA-256: `6007b4a54b35776dfa5b121065f078708d4c0d3b41a634afeccf3e3f795ad054`. The previous release asset generation was preserved before staging this one. App deep/strict signature integrity, DMG verification, asset manifest and all checksums passed. Trusted-distribution verification correctly rejected the ad-hoc identity; no notarization or publication is claimed.

The initial local smoke guard safely refused while ordinary LastKnownGood was running. After the owner quit it, fresh alpha.5 sidecar smoke and both native cases passed. Normal UI Quit, forced-stop cleanup, synthetic capture review/context, full export, offline import and restart history passed. The effective private root and frozen source were verified; ordinary data fingerprints were unchanged in both cases. Release Clippy passed with warnings denied. These are synthetic isolated workflows, not human/native-camera/physical-hardware certification.

[Hosted Quality](https://github.com/infinite2004/LastknownGood/actions/runs/48082905895) and [hosted packaging](https://github.com/infinite2004/LastknownGood/actions/runs/48082887966) for the frozen artifact source both passed. PR merge-ref runs are separate. See the [structured validation record](validation/2026-12-08-endpoint-hardening-results.json).

To launch the local candidate after testing, use:

```sh
open "apps/desktop/src-tauri/target/release/bundle/macos/LastKnownGood.app"
```

To repeat isolated checks after quitting the ordinary app:

```sh
./scripts/smoke-sidecar.sh
.venv/bin/python scripts/native-test-harness.py --app "$PWD/apps/desktop/src-tauri/target/release/bundle/macos/LastKnownGood.app" --mode both
```

Security was re-enabled with explicit owner approval and [dispatched for the artifact source](https://github.com/infinite2004/LastknownGood/actions/runs/48082324568). The earlier dispatch passed; the final source also received a PR-triggered Security run.

### Clean-runner contract correction

Hosted PR Quality passed its full test/build gate but then detected OpenAPI drift: the fresh resolver selected FastAPI 0.165.2/Pydantic 2.14.4 while the validated local bundle used 0.141.1/2.13.4. The schema-producing dependencies are now explicitly pinned to the validated versions. This prevents clean-runner contract drift; updates require regenerated contracts and review. The final clean-source bundle above supersedes the earlier ed9a4f4 artifact. Its smoke and both native workflows were rerun successfully; ordinary data remained unchanged.

Final-source [Security run](https://github.com/infinite2004/LastknownGood/actions/runs/48082905770): secrets/static analysis, JavaScript/Rust audit and PR dependency review all passed. Final-source hosted Quality passed, including the full gate and OpenAPI/version/inventory checks. Push-triggered macOS packaging also passed build, authenticated smoke, isolated normal/forced native validation and artifact upload.

The structured validation record includes the complete changed-file list. Main remains unmerged, no tag exists for this candidate, and no GitHub release was published. The next real-world task is the owner-confirmed ESP32-S3 first session, followed by ten genuine photo imports; signing environment setup can proceed independently.

### Final hosted decision

For artifact source `2f40d0898311b428d0dde913edf3b2965013b86a`, [Quality passed](https://github.com/infinite2004/LastknownGood/actions/runs/48082905895), [Security passed](https://github.com/infinite2004/LastknownGood/actions/runs/48082905770), and [macOS packaging passed](https://github.com/infinite2004/LastknownGood/actions/runs/48082887966). The separate PR package run was still finishing at the evidence freeze. The final documentation commit is separate from the frozen artifact source; its newly triggered checks are not evidence for a different DMG. GitHub Actions provides a seven-day unsigned smoke artifact, not a published trusted release.

No remaining independently executable code task is blocked on a known automated failure. The pending phases require the owner's actual devices/photos, secure signing setup, supported Macs and participants. Readiness remains approximately 70%; local and hosted automated success do not complete those gates.

## December 14 continuation — publication verifier hardening

Rechecked the clean repository at `34520835d71fb1e430fcc5c129caac11d9fbd366`. Both push and PR Quality, Security and macOS packaging completed successfully for that commit; [Quality](https://github.com/infinite2004/LastknownGood/actions/runs/48085078697), [Security](https://github.com/infinite2004/LastknownGood/actions/runs/48085078734), [packaging](https://github.com/infinite2004/LastknownGood/actions/runs/48085078753). Draft PR #3 remains open and GitHub reported its merge state CLEAN. No merge was performed.

A focused release review found that publication verification checked the backend commit but did not explicitly require its dirty flag to be false. It also accepted missing dirty flags, lacked a required distribution-file set, and read control files without rejecting symlinks first. The verifier now requires supported manifest schema/arm64 architecture, the exact versioned DMG and six distribution documents, explicit clean source/backend stamps for trusted mode, a valid backend-source SHA-256, regular control/payload files, and matching checksums. These checks validate artifact consistency; Apple trust still comes from the successful signed candidate workflow, not a manifest flag alone.

Added 17 verifier regressions covering explicit/null/invalid clean flags, wrong architecture/schema, missing DMG, invalid backend hash, wrong backend commit, untrusted candidate, symlinked controls/payload, and payload mutation. Together with the two asset-preparation tests, all 19 focused tests passed. Existing local alpha.5 assets still pass the stricter non-trusted verification. Release instructions now reflect owner-approved local alpha.5 and the separate manual publication workflow.

Changes are limited to release tooling, tests and documentation. The installed application code and the recorded alpha.5 DMG are unchanged; no replacement artifact or new runtime provenance is claimed. Hardware availability, genuine photos, signing credentials, clean Macs and participants remain external gates. No paid calls, tags, merges, publication or further settings changes were made.

December 14 validation: full backend suite **338 passed** (one existing development-only TestClient deprecation warning); release-focused subset **19 passed**. Backend formatting/lint, changed release script lint, OpenAPI/inventory drift, workflow syntax, version consistency and existing asset verification passed. No frontend/runtime code changed, so prior frontend/native evidence retains its original source identity rather than being relabeled as a fresh run. New hosted checks will be triggered by the continuation push.

### Interface handoff — December 14

Created [the pen.dev interface handoff](PEN_DEV_INTERFACE_HANDOFF.md): current visual tokens/layout, navigation, five end-to-end journeys, per-interaction ratings and rationale, detailed destinations/states, consent and recovery requirements, backend wiring, redesign priorities and implementation acceptance screens. Ratings are explicitly provisional source-based judgments, not a fresh screenshot audit or measured usability results. No application behavior was changed.
