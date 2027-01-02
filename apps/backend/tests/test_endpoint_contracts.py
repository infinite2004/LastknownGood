from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from app.core.config import Settings, get_settings
from app.core.paths import ensure_data_dirs
from app.db.migrations import database_path, prepare_database
from app.db.models.entities import Job
from app.db.session import get_session_factory
from app.services.jobs import JobManager, JobQueueError


def test_openapi_describes_actual_private_auth_and_legacy_route(client):
    schema = client.get("/openapi.json").json()
    assert schema["security"] == [{"LaunchBearer": []}]
    assert schema["paths"]["/api/v1/health"]["get"]["security"] == []
    assert schema["paths"]["/api/v1/checkpoints/{checkpoint_id}/restore-dry-run"]["post"]["deprecated"]
    assert client.get("/openapi.json", headers={"Authorization": ""}).status_code == 401
    assert client.put("/api/v1/settings/ai/key", json={"provider": "openai", "api_key": "x" * 4097}).status_code == 422


def test_legacy_capture_migration_never_authenticates_claim(tmp_path):
    settings = Settings(data_dir=tmp_path, seed_demo_project=False)
    ensure_data_dirs(settings)
    prepare_database(settings)
    with closing(sqlite3.connect(database_path(settings))) as db, db:
        db.execute("DROP TABLE diagnosis_request_receipts")
        db.execute("ALTER TABLE evidence DROP COLUMN deleted_at")
        db.execute("ALTER TABLE reports DROP COLUMN checksum")
        db.execute("ALTER TABLE capture_items DROP COLUMN provenance")
        db.execute("UPDATE alembic_version SET version_num='0007'")
        db.execute(
            "INSERT INTO capture_items(source_sha256,normalized_sha256,file_path,title,source,status,"
            "width,height,size_bytes,created_at) VALUES "
            "(?,?,?,'legacy','wearable_import','review',1,1,1,CURRENT_TIMESTAMP)",
            ("a" * 64, "b" * 64, str(tmp_path / "legacy.jpg")),
        )
    prepare_database(settings)
    with closing(sqlite3.connect(database_path(settings))) as db, db:
        assert db.execute("SELECT provenance FROM capture_items").fetchone()[0] == "claimed_wearable"
        assert db.execute("SELECT version_num FROM alembic_version").fetchone()[0] == "0010"


@pytest.mark.asyncio
async def test_interrupted_cloud_job_requires_new_approval(client, project):
    factory = get_session_factory()
    with factory() as db:
        job = Job(
            kind="diagnosis",
            project_id=project["id"],
            status="running",
            payload_json=json.dumps({"approved_for_cloud": True}),
            attempts=1,
            max_attempts=3,
            progress=20,
            cancel_requested=False,
        )
        db.add(job)
        db.commit()
        jid = job.id
    manager = JobManager(factory, get_settings())
    await manager.start()
    try:
        with factory() as db:
            job = db.get(Job, jid)
            assert job.status == "failed" and job.error_code == "fresh_cloud_approval_required"
    finally:
        await manager.shutdown()


def test_cloud_retry_is_rejected_but_explicit_offline_fallback_is_sanitized(client, project):
    factory = get_session_factory()
    settings = get_settings()
    with factory() as db:
        job = Job(
            kind="diagnosis",
            project_id=project["id"],
            status="failed",
            payload_json=json.dumps({"approved_for_cloud": True, "preview_digest": "a" * 64}),
            attempts=1,
            max_attempts=3,
            progress=0,
            cancel_requested=False,
        )
        db.add(job)
        db.commit()
        manager = JobManager(factory, settings)
        settings.ai_provider = "openai"
        with pytest.raises(JobQueueError, match="approval"):
            manager.retry(db, job)
        settings.ai_provider = "mock"
        manager.retry(db, job)
        assert json.loads(job.payload_json)["approved_for_cloud"] is False


def test_generated_inventory_covers_schema_and_native_commands(client):
    root = Path(__file__).resolve().parents[3]
    inventory = json.loads((root / "docs/api-endpoint-inventory.json").read_text())
    actual = {(method.upper(), path) for path, methods in client.get("/openapi.json").json()["paths"].items() for method in methods}
    documented = {(item["method"], item["path"]) for item in inventory["operations"]}
    assert actual <= documented
    assert ("WS", "/api/v1/ws/projects/{project_id}/serial") in documented
    native = {item["command"]: item for item in inventory["native_commands"]}
    assert set(native) == {
        "local_benchmark_readback",
        "set_bench_overlay",
        "quit_application",
        "retry_backend",
        "open_logs",
        "open_data_folder",
        "select_directory",
        "select_data_import",
        "run_recovery_action",
    }
    readback = native["local_benchmark_readback"]
    assert "not HTTP or wearable API" in readback["boundary"]
    assert "No network, recording, file or hardware access" in readback["effects"]
    assert set(readback["frontend_callers"]) == {
        "apps/desktop/src/components/LocalReadback.tsx",
        "apps/desktop/src/components/__tests__/LocalReadback.test.tsx",
    }
