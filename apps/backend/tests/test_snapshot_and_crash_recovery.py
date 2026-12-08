from __future__ import annotations

import json
import sqlite3
import threading
import zipfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core.artifacts import artifact_barrier
from app.core.config import Settings
from app.core.paths import ensure_data_dirs
from app.db.migrations import database_path, prepare_database
from app.services import full_recovery as recovery


class PowerLoss(BaseException):
    pass


def dataset(root: Path, value: str) -> Settings:
    settings = Settings(data_dir=root, seed_demo_project=False)
    ensure_data_dirs(settings)
    prepare_database(settings)
    proof = root / "projects/1/evidence/proof.txt"
    proof.parent.mkdir(parents=True)
    proof.write_text(value)
    (root / "settings/preferences.json").write_text(json.dumps({"fixture": value}))
    with closing(sqlite3.connect(database_path(settings))) as db:
        db.execute(
            "INSERT INTO projects (id,name,description,status,workflow_state,revision,created_at,updated_at) "
            "VALUES (1,'Fixture',?,'setup','project_ready',1,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)",
            (value,),
        )
        db.execute(
            "INSERT INTO evidence (project_id,type,title,file_path,source,include_in_ai_context,extraction_status,created_at) "
            "VALUES (1,'notes','Proof',?,'user',0,'metadata_only',CURRENT_TIMESTAMP)",
            (str(proof),),
        )
        db.commit()
    return settings


def value(settings):
    with closing(sqlite3.connect(database_path(settings))) as db:
        return db.execute("SELECT description FROM projects WHERE id=1").fetchone()[0]


def package_value(path):
    with zipfile.ZipFile(path) as archive:
        return archive.read(f"{recovery.EXPORT_ROOT}/projects/1/evidence/proof.txt").decode()


ACTIVATION_POINTS = ["staging_created", "staging_verified", "activation_intent", "activation_verified", "committed"] + [
    f"{phase}:{index}" for phase in ("target_intent", "old_moved", "new_active") for index in range(4)
]


@pytest.mark.parametrize("point", ACTIVATION_POINTS)
def test_power_loss_at_every_activation_transition_recovers(tmp_path, monkeypatch, point):
    source = dataset(tmp_path / "source", "new")
    target = dataset(tmp_path / "target", "old")
    archive = Path(recovery.export_full_data(source)["archive"])

    def crash(label):
        if label == point:
            raise PowerLoss(label)

    monkeypatch.setattr(recovery, "_journal_checkpoint", crash)
    with pytest.raises(PowerLoss):
        recovery.import_full_data(target, archive)
    monkeypatch.setattr(recovery, "_journal_checkpoint", lambda _: None)
    recovery.recover_pending_import(target)
    expected = "new" if point == "committed" else "old"
    assert value(target) == expected
    assert (target.data_dir / "projects/1/evidence/proof.txt").read_text() == expected
    assert json.loads((target.data_dir / "settings/preferences.json").read_text())["fixture"] == expected
    assert recovery.recover_pending_import(target) is False


ROLLBACK_POINTS = ["rollback_intent"] + [
    f"{phase}:{index}" for phase in ("rollback_copy", "rollback_displaced", "rollback_published", "rollback_recorded") for index in range(4)
]


@pytest.mark.parametrize("point", ROLLBACK_POINTS)
def test_power_loss_during_rollback_is_repeatable(tmp_path, monkeypatch, point):
    source = dataset(tmp_path / "source", "new")
    target = dataset(tmp_path / "target", "old")
    archive = Path(recovery.export_full_data(source)["archive"])

    def activate_crash(label):
        if label == "activation_verified":
            raise PowerLoss(label)

    monkeypatch.setattr(recovery, "_journal_checkpoint", activate_crash)
    with pytest.raises(PowerLoss):
        recovery.import_full_data(target, archive)

    def rollback_crash(label):
        if label == point:
            raise PowerLoss(label)

    monkeypatch.setattr(recovery, "_journal_checkpoint", rollback_crash)
    with pytest.raises(PowerLoss):
        recovery.recover_pending_import(target)
    monkeypatch.setattr(recovery, "_journal_checkpoint", lambda _: None)
    assert recovery.recover_pending_import(target)
    assert value(target) == "old"
    assert (target.data_dir / "projects/1/evidence/proof.txt").read_text() == "old"


def test_export_waits_for_writer_database_and_artifact_generation(tmp_path):
    settings = dataset(tmp_path / "data", "old")
    started, release = threading.Event(), threading.Event()

    def write():
        with artifact_barrier(settings.data_dir).writer(), closing(sqlite3.connect(database_path(settings))) as db:
            db.execute("UPDATE projects SET description='new' WHERE id=1")
            started.set()
            assert release.wait(5)
            (settings.data_dir / "projects/1/evidence/proof.txt").write_text("new")
            db.commit()

    with ThreadPoolExecutor(max_workers=2) as pool:
        writer = pool.submit(write)
        assert started.wait(5)
        exported = pool.submit(recovery.export_full_data, settings)
        assert not exported.done()
        release.set()
        writer.result(timeout=5)
        result = exported.result(timeout=5)
    assert package_value(result["archive"]) == "new"


def test_orm_writers_wait_for_snapshot_staging(tmp_path, monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.db.models.entities import Project

    settings = dataset(tmp_path / "data", "old")
    factory = sessionmaker(bind=create_engine(settings.resolved_database_url), info={"lkg_data_root": str(settings.data_dir)})
    copied, release = threading.Event(), threading.Event()
    original = recovery._copy_artifact

    def pause(source, target):
        copied.set()
        assert release.wait(5)
        return original(source, target)

    monkeypatch.setattr(recovery, "_copy_artifact", pause)

    def write():
        with factory() as db:
            project = db.get(Project, 1)
            project.description = "new"
            (settings.data_dir / "projects/1/evidence/proof.txt").write_text("new")
            db.commit()

    with ThreadPoolExecutor(max_workers=2) as pool:
        export = pool.submit(recovery.export_full_data, settings)
        assert copied.wait(5)
        writer = pool.submit(write)
        assert not writer.done()
        release.set()
        result = export.result(timeout=5)
        writer.result(timeout=5)
    assert package_value(result["archive"]) == "old"
    assert value(settings) == "new"


@pytest.mark.parametrize("failure", [PermissionError("denied"), OSError(28, "disk full")])
def test_interrupted_export_never_publishes_and_can_retry(tmp_path, monkeypatch, failure):
    settings = dataset(tmp_path / "data", "old")
    original = recovery._copy_artifact

    def broken(*_):
        raise failure

    monkeypatch.setattr(recovery, "_copy_artifact", broken)
    with pytest.raises(recovery.FullRecoveryError):
        recovery.export_full_data(settings)
    assert list((settings.data_dir / "exports").glob("*.zip")) == []
    assert value(settings) == "old"
    monkeypatch.setattr(recovery, "_copy_artifact", original)
    assert package_value(recovery.export_full_data(settings)["archive"]) == "old"


def test_missing_artifact_and_low_space_fail_without_activation(tmp_path, monkeypatch):
    source = dataset(tmp_path / "source", "new")
    target = dataset(tmp_path / "target", "old")
    archive = Path(recovery.export_full_data(source)["archive"])
    (source.data_dir / "projects/1/evidence/proof.txt").unlink()
    with pytest.raises(recovery.FullRecoveryError):
        recovery.export_full_data(source)
    monkeypatch.setattr(recovery.shutil, "disk_usage", lambda _: SimpleNamespace(free=0))
    with pytest.raises(recovery.FullRecoveryError):
        recovery.import_full_data(target, archive)
    assert value(target) == "old"


def test_activation_and_failed_rollback_retain_recoverable_generations(tmp_path, monkeypatch):
    source = dataset(tmp_path / "source", "new")
    target = dataset(tmp_path / "target", "old")
    archive = Path(recovery.export_full_data(source)["archive"])
    original_copy = recovery.shutil.copy2

    def fail_activation(label):
        if label == "new_active:1":
            raise OSError("activation interrupted")

    def fail_rollback(source, destination, *args, **kwargs):
        if "/rollback/" in str(source):
            raise PermissionError("rollback copy denied")
        return original_copy(source, destination, *args, **kwargs)

    monkeypatch.setattr(recovery, "_journal_checkpoint", fail_activation)
    monkeypatch.setattr(recovery.shutil, "copy2", fail_rollback)
    with pytest.raises(PermissionError):
        recovery.import_full_data(target, archive)
    journal_path = target.data_dir / "settings/import-journal.json"
    assert journal_path.exists()
    stage = Path(json.loads(journal_path.read_text())["stage"])
    assert (stage / "rollback/database/last-known-good.db").exists()
    monkeypatch.setattr(recovery, "_journal_checkpoint", lambda _: None)
    monkeypatch.setattr(recovery.shutil, "copy2", original_copy)
    assert recovery.recover_pending_import(target)
    assert value(target) == "old"


def test_legacy_action_migration_preserves_history_and_upgrades_import_in_staging(tmp_path):
    from app.db.migrations import current_revision

    source = dataset(tmp_path / "legacy", "legacy-data")
    with closing(sqlite3.connect(database_path(source))) as db:
        db.execute(
            "INSERT INTO experiments (project_id,title,instructions_json,allowed_changes_json,"
            "risk_level,requires_confirmation,expected_outcomes_json,status,created_at) "
            "VALUES (1,'Legacy proposal','[\"free text\"]','[\"wire\"]','low',0,'[]','proposed',CURRENT_TIMESTAMP)"
        )
        db.execute(
            "INSERT INTO experiments (project_id,title,instructions_json,allowed_changes_json,"
            "risk_level,requires_confirmation,expected_outcomes_json,status,created_at) "
            "VALUES (1,'Historical result','[]','[]','low',0,'[]','completed',CURRENT_TIMESTAMP)"
        )
        db.execute("UPDATE projects SET workflow_state='test_proposed'")
        db.execute("ALTER TABLE experiments DROP COLUMN action_json")
        db.execute("DROP TABLE capture_items")
        db.execute("UPDATE alembic_version SET version_num='0005'")
        db.commit()
    legacy_archive = Path(recovery.export_full_data(source)["archive"])
    prepare_database(source)
    assert current_revision(database_path(source)) == "0008"
    with closing(sqlite3.connect(database_path(source))) as db:
        statuses = dict(db.execute("SELECT title,status FROM experiments"))
    assert statuses == {"Legacy proposal": "cancelled", "Historical result": "completed"}
    target = dataset(tmp_path / "target", "old")
    result = recovery.import_full_data(target, legacy_archive)
    assert result["database_revision"] == "0008"
    assert value(target) == "legacy-data"
    assert current_revision(database_path(target)) == "0008"
