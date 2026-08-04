# Closed-alpha completion status

## Serial

- [x] Explicit backend state and stable identity
- [x] Bounded same/changed-path reconnect and stable errors/actions
- [x] Batched writes, rotation, retention, bounded queues/UI/pause buffers
- [x] Connect/disconnect/reconnect/pause/search/filter/copy/export/timestamp/auto-scroll UI
- [ ] Physical four-board matrix

## Checkpoints and full recovery

- [x] Manifest v1, inventories, hashes, completeness, toolchain/dependency capture
- [x] Post-write reopen/extract/hash verification and integrity UI
- [x] Non-overwriting restore dry run and instructions
- [x] Versioned checksummed full export and transactional offline import/rollback
- [x] Retained app-start/pre-migration/pre-import backups and manual exports
- [ ] Signed-package clean-machine recovery/upgrade drill

## Engineering and GitHub

- [x] Generated OpenAPI/TypeScript models/client and drift check
- [x] Quality, security, package, and release workflows
- [x] Diagnostics bundle and security review
- [x] README download experience, stable assets, checksums, installation/privacy/upgrade docs
- [ ] GitHub-hosted workflow evidence on release commit
- [ ] Signed/notarized/stapled DMG and GitHub prerelease

## Validation

- [ ] Clean-machine GitHub download/install/upgrade
- [ ] Live Anthropic validation
- [ ] Physical device matrix
- [ ] Five-user closed alpha and stated thresholds
- [ ] P0/P1 findings resolved

The unchecked items are release blockers, not implied completions.
