"""Checkpoints (gating, immutability, comparison) and report export."""

import json
import zipfile
from pathlib import Path


def _make_working(client, pid):
    response = client.patch(f"/api/v1/projects/{pid}", json={"status": "working"})
    assert response.status_code == 200, response.text


def test_checkpoint_requires_working_status(client, project):
    response = client.post(f"/api/v1/projects/{project['id']}/checkpoints", json={"name": "cp"})
    assert response.status_code == 409


def test_checkpoint_capture_and_comparison(client, project, tmp_path):
    pid = project["id"]
    firmware = tmp_path / "fw"
    firmware.mkdir()
    (firmware / "main.ino").write_text("#define EPD_BUSY 25\n")
    client.patch(f"/api/v1/projects/{pid}", json={"firmware_path": str(firmware)})
    client.post(f"/api/v1/projects/{pid}/pins", json={"signal_name": "BUSY", "board_pin": "25"})
    _make_working(client, pid)
    first = client.post(f"/api/v1/projects/{pid}/checkpoints", json={"name": "known good v1"})
    assert first.status_code == 201, first.text
    cp1 = first.json()
    assert cp1["immutable"] and cp1["firmware_hash"]
    assert cp1["verification_status"] == "passed"
    assert cp1["manifest"]["manifest_version"] == 1
    assert cp1["manifest"]["completeness"] == "complete"
    assert cp1["manifest"]["firmware_files"][0]["relative_path"] == "firmware/main.ino"
    archive_response = client.get(f"/api/v1/checkpoints/{cp1['id']}/download")
    assert archive_response.status_code == 200
    archive_path = tmp_path / "downloaded.zip"
    archive_path.write_bytes(archive_response.content)
    with zipfile.ZipFile(archive_path) as archive:
        embedded = json.loads(archive.read("manifest.json"))
        assert embedded["archive_sha256"] == cp1["manifest"]["archive_sha256"]
    assert cp1["snapshot"]["pins"][0]["board_pin"] == "25"

    destination = tmp_path / "restored"
    restore = client.post(f"/api/v1/checkpoints/{cp1['id']}/restore-dry-run", json={"destination": str(destination)})
    assert restore.status_code == 200, restore.text
    assert restore.json()["verification"] == "passed"
    assert (destination / "main.ino").read_text() == "#define EPD_BUSY 25\n"
    (destination / "do-not-overwrite.txt").write_text("mine")
    refused = client.post(f"/api/v1/checkpoints/{cp1['id']}/restore-dry-run", json={"destination": str(destination)})
    assert refused.status_code == 409
    assert (destination / "do-not-overwrite.txt").read_text() == "mine"

    # Change one pin and the firmware, save another checkpoint, then compare.
    pins = client.get(f"/api/v1/projects/{pid}/pins").json()
    client.patch(f"/api/v1/pins/{pins[0]['id']}", json={"board_pin": "26"})
    (firmware / "main.ino").write_text("#define EPD_BUSY 26\n")
    _make_working(client, pid)
    cp2 = client.post(f"/api/v1/projects/{pid}/checkpoints", json={"name": "known good v2"}).json()

    diff = client.post("/api/v1/checkpoints/compare", json={"left_checkpoint_id": cp1["id"], "right_checkpoint_id": cp2["id"]}).json()
    assert not diff["differences"]["identical"]
    assert diff["differences"]["pins"]["changed"][0]["changes"]["board_pin"] == {"from": "25", "to": "26"}
    assert diff["differences"]["firmware"]["changed"] == ["main.ino"]


def test_report_export_markdown_and_json(client, project):
    pid = project["id"]
    client.post(f"/api/v1/projects/{pid}/observations", json={"type": "symptom", "content": "It broke."})
    reports = client.post(f"/api/v1/projects/{pid}/reports", json={"format": "both"}).json()
    assert {r["format"] for r in reports} == {"markdown", "json"}
    for report in reports:
        assert Path(report["file_path"]).exists()
        download = client.get(f"/api/v1/reports/{report['id']}/download")
        assert download.status_code == 200
    markdown = next(r for r in reports if r["format"] == "markdown")
    text = Path(markdown["file_path"]).read_text()
    assert "## Restoration Instructions" in text and "It broke." in text
