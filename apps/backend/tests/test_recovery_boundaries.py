"""Archive ambiguity and crash-interrupted activation must fail safely."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from app.core.archive_safety import safe_zip_members
from app.core.config import Settings
from app.services.full_recovery import recover_pending_import


@pytest.mark.parametrize("names", [["A", "a"], ["file", "file/child"], ["../bad"], ["firmware\\bad"], ["/absolute"]])
def test_ambiguous_archive_rejected(tmp_path: Path, names: list[str]) -> None:
    path = tmp_path / "malicious.zip"
    with zipfile.ZipFile(path, "w") as archive:
        for name in names:
            archive.writestr(name, "x")
    with zipfile.ZipFile(path) as archive, pytest.raises(ValueError):
        safe_zip_members(archive, max_bytes=1024)


def test_decompression_budget_rejected(tmp_path: Path) -> None:
    path = tmp_path / "large.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("large", "x" * 100)
    with zipfile.ZipFile(path) as archive, pytest.raises(ValueError):
        safe_zip_members(archive, max_bytes=10)


def test_pending_activation_rolls_back_and_is_repeatable(tmp_path: Path) -> None:
    root = tmp_path / "data"
    (root / "settings").mkdir(parents=True)
    (root / "database").mkdir()
    current = root / "database" / "last-known-good.db"
    current.write_bytes(b"incomplete-new-generation")
    stage = tmp_path / "data-import-test"
    backup = stage / "rollback" / "database" / "last-known-good.db"
    backup.parent.mkdir(parents=True)
    backup.write_bytes(b"original-generation")
    journal = {
        "version": 1,
        "stage": str(stage),
        "phase": "activating",
        "targets": [{"relative": "database/last-known-good.db", "existed": True, "started": True}],
    }
    (root / "settings" / "import-journal.json").write_text(json.dumps(journal))
    settings = Settings(data_dir=root)
    assert recover_pending_import(settings)
    assert current.read_bytes() == b"original-generation"
    assert not recover_pending_import(settings)
    assert not stage.exists()


def test_committed_activation_retains_new_generation(tmp_path: Path) -> None:
    root = tmp_path / "data"
    (root / "settings").mkdir(parents=True)
    (root / "projects").mkdir()
    (root / "projects" / "new.txt").write_text("new")
    stage = tmp_path / "data-import-test"
    stage.mkdir()
    journal = {"version": 1, "stage": str(stage), "phase": "committed", "targets": []}
    (root / "settings" / "import-journal.json").write_text(json.dumps(journal))
    assert recover_pending_import(Settings(data_dir=root))
    assert (root / "projects" / "new.txt").read_text() == "new"


def test_restore_preview_does_not_create_destination(client, project, tmp_path):
    firmware = tmp_path / "firmware"
    firmware.mkdir()
    (firmware / "main.ino").write_text("void setup() {}")
    pid = project["id"]
    client.patch(f"/api/v1/projects/{pid}", json={"firmware_path": str(firmware)})
    assert client.patch(f"/api/v1/projects/{pid}", json={"status": "working"}).status_code == 200
    checkpoint = client.post(f"/api/v1/projects/{pid}/checkpoints", json={"name": "Working"})
    assert checkpoint.status_code == 201, checkpoint.text
    destination = tmp_path / "preview-only"
    response = client.post(f"/api/v1/checkpoints/{checkpoint.json()['id']}/restore-preview", json={"destination": str(destination)})
    assert response.status_code == 200, response.text
    assert response.json()["writes_performed"] is False
    assert response.json()["physical_functionality"] == "not_verified"
    assert not destination.exists()


def test_empty_application_export_import(tmp_path: Path) -> None:
    from app.core.paths import ensure_data_dirs
    from app.db.migrations import prepare_database
    from app.services.full_recovery import export_full_data, import_full_data

    source = Settings(data_dir=tmp_path / "source", seed_demo_project=False)
    target = Settings(data_dir=tmp_path / "target", seed_demo_project=False)
    for settings in (source, target):
        ensure_data_dirs(settings)
        prepare_database(settings)
    archive = Path(export_full_data(source)["archive"])
    assert import_full_data(target, archive)["status"] == "imported"
    assert (target.data_dir / "projects").is_dir()
