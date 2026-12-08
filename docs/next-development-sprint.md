# Next development sprint

Baseline: `3e026e5`, version `0.1.0-alpha.4`, clean tree. The supplied sprint directive is saved as [LastKnownGood_Next_Development_Directive.md](LastKnownGood_Next_Development_Directive.md). A separate file of that name was not previously present; the attached directive governs this sprint. Fresh baseline: 198 backend tests and 33 frontend tests passed; the standalone domain suite is a subset, not additional tests.

## Implementation design

1. Native isolation: independent shell/backend guards, owner-marked canonical disposable roots, explicit database/mock provider, authenticated effective-runtime identity before test mutations, exact supervised process ownership, normal UI-command quit distinct from forced termination, and read-only default-data fingerprints. Never launch an ordinary instance through inspection tooling.
2. Diagnostic actions v1: allowlisted parameter-only action requests, server-generated instructions/risk/prerequisites/observations, owned targets and revision checks, explicit clarification without experiments. Existing text diagnoses remain history; legacy proposals are cancelled by migration. Models cannot authorize executable prose.
3. Snapshot coordination: one per-data-root process barrier spans ORM transactions and standalone artifact writes. Export obtains an exclusive generation boundary, creates a SQLite backup and staged matching artifacts, then packages only the staged inventory. The application instance lock excludes another process. Journal transition fault injection proves repeatable rollback and preserves the old generation on activation/rollback failure.
4. Capture Inbox: disabled-by-default feature, bounded locally decoded/normalized metadata-free JPEG/PNG staging, source and normalized checksums, review and explicit project/observation/experiment association through existing evidence, duplicate/quota handling, optional opt-in stable-file watcher, existing exact cloud approval. Inbox files and references participate in the same snapshot/import rules.
5. Validation: generated contracts, failure/concurrency/safety/UI/API/native tests, existing matrices updated honestly. No direct glasses API, phone companion, gateway, voice or Hermes implementation. No paid calls, credentials changes or release publication.

Final implementation and verification results are appended below as work completes.

## Implemented scope

| Area | User-facing result | Backend wiring and safeguards |
| --- | --- | --- |
| Typed actions v1 | Diagnosis offers supported observational work or asks for missing information | Strict version/kind/parameter schema; owned target IDs and project revisions; backend generates instructions, risk, prerequisites, expected observations and power-off requirements; start revalidates and atomically claims the proposal |
| Recovery | Full-data exports include matching database, project artifacts and inbox photos | Shared per-root writer/snapshot barrier; SQLite backup; staged artifact hash/stat checks; low-space preflight; durable activation and repeatable rollback journal; retain the old generation on failure |
| Capture Inbox | Opt in, choose/drop photos or select a dedicated transfer folder, review, attach to a project and optional symptom/experiment, retry/remove | Actual bounded JPEG/PNG decoding, orientation and metadata normalization, checksums, deduplication, quotas, private staging; existing Evidence/revision/cloud-approval path; no automatic diagnosis or upload |
| Native validation | Quit control uses the actual native lifecycle | Independent Rust/Python isolation guards; private canonical owner-marked temp roots; mock-only environment; authenticated runtime identity before mutations; exact supervised process ownership and separate normal/forced outcomes |
| Future wearable support | Clear limits and future integration plan | [Design only](wearable-roadmap.md); no SDK, phone app, gateway, voice or Hermes implementation; loopback remains private |

Main implementation groups: `core/artifacts.py`, `core/native_testing.py`, `schemas/actions.py`, `services/diagnosis/actions.py`, `services/full_recovery.py`, `services/capture_inbox.py`, Capture API/UI, migration `0006`, native shell and `scripts/native-test-harness.py`. Generated OpenAPI/TypeScript contracts and package/release CI validation were updated. Pillow is bundled with the backend; `serde_json` is patched to 1.0.157 for two December 6 Rust advisories.

## Migration and compatibility

Migration `0006` adds the typed action payload and Capture Inbox records. Historical diagnoses, running/completed experiments and results remain readable. Unstarted legacy proposals are cancelled because old prose cannot authorize a new test. Request a fresh diagnosis. Provider payloads must now supply the v1 action; legacy prose is accepted for historical parsing but cannot create authorization. V1 deliberately supports manual observation only, with no rewiring, executable command, source editing, compilation, flashing or power-change action.

Older recognized full-data exports are integrity-checked, migrated in private staging and verified before activation. Unknown/newer schemas fail closed. Imported watched-folder settings are cleared for renewed local consent. Downgrading schema in place is disabled; use a matching older application and pre-upgrade backup. Credentials are not included in exports.

Crash tests caught an open-SQLite-connection failure during staged upgrade/activation. Connections are now explicitly closed and the staged WAL is checkpointed before its database moves. Fault injection covers preferences as well as database/project/inbox targets.

## Verification on December 7, 2026

| Check | Observed result |
| --- | --- |
| Backend suite | 262 passed; one development TestClient deprecation warning |
| Import activation/rollback fault suite | 41 passed, included in backend total; injected loss, repeated recovery, staged legacy upgrade, missing generation, low disk and permission failures |
| Frontend | 36 passed across 9 files |
| Domain standalone runner | 49 passed, overlapping backend total |
| Python lint/type/format | Passed; strict mypy on 88 application source files |
| Generated contracts/version agreement | Passed; version remains 0.1.0-alpha.4 |
| Rust tests/Clippy | Three tests and warnings-denied release Clippy passed after the advisory patch |
| Production dependency audits | Python and npm: no known vulnerabilities; patched Rust: no vulnerability findings, eight upstream warnings retained |
| Secrets | Source-only scan finds only the two existing synthetic redaction fixtures; broad directory scan also matched generated Rust metadata, which is not committed |
| Local app/DMG | Final rebuilt app with bundled Pillow/current backend and patched Rust passes deep strict codesign integrity; DMG checksum verification passes; local ad-hoc artifact only |
| Packaged native journey | Passed normal UI-command quit, offline packaged import, restart/history/capture persistence and separate forced termination; both roots independently verified and real data unchanged |

The native harness is designed to verify effective isolation before mutation, then exercise synthetic photo import/association, context preview, typed diagnosis, experiment/result, checkpoint, full export, normal WebView-to-native Quit, offline packaged import, restart/history, and a separately reported forced termination. CI package/release jobs invoke it. This is not human visual/keyboard/camera validation or real physical power-loss evidence.

## Remaining production work and estimate

The conservative production-readiness estimate remains approximately **70% complete / 30% remaining**, an engineering judgment rather than measured task completion. The sprint closes significant code and automated assurance gaps; it does not close external release gates. Required remaining evidence: human native visual/keyboard journeys; real board/USB/serial/sleep-wake tests; real phone/glasses transfer and camera permissions; budget-approved live providers; Developer ID/notarization/Gatekeeper; clean-Mac install/upgrade/recovery; accessibility and five actual participant sessions; release-commit CI/security evidence. No release, paid provider call, signing credential change, or device certification was performed.

Next smallest action: record a real phone-to-Mac JPEG/PNG transfer using the existing inbox and complete its camera/provider matrix before considering a direct wearable SDK.

## Run it yourself

From the repository root, with Python 3.12, Node 24 and Rust available:

```sh
./scripts/dev.sh
./scripts/test.sh
./scripts/package-macos.sh
.venv/bin/python scripts/native-test-harness.py --app "$PWD/apps/desktop/src-tauri/target/release/bundle/macos/LastKnownGood.app" --mode both
```

Quit the ordinary application before the native harness. It creates its own private temporary data and uses mock AI. `dev.sh` uses the configured app data; use a dedicated `LKG_DATA_DIR` and matching `LKG_DATABASE_URL` for disposable development data. On this machine Node 24 is available by prefixing commands with `env PATH=/tmp/lkg-production-toolchain/node_modules/node/bin:$PATH`. Release Rust checks were used locally to reuse the existing compilation cache under disk constraints; the standard test script uses ordinary Cargo checks.

### Final advisory-patch checks

Rust tests pass **3/3** and release Clippy with warnings denied passes with serde_json 1.0.157. RustSec reports no vulnerability findings and eight upstream warnings: chrono, proc-macro-error and five unic crates are unmaintained; glib has an unsoundness warning. Target-specific dependency trees contain neither chrono nor glib on Apple-silicon macOS. Remaining upstream warnings are retained for release review, not silently suppressed. Python audit reports no known vulnerabilities; npm production audit reports zero vulnerabilities.

After the user closed the ordinary app, the final native harness passed both supervised cases. It verified the effective root before mutations, synthetic photo normalization/association/context, typed diagnosis/test/result, checkpoint, full export, normal UI-command shutdown, offline packaged import, restart/history/inbox persistence, and a separate forced termination. Both sidecar locks released and both read-only real-data fingerprints remained unchanged. [Sanitized results](validation/2026-12-07-native-results.json) are committed; private raw logs remain outside the repository. Normal shutdown wrote the stopped lifecycle marker. The forced case is not counted as a clean shutdown. This completes the automated synthetic end-to-end scope; human visual/camera, physical hardware, live-provider and clean-Mac gates remain open.

Final local DMG: `LastKnownGood_0.1.0-alpha.4_aarch64.dmg`, 29,647,786 bytes, SHA-256 `cdb9768b841637be92b140bbcb86e35a344d123a37d866b7b9acbfc8deaac7a9`. Deep strict codesign verification and `hdiutil verify` pass. It is ad-hoc signed and not notarized; no release was published. Final repository-history Gitleaks scan reports no leaks using the existing exact synthetic-fixture exceptions.
