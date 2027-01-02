# Release process

Current December 14 update: [endpoint hardening sprint](endpoint-hardening-sprint.md). Local alpha.5 preparation is owner-approved; historical evidence below retains its original version and scope.

1. Complete the quality, security, physical-hardware, live-provider, clean-machine, and user-study evidence required for the candidate.
2. Update `CHANGELOG.md`, `docs/release-notes.md`, limitations, hardware support, and the completion audit.
3. Set the same prerelease version in Python, npm, Tauri, and Cargo; run `scripts/check-versions.py`.
4. Merge only after `quality.yml`, `security.yml`, and `package-macos.yml` pass.
5. Obtain owner authorization for the exact tag/source; confirm protected Apple secrets and environments are configured before creating a candidate tag such as `v0.1.0-alpha.5`.
6. Review the release workflow's codesign, Gatekeeper, notarization, stapling, checksum, and asset evidence.
7. Review the signed candidate artifact and notes. With separate owner publication approval, dispatch `publish.yml` using the existing tag and successful candidate run ID; publication does not happen automatically after building.
8. Run the clean-machine GitHub download and upgrade checklist against the exact published artifact.

Publishing a tag/release and changing signing credentials require explicit owner confirmation.

## Prepared next-release controls

The owner approved local alpha.5 preparation, and version-consistent alpha.5 assets have been built and validated. Tags, trusted signing and publication remain separate approval gates. Do not rename an older binary. Update all version sources and lockfiles together, then recheck contracts/versions and rebuild from the exact source commit.

`build-sidecar.sh` stamps backend source SHA-256/dependencies and copies the stamp into the installed package before freezing. Native/smoke runners independently compare runtime provenance to the source tree. Release assets select the exact version/arm64 DMG and matching app plist, create `release-manifest.json`, hash the DMG and every shipped document, and refuse to overwrite a previous `release-assets` generation.

Use `./scripts/prepare-release-assets.sh` for explicitly untrusted local engineering assets. CI uses `--release`, requiring a clean exact version tag and successful Developer ID/notarization/staple/Gatekeeper verification. The signing workflow passes the Developer ID identity into PyInstaller for embedded native libraries, verifies Tauri's app ticket, signs/notarizes/staples the DMG, then verifies both. These credential-dependent steps are prepared, not executed locally.

The signed workflow now runs Rust advisory and secret scans in addition to Python/npm audits, quality, contracts, versions and supervised native checks. Least privilege remains repository read for candidate builds; only the separately approved publication job grants contents write, using `macos-publish`. Candidate signing uses `macos-release`. Repository-owner approval rules/secret availability must be checked in GitHub Settings; source YAML does not prove those rules exist.

Quality, Security and macOS packaging passed for source `2f40d0898311b428d0dde913edf3b2965013b86a` and the subsequent evidence commit `34520835d71fb1e430fcc5c129caac11d9fbd366`. See [the sprint report](endpoint-hardening-sprint.md) for source-specific run URLs and local artifact identity. New changes require their own checks; an earlier pass is not proof for a later commit.

`verify-release-assets.py --require-trusted` validates the exact version/commit, supported schema/architecture, complete distribution payload, explicit clean source and backend stamps, backend source digest, and all manifest/checksum identities. Symlinked control files or payloads are rejected. Manifest consistency alone does not establish Apple trust: the signed candidate workflow must also complete codesign, notarization, stapling and Gatekeeper verification before its artifact is eligible for publication.
