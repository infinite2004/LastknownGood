# Production readiness checklist

Updated December 6, 2026. Evidence is in [production-completion-audit.md](production-completion-audit.md). Checked means implemented and tested locally, never an implied hardware/native/live-provider pass.

## Product and application boundaries

- [x] Project, board/power, serial preferences, firmware/Git relinking editors.
- [x] Component and pin create/edit/remove forms, named controls, validation and error preservation.
- [x] Expected/observed/recent-change symptom capture using existing observations.
- [x] Project revisions, obsolete proposal invalidation, firmware/configuration freshness checks.
- [x] Feature route modules and transport-independent service failures.
- [x] SQLite partial unique active-experiment index; transactional revision/history updates.
- [x] Approval includes provider/model/settings/image manifest/revision.
- [x] Read-only restore preview and separately approved extraction.
- [x] Import activation journal and restart rollback/commit handling.
- [x] Background file writes drain during shutdown; operation/job result committed together.
- [ ] Full accessibility audit and observed ordinary-user native journeys.
- [ ] Typed allowlisted diagnostic actions beyond existing text/category safety rules.
- [ ] Complete independent service/transaction review and concurrent export/artifact coordination.
- [ ] Power-loss fault injection at every import journal boundary, including filesystem durability.

## Verification and distribution

- [x] Final full quality gate on completed work (198 backend, 33 frontend, 2 Rust; domain subset 49).
- [x] Final fresh sidecar/app/DMG build, authenticated smoke, integrity/checksum evidence (ad-hoc local artifact only).
- [x] Corrected supervised native startup uses temporary data and leaves default DB unchanged; lock released after termination.
- [ ] Normal native UI quit, visual startup and full native user journeys.
- [x] Local Python/npm/RustSec/secrets scans; remaining upstream warning applicability recorded.
- [ ] Repeat security gates and warning review on published release commit.
- [ ] GitHub-hosted quality/security/package/release evidence on release commit.
- [ ] Protected `macos-release` environment configured by repository owner.
- [ ] Developer ID signing, notarization, stapling and Gatekeeper pass.
- [ ] Clean Mac install, persistence, recovery, upgrade and retention checks.
- [ ] Physical four-board matrix and sleep/wake.
- [ ] Live providers with explicit spending limits; packaged camera permission matrix.
- [x] Five resettable synthetic scenarios and owner research materials.
- [ ] Five actual participants: at least 4/5 independent loop completion and 4/5 comparison/recovery understanding.
- [ ] All P0/P1 findings resolved before public expansion.

Publication is not authorized by this checklist. Do not publish or change signing credentials automatically.
