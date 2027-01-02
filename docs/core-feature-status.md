# Core feature status — before the Benchstate redesign

Reviewed December 14, 2026 against `fe48037e023bbc55b9a8042357c2a4d600ccb9df` (alpha.5). This page describes the current application, not the planned Pencil product. Documentation-only cleanup does not change runtime behavior or relabel an older binary as a new build.

## Answer

**The existing desktop core works in automated tests and isolated packaged synthetic workflows. Not every planned product feature exists or has real-world validation.** A large redesign should preserve this working core and then connect new surfaces to actual records. Automated success is not proof of physical board compatibility, AI usefulness, native camera behavior or complete accessibility.

| Capability | Current implementation | Evidence / limit |
| --- | --- | --- |
| Projects and hardware records | Implemented: create/edit projects, boards, power, components, pins, serial preferences and folder links | Backend integration and frontend editor tests; recorded values are owner assertions, not measurements. |
| Symptom and evidence | Implemented: expected/observed/recent-change input, bounded upload, extraction, local previews and eligibility | Automated ingestion and UI tests; camera permission states need actual Mac testing. |
| Capture Inbox | Experimental, implemented: JPEG/PNG import, normalization, metadata removal, deduplication, review, explicit project attachment, watcher and quotas | Synthetic capture and persistence verified. Genuine phone/glasses photographs and timings remain pending. |
| Serial | Implemented: discovery, selected port/baud, acquisition, persisted sessions, live display, reconnect, bounded buffers/history and export | Backend/frontend simulated tests and isolation checks. Physical unplug/busy/sleep/wake matrix remains pending. |
| Offline diagnosis | Implemented deterministic mock results, structured hypotheses and evidence references | Automated tests and packaged workflow. It does not inspect image pixels or establish a real fault. |
| Cloud diagnosis | Implemented Anthropic/OpenAI/Gemini adapters, exact-context preview, provider/model/revision-bound approval and paid-request replay protection | Fake-provider and boundary tests. Live account/model behavior and diagnostic quality need separately approved finite-budget tests. |
| Controlled observations | Implemented backend-defined action contracts, prerequisites, explicit start/result/cancel, one active experiment and immutable history | Safety/workflow and transactional tests. User performs supported observations; app does not rewire, flash, edit firmware or control hardware. |
| Working state and checkpoints | Implemented owner-reported working state, checkpoint jobs, immutable manifests and comparison | Automated snapshot/producer/rollback tests. Archive integrity does not certify the physical circuit. |
| Recovery and export | Implemented project reports, full-data backup, read-only checkpoint preview, approved extraction and native staged full import | Fault-injection and isolated packaged export/import/restart verified; clean/second-Mac and actual power-loss drills remain pending. |
| Jobs and security | Implemented persistent background jobs, cancellation/retry rules, loopback authenticated HTTP/WS and private file boundaries | Backend/security suites. No complete Pencil Job Center exists yet. |
| Packaging | Self-contained local arm64 alpha.5 app/DMG and passing hosted package workflow | Local artifact is ad-hoc signed. Developer ID, notarization, Gatekeeper distribution acceptance and published release are pending. |

## Verified source-specific evidence

Current HEAD has successful hosted [Quality](https://github.com/infinite2004/LastknownGood/actions/runs/49226204472), [Security](https://github.com/infinite2004/LastknownGood/actions/runs/49226204458) and [macOS package/smoke](https://github.com/infinite2004/LastknownGood/actions/runs/49226204407) runs. These include full development gates and guarded packaged checks; they are not physical or human acceptance results.

Previous locally recorded counts are 338 backend tests, 42 frontend tests and three Rust tests. The 49 domain checks overlap backend coverage. Fresh backend rerun for this review: **338 passed in 40.67 seconds**, with one existing development-only Starlette TestClient deprecation warning. Frontend/Rust/native gates were not rerun locally for a Markdown-only change; the cited current-source hosted runs provide that evidence. No ordinary app data was used for destructive testing and no paid API request was made.

The exact existing local DMG and sanitized native results remain in [December 8 validation](validation/2026-12-08-endpoint-hardening-results.json); release-tool regressions are recorded in [December 14 validation](validation/2026-12-14-release-verification-results.json). Those records retain their own source identities. Current release and installation instructions are in [release-process.md](release-process.md) and [installation.md](installation.md).

## Missing or gated Benchstate features

The master directive requests additional work. Do not represent these as working features:

- The approved Pencil sidebar/shell and Greenhouse Node 04 first-run journey: not implemented; actual canvas access is currently unavailable.
- Persistent multiple engineering conversations and messages: local-only project slice implemented on `/projects/{id}/assistant` (user-authored notes/drafts, no model replies or provider calls), plus a local frozen-context diagnosis-review preview bridge consumed preview-only from a selected snapshot in `EngineeringAssistant` with no send/approve action, job, receipt, consent or diagnosis-flow mutation; existing diagnosis history remains separate.
- First-class immutable context versions, conversation history scopes and selected serial-range freshness policy: local project conversations can freeze explicit message/evidence selections into immutable context versions with digest/full snapshot review and a preview-only diagnosis-review bridge UI that rechecks current references and source file bytes and returns a domain-separated non-consent digest; selected serial-range freshness, exact model send/approval flow and any model send/consent remain missing. Retain existing stricter diagnosis freshness until owner approval.
- Full Job/Recovery Center and designed interruption/resume interface: partially covered by persisted jobs/experiment records, not implemented as the requested complete surface.
- Optional Context Probe, verified instruments, authenticated wearable SDK capture, phone companion and secure gateway: future-gated; no physical support is claimed.
- Web Evidence Vault/accounts/sync: future-gated on explicit privacy/tenancy/retention decisions. Desktop stays independent.

Branding, privacy/retention, hardware support, revised context freshness and gateway architecture remain owner decisions. Benchstate is exploratory; technical package/data/bundle names stay LastKnownGood.

## Documentation cleanup

Removed superseded status/roadmap reports from the working tree, not the current feature guides, protocols, design handoff or structured validation evidence. The removed files remain recoverable from Git commit `fe48037e023bbc55b9a8042357c2a4d600ccb9df`:

- `alpha-completion-audit.md`
- `closed-alpha-completion-status.md`
- `github-alpha-completion-audit.md`
- `production-buildout-progress.md`
- `production-completion-audit.md`
- `production-readiness-audit.md`
- `project-production-rundown.md`
- `system-status-and-end-to-end-implementation.md`
- `system-overview-and-roadmap.md`
- `next-development-sprint.md`
- `next-release-audit.md`

These overlapping reports mixed historical counts, alpha.4 status and now-completed release preparation. Their live links now point here. Historical milestone notes and immutable validation JSON are retained as dated evidence, not as current readiness claims. No subjective readiness percentage replaces the feature/gate matrix above.

## GitHub and Mac mini update

As checked December 14, current source `ba42df2b7e726829ca30611464b88764051f9fa3` has passing hosted [Quality](https://github.com/infinite2004/LastknownGood/actions/runs/49456702403), [Security](https://github.com/infinite2004/LastknownGood/actions/runs/49456702391) and [packaged smoke](https://github.com/infinite2004/LastknownGood/actions/runs/49456702395). No open GitHub issues were returned; this does not prove absence of defects. Draft PR #3 remains unmerged and no GitHub Releases exist. The owner's M4 Mac mini / 24 GB / reported macOS 26.6.2 acceptance session and download channels are documented in [installation](installation.md). Its physical/cross-Mac results remain pending. This update fixes stale alpha.4 installer/checksum instructions and obsolete limitations; it does not rebuild or certify a new DMG.


- Exact frozen-context provider candidate: preview-only backend and internal verifier implemented; redacted selected user messages and current explicit evidence bound to exact serialized payload, provider/model and budget, prompt/schema hashes, revision and scope. The separate approved submission backend now supports durable one-use job-bound receipts, a claimed dispatch and stale/replay guards; tested only with local mock and injected test providers. Next expose exact candidate review and explicit confirmation in the UI.
