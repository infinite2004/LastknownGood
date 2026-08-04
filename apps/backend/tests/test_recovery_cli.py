"""Offline recovery actions exposed to the packaged startup window."""

from __future__ import annotations

import json
import sqlite3
import zipfile
from pathlib import Path

import pytest

from app.core.config import Settings
from app.core.paths import ensure_data_dirs
from app.db.migrations import create_database_backup, database_path, prepare_database
from app.recovery_cli import RecoveryActionError, export_existing_data, restore_latest, safe_reset


def _settings(root: Path) -> Settings:
    return Settings(data_dir=root, seed_demo_project=False)


def test_recovery_export_contains_manifest_and_existing_files(tmp_path: Path) -> None:
    settings = _settings(tmp_path / "data")
    ensure_data_dirs(settings)
    prepare_database(settings)
    evidence = settings.data_dir / "projects" / "7" / "evidence" / "note.txt"
    evidence.parent.mkdir(parents=True)
    evidence.write_text("local recovery evidence", encoding="utf-8")

    result = export_existing_data(settings)
    archive_path = Path(result["archive"])

    assert archive_path.is_file()
    with zipfile.ZipFile(archive_path) as archive:
        manifest = json.loads(archive.read("manifest.json"))
        assert "projects/7/evidence/note.txt" in manifest["files"]
        assert archive.read("data/projects/7/evidence/note.txt") == b"local recovery evidence"


def test_restore_latest_uses_verified_backup(tmp_path: Path) -> None:
    settings = _settings(tmp_path / "data")
    ensure_data_dirs(settings)
    prepared = prepare_database(settings)
    path = database_path(settings)
    with sqlite3.connect(path) as connection:
        connection.execute(
            "INSERT INTO board_profiles (key, name, default_baud_rate, supported) VALUES ('restore-ui', 'Restore UI', 115200, 1)"
        )
    backup = create_database_backup(
        settings,
        "app-start",
        source_revision=prepared.current_revision,
        target_revision=prepared.target_revision,
    )
    assert backup is not None
    with sqlite3.connect(path) as connection:
        connection.execute("DELETE FROM board_profiles WHERE key='restore-ui'")

    result = restore_latest(settings)

    assert result["restored_from"] == str(backup)
    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM board_profiles WHERE key='restore-ui'").fetchone()[0] == 1


def test_safe_reset_requires_confirmation_and_preserves_previous_data(tmp_path: Path) -> None:
    settings = _settings(tmp_path / "data")
    ensure_data_dirs(settings)
    marker = settings.data_dir / "projects" / "important.txt"
    marker.write_text("preserve me", encoding="utf-8")

    with pytest.raises(RecoveryActionError, match="RESET"):
        safe_reset(settings, "reset")
    result = safe_reset(settings, "RESET")

    previous = Path(result["previous_data"])
    assert (previous / "projects" / "important.txt").read_text(encoding="utf-8") == "preserve me"
    assert settings.data_dir.is_dir()
    assert not marker.exists()
