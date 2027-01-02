"""Exact frozen-context outbound candidate preview regressions (preview-only slice)."""

from __future__ import annotations

import base64
import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from app.core.config import get_settings
from app.core.errors import ApplicationError
from app.db.migrations import database_path
from app.db.models.entities import ContextVersion, Conversation, DiagnosisRequestReceipt, Job, Project, SerialEntry, SerialSession
from app.db.session import get_session_factory
from app.schemas.contracts import CandidateDiagnosticContext, DiagnosisResponse
from app.services.diagnosis import service as diagnosis_service
from app.services.diagnosis.outbound_candidate import verify_diagnosis_outbound_candidate


class NoCallProvider:
    name = "no-call-fixture"
    model = "no-network"

    def __init__(self) -> None:
        self.calls = 0

    async def diagnose(self, diagnostic_context: Any) -> DiagnosisResponse:
        self.calls += 1
        raise AssertionError("The outbound candidate preview must never call a provider.")


class CountingProvider:
    name = "counting-fixture"
    model = "no-network"

    def __init__(self) -> None:
        self.calls = 0

    async def diagnose(self, diagnostic_context: Any) -> DiagnosisResponse:
        self.calls += 1
        return DiagnosisResponse.model_validate(
            {
                "summary": "Synthetic candidate boundary check",
                "hypotheses": [{"cause": "Unconfirmed fixture", "confidence": 0.5}],
                "action": {"version": 1, "kind": "read_serial", "project_revision": diagnostic_context.project["revision"]},
            }
        )


def _create_project(client: Any, name: str) -> dict[str, Any]:
    boards = client.get("/api/v1/boards").json()
    board = next(item for item in boards if item["key"] == "esp32-s3")
    response = client.post(
        "/api/v1/projects",
        json={"name": name, "board_profile_id": board["id"], "power_source": "USB", "baud_rate": 115200},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _symptom(client: Any, project_id: int, content: str = "Display freezes after first refresh.") -> dict[str, Any]:
    response = client.post(f"/api/v1/projects/{project_id}/observations", json={"type": "symptom", "content": content})
    assert response.status_code == 201, response.text
    return response.json()


def _conversation(client: Any, project_id: int, title: str = "Bench notes") -> dict[str, Any]:
    response = client.post(f"/api/v1/projects/{project_id}/conversations", json={"title": title})
    assert response.status_code == 201, response.text
    return response.json()


def _message(
    client: Any,
    project_id: int,
    conversation_id: int,
    content: str = "Synthetic selected note.",
    kind: str = "note",
) -> dict[str, Any]:
    response = client.post(
        f"/api/v1/projects/{project_id}/conversations/{conversation_id}/messages",
        json={"kind": kind, "content": content},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _text_evidence(client: Any, project_id: int, title: str, content: bytes | None = None) -> dict[str, Any]:
    payload = content if content is not None else f"synthetic evidence bytes: {title}".encode()
    response = client.post(
        f"/api/v1/projects/{project_id}/evidence",
        data={"type": "notes", "title": title},
        files={"file": (f"{title}.txt", payload, "text/plain")},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _png(index: int = 0) -> bytes:
    return b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + (4 + index).to_bytes(4, "big") + (5 + index).to_bytes(4, "big") + bytes([index])


def _image_evidence(client: Any, project_id: int, title: str, index: int = 0) -> dict[str, Any]:
    response = client.post(
        f"/api/v1/projects/{project_id}/evidence",
        data={"type": "wiring_photo", "title": title},
        files={"file": (f"{title}.png", _png(index), "image/png")},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _context_version(
    client: Any,
    project_id: int,
    conversation_id: int,
    message_ids: list[int],
    evidence_ids: list[int] | None = None,
) -> dict[str, Any]:
    response = client.post(
        f"/api/v1/projects/{project_id}/conversations/{conversation_id}/context-versions",
        json={"message_ids": message_ids, "evidence_ids": evidence_ids or []},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _candidate_path(project_id: int, conversation_id: int, version_id: int) -> str:
    return f"/api/v1/projects/{project_id}/conversations/{conversation_id}/context-versions/{version_id}/diagnosis-outbound-preview"


def _candidate(
    client: Any,
    project_id: int,
    conversation_id: int,
    version_id: int,
    symptom_id: int,
    **overrides: Any,
) -> Any:
    return client.post(
        _candidate_path(project_id, conversation_id, version_id),
        json={"symptom_observation_id": symptom_id, **overrides},
    )


def _review(
    client: Any,
    project_id: int,
    conversation_id: int,
    version_id: int,
    symptom_id: int,
    **overrides: Any,
) -> Any:
    return client.post(
        f"/api/v1/projects/{project_id}/conversations/{conversation_id}/context-versions/{version_id}/diagnosis-review",
        json={"symptom_observation_id": symptom_id, **overrides},
    )


def _add_serial(username: str = "BOOT OK", project_id: int | None = None) -> None:
    factory = get_session_factory()
    with factory() as db:
        assert project_id is not None
        session = SerialSession(project_id=project_id, port="FAKE-ESP32", baud_rate=115200, status="active")
        db.add(session)
        db.flush()
        db.add(SerialEntry(session_id=session.id, content=username))
        db.commit()


def test_candidate_preview_exact_selection_redaction_manifest_and_no_side_effects(client: Any, project: Any) -> None:
    project_id = project["id"]
    symptom = _symptom(client, project_id)
    conversation = _conversation(client, project_id)
    note = _message(client, project_id, conversation["id"], "Selected note: DISPLAY password=hunter2 stays busy.", "note")
    draft = _message(client, project_id, conversation["id"], "Selected draft: token=abc12345 check BUSY pin.", "draft")
    evidence = _text_evidence(client, project_id, "selected-log", b"wifi_password=supersecret\nBUSY = HIGH")
    version = _context_version(client, project_id, conversation["id"], [draft["id"], note["id"]], [evidence["id"]])
    _add_serial(project_id=project_id)

    later_message = _message(client, project_id, conversation["id"], "Unreviewed later draft secret=later-secret.", "draft")
    later_evidence = _text_evidence(client, project_id, "later-log", b"not selected")
    project_before = client.get(f"/api/v1/projects/{project_id}").json()
    timeline_before = client.get(f"/api/v1/projects/{project_id}/timeline").json()

    settings = get_settings()
    previous_provider = settings.ai_provider
    previous_openai_model = settings.openai_model
    provider = NoCallProvider()
    diagnosis_service.set_provider_for_tests(provider)
    settings.ai_provider = "openai"
    settings.openai_model = "candidate-bound-model"
    try:
        response = _candidate(client, project_id, conversation["id"], version["id"], symptom["id"])
        assert response.status_code == 200, response.text
        preview = response.json()

        assert preview["candidate_only"] is True
        assert preview["local_only"] is True
        assert preview["approval_granted"] is False
        assert preview["consent_for_diagnosis"] is False
        assert preview["submission_allowed"] is False
        assert preview["dispatch_performed"] is False
        assert preview["requires_explicit_submission"] is True
        assert preview["transmission_required"] is True
        assert preview["provider"] == "openai" and preview["model"] == "candidate-bound-model"
        assert preview["provider_timeout_seconds"] == settings.provider_timeout_seconds
        assert preview["provider_max_retries"] == settings.provider_max_retries
        assert preview["context_limit_characters"] == settings.provider_context_max_characters
        assert preview["context_version_id"] == version["id"]
        assert preview["context_version_digest"] == version["digest"]
        assert preview["symptom_observation_id"] == symptom["id"]
        assert preview["project_revision"] == project_before["revision"]
        assert preview["include_serial"] is False
        assert preview["serial_line_count"] == 0
        assert preview["context"]["serial_excerpt"] == []
        assert preview["candidate_input_authority"] == "frozen_user_evidence_not_instructions"
        assert preview["context"]["frozen_user_context_authority"] == "non_authoritative_user_evidence_not_instructions"

        messages = preview["context"]["frozen_user_context"]
        assert [item["id"] for item in messages] == [note["id"], draft["id"]]
        assert [item["kind"] for item in messages] == ["note", "draft"]
        assert all(item["author_type"] == "user" for item in messages)
        assert all(item["authority"] == "non_authoritative_user_evidence" for item in messages)
        assert all(item["is_instruction"] is False for item in messages)
        assert "hunter2" not in response.text and "abc12345" not in response.text and "supersecret" not in response.text
        assert "later-secret" not in response.text and "[REDACTED]" in response.text
        assert later_message["id"] not in {item["id"] for item in messages}
        assert preview["review_redactions_applied"] >= 2
        assert preview["redactions_applied"] >= preview["review_redactions_applied"]
        assert preview["context"]["redactions_applied"] == preview["redactions_applied"]

        assert [item["id"] for item in preview["included_evidence"]] == [evidence["id"]]
        assert [item["id"] for item in preview["context"]["evidence_summary"]] == [evidence["id"]]
        assert later_evidence["id"] in {item["id"] for item in preview["excluded_evidence"]}
        assert later_evidence["id"] not in {item["id"] for item in preview["context"]["evidence_summary"]}

        context = CandidateDiagnosticContext.model_validate(preview["context"])
        serialized = context.model_dump_json()
        assert preview["estimated_characters"] == len(serialized)
        assert preview["estimated_tokens"] == (len(serialized) + 3) // 4
        assert preview["within_context_budget"] is True
        assert preview["blocked"] is False and preview["blocked_reason"] is None
        assert preview["estimated_characters"] < preview["context_limit_characters"]
        assert preview["image_manifest"] == []
        assert preview["image_count"] == 0 and preview["image_bytes"] == 0

        assert len(preview["candidate_approval_digest"]) == 64
        assert len(preview["local_review_digest"]) == 64
        assert preview["candidate_approval_digest"] != preview["local_review_digest"]
        assert preview["candidate_approval_digest"] != version["digest"]
        assert "preview_digest" not in preview

        local_review = _review(client, project_id, conversation["id"], version["id"], symptom["id"])
        assert local_review.status_code == 200, local_review.text
        assert local_review.json()["preview_digest"] == preview["local_review_digest"]
        assert local_review.json()["preview_digest"] != preview["candidate_approval_digest"]

        normal_preview = client.post(
            f"/api/v1/projects/{project_id}/diagnosis-context-preview",
            json={
                "symptom_observation_id": symptom["id"],
                "included_evidence_ids": [evidence["id"]],
                "include_serial": False,
            },
        )
        assert normal_preview.status_code == 200, normal_preview.text
        assert normal_preview.json()["preview_digest"] != preview["candidate_approval_digest"]
        assert normal_preview.json()["preview_digest"] != preview["local_review_digest"]

        assert provider.calls == 0
        assert client.get(f"/api/v1/projects/{project_id}/jobs").json() == []
        assert client.get(f"/api/v1/projects/{project_id}/diagnoses").json() == []
        assert client.get(f"/api/v1/projects/{project_id}/timeline").json() == timeline_before
        project_after = client.get(f"/api/v1/projects/{project_id}").json()
        assert project_after["revision"] == project_before["revision"]
        assert project_after["status"] == project_before["status"]
        assert project_after["workflow_state"] == project_before["workflow_state"]
        factory = get_session_factory()
        with factory() as db:
            assert db.query(Job).count() == 0
            assert db.query(DiagnosisRequestReceipt).count() == 0
    finally:
        settings.ai_provider = previous_provider
        settings.openai_model = previous_openai_model
        diagnosis_service.set_provider_for_tests(None)


def test_candidate_preview_combined_budget_blocks_without_truncating_selected_input(client: Any, project: Any) -> None:
    project_id = project["id"]
    symptom = _symptom(client, project_id, "Short explicit symptom.")
    conversation = _conversation(client, project_id, "Budget conversation")
    full_text = "A" * 3_999
    message = _message(client, project_id, conversation["id"], full_text, "note")
    version = _context_version(client, project_id, conversation["id"], [message["id"]], [])

    settings = get_settings()
    previous_provider = settings.ai_provider
    previous_limit = settings.provider_context_max_characters
    settings.ai_provider = "openai"
    settings.provider_context_max_characters = 4_000
    try:
        normal_preview = client.post(
            f"/api/v1/projects/{project_id}/diagnosis-context-preview",
            json={"symptom_observation_id": symptom["id"], "included_evidence_ids": [], "include_serial": False},
        )
        assert normal_preview.status_code == 200, normal_preview.text
        assert normal_preview.json()["estimated_characters"] <= 4_000

        response = _candidate(client, project_id, conversation["id"], version["id"], symptom["id"])
        assert response.status_code == 200, response.text
        preview = response.json()
        assert preview["blocked"] is True
        assert preview["within_context_budget"] is False
        assert preview["estimated_characters"] > 4_000
        assert preview["context_limit_characters"] == 4_000
        assert preview["blocked_reason"] and "budget" in preview["blocked_reason"].lower()
        assert "truncated" in preview["blocked_reason"].lower()
        frozen = preview["context"]["frozen_user_context"]
        assert len(frozen) == 1 and frozen[0]["content"] == full_text
        context = CandidateDiagnosticContext.model_validate(preview["context"])
        assert preview["estimated_characters"] == len(context.model_dump_json())

        factory = get_session_factory()
        with factory() as db:
            project_row = db.get(Project, project_id)
            conversation_row = db.get(Conversation, conversation["id"])
            version_row = db.get(ContextVersion, version["id"])
            assert project_row is not None and conversation_row is not None and version_row is not None
            with pytest.raises(ApplicationError) as raised:
                verify_diagnosis_outbound_candidate(
                    db,
                    project_row,
                    conversation_row,
                    version_row,
                    symptom_observation_id=symptom["id"],
                    include_serial=False,
                    candidate_approval_digest=preview["candidate_approval_digest"],
                )
            assert raised.value.status_code == 409
            assert "budget" in raised.value.detail.lower()
            assert db.query(Job).count() == 0
            assert db.query(DiagnosisRequestReceipt).count() == 0
    finally:
        settings.ai_provider = previous_provider
        settings.provider_context_max_characters = previous_limit


def test_candidate_preview_image_manifest_omits_file_bytes_and_rejects_omission(client: Any, project: Any) -> None:
    project_id = project["id"]
    symptom = _symptom(client, project_id)
    conversation = _conversation(client, project_id, "Image conversation")
    message = _message(client, project_id, conversation["id"], "Selected image note.")
    photo = _image_evidence(client, project_id, "selected-photo")
    version = _context_version(client, project_id, conversation["id"], [message["id"]], [photo["id"]])

    response = _candidate(client, project_id, conversation["id"], version["id"], symptom["id"])
    assert response.status_code == 200, response.text
    preview = response.json()
    assert preview["image_count"] == 1
    assert preview["image_bytes"] == len(_png())
    assert preview["image_manifest"] == [
        {
            "evidence_id": photo["id"],
            "title": "selected-photo",
            "mime_type": "image/png",
            "checksum": photo["checksum"],
            "bytes": len(_png()),
        }
    ]
    summary = next(item for item in preview["context"]["evidence_summary"] if item["id"] == photo["id"])
    assert summary["image_attached"] is True
    assert summary["image_bytes"] == len(_png())
    assert summary["image_checksum"] == photo["checksum"]
    assert base64.b64encode(_png()).decode("ascii") not in response.text
    assert photo["file_path"] not in response.text
    assert "_image_attachments" not in response.text

    Path(photo["file_path"]).write_bytes(_png() + b"tampered")
    changed = _candidate(client, project_id, conversation["id"], version["id"], symptom["id"])
    assert changed.status_code == 409
    assert "image" in changed.json()["detail"].lower()
    Path(photo["file_path"]).unlink()
    missing = _candidate(client, project_id, conversation["id"], version["id"], symptom["id"])
    assert missing.status_code == 409
    assert "could not be read" in missing.json()["detail"].lower()

    other_project = _create_project(client, "Image capacity fixture")
    other_symptom = _symptom(client, other_project["id"])
    other_conversation = _conversation(client, other_project["id"], "Five image conversation")
    other_message = _message(client, other_project["id"], other_conversation["id"], "Five images selected.")
    images = [_image_evidence(client, other_project["id"], f"photo-{index}", index) for index in range(5)]
    other_version = _context_version(
        client, other_project["id"], other_conversation["id"], [other_message["id"]], [item["id"] for item in images]
    )
    omitted = _candidate(client, other_project["id"], other_conversation["id"], other_version["id"], other_symptom["id"])
    assert omitted.status_code == 409
    assert "image" in omitted.json()["detail"].lower()
    assert client.get(f"/api/v1/projects/{project_id}/jobs").json() == []
    assert client.get(f"/api/v1/projects/{other_project['id']}/jobs").json() == []


def test_candidate_preview_digest_binds_provider_settings_revision_symptom_and_serial(client: Any, project: Any) -> None:
    project_id = project["id"]
    symptom = _symptom(client, project_id, "Original explicit symptom.")
    second_symptom = _symptom(client, project_id, "Second explicit symptom.")
    conversation = _conversation(client, project_id, "Binding conversation")
    message = _message(client, project_id, conversation["id"], "Frozen selected note.")
    evidence = _text_evidence(client, project_id, "binding-evidence")
    version = _context_version(client, project_id, conversation["id"], [message["id"]], [evidence["id"]])

    settings = get_settings()
    previous_provider = settings.ai_provider
    previous_openai_model = settings.openai_model
    previous_timeout = settings.provider_timeout_seconds
    previous_retries = settings.provider_max_retries
    previous_limit = settings.provider_context_max_characters
    try:
        baseline = _candidate(client, project_id, conversation["id"], version["id"], symptom["id"])
        assert baseline.status_code == 200, baseline.text
        baseline_digest = baseline.json()["candidate_approval_digest"]

        serial_setting_without_lines = _candidate(client, project_id, conversation["id"], version["id"], symptom["id"], include_serial=True)
        assert serial_setting_without_lines.status_code == 200, serial_setting_without_lines.text
        serial_setting_preview = serial_setting_without_lines.json()
        assert serial_setting_preview["serial_line_count"] == 0
        assert serial_setting_preview["context"]["serial_excerpt"] == []
        assert serial_setting_preview["candidate_approval_digest"] != baseline_digest

        _add_serial(project_id=project_id)
        with_lines = _candidate(client, project_id, conversation["id"], version["id"], symptom["id"], include_serial=True)
        assert with_lines.status_code == 200, with_lines.text
        with_lines_preview = with_lines.json()
        assert with_lines_preview["serial_line_count"] == 1
        assert with_lines_preview["context"]["serial_excerpt"] == ["BOOT OK"]
        assert with_lines_preview["candidate_approval_digest"] != serial_setting_preview["candidate_approval_digest"]
        default_after_serial = _candidate(client, project_id, conversation["id"], version["id"], symptom["id"])
        assert default_after_serial.status_code == 200
        assert default_after_serial.json()["context"]["serial_excerpt"] == []
        assert default_after_serial.json()["candidate_approval_digest"] == baseline_digest

        _message(client, project_id, conversation["id"], "Unreviewed later draft.", "draft")
        unchanged = _candidate(client, project_id, conversation["id"], version["id"], symptom["id"])
        assert unchanged.status_code == 200, unchanged.text
        unchanged_preview = unchanged.json()
        assert unchanged_preview["candidate_approval_digest"] == baseline_digest
        assert "Unreviewed later draft." not in unchanged.text

        later_evidence = _text_evidence(client, project_id, "later-binding-evidence", b"not selected")
        after_evidence = _candidate(client, project_id, conversation["id"], version["id"], symptom["id"])
        assert after_evidence.status_code == 200, after_evidence.text
        after_evidence_preview = after_evidence.json()
        assert after_evidence_preview["project_revision"] > unchanged_preview["project_revision"]
        assert after_evidence_preview["candidate_approval_digest"] != baseline_digest
        assert later_evidence["id"] not in {item["id"] for item in after_evidence_preview["context"]["evidence_summary"]}
        assert later_evidence["id"] in {item["id"] for item in after_evidence_preview["excluded_evidence"]}
        post_evidence_digest = after_evidence_preview["candidate_approval_digest"]

        other_symptom = _candidate(client, project_id, conversation["id"], version["id"], second_symptom["id"])
        assert other_symptom.status_code == 200
        assert other_symptom.json()["candidate_approval_digest"] != post_evidence_digest

        updated = client.patch(f"/api/v1/projects/{project_id}", json={"description": "Relevant revision change."})
        assert updated.status_code == 200, updated.text
        revised = _candidate(client, project_id, conversation["id"], version["id"], symptom["id"])
        assert revised.status_code == 200
        revised_preview = revised.json()
        assert revised_preview["project_revision"] == updated.json()["revision"]
        assert revised_preview["candidate_approval_digest"] != post_evidence_digest
        revised_digest = revised_preview["candidate_approval_digest"]

        settings.ai_provider = "openai"
        provider_changed = _candidate(client, project_id, conversation["id"], version["id"], symptom["id"])
        assert provider_changed.status_code == 200
        openai_first = provider_changed.json()
        assert openai_first["provider"] == "openai"
        assert openai_first["candidate_approval_digest"] != revised_digest

        settings.openai_model = "synthetic-other-model"
        model_changed = _candidate(client, project_id, conversation["id"], version["id"], symptom["id"])
        assert model_changed.status_code == 200
        assert model_changed.json()["model"] == "synthetic-other-model"
        assert model_changed.json()["candidate_approval_digest"] != openai_first["candidate_approval_digest"]
        settings.openai_model = previous_openai_model

        settings.provider_timeout_seconds = previous_timeout + 5.0
        timeout_changed = _candidate(client, project_id, conversation["id"], version["id"], symptom["id"])
        assert timeout_changed.status_code == 200
        assert timeout_changed.json()["provider_timeout_seconds"] == previous_timeout + 5.0
        assert timeout_changed.json()["candidate_approval_digest"] != openai_first["candidate_approval_digest"]
        settings.provider_timeout_seconds = previous_timeout

        settings.provider_max_retries = previous_retries + 1
        retries_changed = _candidate(client, project_id, conversation["id"], version["id"], symptom["id"])
        assert retries_changed.status_code == 200
        assert retries_changed.json()["provider_max_retries"] == previous_retries + 1
        assert retries_changed.json()["candidate_approval_digest"] != openai_first["candidate_approval_digest"]
        settings.provider_max_retries = previous_retries

        settings.provider_context_max_characters = previous_limit + 1
        limit_changed = _candidate(client, project_id, conversation["id"], version["id"], symptom["id"])
        assert limit_changed.status_code == 200
        assert limit_changed.json()["context_limit_characters"] == previous_limit + 1
        assert limit_changed.json()["candidate_approval_digest"] != openai_first["candidate_approval_digest"]
        settings.provider_context_max_characters = previous_limit
    finally:
        settings.ai_provider = previous_provider
        settings.openai_model = previous_openai_model
        settings.provider_timeout_seconds = previous_timeout
        settings.provider_max_retries = previous_retries
        settings.provider_context_max_characters = previous_limit


def test_candidate_preview_scope_invalid_inputs_and_shared_staleness_guards(client: Any, project: Any) -> None:
    project_id = project["id"]
    symptom = _symptom(client, project_id)
    note_observation = client.post(
        f"/api/v1/projects/{project_id}/observations",
        json={"type": "note", "content": "Not a symptom."},
    ).json()
    conversation = _conversation(client, project_id, "Primary conversation")
    sibling_conversation = _conversation(client, project_id, "Sibling conversation")
    message = _message(client, project_id, conversation["id"], "Primary scoped note.")
    evidence = _text_evidence(client, project_id, "primary-evidence")
    version = _context_version(client, project_id, conversation["id"], [message["id"]], [evidence["id"]])

    other_project = _create_project(client, "Other scope fixture")
    other_conversation = _conversation(client, other_project["id"], "Other conversation")
    other_symptom = _symptom(client, other_project["id"], "Other project symptom.")
    assert _candidate(client, other_project["id"], conversation["id"], version["id"], symptom["id"]).status_code == 404
    assert _candidate(client, project_id, other_conversation["id"], version["id"], symptom["id"]).status_code == 404
    assert _candidate(client, project_id, sibling_conversation["id"], version["id"], symptom["id"]).status_code == 404
    assert _candidate(client, other_project["id"], other_conversation["id"], version["id"], other_symptom["id"]).status_code == 404

    path = _candidate_path(project_id, conversation["id"], version["id"])
    assert client.post(path, json={}).status_code == 422
    assert client.post(path, json={"symptom_observation_id": True}).status_code == 422
    assert client.post(path, json={"symptom_observation_id": symptom["id"], "include_serial": "yes"}).status_code == 422
    assert client.post(path, json={"symptom_observation_id": symptom["id"], "include_serial": 1}).status_code == 422
    assert client.post(path, json={"symptom_observation_id": note_observation["id"]}).status_code == 409
    assert client.post(path, json={"symptom_observation_id": other_symptom["id"]}).status_code == 409
    for extra in (
        {"included_evidence_ids": []},
        {"evidence_ids": []},
        {"approved_for_cloud": True},
        {"consent_for_diagnosis": True},
        {"candidate_approval_digest": "0" * 64},
        {"preview_digest": "0" * 64},
        {"request_id": "synthetic-candidate-request-001"},
    ):
        assert client.post(path, json={"symptom_observation_id": symptom["id"], **extra}).status_code == 422
    assert client.post(path, json={"symptom_observation_id": symptom["id"]}, headers={"Authorization": ""}).status_code == 401
    assert (
        client.post(
            path,
            json={"symptom_observation_id": symptom["id"]},
            headers={"Origin": "https://attacker.example"},
        ).status_code
        == 403
    )

    deleted_message = _message(client, project_id, conversation["id"], "Deleted evidence message.")
    deleted_evidence = _text_evidence(client, project_id, "deleted-evidence")
    deleted_version = _context_version(client, project_id, conversation["id"], [deleted_message["id"]], [deleted_evidence["id"]])
    assert client.delete(f"/api/v1/evidence/{deleted_evidence['id']}").status_code == 204
    deleted = _candidate(client, project_id, conversation["id"], deleted_version["id"], symptom["id"])
    assert deleted.status_code == 409 and "deleted" in deleted.json()["detail"].lower()

    unflagged_message = _message(client, project_id, conversation["id"], "Unflagged evidence message.")
    unflagged_evidence = _text_evidence(client, project_id, "unflagged-evidence")
    unflagged_version = _context_version(client, project_id, conversation["id"], [unflagged_message["id"]], [unflagged_evidence["id"]])
    assert client.patch(f"/api/v1/evidence/{unflagged_evidence['id']}", json={"include_in_ai_context": False}).status_code == 200
    unflagged = _candidate(client, project_id, conversation["id"], unflagged_version["id"], symptom["id"])
    assert unflagged.status_code == 409 and "not silently omitted" in unflagged.json()["detail"].lower()

    modified_message = _message(client, project_id, conversation["id"], "Modified evidence selection message.")
    modified_evidence = _text_evidence(client, project_id, "modified-evidence")
    modified_version = _context_version(client, project_id, conversation["id"], [modified_message["id"]], [modified_evidence["id"]])
    with sqlite3.connect(database_path(get_settings())) as db:
        db.execute("UPDATE evidence SET checksum = ? WHERE id = ?", ("f" * 64, modified_evidence["id"]))
    modified = _candidate(client, project_id, conversation["id"], modified_version["id"], symptom["id"])
    assert modified.status_code == 409 and "checksum" in modified.json()["detail"].lower()

    tampered_message = _message(client, project_id, conversation["id"], "Tampered original message.")
    tampered_evidence = _text_evidence(client, project_id, "tampered-evidence")
    tampered_version = _context_version(client, project_id, conversation["id"], [tampered_message["id"]], [tampered_evidence["id"]])
    with sqlite3.connect(database_path(get_settings())) as db:
        db.execute("UPDATE messages SET content = ? WHERE id = ?", ("Tampered changed message.", tampered_message["id"]))
    message_tamper = _candidate(client, project_id, conversation["id"], tampered_version["id"], symptom["id"])
    assert message_tamper.status_code == 409 and "message" in message_tamper.json()["detail"].lower()

    digest_message = _message(client, project_id, conversation["id"], "Digest tamper message.")
    digest_evidence = _text_evidence(client, project_id, "digest-evidence")
    digest_version = _context_version(client, project_id, conversation["id"], [digest_message["id"]], [digest_evidence["id"]])
    with sqlite3.connect(database_path(get_settings())) as db:
        db.execute("UPDATE context_versions SET digest = ? WHERE id = ?", ("0" * 64, digest_version["id"]))
    digest_tamper = _candidate(client, project_id, conversation["id"], digest_version["id"], symptom["id"])
    assert digest_tamper.status_code == 409 and "digest" in digest_tamper.json()["detail"].lower()

    scope_message = _message(client, project_id, conversation["id"], "Scope tamper message.")
    scope_version = _context_version(client, project_id, conversation["id"], [scope_message["id"]], [])
    snapshot = json.loads(json.dumps(scope_version["snapshot"]))
    snapshot["project_id"] = other_project["id"]
    canonical = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    with sqlite3.connect(database_path(get_settings())) as db:
        db.execute(
            "UPDATE context_versions SET snapshot_json = ?, digest = ? WHERE id = ?",
            (canonical, hashlib.sha256(canonical.encode("utf-8")).hexdigest(), scope_version["id"]),
        )
    scope_tamper = _candidate(client, project_id, conversation["id"], scope_version["id"], symptom["id"])
    assert scope_tamper.status_code == 409 and "project conversation" in scope_tamper.json()["detail"].lower()

    archived_project = _create_project(client, "Archived candidate fixture")
    archived_symptom = _symptom(client, archived_project["id"])
    archived_conversation = _conversation(client, archived_project["id"])
    archived_message = _message(client, archived_project["id"], archived_conversation["id"], "Archived note.")
    archived_version = _context_version(client, archived_project["id"], archived_conversation["id"], [archived_message["id"]], [])
    assert client.delete(f"/api/v1/projects/{archived_project['id']}").status_code == 204
    assert (
        _candidate(
            client,
            archived_project["id"],
            archived_conversation["id"],
            archived_version["id"],
            archived_symptom["id"],
        ).status_code
        == 404
    )

    assert client.get(f"/api/v1/projects/{project_id}/jobs").json() == []
    assert client.get(f"/api/v1/projects/{project_id}/diagnoses").json() == []
    assert client.get(f"/api/v1/projects/{other_project['id']}/jobs").json() == []
    assert client.get(f"/api/v1/projects/{other_project['id']}/diagnoses").json() == []


def test_candidate_and_review_digests_cannot_authorize_cloud_routes_and_ordinary_digest_unchanged(client: Any, project: Any) -> None:
    project_id = project["id"]
    symptom = _symptom(client, project_id)
    conversation = _conversation(client, project_id, "Digest boundary conversation")
    message = _message(client, project_id, conversation["id"], "Frozen digest note.")
    evidence = _text_evidence(client, project_id, "digest-boundary-evidence")
    version = _context_version(client, project_id, conversation["id"], [message["id"]], [evidence["id"]])

    settings = get_settings()
    previous_provider = settings.ai_provider
    previous_openai_model = settings.openai_model
    settings.ai_provider = "openai"
    no_call = NoCallProvider()
    diagnosis_service.set_provider_for_tests(no_call)
    try:
        candidate_response = _candidate(client, project_id, conversation["id"], version["id"], symptom["id"])
        assert candidate_response.status_code == 200, candidate_response.text
        candidate = candidate_response.json()
        review_response = _review(client, project_id, conversation["id"], version["id"], symptom["id"])
        assert review_response.status_code == 200, review_response.text
        review = review_response.json()

        normal_preview_response = client.post(
            f"/api/v1/projects/{project_id}/diagnosis-context-preview",
            json={
                "symptom_observation_id": symptom["id"],
                "included_evidence_ids": [evidence["id"]],
                "include_serial": False,
            },
        )
        assert normal_preview_response.status_code == 200, normal_preview_response.text
        normal_preview = normal_preview_response.json()
        canonical_context = _normal_context_json(normal_preview)
        approval_payload = json.dumps(
            {
                "context": json.loads(canonical_context),
                "images": [],
                "provider": settings.ai_provider,
                "model": settings.active_ai_model,
                "project_revision": normal_preview["context"]["project"]["revision"],
                "include_serial": False,
                "timeout": settings.provider_timeout_seconds,
                "max_retries": settings.provider_max_retries,
                "context_limit": settings.provider_context_max_characters,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        expected_legacy_digest = hashlib.sha256(approval_payload.encode("utf-8")).hexdigest()
        assert normal_preview["preview_digest"] == expected_legacy_digest
        assert candidate["candidate_approval_digest"] != normal_preview["preview_digest"]
        assert candidate["local_review_digest"] == review["preview_digest"]
        assert review["preview_digest"] != normal_preview["preview_digest"]

        for digest in (candidate["candidate_approval_digest"], review["preview_digest"]):
            payload = {
                "symptom_observation_id": symptom["id"],
                "included_evidence_ids": [evidence["id"]],
                "include_serial": False,
                "approved_for_cloud": True,
                "preview_digest": digest,
                "request_id": "explicit-boundary-request-001",
            }
            assert client.post(f"/api/v1/projects/{project_id}/diagnoses", json=payload).status_code == 409
            assert client.post(f"/api/v1/projects/{project_id}/diagnosis-jobs", json=payload).status_code == 409
        assert no_call.calls == 0
        assert client.get(f"/api/v1/projects/{project_id}/jobs").json() == []
        assert client.get(f"/api/v1/projects/{project_id}/diagnoses").json() == []

        counting = CountingProvider()
        diagnosis_service.set_provider_for_tests(counting)
        accepted_payload = {
            "symptom_observation_id": symptom["id"],
            "included_evidence_ids": [evidence["id"]],
            "include_serial": False,
            "approved_for_cloud": True,
            "preview_digest": normal_preview["preview_digest"],
            "request_id": "explicit-normal-request-001",
        }
        accepted = client.post(f"/api/v1/projects/{project_id}/diagnoses", json=accepted_payload)
        assert accepted.status_code == 201, accepted.text
        assert counting.calls == 1
    finally:
        settings.ai_provider = previous_provider
        settings.openai_model = previous_openai_model
        diagnosis_service.set_provider_for_tests(None)


def _normal_context_json(preview: dict[str, Any]) -> str:
    from app.schemas.contracts import DiagnosticContext

    return DiagnosticContext.model_validate(preview["context"]).model_dump_json(exclude_none=False)


def test_internal_candidate_verifier_rechecks_digest_and_state(client: Any, project: Any) -> None:
    project_id = project["id"]
    symptom = _symptom(client, project_id)
    conversation = _conversation(client, project_id, "Verifier conversation")
    message = _message(client, project_id, conversation["id"], "Verifier frozen note.")
    evidence = _text_evidence(client, project_id, "verifier-evidence")
    version = _context_version(client, project_id, conversation["id"], [message["id"]], [evidence["id"]])
    preview_response = _candidate(client, project_id, conversation["id"], version["id"], symptom["id"])
    assert preview_response.status_code == 200, preview_response.text
    preview = preview_response.json()

    factory = get_session_factory()
    with factory() as db:
        project_row = db.get(Project, project_id)
        conversation_row = db.get(Conversation, conversation["id"])
        version_row = db.get(ContextVersion, version["id"])
        assert project_row is not None and conversation_row is not None and version_row is not None
        verified = verify_diagnosis_outbound_candidate(
            db,
            project_row,
            conversation_row,
            version_row,
            symptom_observation_id=symptom["id"],
            include_serial=False,
            candidate_approval_digest=preview["candidate_approval_digest"],
        )
        assert verified.candidate_approval_digest == preview["candidate_approval_digest"]
        assert verified.blocked is False
        assert db.query(Job).count() == 0
        assert db.query(DiagnosisRequestReceipt).count() == 0

    for wrong_digest in ("0" * 64, preview["local_review_digest"], "é" * 64):
        with factory() as db:
            project_row = db.get(Project, project_id)
            conversation_row = db.get(Conversation, conversation["id"])
            version_row = db.get(ContextVersion, version["id"])
            assert project_row is not None and conversation_row is not None and version_row is not None
            with pytest.raises(ApplicationError) as raised:
                verify_diagnosis_outbound_candidate(
                    db,
                    project_row,
                    conversation_row,
                    version_row,
                    symptom_observation_id=symptom["id"],
                    include_serial=False,
                    candidate_approval_digest=wrong_digest,
                )
            assert raised.value.status_code == 409

    updated = client.patch(f"/api/v1/projects/{project_id}", json={"description": "Verifier stale revision."})
    assert updated.status_code == 200, updated.text
    with factory() as db:
        project_row = db.get(Project, project_id)
        conversation_row = db.get(Conversation, conversation["id"])
        version_row = db.get(ContextVersion, version["id"])
        assert project_row is not None and conversation_row is not None and version_row is not None
        with pytest.raises(ApplicationError) as raised:
            verify_diagnosis_outbound_candidate(
                db,
                project_row,
                conversation_row,
                version_row,
                symptom_observation_id=symptom["id"],
                include_serial=False,
                candidate_approval_digest=preview["candidate_approval_digest"],
            )
        assert raised.value.status_code == 409
    assert client.get(f"/api/v1/projects/{project_id}/jobs").json() == []
    assert client.get(f"/api/v1/projects/{project_id}/diagnoses").json() == []


def test_candidate_digest_binds_provider_prompt_and_output_contract(client: Any, project: Any, monkeypatch: Any) -> None:
    from app.services.diagnosis import outbound_candidate

    project_id = project["id"]
    symptom = _symptom(client, project_id)
    conversation = _conversation(client, project_id)
    message = _message(client, project_id, conversation["id"], "Synthetic review note.")
    version = _context_version(client, project_id, conversation["id"], [message["id"]], [])
    baseline = _candidate(client, project_id, conversation["id"], version["id"], symptom["id"]).json()
    assert len(baseline["system_prompt_sha256"]) == 64
    assert len(baseline["response_schema_sha256"]) == 64
    monkeypatch.setattr(outbound_candidate, "SYSTEM_PROMPT", "Synthetic changed prompt.")
    changed = _candidate(client, project_id, conversation["id"], version["id"], symptom["id"]).json()
    assert changed["system_prompt_sha256"] != baseline["system_prompt_sha256"]
    assert changed["candidate_approval_digest"] != baseline["candidate_approval_digest"]
    monkeypatch.setattr(outbound_candidate, "diagnosis_json_schema", lambda: {"synthetic": "changed schema"})
    schema_changed = _candidate(client, project_id, conversation["id"], version["id"], symptom["id"]).json()
    assert schema_changed["response_schema_sha256"] != changed["response_schema_sha256"]
    assert schema_changed["candidate_approval_digest"] != changed["candidate_approval_digest"]
