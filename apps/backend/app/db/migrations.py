"""SQLite integrity, backup, migration, and restore lifecycle."""

from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, Protocol

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy.engine import make_url

from app.core.config import Settings

BackupKind = Literal["app-start", "pre-migration", "pre-restore"]


class DatabaseStatusCallback(Protocol):
    def __call__(self, phase: str, message: str) -> None: ...


class DatabaseStartupError(RuntimeError):
    def __init__(self, message: str, *, code: str, backup_path: Path | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.backup_path = backup_path


@dataclass(frozen=True)
class DatabasePreparation:
    previous_revision: str | None
    current_revision: str
    target_revision: str
    backup_path: Path | None
    migrated: bool
    created: bool


@dataclass(frozen=True)
class BackupManifest:
    schema_version: int
    kind: BackupKind
    created_at: str
    app_version: str
    source_revision: str | None
    target_revision: str | None
    recovery_file: str
    files: dict[str, str]


def build_alembic_config(settings: Settings) -> Config:
    migration_root = Path(__file__).resolve().parents[1] / "migrations"
    config = Config()
    config.set_main_option("script_location", str(migration_root))
    config.set_main_option("sqlalchemy.url", settings.resolved_database_url)
    return config


def database_path(settings: Settings) -> Path:
    url = make_url(settings.resolved_database_url)
    if url.drivername != "sqlite" or not url.database or url.database == ":memory:":
        raise DatabaseStartupError(
            "The alpha supports a file-backed SQLite database only.",
            code="unsupported_database",
        )
    return Path(url.database).expanduser().resolve()


def migration_head(settings: Settings) -> str:
    head = ScriptDirectory.from_config(build_alembic_config(settings)).get_current_head()
    if head is None:
        raise DatabaseStartupError("No Alembic migration head is available.", code="migration_configuration_error")
    return head


def current_revision(path: Path) -> str | None:
    if not path.exists():
        return None
    try:
        with closing(sqlite3.connect(path)) as connection, connection:
            row = connection.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='alembic_version'").fetchone()
            if row is None:
                return None
            revision = connection.execute("SELECT version_num FROM alembic_version LIMIT 1").fetchone()
            return str(revision[0]) if revision is not None else None
    except sqlite3.DatabaseError as error:
        raise DatabaseStartupError("The database revision could not be read.", code="database_unreadable") from error


def verify_database_integrity(path: Path) -> None:
    if not path.exists():
        return
    try:
        with closing(sqlite3.connect(path)) as connection, connection:
            results = [str(row[0]) for row in connection.execute("PRAGMA integrity_check")]
    except sqlite3.DatabaseError as error:
        raise DatabaseStartupError("The database could not be opened for an integrity check.", code="database_corrupt") from error
    if results != ["ok"]:
        raise DatabaseStartupError(
            f"SQLite integrity check failed: {'; '.join(results[:3])}",
            code="database_corrupt",
        )


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _backup_name() -> str:
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%S.%fZ")


def create_database_backup(
    settings: Settings,
    kind: BackupKind,
    *,
    source_revision: str | None,
    target_revision: str | None,
) -> Path | None:
    source_path = database_path(settings)
    if not source_path.exists():
        return None

    backup_parent = settings.data_dir / "backups" / kind
    backup_parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    final_dir = backup_parent / _backup_name()
    staging_dir = backup_parent / f".{final_dir.name}.building"
    staging_dir.mkdir(mode=0o700)
    try:
        recovery_path = staging_dir / "database.sqlite3"
        with closing(sqlite3.connect(source_path)) as source, closing(sqlite3.connect(recovery_path)) as recovery_connection:
            source.backup(recovery_connection)

        copied_files: list[Path] = [recovery_path]
        for suffix in ("", "-wal", "-shm"):
            component = Path(f"{source_path}{suffix}")
            if component.exists():
                component_copy = staging_dir / f"source{suffix or '.sqlite3'}"
                shutil.copy2(component, component_copy)
                copied_files.append(component_copy)

        checksums = {path.name: _sha256(path) for path in copied_files}
        manifest = BackupManifest(
            schema_version=1,
            kind=kind,
            created_at=datetime.now(UTC).isoformat(),
            app_version=settings.app_version,
            source_revision=source_revision,
            target_revision=target_revision,
            recovery_file=recovery_path.name,
            files=checksums,
        )
        manifest_path = staging_dir / "manifest.json"
        manifest_path.write_text(json.dumps(asdict(manifest), indent=2, sort_keys=True) + "\n", encoding="utf-8")
        staging_dir.rename(final_dir)
    except Exception:
        shutil.rmtree(staging_dir, ignore_errors=True)
        raise

    _prune_backups(backup_parent, settings.backup_retention)
    return final_dir


def _prune_backups(parent: Path, retention: int) -> None:
    backups = sorted((path for path in parent.iterdir() if path.is_dir() and not path.name.startswith(".")), reverse=True)
    for expired in backups[retention:]:
        shutil.rmtree(expired)


def read_backup_manifest(backup_dir: Path) -> BackupManifest:
    try:
        raw: dict[str, Any] = json.loads((backup_dir / "manifest.json").read_text(encoding="utf-8"))
        manifest = BackupManifest(**raw)
    except (OSError, TypeError, ValueError, json.JSONDecodeError) as error:
        raise DatabaseStartupError("The backup manifest is missing or invalid.", code="backup_invalid") from error
    for name, expected in manifest.files.items():
        candidate = backup_dir / name
        if not candidate.is_file() or _sha256(candidate) != expected:
            raise DatabaseStartupError(f"Backup checksum validation failed for {name}.", code="backup_invalid")
    return manifest


def restore_database_backup(settings: Settings, backup_dir: Path) -> Path:
    """Validate and restore a backup, preserving the current database first."""
    manifest = read_backup_manifest(backup_dir)
    source = backup_dir / manifest.recovery_file
    destination = database_path(settings)
    previous_revision = current_revision(destination)
    safety_backup = create_database_backup(
        settings,
        "pre-restore",
        source_revision=previous_revision,
        target_revision=manifest.source_revision,
    )
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    staging = destination.with_suffix(f"{destination.suffix}.restoring")
    shutil.copy2(source, staging)
    verify_database_integrity(staging)
    staging.replace(destination)
    for suffix in ("-wal", "-shm"):
        Path(f"{destination}{suffix}").unlink(missing_ok=True)
    return safety_backup or backup_dir


def prepare_database(settings: Settings, status_callback: DatabaseStatusCallback | None = None) -> DatabasePreparation:
    path = database_path(settings)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    existed = path.exists()
    verify_database_integrity(path)
    previous = current_revision(path)
    target = migration_head(settings)
    backup_path: Path | None = None
    migrated = previous != target

    if existed:
        kind: BackupKind = "pre-migration" if migrated else "app-start"
        if status_callback is not None:
            status_callback("backing_up", "Creating a verified database backup.")
        try:
            backup_path = create_database_backup(
                settings,
                kind,
                source_revision=previous,
                target_revision=target,
            )
        except (OSError, sqlite3.DatabaseError) as error:
            raise DatabaseStartupError("A verified startup backup could not be created.", code="backup_failed") from error

    if migrated:
        if status_callback is not None:
            status_callback("migrating_database", "Applying packaged database migrations.")
        try:
            command.upgrade(build_alembic_config(settings), "head")
        except Exception as error:
            raise DatabaseStartupError(
                "Database migration failed. The application did not become ready.",
                code="migration_failed",
                backup_path=backup_path,
            ) from error

    current = current_revision(path)
    if current != target:
        raise DatabaseStartupError(
            f"Database revision {current!r} does not match migration head {target!r}.",
            code="migration_incomplete",
            backup_path=backup_path,
        )
    verify_database_integrity(path)
    return DatabasePreparation(
        previous_revision=previous,
        current_revision=current,
        target_revision=target,
        backup_path=backup_path,
        migrated=migrated,
        created=not existed,
    )
