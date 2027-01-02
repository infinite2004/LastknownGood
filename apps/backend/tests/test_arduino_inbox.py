"""Local Arduino handoff tests, using no real user data or hardware."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any


def _stage(root: Path, sketch: Path, **overrides: Any) -> Path:
    record = {
        "format": "lkg-arduino-diagnostic-v1",
        "origin": "arduino-ide-extension",
        "captured_at": datetime.now(UTC).isoformat(),
        "sketch_path": str(sketch),
        "board_fqbn": "arduino:avr:uno",
        "selected_port": None,
        "output": "fork/exec avr-g++: bad CPU type in executable",
        "error_class": "host_architecture",
        "scope": "Operator-reviewed copied output; not an attested latest Verify, upload or hardware test.",
    }
    record.update(overrides)
    payload = json.dumps(record).encode()
    folder = root / "arduino-inbox"
    folder.mkdir(mode=0o700, exist_ok=True)
    target = folder / (hashlib.sha256(str(sketch).encode()).hexdigest() + "-" + hashlib.sha256(payload).hexdigest() + ".json")
    target.write_bytes(payload)
    target.chmod(0o600)
    return target


def _link(client: Any, project: Any, path: Path) -> str:
    path.mkdir(exist_ok=True)
    assert client.patch(f"/api/v1/projects/{project['id']}", json={"firmware_path": str(path)}).status_code == 200
    return f"/api/v1/projects/{project['id']}/arduino-inbox/import-latest"


def test_exact_project_import_and_duplicate(client: Any, project: Any, tmp_path: Path) -> None:
    sketch = tmp_path / "Foo"
    endpoint = _link(client, project, sketch)
    _stage(tmp_path, tmp_path / "Other")
    assert client.post(endpoint).status_code == 404
    _stage(tmp_path, sketch)
    first = client.post(endpoint)
    assert first.status_code == 200, first.text
    evidence = first.json()
    assert evidence["project_id"] == project["id"]
    assert evidence["include_in_ai_context"] is False
    assert evidence["type"] == "error_message"
    assert "bad CPU type" in evidence["extracted_text"]
    assert client.post(endpoint).json()["id"] == evidence["id"]
    assert len(client.get(f"/api/v1/projects/{project['id']}/evidence").json()) == 1
    assert client.delete(f"/api/v1/evidence/{evidence['id']}").status_code == 204
    assert client.post(endpoint).status_code == 409


def test_ambiguous_project_and_corrupt_receipt_refused(client: Any, project: Any, tmp_path: Path) -> None:
    sketch = tmp_path / "Foo"
    endpoint = _link(client, project, sketch)
    target = _stage(tmp_path, sketch)
    target.write_bytes(b"tampered")
    assert client.post(endpoint).status_code == 409
    target.unlink()
    _stage(tmp_path, sketch)
    other = client.post("/api/v1/projects", json={"name": "Other", "firmware_path": str(sketch)})
    assert other.status_code == 201
    assert client.post(endpoint).status_code == 409


def test_symlink_never_read(client: Any, project: Any, tmp_path: Path) -> None:
    sketch = tmp_path / "Foo"
    endpoint = _link(client, project, sketch)
    target = _stage(tmp_path, sketch)
    actual = target.with_suffix(".private")
    target.rename(actual)
    target.symlink_to(actual)
    assert client.post(endpoint).status_code == 409


def test_inconsistent_classifier_rejected(client: Any, project: Any, tmp_path: Path) -> None:
    sketch = tmp_path / "Foo"
    endpoint = _link(client, project, sketch)
    _stage(tmp_path, sketch, error_class="port_transport")
    assert client.post(endpoint).status_code == 409


def test_history_lists_metadata_only_and_imports_exact_selection(client: Any, project: Any, tmp_path: Path) -> None:
    sketch = tmp_path / "Foo"
    endpoint = _link(client, project, sketch).removesuffix("/import-latest")
    assert client.get(endpoint).json() == []
    old = _stage(tmp_path, sketch, captured_at=(datetime.now(UTC) - timedelta(minutes=2)).isoformat())
    old_digest = old.stem.rsplit("-", 1)[1]
    newer = _stage(tmp_path, sketch, output="fatal error: Wire.h: No such file or directory", error_class="source_or_library")
    new_digest = newer.stem.rsplit("-", 1)[1]
    other = _stage(tmp_path, tmp_path / "Other")
    other_digest = other.stem.rsplit("-", 1)[1]
    records = client.get(endpoint).json()
    assert [item["digest"] for item in records] == [new_digest, old_digest]
    assert all(item["status"] == "pending" and "output" not in item and "sketch_path" not in item for item in records)
    assert client.post(f"{endpoint}/{other_digest}/import").status_code == 404
    assert client.post(f"{endpoint}/not-a-digest/import").status_code == 422
    selected = client.post(f"{endpoint}/{old_digest}/import")
    assert selected.status_code == 200, selected.text
    evidence = selected.json()
    assert evidence["checksum"] == old_digest and not evidence["include_in_ai_context"]
    assert client.post(f"{endpoint}/{old_digest}/import").json()["id"] == evidence["id"]
    rows = client.get(endpoint).json()
    assert [item["status"] for item in rows] == ["pending", "attached"]
    assert rows[1]["evidence_id"] == evidence["id"]
    assert client.delete(f"/api/v1/evidence/{evidence['id']}").status_code == 204
    assert client.get(endpoint).json()[1]["status"] == "removed"
    assert client.post(f"{endpoint}/{old_digest}/import").status_code == 409
    assert client.post(f"{endpoint}/{new_digest}/import").json()["checksum"] == new_digest


def test_selected_inbox_does_not_follow_tampered_receipt_or_relinked_project(client: Any, project: Any, tmp_path: Path) -> None:
    sketch = tmp_path / "Foo"
    endpoint = _link(client, project, sketch).removesuffix("/import-latest")
    receipt = _stage(tmp_path, sketch)
    digest = client.get(endpoint).json()[0]["digest"]
    receipt.write_bytes(b"tampered")
    assert client.post(f"{endpoint}/{digest}/import").status_code == 409
    receipt.unlink()
    _stage(tmp_path, sketch)
    assert client.get(endpoint).status_code == 200
    _link(client, project, tmp_path / "Bar")
    assert client.get(endpoint).json() == []
    assert client.post(f"{endpoint}/{digest}/import").status_code == 404


def test_archive_preserves_exact_attached_evidence_and_frees_inbox_slot(client: Any, project: Any, tmp_path: Path) -> None:
    sketch = tmp_path / "Foo"
    base = _link(client, project, sketch).removesuffix("/import-latest")
    target = _stage(tmp_path, sketch)
    digest = client.get(base).json()[0]["digest"]
    endpoint = f"{base}/{digest}/archive"
    assert client.post(endpoint).status_code == 409
    assert target.exists()
    attached = client.post(f"{base}/{digest}/import").json()
    payload = target.read_bytes()
    assert client.post(endpoint).status_code == 204
    assert not target.exists()
    assert client.get(base).json() == []
    copies = list((tmp_path / "arduino-inbox-archive").glob("*.json"))
    assert len(copies) == 1 and copies[0].read_bytes() == payload
    assert client.get(f"/api/v1/evidence/{attached['id']}/content").content == payload
    assert client.post(f"{base}/{digest}/import").status_code == 404
    assert len(client.get(f"/api/v1/projects/{project['id']}/evidence").json()) == 1


def test_archive_refuses_damaged_attached_copy_and_symlink_destination(client: Any, project: Any, tmp_path: Path) -> None:
    sketch = tmp_path / "Foo"
    base = _link(client, project, sketch).removesuffix("/import-latest")
    target = _stage(tmp_path, sketch)
    digest = client.get(base).json()[0]["digest"]
    attached = client.post(f"{base}/{digest}/import").json()
    artifact = Path(attached["file_path"])
    original = artifact.read_bytes()
    artifact.write_bytes(b"tampered")
    assert client.post(f"{base}/{digest}/archive").status_code == 409
    assert target.exists()
    artifact.write_bytes(original)
    archive = tmp_path / "arduino-inbox-archive"
    archive.symlink_to(tmp_path / "other")
    assert client.post(f"{base}/{digest}/archive").status_code == 409
    assert target.exists()
    archive.unlink()
    assert client.post(f"{base}/{digest}/archive").status_code == 204


def test_archive_limit_keeps_pending_copy(client: Any, project: Any, tmp_path: Path) -> None:
    sketch = tmp_path / "Foo"
    base = _link(client, project, sketch).removesuffix("/import-latest")
    target = _stage(tmp_path, sketch)
    digest = client.get(base).json()[0]["digest"]
    assert client.post(f"{base}/{digest}/import").status_code == 200
    archive = tmp_path / "arduino-inbox-archive"
    archive.mkdir(mode=0o700)
    for index in range(256):
        (archive / str(index)).touch()
    assert client.post(f"{base}/{digest}/archive").status_code == 409
    assert target.exists()
