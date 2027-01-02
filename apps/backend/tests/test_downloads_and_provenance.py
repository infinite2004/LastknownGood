from __future__ import annotations

import hashlib
import io

import pytest
from PIL import Image

from app.core.config import get_settings
from app.core.errors import ApplicationError
from app.services.downloads import prepare_download


def photo():
    output = io.BytesIO()
    Image.new("RGB", (80, 60), "blue").save(output, format="JPEG")
    return output.getvalue()


@pytest.mark.parametrize(
    "source,expected",
    [
        ("manual", "manual_import"),
        ("wearable_import", "claimed_wearable"),
        ("phone_transfer", "phone_transfer"),
        ("desktop_camera", "desktop_camera"),
    ],
)
def test_capture_source_is_a_claim_never_authenticated(client, project, source, expected):
    client.put("/api/v1/capture-inbox/settings", json={"enabled": True})
    response = client.post("/api/v1/capture-inbox/items", data={"source": source}, files={"file": ("photo.jpg", photo(), "image/jpeg")})
    assert response.status_code == 201, response.text
    assert response.json()["provenance"] == expected
    item = response.json()
    evidence = client.post(f"/api/v1/capture-inbox/items/{item['id']}/attach", json={"project_id": project["id"]})
    assert evidence.status_code == 200, evidence.text
    data = evidence.json()
    assert data["source"] == "capture_import"
    assert data["extraction_metadata"]["capture_origin_claim"] == expected
    assert data["extraction_metadata"]["capture_origin_authenticated"] is False
    assert data["extraction_metadata"]["capture_source_sha256"] == item["source_sha256"]
    assert data["extraction_metadata"]["capture_normalized_sha256"] == item["normalized_sha256"]
    assert not data["include_in_ai_context"]
    pid = project["id"]
    client.post(f"/api/v1/projects/{pid}/observations", json={"type": "symptom", "content": "Synthetic test"})
    assert client.patch(f"/api/v1/evidence/{data['id']}", json={"include_in_ai_context": True}).status_code == 200
    review = client.post(f"/api/v1/projects/{pid}/diagnosis-context-preview", json={})
    assert review.status_code == 200, review.text
    summary = next(row for row in review.json()["context"]["evidence_summary"] if row["id"] == data["id"])
    assert summary["capture_origin_claim"] == expected
    assert summary["capture_origin_authenticated"] is False
    assert "capture_source_sha256" not in summary

    forged = client.post(
        "/api/v1/capture-inbox/items", data={"source": "authenticated_wearable"}, files={"file": ("photo.jpg", photo(), "image/jpeg")}
    )
    assert forged.status_code == 422


def test_removed_evidence_keeps_tombstone_and_rejects_content(client, project):
    pid = project["id"]
    created = client.post(
        f"/api/v1/projects/{pid}/evidence",
        data={"type": "notes", "title": "Historical fact"},
        files={"file": ("note.txt", b"fixture", "text/plain")},
    ).json()
    assert client.delete(f"/api/v1/evidence/{created['id']}").status_code == 204
    tombstone = client.get(f"/api/v1/evidence/{created['id']}").json()
    assert tombstone["deleted_at"] and tombstone["checksum"] == created["checksum"] and tombstone["title"] == created["title"]
    assert client.get(f"/api/v1/evidence/{created['id']}/content").status_code == 410
    assert client.get(f"/api/v1/projects/{pid}/evidence").json() == []


@pytest.mark.asyncio
async def test_prepared_download_survives_retention_and_closes_copy(tmp_path):
    path = tmp_path / "artifact.txt"
    path.write_bytes(b"retained bytes")
    response = prepare_download(path, tmp_path, checksum=hashlib.sha256(path.read_bytes()).hexdigest())
    path.unlink()
    body = b"".join([chunk async for chunk in response.body_iterator])
    assert body == b"retained bytes"
    assert response.headers["x-lkg-integrity"] == "checksum-verified"


@pytest.mark.parametrize("failure", ["checksum", "symlink", "parent_symlink", "outside", "missing", "corrupt_zip", "oversize"])
def test_download_safety(tmp_path, failure):
    root = tmp_path / "private"
    root.mkdir()
    source = root / "file"
    source.write_bytes(b"fixture")
    kwargs = {}
    if failure == "checksum":
        kwargs["checksum"] = "0" * 64
    if failure == "symlink":
        link = root / "link"
        link.symlink_to(source)
        source = link
    if failure == "parent_symlink":
        folder = root / "folder"
        folder.mkdir()
        (folder / "file").write_bytes(b"fixture")
        link = root / "alias"
        link.symlink_to(folder, target_is_directory=True)
        source = link / "file"
    if failure == "outside":
        source = tmp_path / "outside"
        source.write_bytes(b"private")
    if failure == "missing":
        source.unlink()
    if failure == "corrupt_zip":
        kwargs["archive"] = True
    if failure == "oversize":
        kwargs["max_bytes"] = 1
    with pytest.raises(ApplicationError):
        prepare_download(source, root, **kwargs)


def test_download_endpoint_rejects_modified_evidence(client, project):
    from pathlib import Path

    item = client.post(
        f"/api/v1/projects/{project['id']}/evidence",
        data={"type": "notes", "title": "record"},
        files={"file": ("file.txt", b"original", "text/plain")},
    ).json()
    path = Path(item["file_path"])
    assert path.is_relative_to(get_settings().data_dir)
    path.write_bytes(b"changed")
    assert client.get(f"/api/v1/evidence/{item['id']}/content").status_code == 409


def test_duplicate_import_never_upgrades_origin_claim(client):
    client.put("/api/v1/capture-inbox/settings", json={"enabled": True})
    first = client.post(
        "/api/v1/capture-inbox/items", data={"source": "manual"}, files={"file": ("first.jpg", photo(), "image/jpeg")}
    ).json()
    second = client.post(
        "/api/v1/capture-inbox/items", data={"source": "claimed_wearable"}, files={"file": ("again.jpg", photo(), "image/jpeg")}
    ).json()
    assert second["id"] == first["id"] and second["provenance"] == "manual_import"


@pytest.mark.asyncio
async def test_interrupted_download_closes_private_copy(tmp_path, monkeypatch):
    import tempfile

    from starlette.requests import ClientDisconnect

    original = tempfile.SpooledTemporaryFile
    opened = []

    def tracked(*args, **kwargs):
        spool = original(*args, **kwargs)
        opened.append(spool)
        return spool

    monkeypatch.setattr(tempfile, "SpooledTemporaryFile", tracked)
    path = tmp_path / "data.bin"
    path.write_bytes(b"x" * 100000)
    response = prepare_download(path, tmp_path)

    async def send(message):
        if message["type"] == "http.response.body":
            raise OSError("Synthetic client disconnect")

    async def receive():
        return {"type": "http.disconnect"}

    with pytest.raises(ClientDisconnect):
        await response({"type": "http", "method": "GET", "asgi": {"spec_version": "2.4"}}, receive, send)
    assert opened[0].closed
