# Checkpoint recovery

Each new checkpoint ZIP contains manifest version 1, structured hardware/project state, dependency/toolchain capture, firmware inventory and exclusions, evidence references, a bounded successful serial excerpt, and a deterministic SHA-256 payload digest. Creation occurs in staging; the archive is reopened, checked for unsafe paths/symlinks, extracted to a temporary directory, and every file hash is recalculated before the archive is moved into permanent storage.

Restore dry run accepts only a new or empty destination, checks permissions and free space, verifies the manifest and payload, extracts without touching active firmware, rechecks every hash, compares current and checkpoint state, and returns ordered instructions. The manifest's `archive_sha256` covers all listed payload entries and excludes `manifest.json`, avoiding a self-referential checksum. The final ZIP file SHA-256 is reported separately.
