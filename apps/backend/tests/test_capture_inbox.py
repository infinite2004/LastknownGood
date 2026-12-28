from __future__ import annotations

import asyncio
import hashlib
import io
import json
import sqlite3
from pathlib import Path

import pytest
from PIL import Image

from app.core.config import Settings, get_settings
from app.core.paths import ensure_data_dirs
from app.db.migrations import prepare_database
from app.db.models.entities import CaptureItem
from app.db.session import configure_engine, get_session_factory
from app.services.capture_inbox import CaptureWatcher, read_completed_transfer
from app.services.full_recovery import export_full_data, import_full_data


def photo(color="red", orientation=1, private="synthetic private metadata", size=(100, 60)):
    image = Image.new("RGB", size, color)
    exif = Image.Exif()
    exif[274] = orientation
    exif[270] = private
    output = io.BytesIO()
    image.save(output, format="JPEG", exif=exif)
    return output.getvalue()


def enable(client):
    response = client.put("/api/v1/capture-inbox/settings", json={"enabled": True, "watch_path": None})
    assert response.status_code == 200, response.text


def upload(client, content=None, name="glasses.jpg"):
    return client.post("/api/v1/capture-inbox/items", files={"file": (name, content if content is not None else photo(), "image/jpeg")})


def test_disabled_until_opt_in_and_uses_actual_decoding(client):
    assert upload(client).status_code == 409
    enable(client)
    assert upload(client, b"This is not an image", "claimed.jpg").status_code == 422
    assert upload(client, b"\x89PNG\r\n\x1a\n" + b"truncated", "claimed.jpg").status_code == 422
    assert client.get("/api/v1/capture-inbox/items").json() == []
    assert not list((get_settings().data_dir / "capture-inbox").glob("*.uploading"))


def test_capture_rejects_tiff_even_if_filename_claims_jpeg(client):
    enable(client)
    content = io.BytesIO()
    Image.new("RGB", (32, 32), "blue").save(content, format="TIFF")
    assert upload(client, content.getvalue(), "claimed.jpg").status_code == 422
    assert client.get("/api/v1/capture-inbox/items").json() == []


def test_metadata_orientation_checksums_and_duplicates(client):
    enable(client)
    original = photo(orientation=6)
    response = upload(client, original)
    assert response.status_code == 201, response.text
    item = response.json()
    assert (item["width"], item["height"]) == (60, 100)
    assert item["source_sha256"] == hashlib.sha256(original).hexdigest()
    data = client.get(f"/api/v1/capture-inbox/items/{item['id']}/content").content
    assert hashlib.sha256(data).hexdigest() == item["normalized_sha256"]
    with Image.open(io.BytesIO(data)) as image:
        assert len(image.getexif()) == 0
        assert "xmp" not in image.info and "icc_profile" not in image.info
    assert upload(client, original).json()["id"] == item["id"]
    assert upload(client, photo(orientation=6, private="different transfer metadata")).json()["id"] == item["id"]
    assert len(client.get("/api/v1/capture-inbox/items").json()) == 1


def test_pixel_byte_and_retention_bounds_have_retryable_failures(client):
    enable(client)
    settings = get_settings()
    settings.capture_max_pixels = 10000
    assert upload(client, photo(size=(200, 100))).status_code == 413
    settings.capture_max_pixels = 20000000
    settings.capture_max_items = 1
    first = upload(client).json()
    assert upload(client, photo(color="blue")).status_code == 409
    assert client.delete(f"/api/v1/capture-inbox/items/{first['id']}").status_code == 204
    assert upload(client, photo(color="blue")).status_code == 201
    settings.max_evidence_bytes = 1024
    assert upload(client, b"x" * 2048).status_code == 413


def test_explicit_associations_revision_invalidation_and_no_cloud(client, project):
    enable(client)
    pid = project["id"]
    symptom = client.post(f"/api/v1/projects/{pid}/observations", json={"type": "symptom", "content": "Mismatch"}).json()
    diagnosis = client.post(f"/api/v1/projects/{pid}/diagnoses", json={}).json()
    eid = diagnosis["proposed_experiment_id"]
    before = client.get(f"/api/v1/projects/{pid}").json()["revision"]
    item = upload(client).json()
    evidence = client.post(
        f"/api/v1/capture-inbox/items/{item['id']}/attach", json={"project_id": pid, "observation_id": symptom["id"], "experiment_id": eid}
    )
    assert evidence.status_code == 200, evidence.text
    assert evidence.json()["include_in_ai_context"] is False
    assert evidence.json()["source"] == "capture_import"
    assert evidence.json()["extraction_metadata"]["capture_origin_claim"] == "manual_import"
    assert evidence.json()["extraction_metadata"]["capture_origin_authenticated"] is False
    assert client.get(f"/api/v1/projects/{pid}").json()["revision"] == before + 1
    assert client.get(f"/api/v1/experiments/{eid}").json()["status"] == "cancelled"
    assert client.delete(f"/api/v1/capture-inbox/items/{item['id']}").status_code == 204
    assert client.get(f"/api/v1/evidence/{evidence.json()['id']}/content").status_code == 200
    assert any(row["event_type"] == "capture_attached" for row in client.get(f"/api/v1/projects/{pid}/timeline").json())


def test_cross_project_symptom_or_experiment_cannot_be_associated(client, project):
    enable(client)
    other = client.post("/api/v1/projects", json={"name": "Other", "baud_rate": 115200}).json()["id"]
    symptom = client.post(f"/api/v1/projects/{other}/observations", json={"type": "symptom", "content": "Other symptom"}).json()
    eid = client.post(f"/api/v1/projects/{other}/diagnoses", json={}).json()["proposed_experiment_id"]
    item = upload(client).json()
    for field, value in [("observation_id", symptom["id"]), ("experiment_id", eid)]:
        response = client.post(f"/api/v1/capture-inbox/items/{item['id']}/attach", json={"project_id": project["id"], field: value})
        assert response.status_code == 422
    assert client.get(f"/api/v1/projects/{project['id']}/evidence").json() == []


def test_corrupt_staging_is_detected_and_user_can_reimport(client):
    enable(client)
    item = upload(client).json()
    root = get_settings().data_dir
    staged = next((root / "capture-inbox").glob("*.jpg"))
    staged.write_bytes(b"changed")
    assert client.get(f"/api/v1/capture-inbox/items/{item['id']}/content").status_code == 422
    assert upload(client).status_code == 409
    assert client.delete(f"/api/v1/capture-inbox/items/{item['id']}").status_code == 204
    assert upload(client).status_code == 201


def test_inbox_participates_in_full_export_import(client, tmp_path):
    enable(client)
    item = upload(client).json()
    settings = get_settings()
    exported = export_full_data(settings)
    assert any(row["relative_path"].startswith("capture-inbox/") for row in exported["manifest"]["files"])
    target = Settings(data_dir=tmp_path / "restored", seed_demo_project=False)
    ensure_data_dirs(target)
    prepare_database(target)
    assert import_full_data(target, Path(exported["archive"]))["status"] == "imported"
    with sqlite3.connect(target.data_dir / "database/last-known-good.db") as db:
        raw, checksum = db.execute("SELECT file_path, normalized_sha256 FROM capture_items WHERE id=?", (item["id"],)).fetchone()
    assert Path(raw).is_relative_to(target.data_dir)
    assert hashlib.sha256(Path(raw).read_bytes()).hexdigest() == checksum


def test_watcher_requires_stability_and_rejects_links(tmp_path):
    folder = tmp_path / "transfer"
    folder.mkdir()
    path = folder / "photo.jpg"
    path.write_bytes(photo())
    settings = Settings(data_dir=tmp_path / "data", capture_watch_path=str(folder), capture_inbox_enabled=True)
    watcher = CaptureWatcher()
    assert watcher.ready_files(settings, 0) == []
    assert watcher.ready_files(settings, 1) == []
    path.write_bytes(photo(color="blue"))
    assert watcher.ready_files(settings, 2) == []
    assert watcher.ready_files(settings, 4.1) == [path]
    assert watcher.ready_files(settings, 5) == []
    link = folder / "alias.jpg"
    link.symlink_to(path)
    assert link not in watcher.ready_files(settings, 10)
    with pytest.raises(OSError):
        read_completed_transfer(link, 100000)
    assert read_completed_transfer(path, 100000) == path.read_bytes()


@pytest.fixture()
def watcher_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("LKG_DATA_DIR", str(tmp_path / "data"))
    get_settings.cache_clear()
    settings = get_settings()
    ensure_data_dirs(settings)
    prepare_database(settings)
    configure_engine(settings)
    from app.services import capture_inbox

    watcher = capture_inbox.watcher
    with watcher.guard:
        watcher.seen.clear()
        watcher.attempted.clear()
        watcher.failures.clear()
        watcher.path = None
        watcher.error = None
    try:
        yield settings, watcher
    finally:
        with watcher.guard:
            watcher.seen.clear()
            watcher.attempted.clear()
            watcher.failures.clear()
            watcher.path = None
            watcher.error = None
        get_settings.cache_clear()


def test_watcher_isolates_corrupt_file_and_retries_without_duplicates(watcher_environment, tmp_path):
    settings, watcher = watcher_environment
    folder = (tmp_path / "transfer").resolve()
    folder.mkdir()
    corrupt = folder / "01-corrupt.jpg"
    good = folder / "02-good.jpg"
    corrupt.write_bytes(b"not a complete JPEG")
    good.write_bytes(photo())
    settings.capture_inbox_enabled = True
    settings.capture_watch_path = str(folder)

    asyncio.run(watcher.scan_once(0))
    asyncio.run(watcher.scan_once(2.1))
    with get_session_factory()() as db:
        rows = db.query(CaptureItem).order_by(CaptureItem.id).all()
        assert [(row.title, row.source) for row in rows] == [("02-good.jpg", "watched_folder")]
    assert watcher.error is not None
    assert "01-corrupt.jpg" in watcher.error
    assert "could not be safely decoded" in watcher.error
    assert len(watcher.error) <= 300

    asyncio.run(watcher.scan_once(3.0))
    with get_session_factory()() as db:
        assert db.query(CaptureItem).count() == 1
    assert watcher.error is not None and "01-corrupt.jpg" in watcher.error

    from app.api.routes.capture import retry_watcher

    retry_watcher()
    assert watcher.error is None
    asyncio.run(watcher.scan_once(4.0))
    with get_session_factory()() as db:
        assert db.query(CaptureItem).count() == 1
    assert watcher.error is not None and "01-corrupt.jpg" in watcher.error

    corrupt.write_bytes(photo(color="blue"))
    asyncio.run(watcher.scan_once(5.0))
    assert watcher.error is not None and "01-corrupt.jpg" in watcher.error
    asyncio.run(watcher.scan_once(7.1))
    with get_session_factory()() as db:
        rows = db.query(CaptureItem).order_by(CaptureItem.id).all()
        assert {row.title for row in rows} == {"01-corrupt.jpg", "02-good.jpg"}
    assert watcher.error is None


@pytest.mark.parametrize("change", ["disabled", "moved"])
def test_watcher_does_not_import_queued_old_folder_after_settings_change(watcher_environment, tmp_path, monkeypatch, change):
    settings, watcher = watcher_environment
    old = (tmp_path / f"old-{change}").resolve()
    new = (tmp_path / f"new-{change}").resolve()
    old.mkdir()
    new.mkdir()
    (old / "01-first.jpg").write_bytes(photo())
    (old / "02-second.jpg").write_bytes(photo(color="blue"))
    settings.capture_inbox_enabled = True
    settings.capture_watch_path = str(old)
    from app.services import capture_inbox

    original_ingest = capture_inbox.ingest_photo

    async def ingest_then_change(db, file, *, source="wearable_import"):
        item = await original_ingest(db, file, source=source)
        if change == "disabled":
            settings.capture_inbox_enabled = False
        else:
            settings.capture_watch_path = str(new)
        return item

    monkeypatch.setattr(capture_inbox, "ingest_photo", ingest_then_change)
    asyncio.run(watcher.scan_once(0))
    asyncio.run(watcher.scan_once(2.1))
    with get_session_factory()() as db:
        rows = db.query(CaptureItem).order_by(CaptureItem.id).all()
        assert [row.title for row in rows] == ["01-first.jpg"]
    assert watcher.error is None


def test_feature_preferences_survive_mode_updates(client):
    enable(client)
    client.put("/api/v1/settings/ai/mode", json={"mode": "offline_demo"})
    preferences = json.loads((get_settings().data_dir / "settings/preferences.json").read_text())
    assert preferences["capture_inbox_enabled"] is True


def test_live_folder_watcher_imports_only_completed_opted_in_files(client, tmp_path_factory):
    import time

    folder = tmp_path_factory.mktemp("dedicated-transfer").resolve()
    response = client.put("/api/v1/capture-inbox/settings", json={"enabled": True, "watch_path": str(folder)})
    assert response.status_code == 200, response.text
    (folder / "glasses.jpg").write_bytes(photo())
    deadline = time.monotonic() + 7
    rows = []
    while time.monotonic() < deadline:
        rows = client.get("/api/v1/capture-inbox/items").json()
        if rows:
            break
        time.sleep(0.1)
    assert len(rows) == 1 and rows[0]["source"] == "watched_folder"
    assert rows[0]["project_id"] is None and rows[0]["evidence_id"] is None
    assert client.put("/api/v1/capture-inbox/settings", json={"enabled": False, "watch_path": None}).status_code == 200
