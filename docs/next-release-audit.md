# Next release audit — December 7, 2026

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
