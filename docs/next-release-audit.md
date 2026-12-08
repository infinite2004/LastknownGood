# Next release audit — December 7, 2026

Current December 8 update: [endpoint hardening sprint](endpoint-hardening-sprint.md). Local alpha.5 preparation is owner-approved; historical evidence below retains its original version and scope.

## Frozen baseline

Actual baseline HEAD: `74077496919d0a36faeec7db657b9beb0109d2e8` on `agent/alpha-reliability-buildout`, initially clean and synchronized with origin. This is the completed prior sprint, not its earlier `3e026e5` starting point. No repository AGENTS.md instructions were found. Existing migrations through 0006, generated contracts, action v1, snapshot/journal services, Capture Inbox, native harness, three cloud adapters, release workflows and validation records were inspected.

Fresh baseline: 262 backend tests and 36 frontend tests passed. The standalone 49 domain checks overlap backend coverage. Existing local alpha.4 DMG was 29,647,786 bytes, SHA-256 `cdb9768b841637be92b140bbcb86e35a344d123a37d866b7b9acbfc8deaac7a9`; it predates this round and is not evidence of current source. A new frozen source/dependency stamp and runtime comparison now prevent that ambiguity. Final candidate evidence is appended after rebuilding.

## Defined deliverables and confirmed defects

- Hypothesis explanations lacked typed, validated clickable file provenance and explicit per-hypothesis uncertainty. Added supporting/contradicting IDs, included-context/attached-image checks, immutable historical provenance and UI navigation into existing Evidence.
- Unchanged completed typed actions could be proposed repeatedly. Same revision and hardware/firmware fingerprint now yields clarification with the previous outcome (including inconclusive), rather than another proposal. Added action/result identity to provider context.
- Redaction covered excerpts but missed user-authored project labels, dictionary keys and previous results. Recursive outbound-context redaction now covers those fields, with regression tests.
- Dialog markup lacked keyboard focus lifecycle. Added entry focus, Tab containment, Escape and trigger restoration, verified in component tests. Missing evidence previews now report a recoverable message rather than an unhandled promise rejection. This is not a native VoiceOver certification.
- Asset preparation selected the first DMG and omitted a release manifest. It now requires the exact version/architecture and app version, stages a new generation without overwriting, hashes all assets and records source/build identity.
- Signed packaging did not pass Developer ID to PyInstaller's embedded library signing. It now does; trusted verification explicitly rejects ad-hoc identities and verifies app/DMG signatures, tickets and Gatekeeper. DMG signing/notarization/stapling is explicit. Credential-dependent behavior remains untested.
- The old standalone sidecar smoke script inherited database/provider settings and treated signal termination as shutdown proof. It now sanitizes settings, independently checks a private mock root and source identity, supervises the exact process group and requires a stopped lifecycle marker/released lock.

Migration **0007** adds one nullable `hypotheses.grounding_json` column. Historical rows remain readable with empty provenance; no action-v1 change or lost historical results. Recognized older full exports continue staged migration before activation. Use matching previous app/backup for rollback, not destructive schema downgrade. Generated OpenAPI/TypeScript contracts are refreshed.

## Phase disposition

| Phase | Independently actionable work | External gate |
| --- | --- | --- |
| 0 baseline | Fresh tests, source/runtime provenance, audit | Hosted release-commit CI pending |
| 1 Monoscribe/hardware | Four board protocols and empty result ledger | Actual folder, board/adapter, firmware/libraries/wiring confirmation and physical tests |
| 2 diagnosis | Grounding/repetition/redaction fixes and ten-case benchmark | Owner-scored real usefulness/live evaluation |
| 3 native UX | Focus/evidence/error fixes and review protocol | Screenshot/native review and human keyboard/VoiceOver/camera checks |
| 4 genuine captures | Ten-photo timing/quality/association/recovery protocol | Genuine Ray-Ban photos/phone transfers |
| 5 visual checkpoint comparison | Existing evidence/checkpoint references inspected; safety/consent boundary preserved | Deferred until real capture workflow supports comparison; no speculative comparison pipeline added |
| 6 live/camera | Isolated preparation-first provider runner and native permission matrix | Explicit finite paid budget/exact-context approval; real camera states |
| 7 recovery | Actual producer/export route races, existing 41 crash tests, cross-Mac drill | Real serial/rotation/retention and second-Mac/filesystem evidence |
| 8 distribution | Signing/asset/audit workflow preparation; README download-first | Owner alpha.5 version approval, protected signing environment/credentials, hosted CI, release/tag authorization |
| 9 clean Mac | Exact install/upgrade/rollback protocol | Another supported Mac without developer tools |
| 10 five users | Existing study extended for packaged candidate and metrics | Actual consented participants; no results invented |
| 11 SDK | Current official documentation/sample review and isolated setup plan | Verified genuine capture, exact device/firmware/phone/registration and physical single-photo demonstration |
| 12/13 bridge/voice | Scoped secure architecture documented | Gated on independently demonstrated physical SDK capture; no bridge/voice/Hermes implementation |

## Release decision

Keep the conservative readiness estimate at **approximately 70% complete / 30% remaining**. Test counts alone do not advance it. The provisional alpha.5 version remains unapproved and unbumped; source and engineering artifacts remain alpha.4. No tag or release is published. No paid API call, real hardware control, firmware execution/flash, Git mutation in linked firmware, credential change or fabricated device/human result is authorized by this audit.

Next smallest real-world action: provide the actual Monoscribe folder and owner-confirmed board/wiring/baud, then execute the ESP32-S3 first-session protocol. In parallel, collect ten genuine circuit photos and complete Capture Inbox timings. Signing secrets belong only in protected GitHub environment setup, never ordinary chat.

## Current verification

Final test/build/security/native outcomes and exact artifact identity are recorded below once observed. Local results are separate from hosted CI. Baseline GitHub connector inspection returned no push/PR workflow runs or combined status entries for the exact baseline SHA. No hosted pass is claimed.

### Packaged finding: commit-before-response race

The first rebuilt native normal case passed, but the next isolated case received 404 when immediately starting a just-created experiment. Its synthetic database subsequently contained the experiment. A direct ASGI response-order regression reproduced success headers being sent before the session commit. FastAPI yield dependencies default to request scope; the [documented function scope](https://fastapi.tiangolo.com/tutorial/dependencies/dependencies-with-yield/#early-exit-and-scope) closes the transaction before sending the response.

All route database dependencies now explicitly use function scope. Regression cases assert commit precedes HTTP 201 and an injected commit conflict produces HTTP 409 without first sending success. Full backend suite after the fix: 287 passed. The first incomplete native run is not counted as an overall pass; a fresh frozen rebuild and both native cases are required below. Its disposable data remained isolated; default-data fingerprints were unchanged.

The dependency floor is raised to FastAPI 0.121 (below major 1), where function-scoped yield dependencies are supported. The observed environment uses FastAPI 0.141.1. Candidate provenance includes this dependency declaration; an older alpha.4 package with a different source hash is rejected by the updated harness.

Read-only filename discovery found several Monoscribe-named archives, but no owner-confirmed current firmware folder/board/wiring. None of those archives was extracted, modified, executed or treated as authoritative hardware configuration. Actual Monoscribe source selection remains an owner task.

New hypotheses are now always persisted as unconfirmed even if a provider supplies a confirmed/testing/rejected status. Only recorded experiment results own those transitions; a model cannot confirm its own explanation. A regression test covers this boundary. The final backend suite passes 288 tests, with the existing development-only Starlette TestClient deprecation warning. Strict mypy passes on 90 application source files.


## Final observed acceptance

Frozen source commit: `592f674efb209494a56de9a4e4cab72fb3332eea`, clean working tree at build. Final audit/evidence commits may follow without changing this artifact's source. Version remains `0.1.0-alpha.4`; no alpha.5 version approval was received. [Sanitized machine-readable record](validation/2026-12-07-next-release-results.json) contains source/dependency identity and actual native results.

| Gate | Observed result |
| --- | --- |
| Python tests | **288 passed**, one development-only TestClient warning |
| Frontend | **38 passed / 11 files**; typecheck, warnings-denied ESLint and production build pass |
| Rust | **3 passed**; format and warnings-denied release Clippy pass; Rust source unchanged during later backend fixes |
| Domain | **49 passed**, overlapping backend total |
| Recovery/producer tests | Existing **41** fault cases plus **4** actual-route export races, included in backend total |
| Diagnostic benchmark | **10** deterministic cases, included in backend total; no calibrated real-world accuracy score |
| Python format/lint/types | Passed; strict mypy covers 90 application source files |
| Contracts/version/whitespace | Passed; generated OpenAPI/TypeScript current, version sources agree |
| Frozen sidecar | Authenticated private root and current backend source hash verified; graceful stop marker and released lock |
| Packaged normal case | Synthetic photo review/association/context, typed diagnosis/action/result, checkpoint/export, genuine UI-command Quit, offline packaged import and restart/history/inbox persistence all pass |
| Packaged forced case | Same setup and export pass; separately forced termination and lock release pass; never counted as graceful shutdown |
| Ordinary data | Both final native fingerprints unchanged; every mutation used verified disposable roots |
| Local artifact integrity | Deep strict codesign integrity and hdiutil checksum verification pass; **ad-hoc only** |
| Trusted-release negative check | Correctly refuses ad-hoc identity; no Developer ID/notarization/staple/Gatekeeper pass claimed |
| Asset generation | Exact-version local asset set, release manifest and every checksum verified; distribution_verified=false; previous asset folder preserved under ignored .runtime-data |
| Python/npm audits | No known Python vulnerabilities; zero production npm vulnerabilities |
| RustSec | No vulnerability-class findings; eight upstream warnings retained |
| Gitleaks | No leaks in committed history with existing exact synthetic-fixture exceptions |
| Live runner | Preparation succeeds with **zero** external provider requests |
| Hosted CI | No baseline push/PR runs or combined statuses returned; no hosted pass claimed |

Local asset: `release-assets/LastKnownGood-v0.1.0-alpha.4-macos-arm64.dmg`, **29654775 bytes**, SHA-256:

```text
706315e9f7fec1d9fd739a90c3c296cc81c95e369bdba1f07aa7ad03786f4528
```

Backend source SHA-256: `81c2757a25da5f5e277656f72769b1374dd74f0bc5958bab956c4ffdb67c9d7f`. The runtime inventory records Pillow 13.0.0, FastAPI 0.141.1, SQLAlchemy 2.0.51, Pydantic 2.13.4, pypdf 7.3.0 and Uvicorn 0.52.1. This is a self-contained local engineering artifact, not a published trusted download.

RustSec warnings are chrono, proc-macro-error and five unic maintenance warnings plus glib unsoundness. Apple-silicon target trees contain neither chrono nor glib; remaining upstream warnings require release-commit applicability review and were not suppressed. Gitleaks 8.30.1 and cargo-audit 0.23.0 were downloaded from official releases with checksum verification; no secrets were added. Low host disk space was managed by removing regenerable Rust check metadata and sidecar build intermediates only, preserving source, previous assets and user data.

Native screenshot review is blocked by the computer-use tool error documented in [native-usability-validation.md](native-usability-validation.md). Real Monoscribe/boards, ten genuine photographs, native camera/VoiceOver, live providers with finite budget, a second Mac, five participants and trusted signing/hosted CI are still required. Alpha.5 naming must wait for approval and a version-consistent rebuild; do not relabel this alpha.4 binary.

Changed-file groups: diagnosis schemas/context/orchestration and migration 0007; route transaction scopes; hypothesis/evidence/modal UI; benchmark/regression/producer tests; provenance/live/smoke/release scripts and workflows; validation protocols and audit documents. No linked firmware or wearable implementation was changed.
