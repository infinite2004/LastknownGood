"""Local-only diagnosis review bridge regressions for frozen conversation context versions."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.db.migrations import database_path
from app.db.models.entities import DiagnosisRequestReceipt, Job, SerialEntry, SerialSession
from app.db.session import get_session_factory
from app.schemas.contracts import DiagnosisResponse, DiagnosticContext
from app.services.diagnosis import service as diagnosis_service


class NoCallProvider:
    name = "no-call-fixture"
    model = "no-network"

    def __init__(self) -> None:
        self.calls = 0

    async def diagnose(self, diagnostic_context: DiagnosticContext) -> DiagnosisResponse:
        self.calls += 1
        raise AssertionError("The local diagnosis review bridge must never call a provider.")


def _create_project(client: Any, name: str = "Synthetic Bridge Fixture") -> dict[str, Any]:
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


def _bridge_path(project_id: int, conversation_id: int, version_id: int) -> str:
    return f"/api/v1/projects/{project_id}/conversations/{conversation_id}/context-versions/{version_id}/diagnosis-review"


def _bridge(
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


def _canonical(snapshot: dict[str, Any]) -> str:
    return json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def test_bridge_uses_exact_selected_messages_and_evidence_and_redacts_secrets(client: Any, project: Any) -> None:
    project_id = project["id"]
    symptom = _symptom(client, project_id)
    conversation = _conversation(client, project_id)
    note = _message(
        client,
        project_id,
        conversation["id"],
        "Selected note: DISPLAY password=hunter2 stays busy.",
        "note",
    )
    draft = _message(
        client,
        project_id,
        conversation["id"],
        "Selected draft: token=abc12345 check BUSY pin.",
        "draft",
    )
    selected_evidence = _text_evidence(client, project_id, "selected-log", b"wifi_password=supersecret\nBUSY = HIGH")
    version = _context_version(client, project_id, conversation["id"], [draft["id"], note["id"]], [selected_evidence["id"]])

    later_message = _message(client, project_id, conversation["id"], "Unreviewed later note secret=later-secret.")
    later_evidence = _text_evidence(client, project_id, "later-log", b"not selected")

    response = _bridge(client, project_id, conversation["id"], version["id"], symptom["id"])
    assert response.status_code == 200, response.text
    preview = response.json()

    assert preview["local_only"] is True
    assert preview["consent_for_diagnosis"] is False
    assert preview["submission_allowed"] is False
    assert preview["context_version_id"] == version["id"]
    assert preview["context_version_digest"] == version["digest"]
    assert preview["review_input_authority"] == "user_authored_context_only"
    assert preview["include_serial"] is False
    assert preview["provider"] == "mock" and preview["model"] == "mock-diagnosis-1"
    assert preview["context_limit_characters"] > 0 and preview["within_context_budget"] is True
    assert len(preview["preview_digest"]) == 64
    assert preview["preview_digest"] != version["digest"]

    assert [item["id"] for item in preview["review_messages"]] == [note["id"], draft["id"]]
    assert [item["kind"] for item in preview["review_messages"]] == ["note", "draft"]
    assert all(item["author_type"] == "user" for item in preview["review_messages"])
    assert "hunter2" not in response.text
    assert "abc12345" not in response.text
    assert "supersecret" not in response.text
    assert "later-secret" not in response.text
    assert "[REDACTED]" in response.text
    assert preview["review_redactions_applied"] >= 2
    assert preview["redactions_applied"] >= preview["review_redactions_applied"]
    assert later_message["id"] not in {item["id"] for item in preview["review_messages"]}

    assert [item["id"] for item in preview["included_evidence"]] == [selected_evidence["id"]]
    assert [item["id"] for item in preview["context"]["evidence_summary"]] == [selected_evidence["id"]]
    assert later_evidence["id"] not in {item["id"] for item in preview["context"]["evidence_summary"]}
    assert later_evidence["id"] in {item["id"] for item in preview["excluded_evidence"]}
    assert client.get(f"/api/v1/projects/{project_id}/jobs").json() == []
    assert client.get(f"/api/v1/projects/{project_id}/diagnoses").json() == []

    frozen = client.get(f"/api/v1/projects/{project_id}/conversations/{conversation['id']}/context-versions/{version['id']}").json()
    assert frozen["snapshot"] == version["snapshot"]


def test_bridge_explicit_empty_evidence_and_serial_default_false(client: Any, project: Any) -> None:
    project_id = project["id"]
    symptom = _symptom(client, project_id)
    conversation = _conversation(client, project_id, "Empty evidence conversation")
    selected_message = _message(client, project_id, conversation["id"], "Only this frozen note is selected.")
    version = _context_version(client, project_id, conversation["id"], [selected_message["id"]], [])
    later_evidence = _text_evidence(client, project_id, "unselected-evidence", b"must not become selected")

    factory = get_session_factory()
    with factory() as db:
        session = SerialSession(project_id=project_id, port="FAKE-ESP32", baud_rate=115200, status="active")
        db.add(session)
        db.flush()
        db.add(SerialEntry(session_id=session.id, content="BOOT OK"))
        db.commit()

    default_response = _bridge(client, project_id, conversation["id"], version["id"], symptom["id"])
    assert default_response.status_code == 200, default_response.text
    default_preview = default_response.json()
    assert default_preview["include_serial"] is False
    assert default_preview["serial_line_count"] == 0
    assert default_preview["context"]["serial_excerpt"] == []
    assert default_preview["included_evidence"] == []
    assert default_preview["context"]["evidence_summary"] == []
    assert later_evidence["id"] not in {item["id"] for item in default_preview["context"]["evidence_summary"]}
    assert later_evidence["id"] in {item["id"] for item in default_preview["excluded_evidence"]}

    serial_response = _bridge(
        client,
        project_id,
        conversation["id"],
        version["id"],
        symptom["id"],
        include_serial=True,
    )
    assert serial_response.status_code == 200, serial_response.text
    serial_preview = serial_response.json()
    assert serial_preview["include_serial"] is True
    assert serial_preview["serial_line_count"] == 1
    assert serial_preview["context"]["serial_excerpt"] == ["BOOT OK"]
    assert serial_preview["preview_digest"] != default_preview["preview_digest"]


def test_bridge_rejects_wrong_scope_archived_project_and_invalid_requests(client: Any, project: Any) -> None:
    project_id = project["id"]
    symptom = _symptom(client, project_id)
    conversation = _conversation(client, project_id)
    message = _message(client, project_id, conversation["id"], "Scoped note.")
    evidence = _text_evidence(client, project_id, "scoped evidence")
    version = _context_version(client, project_id, conversation["id"], [message["id"]], [evidence["id"]])

    other_project = _create_project(client, "Other Bridge Fixture")
    other_conversation = _conversation(client, other_project["id"], "Other conversation")
    other_symptom = _symptom(client, other_project["id"], "Other project symptom.")
    note_observation = client.post(
        f"/api/v1/projects/{project_id}/observations",
        json={"type": "note", "content": "Not a symptom."},
    ).json()

    assert _bridge(client, other_project["id"], conversation["id"], version["id"], symptom["id"]).status_code == 404
    assert _bridge(client, project_id, other_conversation["id"], version["id"], symptom["id"]).status_code == 404
    assert _bridge(client, other_project["id"], other_conversation["id"], version["id"], other_symptom["id"]).status_code == 404

    path = _bridge_path(project_id, conversation["id"], version["id"])
    assert client.post(path, json={}).status_code == 422
    assert client.post(path, json={"symptom_observation_id": True}).status_code == 422
    assert client.post(path, json={"symptom_observation_id": note_observation["id"]}).status_code == 409
    assert client.post(path, json={"symptom_observation_id": other_symptom["id"]}).status_code == 409
    for extra in (
        {"included_evidence_ids": []},
        {"evidence_ids": []},
        {"approved_for_cloud": True},
        {"preview_digest": "0" * 64},
        {"request_id": "synthetic-request-id-0001"},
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

    assert client.delete(f"/api/v1/projects/{project_id}").status_code == 204
    assert client.post(path, json={"symptom_observation_id": symptom["id"]}).status_code == 404


def test_bridge_refuses_deleted_unflagged_and_tampered_references(client: Any, project: Any) -> None:
    project_id = project["id"]
    symptom = _symptom(client, project_id)
    conversation = _conversation(client, project_id)

    deleted_message = _message(client, project_id, conversation["id"], "Deleted evidence message.")
    deleted_evidence = _text_evidence(client, project_id, "deleted-evidence")
    deleted_version = _context_version(
        client,
        project_id,
        conversation["id"],
        [deleted_message["id"]],
        [deleted_evidence["id"]],
    )
    assert client.delete(f"/api/v1/evidence/{deleted_evidence['id']}").status_code == 204
    deleted = _bridge(client, project_id, conversation["id"], deleted_version["id"], symptom["id"])
    assert deleted.status_code == 409 and "deleted" in deleted.json()["detail"]

    unflagged_message = _message(client, project_id, conversation["id"], "Unflagged evidence message.")
    unflagged_evidence = _text_evidence(client, project_id, "unflagged-evidence")
    unflagged_version = _context_version(
        client,
        project_id,
        conversation["id"],
        [unflagged_message["id"]],
        [unflagged_evidence["id"]],
    )
    assert client.patch(f"/api/v1/evidence/{unflagged_evidence['id']}", json={"include_in_ai_context": False}).status_code == 200
    unflagged = _bridge(client, project_id, conversation["id"], unflagged_version["id"], symptom["id"])
    assert unflagged.status_code == 409 and "not silently omitted" in unflagged.json()["detail"]

    tampered_message = _message(client, project_id, conversation["id"], "Tampered message original.")
    tampered_evidence = _text_evidence(client, project_id, "tampered-evidence")
    tampered_version = _context_version(
        client,
        project_id,
        conversation["id"],
        [tampered_message["id"]],
        [tampered_evidence["id"]],
    )
    with sqlite3.connect(database_path(get_settings())) as db:
        db.execute("UPDATE messages SET content = ? WHERE id = ?", ("Tampered message changed.", tampered_message["id"]))
    message_tamper = _bridge(client, project_id, conversation["id"], tampered_version["id"], symptom["id"])
    assert message_tamper.status_code == 409 and "message" in message_tamper.json()["detail"]

    digest_message = _message(client, project_id, conversation["id"], "Digest tamper message.")
    digest_evidence = _text_evidence(client, project_id, "digest-evidence")
    digest_version = _context_version(
        client,
        project_id,
        conversation["id"],
        [digest_message["id"]],
        [digest_evidence["id"]],
    )
    with sqlite3.connect(database_path(get_settings())) as db:
        db.execute("UPDATE context_versions SET digest = ? WHERE id = ?", ("0" * 64, digest_version["id"]))
    digest_tamper = _bridge(client, project_id, conversation["id"], digest_version["id"], symptom["id"])
    assert digest_tamper.status_code == 409 and "digest" in digest_tamper.json()["detail"]

    checksum_message = _message(client, project_id, conversation["id"], "Checksum tamper message.")
    checksum_evidence = _text_evidence(client, project_id, "checksum-evidence")
    checksum_version = _context_version(
        client,
        project_id,
        conversation["id"],
        [checksum_message["id"]],
        [checksum_evidence["id"]],
    )
    snapshot = json.loads(_canonical(checksum_version["snapshot"]))
    snapshot["evidence"][0]["checksum"] = "f" * 64
    canonical = _canonical(snapshot)
    with sqlite3.connect(database_path(get_settings())) as db:
        db.execute(
            "UPDATE context_versions SET snapshot_json = ?, digest = ? WHERE id = ?",
            (canonical, hashlib.sha256(canonical.encode("utf-8")).hexdigest(), checksum_version["id"]),
        )
    checksum_tamper = _bridge(client, project_id, conversation["id"], checksum_version["id"], symptom["id"])
    assert checksum_tamper.status_code == 409 and "checksum" in checksum_tamper.json()["detail"]

    assert client.get(f"/api/v1/projects/{project_id}/jobs").json() == []
    assert client.get(f"/api/v1/projects/{project_id}/diagnoses").json() == []


def test_bridge_rejects_tampered_snapshot_scope_and_cross_scope_references(client: Any, project: Any) -> None:
    project_id = project["id"]
    symptom = _symptom(client, project_id)
    conversation = _conversation(client, project_id, "Primary conversation")
    sibling_conversation = _conversation(client, project_id, "Sibling conversation")
    message = _message(client, project_id, conversation["id"], "Primary scoped note.")
    evidence = _text_evidence(client, project_id, "primary-scope-evidence")
    version = _context_version(client, project_id, conversation["id"], [message["id"]], [evidence["id"]])

    sibling_message = _message(client, project_id, sibling_conversation["id"], "Sibling scoped note.")
    other_project = _create_project(client, "Cross Scope Fixture")
    other_evidence = _text_evidence(client, other_project["id"], "other-scope-evidence")
    original_snapshot = version["snapshot"]

    mutations = [
        ("project", lambda snapshot: snapshot.update(project_id=other_project["id"]), "project conversation"),
        ("conversation", lambda snapshot: snapshot.update(conversation_id=sibling_conversation["id"]), "project conversation"),
        (
            "message",
            lambda snapshot: snapshot["messages"][0].update(id=sibling_message["id"], content=sibling_message["content"]),
            "message",
        ),
        (
            "evidence",
            lambda snapshot: snapshot["evidence"][0].update(id=other_evidence["id"], checksum=other_evidence["checksum"]),
            "belongs to this project",
        ),
        ("missing evidence", lambda snapshot: snapshot["evidence"][0].update(id=999_999), "no longer available"),
        ("schema", lambda snapshot: snapshot.update(schema_version=2), "project conversation"),
        (
            "message order",
            lambda snapshot: snapshot.update(messages=list(reversed(snapshot["messages"]))),
            "integrity",
        ),
    ]
    # The order case needs two selected messages; build a second version for it.
    extra_message = _message(client, project_id, conversation["id"], "Second ordered note.")
    two_message_version = _context_version(
        client,
        project_id,
        conversation["id"],
        [message["id"], extra_message["id"]],
        [evidence["id"]],
    )

    for label, mutate, expected_detail in mutations:
        if label == "message order":
            snapshot = json.loads(_canonical(two_message_version["snapshot"]))
            mutate(snapshot)
            version_id = two_message_version["id"]
        else:
            snapshot = json.loads(_canonical(original_snapshot))
            mutate(snapshot)
            version_id = version["id"]
        canonical = _canonical(snapshot)
        with sqlite3.connect(database_path(get_settings())) as db:
            db.execute(
                "UPDATE context_versions SET snapshot_json = ?, digest = ? WHERE id = ?",
                (canonical, hashlib.sha256(canonical.encode("utf-8")).hexdigest(), version_id),
            )
        response = _bridge(client, project_id, conversation["id"], version_id, symptom["id"])
        assert response.status_code == 409, (label, response.text)
        assert expected_detail in response.json()["detail"].lower(), (label, response.json()["detail"])

    assert client.get(f"/api/v1/projects/{project_id}/jobs").json() == []
    assert client.get(f"/api/v1/projects/{project_id}/diagnoses").json() == []
    assert client.get(f"/api/v1/projects/{other_project['id']}/jobs").json() == []
    assert client.get(f"/api/v1/projects/{other_project['id']}/diagnoses").json() == []


def test_bridge_refuses_changed_image_bytes_and_image_budget_omission(client: Any, project: Any) -> None:
    project_id = project["id"]
    symptom = _symptom(client, project_id)
    conversation = _conversation(client, project_id, "Image conversation")
    message = _message(client, project_id, conversation["id"], "Selected image note.")
    photo = _image_evidence(client, project_id, "selected-photo")
    version = _context_version(client, project_id, conversation["id"], [message["id"]], [photo["id"]])

    ok = _bridge(client, project_id, conversation["id"], version["id"], symptom["id"])
    assert ok.status_code == 200, ok.text
    assert ok.json()["image_count"] == 1
    assert ok.json()["image_bytes"] == len(_png())

    Path(photo["file_path"]).write_bytes(_png() + b"tampered")
    changed = _bridge(client, project_id, conversation["id"], version["id"], symptom["id"])
    assert changed.status_code == 409
    assert "image" in changed.json()["detail"].lower()

    Path(photo["file_path"]).unlink()
    missing = _bridge(client, project_id, conversation["id"], version["id"], symptom["id"])
    assert missing.status_code == 409
    assert "could not be read" in missing.json()["detail"].lower()

    other_project = _create_project(client, "Image Budget Fixture")
    other_symptom = _symptom(client, other_project["id"], "Five images symptom.")
    other_conversation = _conversation(client, other_project["id"], "Image budget conversation")
    budget_message = _message(client, other_project["id"], other_conversation["id"], "Five images selected.")
    images = [_image_evidence(client, other_project["id"], f"budget-photo-{index}", index) for index in range(5)]
    budget_version = _context_version(
        client,
        other_project["id"],
        other_conversation["id"],
        [budget_message["id"]],
        [item["id"] for item in images],
    )
    omitted = _bridge(client, other_project["id"], other_conversation["id"], budget_version["id"], other_symptom["id"])
    assert omitted.status_code == 409
    assert "image" in omitted.json()["detail"].lower()
    assert client.get(f"/api/v1/projects/{other_project['id']}/jobs").json() == []
    assert client.get(f"/api/v1/projects/{other_project['id']}/diagnoses").json() == []


def test_bridge_refuses_changed_nonimage_file_before_using_extracted_text(client: Any, project: Any) -> None:
    project_id = project["id"]
    symptom = _symptom(client, project_id)
    conversation = _conversation(client, project_id)
    message = _message(client, project_id, conversation["id"])
    evidence = _text_evidence(client, project_id, "local-text")
    version = _context_version(client, project_id, conversation["id"], [message["id"]], [evidence["id"]])
    assert _bridge(client, project_id, conversation["id"], version["id"], symptom["id"]).status_code == 200
    Path(evidence["file_path"]).write_bytes(b"Changed synthetic evidence.")
    response = _bridge(client, project_id, conversation["id"], version["id"], symptom["id"])
    assert response.status_code == 409
    assert "changed after upload" in response.json()["detail"]
    assert client.get(f"/api/v1/projects/{project_id}/jobs").json() == []


def test_bridge_is_local_only_and_digest_cannot_approve_normal_diagnosis(client: Any, project: Any) -> None:
    project_id = project["id"]
    symptom = _symptom(client, project_id)
    conversation = _conversation(client, project_id, "Consent boundary conversation")
    message = _message(client, project_id, conversation["id"], "Local review note.")
    evidence = _text_evidence(client, project_id, "consent-evidence")
    version = _context_version(client, project_id, conversation["id"], [message["id"]], [evidence["id"]])

    settings = get_settings()
    previous_provider = settings.ai_provider
    provider = NoCallProvider()
    diagnosis_service.set_provider_for_tests(provider)
    settings.ai_provider = "anthropic"
    try:
        timeline_before = client.get(f"/api/v1/projects/{project_id}/timeline").json()
        project_before = client.get(f"/api/v1/projects/{project_id}").json()
        bridge = _bridge(client, project_id, conversation["id"], version["id"], symptom["id"])
        assert bridge.status_code == 200, bridge.text
        preview = bridge.json()
        assert preview["local_only"] is True
        assert preview["consent_for_diagnosis"] is False
        assert preview["submission_allowed"] is False
        assert preview["transmission_required"] is True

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
        assert normal_preview["preview_digest"] != preview["preview_digest"]
        assert preview["context"] == normal_preview["context"]
        assert preview["provider"] == normal_preview["provider"]
        assert preview["model"] == normal_preview["model"]
        assert preview["context_limit_characters"] == normal_preview["context_limit_characters"]

        request_payload = {
            "symptom_observation_id": symptom["id"],
            "included_evidence_ids": [evidence["id"]],
            "include_serial": False,
            "approved_for_cloud": True,
            "preview_digest": preview["preview_digest"],
        }
        rejected = client.post(f"/api/v1/projects/{project_id}/diagnoses", json=request_payload)
        assert rejected.status_code == 409
        rejected_job = client.post(f"/api/v1/projects/{project_id}/diagnosis-jobs", json=request_payload)
        assert rejected_job.status_code == 409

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
        diagnosis_service.set_provider_for_tests(None)


def test_bridge_preview_changes_with_relevant_state_not_unselected_messages(client: Any, project: Any) -> None:
    project_id = project["id"]
    symptom = _symptom(client, project_id, "Original explicit symptom.")
    conversation = _conversation(client, project_id, "State change conversation")
    message = _message(client, project_id, conversation["id"], "Frozen selected note.")
    evidence = _text_evidence(client, project_id, "state-evidence")
    version = _context_version(client, project_id, conversation["id"], [message["id"]], [evidence["id"]])

    baseline_response = _bridge(client, project_id, conversation["id"], version["id"], symptom["id"])
    assert baseline_response.status_code == 200, baseline_response.text
    baseline = baseline_response.json()

    _message(client, project_id, conversation["id"], "Newer unselected note should not alter frozen selection.")
    same_response = _bridge(client, project_id, conversation["id"], version["id"], symptom["id"])
    assert same_response.status_code == 200, same_response.text
    same = same_response.json()
    assert same["preview_digest"] == baseline["preview_digest"]
    assert same["review_messages"] == baseline["review_messages"]

    second_symptom = _symptom(client, project_id, "Different explicit symptom.")
    symptom_response = _bridge(client, project_id, conversation["id"], version["id"], second_symptom["id"])
    assert symptom_response.status_code == 200, symptom_response.text
    symptom_changed = symptom_response.json()
    assert symptom_changed["context"]["symptom"] == "Different explicit symptom."
    assert symptom_changed["preview_digest"] != baseline["preview_digest"]

    settings = get_settings()
    previous_provider = settings.ai_provider
    previous_openai_model = settings.openai_model
    try:
        settings.ai_provider = "openai"
        first_provider = _bridge(client, project_id, conversation["id"], version["id"], second_symptom["id"]).json()
        settings.openai_model = "synthetic-other-model"
        second_provider = _bridge(client, project_id, conversation["id"], version["id"], second_symptom["id"]).json()
        assert first_provider["provider"] == "openai"
        assert first_provider["model"] == previous_openai_model
        assert second_provider["model"] == "synthetic-other-model"
        assert first_provider["preview_digest"] != second_provider["preview_digest"]
        assert first_provider["preview_digest"] != symptom_changed["preview_digest"]
    finally:
        settings.ai_provider = previous_provider
        settings.openai_model = previous_openai_model

    updated_project = client.patch(f"/api/v1/projects/{project_id}", json={"description": "Relevant revision change."})
    assert updated_project.status_code == 200, updated_project.text
    revision_changed = _bridge(client, project_id, conversation["id"], version["id"], second_symptom["id"])
    assert revision_changed.status_code == 200, revision_changed.text
    assert revision_changed.json()["preview_digest"] != symptom_changed["preview_digest"]
    assert revision_changed.json()["review_messages"] == baseline["review_messages"]
