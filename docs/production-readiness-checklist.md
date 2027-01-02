# Production readiness checklist

Reviewed December 27, 2026. Current evidence and missing Benchstate features are in [the product implementation map](product-implementation-map.md). Checked means implemented with automated evidence; physical, human and trusted-distribution gates remain independent.

## Existing desktop core

- [x] Project/configuration/component/pin records and revisions.
- [x] Symptoms, bounded evidence processing and historical provenance.
- [x] Serial sessions, bounded live/history buffers, reconnect and cleanup regressions.
- [x] Offline simulated diagnosis and structured hypothesis grounding.
- [x] Exact cloud-context approval, provider/model binding and duplicate-request prevention.
- [x] One active backend-validated observation, explicit outcome and immutable history.
- [x] Experimental local Capture Inbox, explicit association and honest source claims.
- [x] Checkpoint production/comparison, read-only preview and approved extraction.
- [x] Coordinated full export, native staged import and fault-injected rollback.
- [x] Latest full application suite: 406 backend, 107 frontend, 49 domain checks passed.
- [x] Current-source hosted Quality and unsigned arm64 macOS packaging passed for eee1b40.
- [ ] Hosted Security fully green: Pillow 13.1.0 now required (upstream patch published January 2, 2027); local Python audit is clean, hosted checks pending. No suppression.
- [x] Exact 671cca1 isolated packaged synthetic workflow, source identity, checkpoint restore/tamper refusal, scoped report download and restart persistence, normal/forced shutdown evidence.
- [x] Packaged startup corruption fails closed, verified offline restore preserves damaged bytes, and fake serial history survives normal/forced shutdown.
- [x] Exact packaged upgrade from historical schema 0009 to 0010 preserves seeded project, observation and receipt, verifies pre-migration backup across restart.
- [x] Version-consistent unsigned alpha.5 test artifact recorded; publication not approved.

## Pending acceptance and distribution

- [ ] Owner-confirmed physical board, serial, sleep/wake and real electrical observations.
- [ ] Ten genuine phone/glasses photos with actual transfer/usable-evidence timings.
- [ ] Live providers under explicit finite-budget authorization and quality evaluation.
- [ ] Real packaged camera permission, native keyboard/screen reader and zoom review.
- [ ] Protected signing/publishing environments and secure Apple credentials.
- [ ] Developer ID, notarization, stapling and Gatekeeper verification of final DMG.
- [ ] Clean and cross-Mac installation, upgrade, persistence and recovery drills.
- [ ] Five actual user sessions; resolve demonstrated P0/P1 findings.
- [ ] Exact future release-commit checks and separate tag/publication authorization.

## Benchstate scope beyond the working core

- [x] Inspect authoritative Pencil document and map 36 frames to implementation.
- [x] Implement core shell, first-run and isolated synthetic vertical slice; physical acceptance separate.
- [x] Persistent engineering conversations and immutable context-version model; exact-candidate review and mock job verified.
- [x] Project-scoped Jobs & Recovery and global integrity/recovery surfaces; simulated interruptions verified.
- [ ] Resolve owner-controlled branding, retention and context-freshness decisions.
- [ ] Optional Context Probe, instruments and wearable stages after their approval/physical gates.
- [ ] Optional Evidence Vault architecture/privacy approval before any hosted dependency.

No readiness percentage substitutes for these gates. No release, merge, tag or repository-settings change is authorized by this checklist.
