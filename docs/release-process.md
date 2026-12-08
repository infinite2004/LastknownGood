# Release process

Current December 8 update: [endpoint hardening sprint](endpoint-hardening-sprint.md). Local alpha.5 preparation is owner-approved; historical evidence below retains its original version and scope.

1. Complete the quality, security, physical-hardware, live-provider, clean-machine, and user-study evidence required for the candidate.
2. Update `CHANGELOG.md`, `docs/release-notes.md`, limitations, hardware support, and the completion audit.
3. Set the same prerelease version in Python, npm, Tauri, and Cargo; run `scripts/check-versions.py`.
4. Merge only after `quality.yml`, `security.yml`, and `package-macos.yml` pass.
5. Confirm protected Apple secrets are configured, then create and push a signed tag such as `v0.1.0-alpha.4`.
6. Review the release workflow's codesign, Gatekeeper, notarization, stapling, checksum, and asset evidence.
7. Inspect the draft/prerelease assets and notes before expanding access.
8. Run the clean-machine GitHub download and upgrade checklist against the exact published artifact.

Publishing a tag/release and changing signing credentials require explicit owner confirmation.

## Prepared next-release controls

Version is still alpha.4 until the owner approves the provisional alpha.5 bump. Do not rename an alpha.4 binary to alpha.5. Update all version sources and lockfiles together, then recheck contracts/versions and rebuild from the exact source commit.

`build-sidecar.sh` stamps backend source SHA-256/dependencies and copies the stamp into the installed package before freezing. Native/smoke runners independently compare runtime provenance to the source tree. Release assets select the exact version/arm64 DMG and matching app plist, create `release-manifest.json`, hash the DMG and every shipped document, and refuse to overwrite a previous `release-assets` generation.

Use `./scripts/prepare-release-assets.sh` for explicitly untrusted local engineering assets. CI uses `--release`, requiring a clean exact version tag and successful Developer ID/notarization/staple/Gatekeeper verification. The signing workflow passes the Developer ID identity into PyInstaller for embedded native libraries, verifies Tauri's app ticket, signs/notarizes/staples the DMG, then verifies both. These credential-dependent steps are prepared, not executed locally.

The signed workflow now runs Rust advisory and secret scans in addition to Python/npm audits, quality, contracts, versions and supervised native checks. Least privilege remains repository read by default and release-job write only, with `macos-release` environment protection. Repository-owner approval rules/secret availability must be checked in GitHub Settings; source YAML does not prove those rules exist.

Hosted inspection of baseline `74077496919d0a36faeec7db657b9beb0109d2e8` returned no push or PR workflow runs and no combined status entries. No hosted CI pass is claimed. Run Quality, Security and Package macOS workflows against the candidate branch using Actions → Run workflow (or an authorized PR), inspect full logs/artifacts and record run URLs and exact head SHA before release approval. Do not push a tag or publish from this preparation session.
