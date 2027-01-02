"""SQLite integrity, backup, migration, and restore lifecycle."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import tempfile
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


def _sync_directory(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _sync_file(path: Path) -> None:
    with path.open("rb") as handle:
        os.fsync(handle.fileno())


def create_database_backup(
    settings: Settings,
    kind: BackupKind,
    *,
    source_revision: str | None,
    target_revision: str | None,
    source_override: Path | None = None,
) -> Path | None:
    source_path = source_override or database_path(settings)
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

        verify_database_integrity(recovery_path)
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
        read_backup_manifest(staging_dir)
        for file in [*copied_files, manifest_path]:
            _sync_file(file)
        _sync_directory(staging_dir)
        staging_dir.rename(final_dir)
        _sync_directory(backup_parent)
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
        manifest_file = backup_dir / "manifest.json"
        if backup_dir.is_symlink() or manifest_file.is_symlink():
            raise ValueError("aliased backup")
        raw: dict[str, Any] = json.loads(manifest_file.read_text(encoding="utf-8"))
        manifest = BackupManifest(**raw)
    except (OSError, TypeError, ValueError, json.JSONDecodeError) as error:
        raise DatabaseStartupError("The backup manifest is missing or invalid.", code="backup_invalid") from error
    allowed = {"database.sqlite3", "source.sqlite3", "source-wal", "source-shm"}
    if (
        type(manifest.schema_version) is not int
        or manifest.schema_version != 1
        or manifest.kind not in ("app-start", "pre-migration", "pre-restore")
        or not isinstance(manifest.created_at, str)
        or not isinstance(manifest.app_version, str)
        or (manifest.source_revision is not None and not isinstance(manifest.source_revision, str))
        or (manifest.target_revision is not None and not isinstance(manifest.target_revision, str))
        or not isinstance(manifest.files, dict)
        or manifest.recovery_file != "database.sqlite3"
        or manifest.recovery_file not in manifest.files
        or not set(manifest.files).issubset(allowed)
    ):
        raise DatabaseStartupError("The backup manifest names an unsupported recovery file.", code="backup_invalid")
    for name, expected in manifest.files.items():
        candidate = backup_dir / name
        if (
            not isinstance(expected, str)
            or re.fullmatch(r"[a-f0-9]{64}", expected) is None
            or candidate.is_symlink()
            or not candidate.is_file()
            or _sha256(candidate) != expected
        ):
            raise DatabaseStartupError(f"Backup checksum validation failed for {name}.", code="backup_invalid")
    return manifest


_COMPONENTS = ("", "-wal", "-shm", "-journal")


def _raw_components(source: Path) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for suffix in _COMPONENTS:
        component = Path(f"{source}{suffix}")
        if component.is_symlink() or (component.exists() and not component.is_file()):
            raise DatabaseStartupError("An unsafe database component prevents recovery.", code="backup_failed")
        if component.is_file():
            hashes[f"source{suffix or '.sqlite3'}"] = _sha256(component)
    return hashes


def _preserve_raw_database(settings: Settings, source: Path) -> Path | None:
    """Capture all source components before opening SQLite; caller holds the app lock."""
    hashes = _raw_components(source)
    if not hashes:
        return None
    if "source.sqlite3" not in hashes:
        raise DatabaseStartupError("Database components exist without the main file.", code="backup_failed")
    parent = settings.data_dir / "backups" / "raw-pre-restore"
    parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if parent.resolve() != parent or parent.stat().st_mode & 0o077:
        raise DatabaseStartupError("Raw recovery storage is not a private canonical directory.", code="backup_failed")
    _sync_directory(parent.parent)
    final = parent / _backup_name()
    staging = Path(tempfile.mkdtemp(prefix=".raw-", dir=parent))
    try:
        for suffix in _COMPONENTS:
            name = f"source{suffix or '.sqlite3'}"
            if name not in hashes:
                continue
            saved = staging / name
            with Path(f"{source}{suffix}").open("rb") as original, saved.open("xb") as copy:
                shutil.copyfileobj(original, copy)
                copy.flush()
                os.fsync(copy.fileno())
            saved.chmod(0o600)
            if _sha256(saved) != hashes[name]:
                raise DatabaseStartupError("Raw database preservation could not be verified.", code="backup_failed")
        if _raw_components(source) != hashes:
            raise DatabaseStartupError("Database components changed during preservation.", code="backup_failed")
        manifest = staging / "manifest.json"
        manifest.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "kind": "raw-pre-restore",
                    "recoverable": False,
                    "created_at": datetime.now(UTC).isoformat(),
                    "files": hashes,
                },
                indent=2,
                sort_keys=True,
            ),
            encoding="utf-8",
        )
        manifest.chmod(0o600)
        _sync_file(manifest)
        _sync_directory(staging)
        staging.rename(final)
        _sync_directory(parent)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return final


def _pending_restore_path(settings: Settings) -> Path:
    return database_path(settings).parent / ".pending-database-restore"


def database_restore_pending(settings: Settings) -> bool:
    pending = _pending_restore_path(settings)
    return pending.exists() or pending.is_symlink()


def recover_pending_database_restore(settings: Settings) -> bool:
    """Finish a verified, already-approved offline restore before SQLite is opened.

    The immutable staged replacement remains available until old sidecars are
    durably removed and replacement is durable; interrupted work can be resumed.
    """
    pending = _pending_restore_path(settings)
    if pending.is_symlink():
        raise DatabaseStartupError("Unsafe pending database recovery path.", code="restore_pending_invalid")
    if not pending.exists():
        return False
    destination = database_path(settings)
    try:
        marker, replacement = pending / "intent.json", pending / "replacement.sqlite3"
        if not pending.is_dir() or marker.is_symlink() or replacement.is_symlink():
            raise ValueError("aliased recovery state")
        intent = json.loads(marker.read_text(encoding="utf-8"))
        checksum = intent.get("sha256")
        if (
            intent.get("schema_version") != 1
            or not isinstance(checksum, str)
            or re.fullmatch(r"[a-f0-9]{64}", checksum) is None
            or _sha256(replacement) != checksum
        ):
            raise ValueError("invalid staged replacement")
        raw_ref = intent.get("raw_snapshot")
        if raw_ref is not None:
            if not isinstance(raw_ref, str):
                raise ValueError("invalid raw snapshot path")
            parts = Path(raw_ref).parts
            if len(parts) != 3 or parts[0] != "backups" or parts[1] not in {"raw-pre-restore", "damaged-pre-restore"}:
                raise ValueError("invalid raw snapshot scope")
            raw = settings.data_dir / raw_ref
            if raw.resolve() != raw or not raw.is_dir():
                raise ValueError("missing raw snapshot")
            raw_file = raw / "manifest.json"
            if raw_file.is_symlink() or _sha256(raw_file) != intent.get("raw_manifest_sha256"):
                raise ValueError("raw snapshot manifest changed")
            raw_manifest = json.loads(raw_file.read_text(encoding="utf-8"))
            files = raw_manifest.get("files")
            allowed = {f"source{suffix or '.sqlite3'}" for suffix in _COMPONENTS}
            if not isinstance(files, dict) or "source.sqlite3" not in files or not set(files).issubset(allowed):
                raise ValueError("invalid raw snapshot manifest")
            for name, expected in files.items():
                item = raw / name
                if item.is_symlink() or _sha256(item) != expected:
                    raise ValueError("raw snapshot byte mismatch")
        # Check a separate file; never open the immutable recovery copy with
        # SQLite's potentially mutating journal recovery before activation.
        with tempfile.TemporaryDirectory(prefix=".activate-", dir=destination.parent) as folder:
            activation = Path(folder) / "database.sqlite3"
            shutil.copyfile(replacement, activation)
            activation.chmod(0o600)
            verify_database_integrity(activation)
            if _sha256(activation) != checksum:
                raise ValueError("recovery copy changed during integrity check")
            _sync_file(activation)
            # The old generation was durably preserved before publishing intent.
            # Remove old sidecars first. On interruption, the persistent marker
            # forces completion before any new SQLite connection can happen.
            for suffix in _COMPONENTS[1:]:
                Path(f"{destination}{suffix}").unlink(missing_ok=True)
            _sync_directory(destination.parent)
            activation.replace(destination)
            _sync_directory(destination.parent)
        # Retire the marker atomically BEFORE deleting its replacement.
        retired = pending.with_name(f".completed-restore-{_backup_name()}")
        pending.rename(retired)
        _sync_directory(pending.parent)
        shutil.rmtree(retired, ignore_errors=True)
    except (OSError, ValueError, AttributeError, sqlite3.DatabaseError) as error:
        raise DatabaseStartupError(
            "Pending database restore could not be completed; retry recovery after checking storage.",
            code="restore_pending_invalid",
            backup_path=pending,
        ) from error
    return True


def restore_database_backup(settings: Settings, backup_dir: Path) -> Path:
    """Validate replacement and preserve original bytes before any destructive step."""
    destination = database_path(settings)
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if database_restore_pending(settings):
        raise DatabaseStartupError("Retry startup to complete the previously approved database restore.", code="restore_pending")
    manifest = read_backup_manifest(backup_dir)
    source = backup_dir / manifest.recovery_file
    pending = _pending_restore_path(settings)
    with tempfile.TemporaryDirectory(prefix=".restore-", dir=destination.parent) as folder:
        stage = Path(folder) / "intent"
        stage.mkdir(mode=0o700)
        replacement = stage / "replacement.sqlite3"
        shutil.copyfile(source, replacement)
        replacement.chmod(0o600)
        if _sha256(replacement) != manifest.files[manifest.recovery_file]:
            raise DatabaseStartupError("The staged recovery copy changed.", code="backup_invalid")
        verify_database_integrity(replacement)
        actual_revision = current_revision(replacement)
        supported = {revision.revision for revision in ScriptDirectory.from_config(build_alembic_config(settings)).walk_revisions()}
        if actual_revision != manifest.source_revision or (actual_revision is not None and actual_revision not in supported):
            raise DatabaseStartupError("The backup database revision does not match its manifest or is unsupported.", code="backup_invalid")
        if _sha256(replacement) != manifest.files[manifest.recovery_file]:
            raise DatabaseStartupError("The verified recovery copy changed.", code="backup_invalid")
        raw = _preserve_raw_database(settings, destination)
        safety_backup: Path | None = raw
        raw_evidence = raw
        if raw is not None:
            working = Path(folder) / "prior.sqlite3"
            raw_manifest = json.loads((raw / "manifest.json").read_text(encoding="utf-8"))
            for suffix in _COMPONENTS:
                component = raw / f"source{suffix or '.sqlite3'}"
                if component.is_file():
                    shutil.copyfile(component, Path(f"{working}{suffix}"))
            try:
                verify_database_integrity(working)
                previous_revision = current_revision(working)
            except DatabaseStartupError as error:
                if error.code not in {"database_corrupt", "database_unreadable"}:
                    raise
                damaged_parent = settings.data_dir / "backups" / "damaged-pre-restore"
                damaged_parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                if damaged_parent.resolve() != damaged_parent or damaged_parent.stat().st_mode & 0o077:
                    raise DatabaseStartupError("Damaged recovery storage is not private.", code="backup_failed") from error
                _sync_directory(damaged_parent.parent)
                damaged = damaged_parent / raw.name
                raw.rename(damaged)
                _sync_directory(damaged_parent)
                _sync_directory(raw.parent)
                safety_backup = damaged
                raw_evidence = damaged
            else:
                safety_backup = (
                    create_database_backup(
                        settings,
                        "pre-restore",
                        source_revision=previous_revision,
                        target_revision=manifest.source_revision,
                        source_override=working,
                    )
                    or raw
                )
            if _raw_components(destination) != raw_manifest["files"]:
                raise DatabaseStartupError("Database changed before restore commit.", code="backup_failed")
        marker = stage / "intent.json"
        marker.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "sha256": _sha256(replacement),
                    "raw_snapshot": raw_evidence.relative_to(settings.data_dir).as_posix() if raw_evidence else None,
                    "raw_manifest_sha256": _sha256(raw_evidence / "manifest.json") if raw_evidence else None,
                }
            ),
            encoding="utf-8",
        )
        marker.chmod(0o600)
        _sync_file(replacement)
        _sync_file(marker)
        _sync_directory(stage)
        stage.rename(pending)
        _sync_directory(destination.parent)
    recover_pending_database_restore(settings)
    return safety_backup or backup_dir


def prepare_database(settings: Settings, status_callback: DatabaseStatusCallback | None = None) -> DatabasePreparation:
    path = database_path(settings)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    recover_pending_database_restore(settings)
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
