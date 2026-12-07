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
