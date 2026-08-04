"""Pytest fixtures: isolated temp data dir + SQLite DB per test, mock provider.

Every process-wide singleton the app installs must be torn down between tests.
A watcher or serial thread that outlives its test writes into the *next* test's
database, which previously produced a green suite that was silently corrupt.
"""

from __future__ import annotations

import os
import tempfile
import threading
from collections.abc import Iterator
from typing import Any

import pytest

# Configure environment BEFORE app modules read settings.
_tmp = tempfile.mkdtemp(prefix="lkg-test-")
os.environ["LKG_DATA_DIR"] = _tmp
os.environ["LKG_SEED_DEMO_PROJECT"] = "false"
os.environ["LKG_ENABLE_FAKE_SERIAL"] = "true"
os.environ["LKG_AI_PROVIDER"] = "mock"


def reset_process_singletons() -> None:
    """Shut down and discard every process-wide manager, then the DB engine.

    Order matters: watchers and serial sessions must stop *before* the engine is
    disposed, otherwise a background thread can write through a dead engine.
    """
    from app.services.firmware.watcher import reset_watch_manager_for_tests
    from app.services.serial import manager as serial_manager

    reset_watch_manager_for_tests()
    serial_manager.reset_manager_for_tests()

    from app.db import session as db_session

    db_session.reset_engine_for_tests()


def live_watchdog_threads() -> list[threading.Thread]:
    """Live watchdog observer/emitter threads, identified by module origin."""
    return [thread for thread in threading.enumerate() if (type(thread).__module__ or "").startswith("watchdog.") and thread.is_alive()]


@pytest.fixture(autouse=True)
def _no_leaked_watcher_threads() -> Iterator[None]:
    """Fail any test that leaves a watchdog thread running (spec Stage 1.3)."""
    yield
    reset_process_singletons()
    leaked = [thread.name for thread in live_watchdog_threads()]
    assert not leaked, f"watchdog threads outlived the test: {leaked}"


@pytest.fixture()
def client(tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    monkeypatch.setenv("LKG_DATA_DIR", str(tmp_path))
    from app.core import config

    config.get_settings.cache_clear()
    settings = config.get_settings()
    assert settings.launch_token is not None
    reset_process_singletons()

    from fastapi.testclient import TestClient

    from app.main import create_app

    app = create_app()
    with TestClient(app, headers={"Authorization": f"Bearer {settings.launch_token.get_secret_value()}"}) as test_client:
        yield test_client
    reset_process_singletons()
    config.get_settings.cache_clear()


@pytest.fixture()
def project(client: Any) -> Any:
    boards = client.get("/api/v1/boards").json()
    esp32s3 = next(b for b in boards if b["key"] == "esp32-s3")
    response = client.post(
        "/api/v1/projects",
        json={"name": "Test Rig", "board_profile_id": esp32s3["id"], "power_source": "USB", "baud_rate": 115200},
    )
    assert response.status_code == 201, response.text
    return response.json()
