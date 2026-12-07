"""Versioned, checksummed full-data export and offline transactional import."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import uuid
import zipfile
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from alembic.script import ScriptDirectory

from app.core.archive_safety import safe_zip_members
from app.core.artifacts import artifact_barrier
from app.core.config import Settings, get_settings
from app.core.errors import ApplicationError
from app.core.paths import ensure_data_dirs
from app.db.migrations import (
    build_alembic_config,
    current_revision,
    database_path,
    migration_head,
    prepare_database,
    verify_database_integrity,
)

EXPORT_FORMAT_VERSION = 1
EXPORT_ROOT = "LastKnownGood-export"


class FullRecoveryError(ApplicationError):
    def __init__(self, message: str, *, status_code: int = 422) -> None:
        super().__init__(status_code=status_code, detail=message)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _timestamp() -> str:
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%S.%fZ")


def _copy_database(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(source)) as live, closing(sqlite3.connect(destination)) as copy:
        live.backup(copy)
        copy.execute("PRAGMA journal_mode=DELETE")
        copy.commit()
    verify_database_integrity(destination)


def _related_entity(relative: Path) -> str | None:
    parts = relative.parts
    if len(parts) >= 2 and parts[0] == "projects":
        return f"project:{parts[1]}"
    if parts and parts[0] == "database":
        return "application_database"
    if parts and parts[0] == "settings":
        return "application_preferences"
    return None


def _safe_project_files(root: Path) -> list[Path]:
    files: list[Path] = []
    candidates = [path for folder in (root / "projects", root / "capture-inbox") if folder.is_dir() for path in folder.rglob("*")]
    for path in candidates:
        if path.is_symlink():
            raise FullRecoveryError(f"Refusing to export symlink: {path.relative_to(root)}")
        if path.is_file() and not any(part.startswith(".") for part in path.relative_to(root).parts) and not path.name.endswith(".tmp"):
            files.append(path)
    return sorted(files)


def _database_references(path: Path) -> list[str]:
    references: list[str] = []
    with closing(sqlite3.connect(path)) as connection, connection:
        for table, column in (
            ("evidence", "file_path"),
            ("serial_sessions", "log_file_path"),
            ("checkpoints", "firmware_archive_path"),
            ("reports", "file_path"),
            ("capture_items", "file_path"),
        ):
            exists = connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
            if not exists:
                continue
            references.extend(str(row[0]) for row in connection.execute(f"SELECT {column} FROM {table} WHERE {column} IS NOT NULL"))  # noqa: S608 - fixed identifiers
    return references


def _verify_references(database: Path, staged_root: Path, source_root: Path | None = None) -> None:
    for raw in _database_references(database):
        reference = Path(raw).expanduser()
        if source_root is not None:
            try:
                relative = reference.resolve().relative_to(source_root.resolve())
            except (OSError, ValueError) as error:
                raise FullRecoveryError(f"A referenced artifact is outside the application data directory: {reference.name}") from error
        else:
            parts = reference.parts
            try:
                project_index = next(i for i, part in enumerate(parts) if part in {"projects", "capture-inbox"})
            except (ValueError, StopIteration) as error:
                raise FullRecoveryError(f"A referenced artifact has no portable project path: {reference.name}") from error
            relative = Path(*parts[project_index:])
        if not (staged_root / relative).is_file():
            raise FullRecoveryError(f"A required referenced artifact is missing: {relative}")


def _rewrite_references_for_import(database: Path, target_root: Path) -> None:
    """Make absolute artifact references portable to the importing data root."""
    with closing(sqlite3.connect(database)) as connection, connection:
        for table, column in (
            ("evidence", "file_path"),
            ("serial_sessions", "log_file_path"),
            ("checkpoints", "firmware_archive_path"),
            ("reports", "file_path"),
            ("capture_items", "file_path"),
        ):
            exists = connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
            if not exists:
                continue
            values = [str(row[0]) for row in connection.execute(f"SELECT {column} FROM {table} WHERE {column} IS NOT NULL")]  # noqa: S608
            for raw in values:
                parts = Path(raw).parts
                try:
                    project_index = next(i for i, part in enumerate(parts) if part in {"projects", "capture-inbox"})
                except (ValueError, StopIteration) as error:
                    raise FullRecoveryError(f"A referenced artifact has no portable project path: {Path(raw).name}") from error
                portable = target_root / Path(*parts[project_index:])
                connection.execute(f"UPDATE {table} SET {column}=? WHERE {column}=?", (str(portable), raw))  # noqa: S608


def _build_export(settings: Settings, destination: Path) -> dict[str, Any]:
    try:
        return _build_export_snapshot(settings, destination)
    except (OSError, sqlite3.Error, zipfile.BadZipFile) as error:
        raise FullRecoveryError(
            "Export staging failed. No incomplete package was published; check disk space and file permissions, then retry.",
            status_code=507 if isinstance(error, OSError) and error.errno == 28 else 422,
        ) from error


def _build_export_snapshot(settings: Settings, destination: Path) -> dict[str, Any]:
    root = ensure_data_dirs(settings)
    source_database = database_path(settings)
    if not source_database.is_file():
        raise FullRecoveryError("The application database does not exist.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="lkg-full-export-", dir=destination.parent) as temporary:
        package = Path(temporary) / EXPORT_ROOT
        copied_database = package / "database" / "last-known-good.db"
        with artifact_barrier(settings.data_dir).snapshot():
            required_space = sum(path.stat().st_size for path in _safe_project_files(root)) + source_database.stat().st_size
            wal = Path(f"{source_database}-wal")
            required_space += wal.stat().st_size if wal.exists() else 0
            if shutil.disk_usage(destination.parent).free < required_space * 2 + 1024 * 1024:
                raise FullRecoveryError("Insufficient disk space for a staged, verified full export.", status_code=507)
            _copy_database(source_database, copied_database)
            for source in _safe_project_files(root):
                relative = source.relative_to(root)
                target = package / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                _copy_artifact(source, target)
            preferences = root / "settings" / "preferences.json"
            if preferences.is_file():
                target = package / "settings" / "preferences.json"
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(preferences, target)
            _verify_references(copied_database, package, root)
            for suffix in ("-wal", "-shm"):
                Path(f"{copied_database}{suffix}").unlink(missing_ok=True)
        files: list[dict[str, Any]] = []
        for path in sorted(item for item in package.rglob("*") if item.is_file()):
            relative = path.relative_to(package)
            files.append(
                {
                    "relative_path": relative.as_posix(),
                    "size": path.stat().st_size,
                    "sha256": _sha256(path),
                    "related_entity": _related_entity(relative),
                    "requirement": "optional" if relative == Path("settings/preferences.json") else "required",
                }
            )
        manifest: dict[str, Any] = {
            "export_format_version": EXPORT_FORMAT_VERSION,
            "application_version": settings.app_version,
            "database_revision": current_revision(copied_database),
            "created_at": datetime.now(UTC).isoformat(),
            "files": files,
            "excluded": [
                "API keys",
                "launch tokens",
                "keychain material",
                "temporary files",
                "disposable caches",
                "logs",
                "automatic backups",
            ],
        }
        (package / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        staged_archive = Path(temporary) / destination.name
        with zipfile.ZipFile(staged_archive, "w", zipfile.ZIP_DEFLATED) as archive:
            for item in files:
                archive_relative = str(item["relative_path"])
                archive.write(package / archive_relative, f"{EXPORT_ROOT}/{archive_relative}")
            archive.write(package / "manifest.json", f"{EXPORT_ROOT}/manifest.json")
        verify_export(staged_archive, expected_revision=manifest["database_revision"])
        os.replace(staged_archive, destination)
    return {"archive": str(destination), "sha256": _sha256(destination), "manifest": manifest}


def export_full_data(settings: Settings | None = None, destination: Path | None = None) -> dict[str, Any]:
    resolved = settings or get_settings()
    final = destination or resolved.data_dir / "exports" / f"LastKnownGood-export-{_timestamp()}.zip"
    result = _build_export(resolved, final)
    if destination is None:
        exports = sorted(resolved.data_dir.joinpath("exports").glob("LastKnownGood-export-*.zip"), reverse=True)
        for expired in exports[3:]:
            expired.unlink()
    return result


def _safe_members(archive: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    try:
        members = safe_zip_members(archive, max_bytes=2 * 1024 * 1024 * 1024)
    except ValueError as error:
        raise FullRecoveryError(str(error)) from error
    for member in members:
        if not member.filename.startswith(EXPORT_ROOT + "/"):
            raise FullRecoveryError("The export has an unexpected top-level layout.")
    return members


def verify_export(archive_path: Path, *, expected_revision: str | None = None) -> dict[str, Any]:
    if not archive_path.is_file() or not zipfile.is_zipfile(archive_path):
        raise FullRecoveryError("The selected file is not a valid LastKnownGood export.")
    with zipfile.ZipFile(archive_path, "r") as archive:
        members = _safe_members(archive)
        manifest_name = f"{EXPORT_ROOT}/manifest.json"
        if manifest_name not in {member.filename for member in members}:
            raise FullRecoveryError("The export manifest is missing.")
        if archive.getinfo(manifest_name).file_size > 4 * 1024 * 1024:
            raise FullRecoveryError("Export manifest exceeds the size limit.")
        manifest = json.loads(archive.read(manifest_name))
        if manifest.get("export_format_version") != EXPORT_FORMAT_VERSION:
            raise FullRecoveryError("The export format version is not supported.")
        if expected_revision is not None and manifest.get("database_revision") != expected_revision:
            raise FullRecoveryError("The database revision does not match the export manifest.")
        by_name = {member.filename: member for member in members}
        listed = [f"{EXPORT_ROOT}/{item['relative_path']}" for item in manifest.get("files", [])]
        if len(listed) != len(set(listed)) or set(by_name) - {manifest_name} - set(listed):
            raise FullRecoveryError("Export manifest has duplicate or unlisted payloads.")
        database_item = next((item for item in manifest.get("files", []) if item["relative_path"] == "database/last-known-good.db"), None)
        if (
            database_item is None
            or database_item.get("requirement") != "required"
            or f"{EXPORT_ROOT}/database/last-known-good.db" not in by_name
        ):
            raise FullRecoveryError("The export manifest does not declare its database.")
        for item in manifest.get("files", []):
            name = f"{EXPORT_ROOT}/{item['relative_path']}"
            member = by_name.get(name)
            if member is None:
                if item.get("requirement") == "required":
                    raise FullRecoveryError(f"A required export file is missing: {item['relative_path']}")
                continue
            digest = hashlib.sha256(archive.read(member)).hexdigest()
            if member.file_size != item["size"] or digest != item["sha256"]:
                raise FullRecoveryError(f"Export checksum validation failed: {item['relative_path']}")
        return manifest


def _prune_pre_import(settings: Settings) -> None:
    root = settings.data_dir / "backups" / "pre-import"
    backups = sorted(root.glob("*.zip"), reverse=True)
    for expired in backups[settings.backup_retention :]:
        expired.unlink()


def import_full_data(settings: Settings, archive_path: Path) -> dict[str, Any]:
    """Offline-only import. Caller must hold the application instance lock."""
    recover_pending_import(settings)
    manifest = verify_export(archive_path)
    supported = {revision.revision for revision in ScriptDirectory.from_config(build_alembic_config(settings)).walk_revisions()}
    if manifest.get("database_revision") not in supported:
        raise FullRecoveryError("The export database revision is unknown or newer than this application.")
    root = ensure_data_dirs(settings)
    with closing(sqlite3.connect(database_path(settings))) as live_database:
        checkpoint = live_database.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
        if checkpoint is not None and checkpoint[0] != 0:
            raise FullRecoveryError("The current database is busy; close all owners before import.")
    required_bytes = sum(int(item["size"]) for item in manifest["files"] if item.get("requirement") == "required")
    old_bytes = sum(path.stat().st_size for path in _safe_project_files(root)) + database_path(settings).stat().st_size
    if shutil.disk_usage(root.parent).free < required_bytes * 2 + old_bytes * 2 + 1024 * 1024:
        raise FullRecoveryError("There is not enough free disk space to stage and roll back this import.")
    backup_dir = root / "backups" / "pre-import"
    backup_dir.mkdir(parents=True, exist_ok=True)
    safety_backup = backup_dir / f"LastKnownGood-pre-import-{_timestamp()}.zip"
    _build_export(settings, safety_backup)
    _prune_pre_import(settings)

    recover_pending_import(settings)
    staging = Path(tempfile.mkdtemp(prefix=f"{root.name}-import-", dir=root.parent))
    journal_path = root / "settings" / "import-journal.json"
    try:
        _write_import_journal(journal_path, {"version": 1, "stage": str(staging), "phase": "preparing", "targets": []})
        _journal_checkpoint("staging_created")
        with zipfile.ZipFile(archive_path, "r") as archive:
            archive.extractall(staging, _safe_members(archive))
        package = staging / EXPORT_ROOT
        staged_database = package / "database" / "last-known-good.db"
        verify_database_integrity(staged_database)
        if current_revision(staged_database) != manifest.get("database_revision"):
            raise FullRecoveryError("The staged database revision differs from its verified manifest.")
        if current_revision(staged_database) != migration_head(settings):
            staged_settings = settings.model_copy(update={"data_dir": package, "database_url": f"sqlite:///{staged_database}"})
            prepare_database(staged_settings)
        if current_revision(staged_database) != migration_head(settings):
            raise FullRecoveryError("The staged database could not be migrated to this application's schema.")
        _verify_references(staged_database, package)
        _rewrite_references_for_import(staged_database, root)
        preferences = package / "settings/preferences.json"
        if preferences.is_file():
            payload = json.loads(preferences.read_text(encoding="utf-8"))
            payload["capture_watch_path"] = None  # external-folder consent is local to the originating Mac
            preferences.write_text(json.dumps(payload, sort_keys=True), encoding="utf-8")
        with closing(sqlite3.connect(staged_database)) as staged_connection:
            checkpoint = staged_connection.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
            if checkpoint is not None and checkpoint[0] != 0:
                raise FullRecoveryError("The staged database could not be checkpointed before activation.")
        _sync_tree(package)
        _journal_checkpoint("staging_verified")
        current_database = database_path(settings)
        (package / "projects").mkdir(exist_ok=True)
        targets = [(current_database, staged_database), (root / "projects", package / "projects")]
        (package / "capture-inbox").mkdir(exist_ok=True)
        targets.append((root / "capture-inbox", package / "capture-inbox"))
        preferences_source = package / "settings" / "preferences.json"
        if preferences_source.exists():
            targets.append((root / "settings" / "preferences.json", preferences_source))
        journal: dict[str, Any] = {
            "version": 1,
            "stage": str(staging),
            "phase": "activating",
            "targets": [
                {
                    "relative": str(current.relative_to(root)),
                    "existed": current.exists(),
                    "started": False,
                    "old_inventory": _tree_inventory(current) if current.exists() else None,
                }
                for current, _ in targets
            ],
        }
        _write_import_journal(journal_path, journal)
        _journal_checkpoint("activation_intent")
        for index, (current, incoming) in enumerate(targets):
            backup = staging / "rollback" / current.relative_to(root)
            journal["targets"][index]["started"] = True
            _write_import_journal(journal_path, journal)
            _journal_checkpoint(f"target_intent:{index}")
            if current.exists():
                backup.parent.mkdir(parents=True, exist_ok=True)
                os.replace(current, backup)
                _sync_directory(current.parent)
                _sync_directory(backup.parent)
            _journal_checkpoint(f"old_moved:{index}")
            current.parent.mkdir(parents=True, exist_ok=True)
            os.replace(incoming, current)
            _sync_directory(current.parent)
            _journal_checkpoint(f"new_active:{index}")
        for suffix in ("-wal", "-shm"):
            Path(f"{current_database}{suffix}").unlink(missing_ok=True)
        verify_database_integrity(current_database)
        _verify_references(current_database, root, root)
        _journal_checkpoint("activation_verified")
        journal["phase"] = "committed"
        _write_import_journal(journal_path, journal)
        _journal_checkpoint("committed")
        recover_pending_import(settings)
    except Exception as error:
        if journal_path.exists():
            recover_pending_import(settings)
        else:
            shutil.rmtree(staging, ignore_errors=True)
        raise FullRecoveryError("Import failed; previous data was preserved or restored. Review recovery logs before retrying.") from error
    return {
        "status": "imported",
        "archive": str(archive_path),
        "safety_backup": str(safety_backup),
        "database_revision": migration_head(settings),
        "restart_required": True,
    }


def _sync_directory(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _write_import_journal(path: Path, journal: dict[str, Any]) -> None:
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(journal, handle, sort_keys=True)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)
    _sync_directory(path.parent)


def recover_pending_import(settings: Settings) -> bool:
    """Called offline under the instance lock before migrations open the database.

    A durable intent precedes every rename. Uncommitted activation restores the
    old complete generation; committed activation keeps the new generation.
    Recovery itself is restartable: each restored target is journaled as done.
    """
    root = settings.data_dir
    path = root / "settings" / "import-journal.json"
    if not path.exists():
        return False
    journal = json.loads(path.read_text(encoding="utf-8"))
    staging = Path(journal["stage"])
    if (
        journal.get("version") != 1
        or staging.parent.resolve() != root.parent.resolve()
        or not staging.name.startswith(root.name + "-import-")
        or staging.is_symlink()
    ):
        raise FullRecoveryError("Invalid import recovery journal; automatic activation is blocked.")
    allowed = {"database/last-known-good.db", "projects", "capture-inbox", "settings/preferences.json"}
    if any(item["relative"] not in allowed for item in journal["targets"]):
        raise FullRecoveryError("Invalid import target in recovery journal.")
    if journal["phase"] not in {"preparing", "activating", "rolling_back", "committed"}:
        raise FullRecoveryError("Unknown import journal phase; data was preserved for recovery.")
    if journal["phase"] != "committed":
        journal["phase"] = "rolling_back"
        _write_import_journal(path, journal)
        _journal_checkpoint("rollback_intent")
        for index, item in reversed(list(enumerate(journal["targets"]))):
            if not item["started"] or item.get("restored"):
                continue
            current = root / item["relative"]
            backup = staging / "rollback" / item["relative"]
            expected = item.get("old_inventory")
            if item["existed"] and not backup.exists():
                if expected is None or not current.exists() or _tree_inventory(current) != expected:
                    raise FullRecoveryError("A rollback artifact is missing. The journal and all remaining generations were preserved.")
            else:
                replacement = staging / "restore" / uuid.uuid4().hex / item["relative"]
                if item["existed"]:
                    if expected is not None and _tree_inventory(backup) != expected:
                        raise FullRecoveryError("Rollback checksums failed; the existing data and journal were preserved.")
                    replacement.parent.mkdir(parents=True, exist_ok=True)
                    if backup.is_dir():
                        shutil.copytree(backup, replacement)
                    else:
                        shutil.copy2(backup, replacement)
                    _sync_tree(replacement)
                _journal_checkpoint(f"rollback_copy:{index}")
                if current.exists():
                    displaced = staging / "displaced" / uuid.uuid4().hex / item["relative"]
                    displaced.parent.mkdir(parents=True, exist_ok=True)
                    os.replace(current, displaced)
                    _sync_directory(current.parent)
                _journal_checkpoint(f"rollback_displaced:{index}")
                if item["existed"]:
                    current.parent.mkdir(parents=True, exist_ok=True)
                    os.replace(replacement, current)
                    _sync_directory(current.parent)
                _journal_checkpoint(f"rollback_published:{index}")
            item["restored"] = True
            _write_import_journal(path, journal)
            _journal_checkpoint(f"rollback_recorded:{index}")
        for item in journal["targets"]:
            if item.get("old_inventory") is not None and _tree_inventory(root / item["relative"]) != item["old_inventory"]:
                raise FullRecoveryError("Restored generation verification failed; the journal is retained.")
    path.unlink()
    _sync_directory(path.parent)
    shutil.rmtree(staging, ignore_errors=True)
    return True


def _journal_checkpoint(label: str) -> None:
    """Fault-injection seam; production has no side effect or test-only bypass."""


def _tree_inventory(path: Path) -> dict[str, str]:
    if path.is_symlink():
        raise FullRecoveryError("Symlink in an activation generation.")
    if path.is_file():
        return {".": _sha256(path)}
    result = {}
    for candidate in sorted(path.rglob("*")):
        if candidate.is_symlink():
            raise FullRecoveryError("Symlink in an activation generation.")
        if candidate.is_file():
            result[candidate.relative_to(path).as_posix()] = _sha256(candidate)
    return result


def _sync_tree(path: Path) -> None:
    files = [path] if path.is_file() else [item for item in path.rglob("*") if item.is_file()]
    for file in files:
        with file.open("rb") as handle:
            os.fsync(handle.fileno())
    directories = [path.parent] if path.is_file() else sorted([path, *(p for p in path.rglob("*") if p.is_dir())], reverse=True)
    for directory in directories:
        _sync_directory(directory)


def _copy_artifact(source: Path, target: Path) -> None:
    descriptor = os.open(source, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(descriptor, "rb") as incoming, target.open("xb") as outgoing:
        before = os.fstat(incoming.fileno())
        shutil.copyfileobj(incoming, outgoing, 1024 * 1024)
        outgoing.flush()
        os.fsync(outgoing.fileno())
        after = os.fstat(incoming.fileno())
        if (before.st_size, before.st_mtime_ns, before.st_ino) != (after.st_size, after.st_mtime_ns, after.st_ino):
            raise FullRecoveryError("An artifact changed during snapshot staging. Retry the export.")
    if _sha256(source) != _sha256(target):
        raise FullRecoveryError("Snapshot artifact checksum changed. Retry the export.")
