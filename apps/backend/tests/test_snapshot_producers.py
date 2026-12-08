"""Exercise real producer routes against full export using disposable app data."""

from __future__ import annotations

import io
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from PIL import Image

from app.core.config import get_settings
from app.services.full_recovery import verify_export


@pytest.mark.parametrize("producer", ["evidence", "capture", "checkpoint", "fake_serial"])
def test_export_with_actual_producer(client, project, producer):
    pid = project["id"]
    if producer == "checkpoint":
        client.patch(f"/api/v1/projects/{pid}", json={"status": "working"})
    if producer == "capture":
        client.put("/api/v1/capture-inbox/settings", json={"enabled": True, "watch_path": None})
    start = threading.Barrier(2)

    def write():
        start.wait(timeout=5)
        if producer == "evidence":
            return client.post(
                f"/api/v1/projects/{pid}/evidence",
                data={"type": "notes", "title": "Concurrent note"},
                files={"file": ("record.txt", b"Synthetic concurrent artifact", "text/plain")},
            )
        if producer == "capture":
            payload = io.BytesIO()
            Image.new("RGB", (80, 60), "blue").save(payload, format="JPEG")
            return client.post("/api/v1/capture-inbox/items", files={"file": ("photo.jpg", payload.getvalue(), "image/jpeg")})
        if producer == "checkpoint":
            return client.post(f"/api/v1/projects/{pid}/checkpoints", json={"name": "Concurrent checkpoint"})
        return client.post(f"/api/v1/projects/{pid}/serial/connect", json={"port": "FAKE-ESP32", "baud_rate": 115200})

    def export():
        start.wait(timeout=5)
        return client.post("/api/v1/data-exports", json={})

    with ThreadPoolExecutor(max_workers=2) as pool:
        writer = pool.submit(write)
        backup = pool.submit(export)
        response = writer.result(timeout=20)
        result = backup.result(timeout=20)
    assert response.status_code in (200, 201), response.text
    assert result.status_code == 201, result.text
    if producer == "fake_serial":
        # Also snapshot while ordinary fake acquisition is active.
        result = client.post("/api/v1/data-exports", json={})
        assert result.status_code == 201, result.text
        assert client.post(f"/api/v1/projects/{pid}/serial/disconnect").status_code == 204
    path = get_settings().data_dir / "exports" / result.json()["filename"]
    assert Path(path).is_file()
    assert verify_export(path)["database_revision"] == "0008"
