# Release process

1. Complete the quality, security, physical-hardware, live-provider, clean-machine, and user-study evidence required for the candidate.
2. Update `CHANGELOG.md`, `docs/release-notes.md`, limitations, hardware support, and the completion audit.
3. Set the same prerelease version in Python, npm, Tauri, and Cargo; run `scripts/check-versions.py`.
4. Merge only after `quality.yml`, `security.yml`, and `package-macos.yml` pass.
5. Confirm protected Apple secrets are configured, then create and push a signed tag such as `v0.1.0-alpha.1`.
6. Review the release workflow's codesign, Gatekeeper, notarization, stapling, checksum, and asset evidence.
7. Inspect the draft/prerelease assets and notes before expanding access.
8. Run the clean-machine GitHub download and upgrade checklist against the exact published artifact.

Publishing a tag/release and changing signing credentials require explicit owner confirmation.
