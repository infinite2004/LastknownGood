"""Fail-closed native-test isolation, before any migration or filesystem write."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from app.core.config import Settings


def validate_native_test(settings: Settings) -> None:
    if not settings.native_test_mode:
        return
    raw = Path(os.environ.get("LKG_DATA_DIR", str(settings.data_dir)))
    root = settings.data_dir
    temporary = Path(tempfile.gettempdir()).resolve()
    default = (Path.home() / "Library/Application Support/LastKnownGood").resolve()
    if (
        not raw.is_absolute()
        or raw != raw.resolve()
        or raw != root
        or not root.is_relative_to(temporary)
        or root in (temporary, default)
        or default.is_relative_to(root)
        or root.is_relative_to(default)
        or not root.is_dir()
    ):
        raise RuntimeError("Native testing requires a new canonical disposable directory, never real application data.")
    marker = root / ".native-test-owner"
    if marker.is_symlink() or not marker.is_file() or marker.stat().st_uid != os.getuid() or root.stat().st_uid != os.getuid():
        raise RuntimeError("The disposable native-test owner marker is missing or unsafe.")
    if root.stat().st_mode & 0o077 or marker.stat().st_mode & 0o077:
        raise RuntimeError("Native test directory and owner marker must be private.")
    expected = f"sqlite:///{root / 'database/last-known-good.db'}"
    if settings.resolved_database_url != expected or settings.ai_provider != "mock" or settings.seed_demo_project:
        raise RuntimeError("Native testing requires the isolated database, mock provider and no demo seeding.")
