"""Versioned, checksummed full-data export and offline transactional import."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.core.config import Settings, get_settings
from app.core.paths import ensure_data_dirs
from app.db.migrations import current_revision, database_path, migration_head, verify_database_integrity

EXPORT_FORMAT_VERSION = 1
EXPORT_ROOT = "LastKnownGood-export"


class FullRecoveryError(RuntimeError):
    pass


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
    with sqlite3.connect(source) as live, sqlite3.connect(destination) as copy:
        live.backup(copy)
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
    projects = root / "projects"
    if not projects.is_dir():
        return []
    files: list[Path] = []
    for path in projects.rglob("*"):
        if path.is_symlink():
            raise FullRecoveryError(f"Refusing to export symlink: {path.relative_to(root)}")
        if path.is_file() and not path.name.startswith(".") and not path.name.endswith(".tmp"):
            files.append(path)
    return sorted(files)


def _database_references(path: Path) -> list[str]:
    references: list[str] = []
    with sqlite3.connect(path) as connection:
        for table, column in (
            ("evidence", "file_path"),
            ("serial_sessions", "log_file_path"),
            ("checkpoints", "firmware_archive_path"),
            ("reports", "file_path"),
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
                project_index = parts.index("projects")
            except ValueError as error:
                raise FullRecoveryError(f"A referenced artifact has no portable project path: {reference.name}") from error
            relative = Path(*parts[project_index:])
        if not (staged_root / relative).is_file():
            raise FullRecoveryError(f"A required referenced artifact is missing: {relative}")


def _rewrite_references_for_import(database: Path, target_root: Path) -> None:
    """Make absolute artifact references portable to the importing data root."""
    with sqlite3.connect(database) as connection:
        for table, column in (
            ("evidence", "file_path"),
            ("serial_sessions", "log_file_path"),
            ("checkpoints", "firmware_archive_path"),
            ("reports", "file_path"),
        ):
            exists = connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
            if not exists:
                continue
            values = [str(row[0]) for row in connection.execute(f"SELECT {column} FROM {table} WHERE {column} IS NOT NULL")]  # noqa: S608
            for raw in values:
                parts = Path(raw).parts
                try:
                    project_index = parts.index("projects")
                except ValueError as error:
                    raise FullRecoveryError(f"A referenced artifact has no portable project path: {Path(raw).name}") from error
                portable = target_root / Path(*parts[project_index:])
                connection.execute(f"UPDATE {table} SET {column}=? WHERE {column}=?", (str(portable), raw))  # noqa: S608


def _build_export(settings: Settings, destination: Path) -> dict[str, Any]:
    root = ensure_data_dirs(settings)
    source_database = database_path(settings)
    if not source_database.is_file():
        raise FullRecoveryError("The application database does not exist.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="lkg-full-export-", dir=destination.parent) as temporary:
        package = Path(temporary) / EXPORT_ROOT
        copied_database = package / "database" / "last-known-good.db"
        _copy_database(source_database, copied_database)
        for source in _safe_project_files(root):
            relative = source.relative_to(root)
            target = package / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
        preferences = root / "settings" / "preferences.json"
        if preferences.is_file():
            target = package / "settings" / "preferences.json"
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(preferences, target)
        _verify_references(copied_database, package, root)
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
            for path in sorted(item for item in package.rglob("*") if item.is_file()):
                archive.write(path, f"{EXPORT_ROOT}/{path.relative_to(package).as_posix()}")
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
    members = archive.infolist()
    for member in members:
        path = Path(member.filename)
        mode = member.external_attr >> 16
        if path.is_absolute() or ".." in path.parts or (mode & 0o170000) == 0o120000:
            raise FullRecoveryError(f"Unsafe export member: {member.filename}")
        if not path.parts or path.parts[0] != EXPORT_ROOT:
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
        manifest = json.loads(archive.read(manifest_name))
        if manifest.get("export_format_version") != EXPORT_FORMAT_VERSION:
            raise FullRecoveryError("The export format version is not supported.")
        if expected_revision is not None and manifest.get("database_revision") != expected_revision:
            raise FullRecoveryError("The database revision does not match the export manifest.")
        by_name = {member.filename: member for member in members}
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
    manifest = verify_export(archive_path)
    if manifest.get("database_revision") != migration_head(settings):
        raise FullRecoveryError("The export database revision is incompatible with this application version.")
    root = ensure_data_dirs(settings)
    required_bytes = sum(int(item["size"]) for item in manifest["files"] if item.get("requirement") == "required")
    if shutil.disk_usage(root.parent).free < required_bytes * 3:
        raise FullRecoveryError("There is not enough free disk space to stage and roll back this import.")
    backup_dir = root / "backups" / "pre-import"
    backup_dir.mkdir(parents=True, exist_ok=True)
    safety_backup = backup_dir / f"LastKnownGood-pre-import-{_timestamp()}.zip"
    _build_export(settings, safety_backup)
    _prune_pre_import(settings)

    with tempfile.TemporaryDirectory(prefix="lkg-import-stage-", dir=root.parent) as temporary:
        staging = Path(temporary)
        with zipfile.ZipFile(archive_path, "r") as archive:
            archive.extractall(staging, _safe_members(archive))
        package = staging / EXPORT_ROOT
        staged_database = package / "database" / "last-known-good.db"
        verify_database_integrity(staged_database)
        if current_revision(staged_database) != migration_head(settings):
            raise FullRecoveryError("The staged database revision is incompatible.")
        _verify_references(staged_database, package)
        _rewrite_references_for_import(staged_database, root)

        rollback = staging / "rollback"
        rollback.mkdir()
        current_database = database_path(settings)
        targets = [(current_database, staged_database), (root / "projects", package / "projects")]
        preferences_source = package / "settings" / "preferences.json"
        if preferences_source.exists():
            targets.append((root / "settings" / "preferences.json", preferences_source))
        moved: list[tuple[Path, Path]] = []
        activated: list[Path] = []
        try:
            for current, incoming in targets:
                backup = rollback / current.relative_to(root)
                if current.exists():
                    backup.parent.mkdir(parents=True, exist_ok=True)
                    os.replace(current, backup)
                    moved.append((backup, current))
                incoming.parent.mkdir(parents=True, exist_ok=True)
                current.parent.mkdir(parents=True, exist_ok=True)
                os.replace(incoming, current)
                activated.append(current)
            for suffix in ("-wal", "-shm"):
                Path(f"{current_database}{suffix}").unlink(missing_ok=True)
            verify_database_integrity(current_database)
        except Exception as error:
            for activated_path in reversed(activated):
                if activated_path.is_dir():
                    shutil.rmtree(activated_path, ignore_errors=True)
                else:
                    activated_path.unlink(missing_ok=True)
            for backup, current in reversed(moved):
                os.replace(backup, current)
            raise FullRecoveryError("Import activation failed; the previous data was restored.") from error
    return {
        "status": "imported",
        "archive": str(archive_path),
        "safety_backup": str(safety_backup),
        "database_revision": manifest["database_revision"],
        "restart_required": True,
    }
