"""Application data directory layout (spec section 8)."""
from __future__ import annotations

from pathlib import Path

from app.core.config import get_settings


def ensure_data_dirs() -> Path:
    root = get_settings().data_dir
    for sub in ("database", "projects", "logs", "settings"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    return root


def project_dir(project_id: int, *subdirs: str) -> Path:
    path = get_settings().data_dir / "projects" / str(project_id)
    for sub in ("evidence", "serial", "checkpoints", "exports"):
        (path / sub).mkdir(parents=True, exist_ok=True)
    return path.joinpath(*subdirs) if subdirs else path
