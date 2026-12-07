# Clean install validation

Updated December 6, 2026. Local development-host builds do not substitute for these tests.

| Stage | Required evidence | Status |
| --- | --- | --- |
| Artifact identity | Version, Git SHA/dirty diff, arm64, macOS/build, SHA-256, app/DMG paths | Final local record in audit |
| Developer ID and notarization | Signature identity, hardened runtime, notarization ticket, staple validation | Blocked: signing credentials unavailable |
| Gatekeeper/Finder install | Download from explicit GitHub tag, mount, drag to Applications, Finder launch | Pending clean Mac and official artifact |
| No development tools | Run without Python/Node/Rust/git installed; optional Git absence handled clearly | Pending |
| First-run/onboarding | Demo and new project, permission prompts, clear failure recovery | Pending native observation |
| End-to-end use | Simulated and physical loop, compare, archive extraction, export/import | Automated backend paths only; native/physical pending |
| Restart/persistence | Quit/reopen, no orphan sidecar, full history and preferences retained | Sidecar smoke + automated persistence; Finder pending |
| Upgrade/rollback | Prior alpha data fixture, migrate with backup, retain history, documented rollback | Automated schema tests; real native upgrade pending |
| Uninstall | Remove app; data retention is explicit and intentional | Pending |

Use a spare supported Mac or appropriate isolated native environment and disposable data. Record the exact artifact and observed results, never participant or hardware results inferred from automated tests. Do not override Gatekeeper to describe an unsigned artifact as an official signed release.


Final local artifact: `0.1.0-alpha.4`, arm64, macOS 15.3.1, 25,464,297 bytes. SHA-256: `a0fdde4f897c658eaf72fecb0679e3b28ef4113bd0fa0772e2bb6c706457f4fc`. App signature integrity and DMG checksum verification passed with an ad-hoc identity. A supervised native executable launch verified temporary-directory readiness and an unchanged default database, then released its lock on termination. Native GUI quit did not run and a stopped status marker was not observed. This is development-host subprocess evidence, not a clean-machine/Finder/camera pass. The first native inspection exposed an ignored data override; restoration and the tested fix are documented in the completion audit.

## December 7 sprint evidence boundary

Typed actions, coordinated recovery, and synthetic Capture Inbox tests are recorded in [the sprint report](next-development-sprint.md). They do not constitute physical board, real glasses/phone transfer, paid-provider, packaged camera permission, human accessibility, or clean-Mac evidence. Existing pending matrix entries remain pending.
