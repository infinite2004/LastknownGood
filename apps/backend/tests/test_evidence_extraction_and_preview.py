"""Phase 6 bounded extraction and exact outbound-context approval tests."""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path
from typing import Any

import pytest
from pypdf import PdfWriter

from app.core.config import Settings, get_settings
from app.core.paths import ensure_data_dirs
from app.db.migrations import database_path, prepare_database
from app.services.diagnosis.mock_provider import MockDiagnosisProvider
from app.services.diagnosis.service import set_provider_for_tests


def _symptom(client: Any, project_id: int) -> None:
    response = client.post(
        f"/api/v1/projects/{project_id}/observations",
        json={"type": "symptom", "content": "Display freezes after first refresh."},
    )
    assert response.status_code == 201


def _upload(client: Any, project_id: int, name: str, content: bytes, claimed: str = "application/octet-stream") -> Any:
    return client.post(
        f"/api/v1/projects/{project_id}/evidence",
        data={"type": "notes", "title": name},
        files={"file": (name, content, claimed)},
    )


def test_pending_0001_database_is_backed_up_and_migrated_to_extraction_schema(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "migration", seed_demo_project=False)
    ensure_data_dirs(settings)
    prepare_database(settings)
    path = database_path(settings)
    with sqlite3.connect(path) as connection:
        connection.execute("UPDATE alembic_version SET version_num='0001'")
        connection.execute("ALTER TABLE evidence DROP COLUMN extraction_metadata_json")
        connection.execute("ALTER TABLE evidence DROP COLUMN extraction_status")
        connection.execute("ALTER TABLE evidence DROP COLUMN extracted_text")

    result = prepare_database(settings)

    assert result.previous_revision == "0001"
    assert result.current_revision == "0010"
    assert result.backup_path is not None and result.backup_path.parent.name == "pre-migration"
    with sqlite3.connect(path) as connection:
        columns = {str(row[1]) for row in connection.execute("PRAGMA table_info(evidence)")}
    assert {"extracted_text", "extraction_status", "extraction_metadata_json"} <= columns


@pytest.mark.parametrize(
    ("name", "content", "detected"),
    [
        ("notes.txt", b"Boot OK\nBUSY = HIGH\n", "text/plain"),
        ("main.cpp", b"void setup() { f(1,2); }\nvoid loop() { f(3,4); }\n", "text/plain"),
        ("Sketch.ino", b"void setup() {}\nvoid loop() {}\n", "text/plain"),
        ("platformio.ini", b"[env:uno]\nboard = uno\n", "text/plain"),
        ("state.json", b'{"busy": true, "pin": 25}', "application/json"),
        ("readings.csv", b"time,value\n0,high\n1,high\n", "text/csv"),
        ("notes.md", b"# Observation\n\nBUSY remains high.\n", "text/markdown"),
        ("state.yaml", b"busy: true\npin: 25\n", "application/yaml"),
        ("compiler.log", b"error: PIN_BUSY was not declared\n", "text/x-log"),
        ("change.diff", b"diff --git a/a b/a\n@@ -1 +1 @@\n-old\n+new\n", "text/x-diff"),
    ],
)
def test_content_based_text_extraction(client: Any, project: Any, name: str, content: bytes, detected: str) -> None:
    response = _upload(client, project["id"], name, content, "image/jpeg")
    assert response.status_code == 201, response.text
    evidence = response.json()
    assert evidence["mime_type"] == detected
    assert evidence["extraction_status"] == "complete"
    assert evidence["extracted_text"]
    assert evidence["extraction_metadata"]["claimed_type_matched"] is False
    assert len(evidence["checksum"]) == 64
    assert oct(Path(evidence["file_path"]).stat().st_mode & 0o777) == "0o600"


def test_text_limits_are_disclosed(client: Any, project: Any) -> None:
    content = ("BUSY = HIGH\n" * 4_100).encode()
    response = _upload(client, project["id"], "large.log", content, "text/plain")
    evidence = response.json()
    assert evidence["extraction_status"] == "truncated"
    assert evidence["extraction_metadata"]["truncated"] is True
    assert evidence["extracted_text"].endswith("[TRUNCATED BY LASTKNOWNGOOD]")
    assert len(evidence["extracted_text"]) <= 12_000
    assert evidence["extraction_metadata"]["truncation_reason"] == "character limit"


def test_small_pdf_page_metadata_is_extracted(client: Any, project: Any, tmp_path: Path) -> None:
    path = tmp_path / "small.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    with path.open("wb") as output:
        writer.write(output)
    response = _upload(client, project["id"], "small.pdf", path.read_bytes(), "text/plain")
    assert response.status_code == 201, response.text
    evidence = response.json()
    assert evidence["mime_type"] == "application/pdf"
    assert evidence["extraction_metadata"]["page_count"] == 1


def test_pdf_page_limit_is_disclosed(client: Any, project: Any, tmp_path: Path) -> None:
    path = tmp_path / "many-pages.pdf"
    writer = PdfWriter()
    for _ in range(21):
        writer.add_blank_page(width=100, height=100)
    with path.open("wb") as output:
        writer.write(output)
    evidence = _upload(client, project["id"], path.name, path.read_bytes(), "application/pdf").json()
    assert evidence["extraction_status"] == "truncated"
    assert evidence["extraction_metadata"]["page_count"] == 21
    assert evidence["extraction_metadata"]["pages_extracted"] == 20


def test_image_bytes_are_metadata_only(client: Any, project: Any) -> None:
    png_header = b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + (2).to_bytes(4, "big") + (3).to_bytes(4, "big")
    response = _upload(client, project["id"], "wiring.png", png_header, "image/png")
    assert response.status_code == 201
    evidence = response.json()
    assert evidence["extraction_status"] == "metadata_only"
    assert evidence["extracted_text"] is None
    assert evidence["extraction_metadata"]["width"] == 2
    assert evidence["extraction_metadata"]["height"] == 3
    content = client.get(f"/api/v1/evidence/{evidence['id']}/content")
    assert content.status_code == 200
    assert content.headers["content-type"] == "image/png"
    assert content.content == png_header


def test_circuit_photo_is_disclosed_and_covered_by_approval_digest(client: Any, project: Any) -> None:
    project_id = project["id"]
    _symptom(client, project_id)
    png = b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + (4).to_bytes(4, "big") + (5).to_bytes(4, "big")
    photo = client.post(
        f"/api/v1/projects/{project_id}/evidence",
        data={"type": "wiring_photo", "title": "Circuit overview"},
        files={"file": ("circuit.png", png, "image/png")},
    )
    assert photo.status_code == 201, photo.text

    settings = get_settings()
    previous_provider = settings.ai_provider
    settings.ai_provider = "anthropic"
    try:
        preview = client.post(f"/api/v1/projects/{project_id}/diagnosis-context-preview", json={}).json()
        assert preview["image_count"] == 1
        assert preview["image_bytes"] == len(png)
        item = next(item for item in preview["included_evidence"] if item["id"] == photo.json()["id"])
        assert "pixels will be sent" in item["reason"]

        Path(photo.json()["file_path"]).write_bytes(png + b"changed")
        changed = client.post(f"/api/v1/projects/{project_id}/diagnosis-context-preview", json={}).json()
        assert changed["image_count"] == 0
        assert changed["preview_digest"] != preview["preview_digest"]
    finally:
        settings.ai_provider = previous_provider


def test_metadata_only_preview_uses_fallback_when_image_reason_is_missing(client: Any, project: Any) -> None:
    project_id = project["id"]
    _symptom(client, project_id)
    png = b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + (4).to_bytes(4, "big") + (5).to_bytes(4, "big")
    photo = _upload(client, project_id, "missing.png", png, "image/png").json()
    with sqlite3.connect(database_path(get_settings())) as connection:
        connection.execute("UPDATE evidence SET file_path = NULL, checksum = NULL WHERE id = ?", (photo["id"],))

    preview = client.post(f"/api/v1/projects/{project_id}/diagnosis-context-preview", json={}).json()
    item = next(item for item in preview["included_evidence"] if item["id"] == photo["id"])
    assert item["reason"] == "Image pixels are not attached."


def test_content_extension_mismatch_is_rejected(client: Any, project: Any) -> None:
    response = _upload(client, project["id"], "disguised.txt", b"\x89PNG\r\n\x1a\n" + b"0" * 32, "text/plain")
    assert response.status_code == 422
    assert "extension" in response.json()["detail"]


def test_duplicate_evidence_is_rejected_without_orphan(client: Any, project: Any) -> None:
    first = _upload(client, project["id"], "first.txt", b"same contents", "text/plain")
    assert first.status_code == 201
    duplicate = _upload(client, project["id"], "second.txt", b"same contents", "text/plain")
    assert duplicate.status_code == 409
    evidence_dir = Path(first.json()["file_path"]).parent
    assert sorted(path.name for path in evidence_dir.iterdir()) == ["first.txt"]


@pytest.mark.parametrize(
    "name,content",
    [
        ("binary.bin", b"hello\x00world"),
        ("archive.zip", b"PK\x03\x04not-a-safe-evidence-archive"),
        ("bad.pdf", b"%PDF-this-is-not-a-pdf"),
    ],
)
def test_unsafe_or_malformed_upload_is_rejected_and_cleaned_up(
    client: Any, project: Any, tmp_path: Path, name: str, content: bytes
) -> None:
    response = _upload(client, project["id"], name, content)
    assert response.status_code == 422
    evidence_dir = tmp_path / "projects" / str(project["id"]) / "evidence"
    assert not any(path.name.endswith(".uploading") for path in evidence_dir.glob("*"))
    assert not (evidence_dir / name).exists()


def test_upload_limit_is_enforced_while_streaming(client: Any, project: Any) -> None:
    settings = get_settings()
    previous = settings.max_evidence_bytes
    settings.max_evidence_bytes = 8
    try:
        response = _upload(client, project["id"], "too-large.txt", b"123456789", "text/plain")
    finally:
        settings.max_evidence_bytes = previous
    assert response.status_code == 413


def test_symlink_filename_is_never_followed(client: Any, project: Any, tmp_path: Path) -> None:
    evidence_dir = tmp_path / "projects" / str(project["id"]) / "evidence"
    evidence_dir.mkdir(parents=True, exist_ok=True)
    outside = tmp_path / "outside.txt"
    outside.write_text("do not overwrite", encoding="utf-8")
    os.symlink(outside, evidence_dir / "collision.txt")

    response = _upload(client, project["id"], "collision.txt", b"safe evidence", "text/plain")

    assert response.status_code == 201
    assert Path(response.json()["file_path"]).name == "collision-1.txt"
    assert outside.read_text(encoding="utf-8") == "do not overwrite"


def test_traversal_filename_is_sanitized_inside_project(client: Any, project: Any, tmp_path: Path) -> None:
    response = _upload(client, project["id"], "../../outside.txt", b"safe evidence", "text/plain")
    assert response.status_code == 201
    stored = Path(response.json()["file_path"])
    assert stored.parent == tmp_path / "projects" / str(project["id"]) / "evidence"
    assert stored.name == "outside.txt"


def test_preview_is_exact_redacted_and_controls_evidence_and_serial(client: Any, project: Any) -> None:
    project_id = project["id"]
    _symptom(client, project_id)
    first = _upload(client, project_id, "secret.log", b"wifi_password=hunter2\nBUSY = HIGH", "text/plain").json()
    second = _upload(client, project_id, "excluded.log", b"not needed", "text/plain").json()
    client.patch(f"/api/v1/evidence/{second['id']}", json={"include_in_ai_context": False})

    preview_response = client.post(
        f"/api/v1/projects/{project_id}/diagnosis-context-preview",
        json={"included_evidence_ids": [first["id"]], "include_serial": False},
    )
    assert preview_response.status_code == 200, preview_response.text
    preview = preview_response.json()
    assert preview["mode"] == "offline_demo"
    assert preview["transmission_required"] is False
    assert preview["include_serial"] is False
    assert preview["context"]["serial_excerpt"] == []
    assert "hunter2" not in json.dumps(preview["context"])
    assert "[REDACTED]" in json.dumps(preview["context"])
    assert preview["redactions_applied"] >= 1
    assert [item["id"] for item in preview["included_evidence"]] == [first["id"]]
    assert second["id"] in {item["id"] for item in preview["excluded_evidence"]}

    diagnosis = client.post(
        f"/api/v1/projects/{project_id}/diagnoses",
        json={
            "included_evidence_ids": [first["id"]],
            "include_serial": False,
            "preview_digest": preview["preview_digest"],
        },
    )
    assert diagnosis.status_code == 201, diagnosis.text
    detail = client.get(f"/api/v1/diagnoses/{diagnosis.json()['id']}").json()
    assert detail["input_context"] == preview["context"]


def test_cloud_mode_requires_unchanged_explicit_approval(client: Any, project: Any) -> None:
    project_id = project["id"]
    _symptom(client, project_id)
    settings = get_settings()
    previous_provider = settings.ai_provider
    settings.ai_provider = "anthropic"
    set_provider_for_tests(MockDiagnosisProvider())
    try:
        preview = client.post(f"/api/v1/projects/{project_id}/diagnosis-context-preview", json={}).json()
        assert preview["mode"] == "anthropic_cloud"
        assert preview["transmission_required"] is True

        unapproved = client.post(f"/api/v1/projects/{project_id}/diagnoses", json={})
        assert unapproved.status_code == 409
        changed = client.post(
            f"/api/v1/projects/{project_id}/diagnoses",
            json={"approved_for_cloud": True, "preview_digest": "0" * 64},
        )
        assert changed.status_code == 409
        approved = client.post(
            f"/api/v1/projects/{project_id}/diagnoses",
            json={"approved_for_cloud": True, "preview_digest": preview["preview_digest"]},
        )
        assert approved.status_code == 201, approved.text
    finally:
        settings.ai_provider = previous_provider
        set_provider_for_tests(None)


def test_evidence_upload_limits_and_explicit_local_eligibility(client: Any, project: Any) -> None:
    project_id = project["id"]
    limits = client.get("/api/v1/settings/evidence-limits").json()
    assert limits["max_bytes"] == get_settings().max_evidence_bytes
    assert ".png" in limits["extensions"] and ".tiff" not in limits["extensions"]
    uploaded = client.post(
        f"/api/v1/projects/{project_id}/evidence",
        data={"type": "notes", "title": "Private synthetic evidence", "include_in_ai_context": "false"},
        files={"file": ("private.txt", b"synthetic private text", "text/plain")},
    )
    assert uploaded.status_code == 201
    item = uploaded.json()
    assert item["include_in_ai_context"] is False
    _symptom(client, project_id)
    preview = client.post(f"/api/v1/projects/{project_id}/diagnosis-context-preview", json={}).json()
    assert item["id"] not in {row["id"] for row in preview["included_evidence"]}
    assert client.patch(f"/api/v1/evidence/{item['id']}", json={"include_in_ai_context": True}).status_code == 200
    preview = client.post(f"/api/v1/projects/{project_id}/diagnosis-context-preview", json={}).json()
    assert item["id"] in {row["id"] for row in preview["included_evidence"]}
    assert client.delete(f"/api/v1/evidence/{item['id']}").status_code == 204
    tombstone = client.get(f"/api/v1/evidence/{item['id']}").json()
    assert tombstone["deleted_at"] and tombstone["file_path"] is None and tombstone["checksum"] == item["checksum"]
    assert client.get(f"/api/v1/evidence/{item['id']}/content").status_code == 410
    events = client.get(f"/api/v1/projects/{project_id}/timeline").json()
    assert any(event["event_type"] == "evidence_removed" and event["related_entity_id"] == item["id"] for event in events)
