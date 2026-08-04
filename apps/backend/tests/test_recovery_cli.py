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
from app.services.full_recovery import FullRecoveryError, export_full_data, import_full_data, verify_export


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
        manifest = json.loads(archive.read("LastKnownGood-export/manifest.json"))
        assert any(item["relative_path"] == "projects/7/evidence/note.txt" for item in manifest["files"])
        assert archive.read("LastKnownGood-export/projects/7/evidence/note.txt") == b"local recovery evidence"
        assert "API keys" in manifest["excluded"]


def test_full_export_import_round_trip_and_corruption_rejection(tmp_path: Path) -> None:
    settings = _settings(tmp_path / "data")
    ensure_data_dirs(settings)
    prepare_database(settings)
    database = database_path(settings)
    with sqlite3.connect(database) as connection:
        connection.execute("INSERT INTO board_profiles (key, name, default_baud_rate, supported) VALUES ('exported', 'Exported', 9600, 1)")
    artifact = settings.data_dir / "projects" / "9" / "evidence" / "proof.txt"
    artifact.parent.mkdir(parents=True)
    artifact.write_text("original", encoding="utf-8")
    preferences = settings.data_dir / "settings" / "preferences.json"
    preferences.write_text('{"diagnosis_mode":"offline_demo"}', encoding="utf-8")

    exported = export_full_data(settings)
    archive = Path(exported["archive"])
    assert verify_export(archive)["database_revision"] is not None
    target = _settings(tmp_path / "clean-data")
    ensure_data_dirs(target)
    prepare_database(target)
    imported = import_full_data(target, archive)
    assert imported["restart_required"] is True
    assert Path(imported["safety_backup"]).is_file()
    restored_artifact = target.data_dir / "projects" / "9" / "evidence" / "proof.txt"
    assert restored_artifact.read_text(encoding="utf-8") == "original"
    with sqlite3.connect(database_path(target)) as connection:
        assert connection.execute("SELECT COUNT(*) FROM board_profiles WHERE key='exported'").fetchone()[0] == 1

    corrupt = tmp_path / "corrupt.zip"
    with zipfile.ZipFile(archive, "r") as source, zipfile.ZipFile(corrupt, "w") as output:
        for member in source.infolist():
            contents = source.read(member)
            if member.filename == "LastKnownGood-export/database/last-known-good.db":
                contents = b"corrupt"
            output.writestr(member, contents)
    with pytest.raises(FullRecoveryError, match="checksum"):
        verify_export(corrupt)


def test_full_export_rejects_path_traversal(tmp_path: Path) -> None:
    malicious = tmp_path / "malicious.zip"
    with zipfile.ZipFile(malicious, "w") as archive:
        archive.writestr("LastKnownGood-export/../../escape", b"bad")
        archive.writestr("LastKnownGood-export/manifest.json", '{"export_format_version":1,"files":[]}')
    with pytest.raises(FullRecoveryError, match="Unsafe"):
        verify_export(malicious)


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
