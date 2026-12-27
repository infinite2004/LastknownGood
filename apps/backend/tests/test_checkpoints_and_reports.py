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


def test_compare_rejects_other_project_and_same_checkpoint(client, project):
    first = project["id"]
    second = client.post("/api/v1/projects", json={"name": "Other synthetic project"}).json()["id"]
    _make_working(client, first)
    _make_working(client, second)
    a = client.post(f"/api/v1/projects/{first}/checkpoints", json={"name": "One"}).json()["id"]
    b = client.post(f"/api/v1/projects/{second}/checkpoints", json={"name": "Two"}).json()["id"]
    assert client.post("/api/v1/checkpoints/compare", json={"left_checkpoint_id": a, "right_checkpoint_id": b}).status_code == 404
    assert client.post("/api/v1/checkpoints/compare", json={"left_checkpoint_id": a, "right_checkpoint_id": a}).status_code == 422


def test_restore_rejects_changed_valid_zip_and_parent_symlink(client, project, tmp_path):
    pid = project["id"]
    fw = tmp_path / "fw"
    fw.mkdir()
    (fw / "main.ino").write_text("synthetic firmware")
    client.patch(f"/api/v1/projects/{pid}", json={"firmware_path": str(fw)})
    _make_working(client, pid)
    checkpoint = client.post(f"/api/v1/projects/{pid}/checkpoints", json={"name": "Known"}).json()
    cid = checkpoint["id"]
    dest = tmp_path / "destination"
    preview = client.post(f"/api/v1/checkpoints/{cid}/restore-preview", json={"destination": str(dest)})
    assert preview.status_code == 200 and preview.json()["destination"] == str(dest.resolve())
    assert not dest.exists()
    real = tmp_path / "real"
    real.mkdir()
    alias = tmp_path / "alias"
    alias.symlink_to(real, target_is_directory=True)
    assert client.post(f"/api/v1/checkpoints/{cid}/restore-preview", json={"destination": str(alias / "folder")}).status_code == 409
    archive = next(tmp_path.rglob(f"checkpoint-{cid}.zip"))
    with zipfile.ZipFile(archive, "a") as zf:
        zf.comment = b"changed bytes but otherwise valid archive"
    assert client.get(f"/api/v1/checkpoints/{cid}/download?expected_sha256={checkpoint['archive_file_sha256']}").status_code == 409
    assert client.post(f"/api/v1/checkpoints/{cid}/restore-preview", json={"destination": str(dest)}).status_code == 422
    assert (
        client.post(
            f"/api/v1/checkpoints/{cid}/restore-extract",
            json={"destination": str(dest), "approved": True, "archive_file_sha256": checkpoint["archive_file_sha256"]},
        ).status_code
        == 422
    )
    assert not dest.exists()


def test_report_download_is_project_and_checksum_bound(client, project):
    pid = project["id"]
    report = client.post(f"/api/v1/projects/{pid}/reports", json={"format": "json"}).json()[0]
    rid = report["id"]
    assert client.get(f"/api/v1/reports/{rid}?expected_project_id={pid}").json()["checksum"] == report["checksum"]
    assert client.get(f"/api/v1/reports/{rid}?expected_project_id={pid + 1}").status_code == 404
    assert client.get(f"/api/v1/reports/{rid}/download?expected_project_id={pid + 1}").status_code == 404
    assert client.get(f"/api/v1/reports/{rid}/download?expected_sha256={'0' * 64}").status_code == 409
    response = client.get(f"/api/v1/reports/{rid}/download?expected_project_id={pid}&expected_sha256={report['checksum']}")
    assert response.status_code == 200 and response.headers["x-lkg-sha256"] == report["checksum"]

    Path(report["file_path"]).write_bytes(b"modified report bytes")
    assert client.get(f"/api/v1/reports/{rid}/download?expected_project_id={pid}&expected_sha256={report['checksum']}").status_code == 409
