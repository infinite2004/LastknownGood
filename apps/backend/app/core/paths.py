"""Application data directory layout and permissions."""

from __future__ import annotations

from pathlib import Path

from app.core.config import Settings, get_settings

_PRIVATE_DIRECTORY_MODE = 0o700
_DATA_SUBDIRECTORIES = (
    "database",
    "projects",
    "logs",
    "settings",
    "backups",
    "backups/app-start",
    "backups/pre-migration",
    "backups/pre-restore",
    "backups/pre-import",
    "exports",
)


def _ensure_private_directory(path: Path) -> None:
    path.mkdir(mode=_PRIVATE_DIRECTORY_MODE, parents=True, exist_ok=True)
    path.chmod(_PRIVATE_DIRECTORY_MODE)


def ensure_data_dirs(settings: Settings | None = None) -> Path:
    root = (settings or get_settings()).data_dir
    _ensure_private_directory(root)
    for sub in _DATA_SUBDIRECTORIES:
        _ensure_private_directory(root / sub)
    return root


def project_dir(project_id: int, *subdirs: str) -> Path:
    path = get_settings().data_dir / "projects" / str(project_id)
    _ensure_private_directory(path)
    for sub in ("evidence", "serial", "checkpoints", "exports"):
        _ensure_private_directory(path / sub)
    return path.joinpath(*subdirs) if subdirs else path
