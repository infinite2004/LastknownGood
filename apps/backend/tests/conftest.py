"""Pytest fixtures: isolated temp data dir + SQLite DB per test, mock provider."""
from __future__ import annotations

import os
import tempfile

import pytest

# Configure environment BEFORE app modules read settings.
_tmp = tempfile.mkdtemp(prefix="lkg-test-")
os.environ["LKG_DATA_DIR"] = _tmp
os.environ["LKG_SEED_DEMO_PROJECT"] = "false"
os.environ["LKG_ENABLE_FAKE_SERIAL"] = "true"
os.environ["LKG_AI_PROVIDER"] = "mock"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("LKG_DATA_DIR", str(tmp_path))
    from app.core import config
    config.get_settings.cache_clear()
    from app.db import session as db_session
    db_session.reset_engine_for_tests()
    from app.services.serial import manager as serial_manager
    serial_manager.reset_manager_for_tests()

    from fastapi.testclient import TestClient
    from app.core.paths import ensure_data_dirs
    from app.db.session import get_session_factory, init_db
    from app.main import create_app
    from app.services.seed import seed_board_profiles

    ensure_data_dirs()
    init_db()
    with get_session_factory()() as db:
        seed_board_profiles(db)
        db.commit()

    app = create_app()
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def project(client):
    boards = client.get("/api/v1/boards").json()
    esp32s3 = next(b for b in boards if b["key"] == "esp32-s3")
    response = client.post("/api/v1/projects", json={"name": "Test Rig", "board_profile_id": esp32s3["id"], "power_source": "USB", "baud_rate": 115200})
    assert response.status_code == 201, response.text
    return response.json()
