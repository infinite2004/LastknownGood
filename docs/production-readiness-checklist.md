# Production readiness checklist

Current December 8 update: [endpoint hardening sprint](endpoint-hardening-sprint.md). Local alpha.5 preparation is owner-approved; historical evidence below retains its original version and scope.

Updated December 7, 2026. Evidence is in [production-completion-audit.md](production-completion-audit.md). Checked means implemented and tested locally, never an implied hardware/native/live-provider pass.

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
- [x] Versioned allowlisted observational actions compiled by the backend; ownership/revision/prerequisite/clarification gates.
- [x] Shared ORM/artifact writer barrier and coordinated SQLite-backup snapshots with concurrent writer tests.
- [ ] Independent production service/transaction review.
- [x] Injected process-loss tests at activation and repeated rollback transitions, including preferences and missing-generation failures.
- [ ] Real power-loss/filesystem durability and clean-machine recovery drills.

## Verification and distribution

- [x] Current automated gates: 288 backend, 38 frontend, 3 Rust; domain subset 49. Synthetic packaged acceptance passes; human native acceptance remains separately pending.
- [x] Final fresh sidecar/app/DMG build, authenticated smoke, integrity/checksum evidence (ad-hoc local artifact only).
- [x] Corrected supervised native startup uses temporary data and leaves default DB unchanged; lock released after termination.
- [x] Automated WebView-to-native Quit completes clean shutdown in an isolated packaged instance.
- [ ] Human visual startup, keyboard/accessibility and full native user journeys.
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

## December 7 sprint additions

- [x] Optional local Capture Inbox, normalization/metadata stripping, explicit association, retries/quotas, watcher and backup integration.
- [x] Future wearable architecture documented; no direct SDK or remote sidecar exposure.
- [x] Independent native isolation guards and authenticated effective-root verification before mutations.
- [x] Current packaged synthetic normal UI-command quit, offline import/restart/history and separate forced-termination checks; real-data fingerprints unchanged.

Current results and qualifications supersede earlier counts: [sprint report](next-development-sprint.md). External release gates above remain open.

## Next-release validation round

- [x] Validated supporting/contradicting hypothesis references and uncertainty; qualitative UI ranking.
- [x] Withhold unchanged repeated completed actions; allow fresh serial/evidence inputs.
- [x] Recursive outbound redaction includes project labels, history and keys.
- [x] Ten-case deterministic diagnostic benchmark; mock/live evidence separated.
- [x] Modal keyboard lifecycle and evidence navigation/error recovery component checks.
- [x] Owner-run Monoscribe, four-board, ten-photo, camera, cross-Mac and five-user protocols prepared.
- [x] Preparation-first live runner with exact context approval and one-request cap; zero paid calls during development.
- [x] Exact-version staged asset manifest/checksums and signing pipeline safeguards implemented.
- [ ] Alpha.5 version approval, trusted signed artifact and hosted release-commit evidence.

Current authoritative results, defects, artifact identity and external gates: [next-release-audit.md](next-release-audit.md). The ~70% production estimate remains unchanged.

- [x] Confirmed native-discovered commit-before-response race fixed across database routes; success and conflict response-order regressions pass.
- [x] Final current-source packaged normal/recovery/restart and separate forced cases pass with unchanged ordinary data.
- [ ] Human screenshot/keyboard/VoiceOver review remains blocked/pending; capture tool failed before accepted screenshots.
