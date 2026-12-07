# Recovery verification

Updated December 6, 2026.

Three separate claims must remain separate: **archive integrity** (stored bytes match hashes), **restoration completeness** (required files/toolchain/configuration are available), and **physical functionality** (a real device behaves correctly). Only the first is established by archive verification.

Implemented automated paths: checkpoint inventory/checksum/extraction, read-only preview that creates no destination, approved extraction tied to external ZIP checksum, full export/import/reference rewriting, corruption rejection, traversal/symlink checks, duplicate/case/path-collision/decompression bounds, revision migration, and import-journal rollback/committed-generation recovery. Extraction uses exclusive file creation; active firmware is never overwritten or flashed.

Checkpoint manifests retain the legacy `archive_sha256` payload digest for compatibility and also label `payload_sha256`; the actual ZIP byte checksum is outside the archive in `archive_file_sha256`. Full export returns an external SHA-256.

Import activation writes a durable intent before each rename, retains rollback files in sibling staging, and recovers under the instance lock before migrations. Incomplete activation restores the previous generation; committed activation keeps the new one. Journal recovery is repeatable. A process crash test at every individual filesystem operation and actual power-loss durability validation are still pending; basic journal fixtures do not prove those stronger properties.

App-managed artifact references are rewritten on import. Unavailable external firmware/Git folders can be relinked in Project settings. A complete portable external-toolchain installation is not bundled by checkpoint restore.

Remaining release gates: coordinate all concurrent artifact writers with export snapshots; stress missing/mutating files and live serial export; inject crashes at every journal/rename/copy step; test migration failure/old-version rollback with packaged artifacts; perform a signed clean-machine export/import/recovery drill and independently verify real device behavior.

## December 7 sprint evidence boundary

Typed actions, coordinated recovery, and synthetic Capture Inbox tests are recorded in [the sprint report](next-development-sprint.md). They do not constitute physical board, real glasses/phone transfer, paid-provider, packaged camera permission, human accessibility, or clean-Mac evidence. Existing pending matrix entries remain pending.

## Next-release concurrent and cross-Mac drill

Keep the existing snapshot barrier and journal. Unit/fault tests exercise the common writer boundary and activation/rollback transitions; native harness exercises synthetic full export/import/restart. For each actual producer, run a separate disposable data-root scenario and record source/checksum/OS, action timings, manifest/reference verification and outcomes:

| Concurrent producer / recovery condition | Required acceptance | Real-device/second-Mac status |
| --- | --- | --- |
| Ordinary serial acquisition and rotation/retention | Export verifies; all referenced retained log files exist; writer resumes | Pending real serial |
| Evidence upload | Export represents one committed generation; no partial upload included | API/barrier tests; owner drill pending |
| Checkpoint archive/report job | Export contains matching rows/artifacts, no dangling references | Automated lifecycle/barrier tests; owner drill pending |
| Capture Inbox import/watcher | Canonical image and DB references agree; staging excluded | Synthetic tests; genuine transfer pending |
| Older recognized schema | Upgrade in staging, then verify before activation | Automated regression pass |
| Missing/corrupt artifact, low disk, activation/rollback failure | Fail closed, retain recoverable old generation and journal | Automated fault tests; filesystem/real-power-loss drill pending |
| Unavailable external firmware folder | Local history opens; folder clearly unavailable; no write to old path | Cross-Mac pending |

On Mac A export synthetic validation data with photos/checkpoints and record archive SHA-256. Copy archive and exact app/DMG to supported Mac B without developer tools. Verify the archive, import into a new validation account/root, restart twice, inspect evidence/inbox/checkpoints/reports/serial history and relink firmware only after explicit directory selection. Confirm old Mac A external paths are not accessed and watched-folder consent is cleared. Repeat with a known older recognized export, corrupt copy, missing source folder and insufficient disk. Preserve both previous generations and independent copies until verification completes. Record failures instead of repeatedly attempting destructive recovery. This protocol has not been executed on another Mac.
