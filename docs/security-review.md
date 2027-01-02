# Closed-alpha security review

## Scope and classification

| Area | Classification | Current gate | Remaining action |
|---|---|---|---|
| FastAPI, SQLAlchemy, pySerial, keyring, parsers | Shipped runtime | `pip-audit`, Ruff security rules, upload/auth/recovery tests | Review every advisory before release; do not force breaking upgrades |
| React | Shipped runtime | `npm audit --omit=dev` | Resolve applicable high/critical findings |
| Vite, Vitest, ESLint, Tauri CLI | Development/build time | full npm audit and lockfile review | Separate build-only findings from shipped WebView code |
| Rust/Tauri crates | Shipped shell and build dependencies | RustSec `cargo audit` | Resolve applicable advisories or document a bounded exception |
| Repository secrets | Build and source | Gitleaks full-history scan | Rotate immediately if a real credential is detected |
| Local-origin boundary | Shipped runtime | bearer token, origin allowlist, HTTP/WS/file tests | Repeat against packaged build |
| Evidence/checkpoint/import archives | Shipped runtime | extension/content checks, size bounds, traversal/symlink/checksum tests | Add fuzzing after closed alpha |
| Apple signing credentials | Release infrastructure only | protected GitHub environment secrets | Configure and review access before first tag |

## Reviewed controls

The backend binds only to IPv4 loopback and requires a random 256-bit per-launch token. WebSocket authentication uses a negotiated subprotocol and accepted local origins. Secrets are keychain/environment-only, redacted from provider context and diagnostics, and excluded from checkpoints/full exports. Firmware and Git integrations remain read-only. Imports and checkpoint extraction reject absolute paths, traversal, and symlinks. Full import runs offline, preserves a pre-import package, stages and verifies all data, and rolls back activation failures.

## Current findings

- No real secret is intentionally committed. Test keys are synthetic and confined to tests.
- Dependency audit results must be captured from GitHub Actions for the release commit; local passing code tests do not substitute for those reports.
- `StarletteDeprecationWarning` from the current test client is development-only and not a shipped vulnerability, but dependency compatibility should be updated deliberately.
- Apple credentials are not configured or inspected in this implementation pass.
- A signed/notarized artifact has not yet been assessed, so runtime signing claims remain blocked.

## Remediation policy

P0/P1 security issues, applicable shipped-runtime high/critical advisories, authentication bypasses, unsafe archive extraction, secret leakage, and signing verification failures block release. Build-only or non-applicable findings require written justification and an owner/date; they are not silently ignored.


## December 6, 2026 production pass

Fresh baseline scans found 22 npm findings (including build dependencies), 36 Python advisories across certifi/pypdf, and two RustSec vulnerabilities (cookie 0.18.1 and url 2.5.8). These supersede older undocumented audit assumptions. Remediation upgrades the frontend to Node 24, Vite 8, Vitest 5, React Router 7, Zod 4 and compatible form dependencies; Python minimums now require patched pypdf/certifi. Final scan results and remaining Rust warnings are recorded in the completion audit.

Gitleaks history findings point at synthetic redaction-test fixtures; classify only after inspecting the fixture, use exact fingerprint exceptions, and never broadly ignore production directories. Generated build/dependency directories are not release source. No real credentials were read, changed or transmitted during this pass.

The release job now names the `macos-release` environment and scopes write access to that job. Required reviewers, protected tags, secret scope and environment policy remain owner configuration, not something YAML alone proves. No release was published.

New controls include project revision/fingerprint freshness, model/provider/settings-bound approval, cross-project evidence/component validation, stricter ZIP ambiguity/size checks and an offline activation journal. Typed action allowlists, comprehensive prompt-injection/electrical-safety assurance, concurrent export writer coordination and native signed-artifact boundary testing remain open.

## Next-release implementation review

Typed action v1 remains observational only. New hypothesis provenance is explanatory: IDs must be included in approved context, images must actually be attached, and one ID cannot be simultaneously asserted as support and contradiction. Links do not establish that a claim is true. Repeated completed actions at the same project revision and hardware/firmware fingerprint yield clarification instead of another experiment; new evidence/symptoms can legitimately permit a new review.

Confirmed privacy gap fixed: recursive outbound redaction now includes project/component labels, user-authored dictionary keys, previous outcomes and checkpoint fields. No pattern-based redactor guarantees removal of all possible secrets; review the preview.

Packaging now stamps backend source/dependencies, checks runtime source identity, selects exact-version DMGs, stages checksummed assets without overwriting old generations and requires a clean exact tag plus Developer ID verification for trusted-release asset preparation. PyInstaller receives the real Developer ID identity to sign collected native libraries before freezing. Ad-hoc artifacts are rejected by release verification. Signing/notarization is not claimed until credentials are supplied through the protected environment and the signed native runtime/clean-Mac gates pass.

Sources: [PyInstaller macOS signing](https://pyinstaller.org/en/stable/feature-notes.html#macos-binary-code-signing), [Apple distribution](https://developer.apple.com/documentation/xcode/packaging-mac-software-for-distribution), [Apple notarization](https://developer.apple.com/documentation/security/notarizing-macos-software-before-distribution). No signing credentials were read, changed or placed in source.


## December 26 dependency audit gate

GitHub Security reported Pillow 13.0.0 affected by [CVE-2026-137940](https://github.com/python-pillow/Pillow/security/advisories/GHSA-rr9w-vmjp-9cg9). The upstream advisory lists 13.1.0 as patched, but the official PyPI registry still reports 13.0.0 as latest. The application's only Pillow decode path explicitly allows JPEG/PNG and never calls ImageMath; a regression test rejects TIFF bytes even when named JPEG. This is a reachability restriction, not a claim that the installed dependency is patched. Keep the dependency audit failing until a verified upstream release is available, upgrade the minimum, rerun the complete test/security/package checks, and do not distribute a release meanwhile.

### Reliability recheck, December 28

Official PyPI still lists Pillow 13.0.0 as the latest release; the fixed 13.1.0
is unavailable. Keep CVE-2026-137940 as a release blocker, with no audit exception.
The approved release workflow still performs all dependency and security checks
before Developer ID certificate import. Historical migration/backup acceptance
is now required in both smoke-package and signed-candidate workflows, not only
manual testing. The smoke workflow fetches Git history because the migration
harness verifies an actual historical source revision. These changes do not
publish a release or create a tag.

The Mac mini's installed Arduino AVR compiler is an x86_64 executable;
`arch -x86_64 /usr/bin/true` returns `Bad CPU type in executable`, so Rosetta is
not available on that host. The UI now explains that failure as host-toolchain
compatibility, not a wiring fault. An owner-approved Rosetta install or verified
supported native AVR toolchain is required before another actual UNO compile.
No system install or license acceptance occurred. The native ESP32 toolchain and
actual compile-only benchmark remain verified and do not require Rosetta.

## January 2 dependency update

The official [PyPI release](https://pypi.org/project/Pillow/13.1.0/) is now available and the [upstream advisory](https://github.com/python-pillow/Pillow/security/advisories/GHSA-rr9w-vmjp-9cg9) identifies 13.1.0 as patched. The backend now requires Pillow >=13.1.0,<14. The existing JPEG/PNG-only boundary and all independent security checks remain unchanged. Hosted Quality, Security and isolated packaging must pass on the upgraded source before recording the release gate as cleared. No audit exception, publication or activation is authorized by this change.

Local validation with Pillow 13.1.0 on January 2: pip check and pip-audit passed (no known vulnerabilities; the unpublished local backend itself has no PyPI record). 432 backend, 49 domain, 123 frontend, and six Arduino-extension tests passed; formatting, lint, repository CI type checks, production frontend build, OpenAPI, versions, workflow and endpoint checks passed. Backend tests used the null keyring and no live provider keys. Rust and native-package checks are delegated to the existing hosted workflows; no active app restart.
