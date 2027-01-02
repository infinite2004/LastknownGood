"""Persistent local assistant storage slice: conversations, append-only user messages and frozen context versions."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any

from app.core.config import Settings, get_settings
from app.core.paths import ensure_data_dirs
from app.db.migrations import database_path, prepare_database
from app.services import full_recovery as recovery


def _settings(root: Path) -> Settings:
    return Settings(data_dir=root, seed_demo_project=False)


def _create_project(client: Any, name: str = "Assistant Fixture") -> dict[str, Any]:
    boards = client.get("/api/v1/boards").json()
    board = next(item for item in boards if item["key"] == "esp32-s3")
    response = client.post(
        "/api/v1/projects",
        json={"name": name, "board_profile_id": board["id"], "power_source": "USB", "baud_rate": 115200},
    )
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
    content: str = "Synthetic local note.",
    kind: str = "note",
) -> dict[str, Any]:
    response = client.post(
        f"/api/v1/projects/{project_id}/conversations/{conversation_id}/messages",
        json={"kind": kind, "content": content},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _evidence(
    client: Any,
    project_id: int,
    title: str = "Synthetic log",
    content: bytes = b"synthetic evidence bytes",
) -> dict[str, Any]:
    response = client.post(
        f"/api/v1/projects/{project_id}/evidence",
        data={"type": "notes", "title": title},
        files={"file": (f"{title}.txt", content, "text/plain")},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _context_version(
    client: Any,
    project_id: int,
    conversation_id: int,
    message_ids: list[int],
    evidence_ids: list[int] | None = None,
) -> Any:
    return client.post(
        f"/api/v1/projects/{project_id}/conversations/{conversation_id}/context-versions",
        json={"message_ids": message_ids, "evidence_ids": evidence_ids or []},
    )


def _canonical(snapshot: dict[str, Any]) -> str:
    return json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _seed_minimal_project(settings: Settings, name: str = "Recovery Fixture") -> Path:
    ensure_data_dirs(settings)
    prepare_database(settings)
    path = database_path(settings)
    with sqlite3.connect(path) as connection:
        connection.execute(
            "INSERT INTO projects (name,status,workflow_state,revision,created_at,updated_at) "
            "VALUES (?,'setup','project_ready',1,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)",
            (name,),
        )
        connection.execute(
            "INSERT INTO evidence (project_id,type,title,source,include_in_ai_context,extraction_status,created_at) "
            "VALUES (1,'notes','Synthetic note','user',1,'complete',CURRENT_TIMESTAMP)"
        )
    return path


def test_conversation_message_and_frozen_context_round_trip_without_provider_calls(client: Any, project: Any) -> None:
    project_id = project["id"]
    evidence = _evidence(client, project_id)
    conversation = _conversation(client, project_id)
    assert conversation["project_id"] == project_id
    assert [item["id"] for item in client.get(f"/api/v1/projects/{project_id}/conversations").json()] == [conversation["id"]]

    note = _message(client, project_id, conversation["id"], "Symptom: synthetic display stays busy.", "note")
    draft = _message(client, project_id, conversation["id"], "Draft: inspect pin 25 before any test.", "draft")
    assert note["author_type"] == "user" and draft["author_type"] == "user"
    assert note["kind"] == "note" and draft["kind"] == "draft"
    listed = client.get(f"/api/v1/projects/{project_id}/conversations/{conversation['id']}/messages").json()
    assert [item["id"] for item in listed] == [note["id"], draft["id"]]
    assert [item["author_type"] for item in listed] == ["user", "user"]

    settings = get_settings()
    previous_provider = settings.ai_provider
    settings.ai_provider = "anthropic"  # no provider request is allowed in this slice
    try:
        response = _context_version(
            client,
            project_id,
            conversation["id"],
            [draft["id"], note["id"]],
            [evidence["id"]],
        )
    finally:
        settings.ai_provider = previous_provider
    assert response.status_code == 201, response.text
    version = response.json()
    snapshot = version["snapshot"]
    assert snapshot == {
        "schema_version": 1,
        "project_id": project_id,
        "conversation_id": conversation["id"],
        "messages": [
            {"id": note["id"], "kind": "note", "author_type": "user", "content": note["content"]},
            {"id": draft["id"], "kind": "draft", "author_type": "user", "content": draft["content"]},
        ],
        "evidence": [{"id": evidence["id"], "checksum": evidence["checksum"]}],
    }
    assert version["digest"] == hashlib.sha256(_canonical(snapshot).encode("utf-8")).hexdigest()
    serialized = json.dumps(snapshot)
    assert evidence["file_path"] not in serialized
    assert "synthetic evidence bytes" not in serialized
    assert "file_path" not in serialized and "extracted_text" not in serialized
    assert client.get(f"/api/v1/projects/{project_id}/jobs").json() == []

    listed_versions = client.get(f"/api/v1/projects/{project_id}/conversations/{conversation['id']}/context-versions").json()
    assert [item["id"] for item in listed_versions] == [version["id"]]
    fetched = client.get(f"/api/v1/projects/{project_id}/conversations/{conversation['id']}/context-versions/{version['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["snapshot"] == snapshot and fetched.json()["digest"] == version["digest"]


def test_frozen_context_version_is_immutable_after_tombstone_and_new_messages(client: Any, project: Any) -> None:
    project_id = project["id"]
    evidence = _evidence(client, project_id, "Historical proof")
    conversation = _conversation(client, project_id)
    first = _message(client, project_id, conversation["id"], "Original selected note.")
    created = _context_version(client, project_id, conversation["id"], [first["id"]], [evidence["id"]])
    assert created.status_code == 201, created.text
    frozen = created.json()

    second = _message(client, project_id, conversation["id"], "Later unselected note.")
    assert client.delete(f"/api/v1/evidence/{evidence['id']}").status_code == 204
    assert client.get(f"/api/v1/evidence/{evidence['id']}/content").status_code == 410

    read = client.get(f"/api/v1/projects/{project_id}/conversations/{conversation['id']}/context-versions/{frozen['id']}")
    assert read.status_code == 200
    assert read.json()["snapshot"] == frozen["snapshot"]
    assert read.json()["digest"] == frozen["digest"]
    assert read.json()["snapshot"]["evidence"] == [{"id": evidence["id"], "checksum": evidence["checksum"]}]
    assert [item["id"] for item in read.json()["snapshot"]["messages"]] == [first["id"]]

    newer = _context_version(client, project_id, conversation["id"], [second["id"]], [])
    assert newer.status_code == 201, newer.text
    assert [item["id"] for item in newer.json()["snapshot"]["messages"]] == [second["id"]]
    assert newer.json()["snapshot"]["evidence"] == []
    assert newer.json()["digest"] != frozen["digest"]
    assert (
        client.patch(
            f"/api/v1/projects/{project_id}/conversations/{conversation['id']}/context-versions/{frozen['id']}",
            json={"digest": "0" * 64},
        ).status_code
        == 405
    )
    assert (
        client.delete(f"/api/v1/projects/{project_id}/conversations/{conversation['id']}/context-versions/{frozen['id']}").status_code
        == 405
    )


def test_frozen_history_read_rejects_corrupt_digest_and_scope(client: Any, project: Any) -> None:
    pid = project["id"]
    conversation = _conversation(client, pid)
    note = _message(client, pid, conversation["id"], "Original immutable note.")
    created = _context_version(client, pid, conversation["id"], [note["id"]], []).json()
    path = f"/api/v1/projects/{pid}/conversations/{conversation['id']}/context-versions/{created['id']}"
    assert client.get(path).status_code == 200
    with sqlite3.connect(database_path(get_settings())) as db:
        db.execute("UPDATE context_versions SET digest = ? WHERE id = ?", ("0" * 64, created["id"]))
    rejected = client.get(path)
    assert rejected.status_code == 409 and "digest" in rejected.json()["detail"].lower()
    assert "Original immutable note" not in rejected.text
    snapshot = {**created["snapshot"], "project_id": pid + 1}
    canonical = json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    with sqlite3.connect(database_path(get_settings())) as db:
        db.execute(
            "UPDATE context_versions SET snapshot_json = ?, digest = ? WHERE id = ?",
            (canonical, hashlib.sha256(canonical.encode()).hexdigest(), created["id"]),
        )
    rejected = client.get(path)
    assert rejected.status_code == 409 and "project conversation" in rejected.json()["detail"].lower()
    assert "Original immutable note" not in rejected.text


def test_cross_project_and_cross_conversation_references_rejected(client: Any, project: Any) -> None:
    first_project = project["id"]
    second_project = _create_project(client, "Other Fixture")["id"]
    first_conversation = _conversation(client, first_project, "First conversation")
    sibling_conversation = _conversation(client, first_project, "Sibling conversation")
    other_conversation = _conversation(client, second_project, "Other project conversation")
    first_message = _message(client, first_project, first_conversation["id"], "First project note.")
    sibling_message = _message(client, first_project, sibling_conversation["id"], "Sibling note.")
    other_message = _message(client, second_project, other_conversation["id"], "Other project note.")
    first_evidence = _evidence(client, first_project, "First project evidence")
    other_evidence = _evidence(client, second_project, "Other project evidence")

    assert client.get(f"/api/v1/projects/{first_project}/conversations/{other_conversation['id']}/messages").status_code == 404
    assert (
        client.post(
            f"/api/v1/projects/{first_project}/conversations/{other_conversation['id']}/messages",
            json={"kind": "note", "content": "Cross-project append"},
        ).status_code
        == 404
    )
    assert client.get(f"/api/v1/projects/{first_project}/conversations/{other_conversation['id']}/context-versions").status_code == 404
    assert _context_version(client, first_project, other_conversation["id"], [other_message["id"]]).status_code == 404
    assert _context_version(client, first_project, first_conversation["id"], [other_message["id"]]).status_code == 422
    assert _context_version(client, first_project, first_conversation["id"], [sibling_message["id"]]).status_code == 422
    assert (
        _context_version(client, first_project, first_conversation["id"], [first_message["id"]], [other_evidence["id"]]).status_code == 422
    )
    assert (
        _context_version(
            client,
            first_project,
            first_conversation["id"],
            [first_message["id"], sibling_message["id"]],
            [first_evidence["id"]],
        ).status_code
        == 422
    )

    valid = _context_version(client, first_project, first_conversation["id"], [first_message["id"]], [first_evidence["id"]])
    assert valid.status_code == 201, valid.text
    version_id = valid.json()["id"]
    assert (
        client.get(f"/api/v1/projects/{first_project}/conversations/{sibling_conversation['id']}/context-versions/{version_id}").status_code
        == 404
    )
    assert (
        client.get(f"/api/v1/projects/{second_project}/conversations/{other_conversation['id']}/context-versions/{version_id}").status_code
        == 404
    )
    first_conversations = client.get(f"/api/v1/projects/{first_project}/conversations").json()
    assert other_conversation["id"] not in {item["id"] for item in first_conversations}
    first_messages = client.get(f"/api/v1/projects/{first_project}/conversations/{first_conversation['id']}/messages").json()
    assert {item["id"] for item in first_messages} == {first_message["id"]}


def test_archived_project_rejects_all_assistant_operations(client: Any, project: Any) -> None:
    project_id = project["id"]
    conversation = _conversation(client, project_id)
    message = _message(client, project_id, conversation["id"])
    evidence = _evidence(client, project_id)
    version = _context_version(client, project_id, conversation["id"], [message["id"]], [evidence["id"]]).json()
    assert client.delete(f"/api/v1/projects/{project_id}").status_code == 204

    assert client.get(f"/api/v1/projects/{project_id}/conversations").status_code == 404
    assert client.post(f"/api/v1/projects/{project_id}/conversations", json={"title": "Blocked"}).status_code == 404
    messages_path = f"/api/v1/projects/{project_id}/conversations/{conversation['id']}/messages"
    assert client.get(messages_path).status_code == 404
    assert client.post(messages_path, json={"kind": "note", "content": "Blocked"}).status_code == 404
    versions_path = f"/api/v1/projects/{project_id}/conversations/{conversation['id']}/context-versions"
    assert client.get(versions_path).status_code == 404
    assert client.post(versions_path, json={"message_ids": [message["id"]]}).status_code == 404
    assert client.get(f"{versions_path}/{version['id']}").status_code == 404


def test_invalid_and_oversize_assistant_requests_are_rejected(client: Any, project: Any) -> None:
    project_id = project["id"]
    conversations_path = f"/api/v1/projects/{project_id}/conversations"
    for payload in ({}, {"title": ""}, {"title": "   "}, {"title": "x" * 201}, {"title": None}):
        assert client.post(conversations_path, json=payload).status_code == 422

    conversation = _conversation(client, project_id)
    messages_path = f"/api/v1/projects/{project_id}/conversations/{conversation['id']}/messages"
    for payload in (
        {},
        {"content": ""},
        {"content": "   "},
        {"content": "x" * 8_001},
        {"kind": "note"},
        {"kind": "assistant", "content": "Pretend reply"},
        {"kind": "reply", "content": "Pretend reply"},
        {"kind": "note", "content": "x" * 8_001},
        {"kind": "note", "content": 42},
    ):
        assert client.post(messages_path, json=payload).status_code == 422
    boundary = client.post(messages_path, json={"kind": "draft", "content": "x" * 8_000})
    assert boundary.status_code == 201, boundary.text
    message = boundary.json()
    evidence = _evidence(client, project_id)
    versions_path = f"/api/v1/projects/{project_id}/conversations/{conversation['id']}/context-versions"
    for payload in (
        {},
        {"message_ids": []},
        {"message_ids": [message["id"]], "evidence_ids": [0]},
        {"message_ids": [message["id"]], "evidence_ids": ["1"]},
        {"message_ids": [True]},
        {"message_ids": [0]},
        {"message_ids": list(range(1, 102))},
        {"message_ids": [message["id"]], "evidence_ids": list(range(1, 22))},
        {"message_ids": [message["id"], message["id"]]},
        {"message_ids": [message["id"]], "evidence_ids": [evidence["id"], evidence["id"]]},
        {"message_ids": [999_999]},
        {"message_ids": [message["id"]], "evidence_ids": [999_999]},
    ):
        assert client.post(versions_path, json=payload).status_code == 422, payload
    assert client.get(f"{conversations_path}?limit=0").status_code == 422
    assert client.get(f"{conversations_path}?limit=201").status_code == 422
    assert client.get(f"{messages_path}?limit=0").status_code == 422
    assert client.get(f"{messages_path}?limit=501").status_code == 422
    assert client.get(f"{versions_path}?limit=0").status_code == 422
    assert client.get(f"{versions_path}?limit=201").status_code == 422
    assert client.get(versions_path).json() == []


def test_assistant_routes_require_launch_auth_and_allowed_origin(client: Any, project: Any) -> None:
    project_id = project["id"]
    conversation = _conversation(client, project_id)
    message = _message(client, project_id, conversation["id"])
    version = _context_version(client, project_id, conversation["id"], [message["id"]]).json()
    paths = [
        ("get", f"/api/v1/projects/{project_id}/conversations", None),
        ("post", f"/api/v1/projects/{project_id}/conversations", {"title": "No auth"}),
        ("get", f"/api/v1/projects/{project_id}/conversations/{conversation['id']}/messages", None),
        (
            "post",
            f"/api/v1/projects/{project_id}/conversations/{conversation['id']}/messages",
            {"kind": "note", "content": "No auth"},
        ),
        ("get", f"/api/v1/projects/{project_id}/conversations/{conversation['id']}/context-versions", None),
        (
            "post",
            f"/api/v1/projects/{project_id}/conversations/{conversation['id']}/context-versions",
            {"message_ids": [message["id"]]},
        ),
        (
            "get",
            f"/api/v1/projects/{project_id}/conversations/{conversation['id']}/context-versions/{version['id']}",
            None,
        ),
    ]
    for method, path, payload in paths:
        unauthenticated = getattr(client, method)(path, headers={"Authorization": ""}, **({"json": payload} if payload else {}))
        assert unauthenticated.status_code == 401, (method, path)
        bad_origin = getattr(client, method)(
            path,
            headers={"Origin": "https://attacker.example"},
            **({"json": payload} if payload else {}),
        )
        assert bad_origin.status_code == 403, (method, path)


def test_preexisting_0008_database_migrates_additively_to_current_head(tmp_path: Path) -> None:
    settings = _settings(tmp_path / "migration-data")
    ensure_data_dirs(settings)
    first = prepare_database(settings)
    assert first.current_revision == "0010"
    path = database_path(settings)
    with sqlite3.connect(path) as connection:
        connection.execute(
            "INSERT INTO projects (name,status,workflow_state,revision,created_at,updated_at) "
            "VALUES ('Preserved project','setup','project_ready',1,CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)"
        )
        connection.execute(
            "INSERT INTO evidence (project_id,type,title,source,include_in_ai_context,extraction_status,created_at) "
            "VALUES (1,'notes','Preserved evidence','user',1,'complete',CURRENT_TIMESTAMP)"
        )
        connection.execute("DROP TABLE context_versions")
        connection.execute("DROP TABLE messages")
        connection.execute("DROP TABLE conversations")
        connection.execute("UPDATE alembic_version SET version_num='0008'")

    result = prepare_database(settings)

    assert result.previous_revision == "0008"
    assert result.current_revision == result.target_revision == "0010"
    assert result.migrated is True
    assert result.backup_path is not None and result.backup_path.parent.name == "pre-migration"
    with sqlite3.connect(path) as connection:
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"conversations", "messages", "context_versions"} <= tables
        assert connection.execute("SELECT name FROM projects").fetchone()[0] == "Preserved project"
        assert connection.execute("SELECT title FROM evidence").fetchone()[0] == "Preserved evidence"
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone()[0] == "0010"


def test_assistant_data_survives_full_export_import_round_trip(tmp_path: Path) -> None:
    source = _settings(tmp_path / "source")
    path = _seed_minimal_project(source)
    snapshot = {
        "schema_version": 1,
        "project_id": 1,
        "conversation_id": 1,
        "messages": [{"id": 1, "kind": "note", "author_type": "user", "content": "Recovery note"}],
        "evidence": [{"id": 1, "checksum": None}],
    }
    canonical = _canonical(snapshot)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    with sqlite3.connect(path) as connection:
        connection.execute(
            "INSERT INTO conversations (id,project_id,title,created_at) VALUES (1,1,'Recovery conversation',CURRENT_TIMESTAMP)"
        )
        connection.execute(
            "INSERT INTO messages (id,project_id,conversation_id,kind,author_type,content,created_at) "
            "VALUES (1,1,1,'note','user','Recovery note',CURRENT_TIMESTAMP)"
        )
        connection.execute(
            "INSERT INTO context_versions (id,project_id,conversation_id,digest,snapshot_json,created_at) "
            "VALUES (1,1,1,?,?,CURRENT_TIMESTAMP)",
            (digest, canonical),
        )

    archive = Path(recovery.export_full_data(source)["archive"])
    target = _settings(tmp_path / "target")
    ensure_data_dirs(target)
    prepare_database(target)
    imported = recovery.import_full_data(target, archive)

    assert imported["database_revision"] == "0010"
    with sqlite3.connect(database_path(target)) as connection:
        assert connection.execute("SELECT title FROM conversations").fetchone()[0] == "Recovery conversation"
        assert connection.execute("SELECT content FROM messages").fetchone()[0] == "Recovery note"
        restored = connection.execute("SELECT digest,snapshot_json FROM context_versions").fetchone()
    assert restored == (digest, canonical)
    assert "file_path" not in restored[1] and "extracted_text" not in restored[1]


def test_legacy_0008_export_imports_and_upgrades_to_current_head(tmp_path: Path) -> None:
    source = _settings(tmp_path / "legacy-source")
    path = _seed_minimal_project(source, "Preserved legacy project")
    with sqlite3.connect(path) as connection:
        connection.execute("DROP TABLE context_versions")
        connection.execute("DROP TABLE messages")
        connection.execute("DROP TABLE conversations")
        connection.execute("UPDATE alembic_version SET version_num='0008'")
    archive = Path(recovery.export_full_data(source)["archive"])
    assert recovery.verify_export(archive)["database_revision"] == "0008"

    target = _settings(tmp_path / "legacy-target")
    ensure_data_dirs(target)
    prepare_database(target)
    assert recovery.import_full_data(target, archive)["database_revision"] == "0010"
    with sqlite3.connect(database_path(target)) as connection:
        assert connection.execute("SELECT name FROM projects").fetchone()[0] == "Preserved legacy project"
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"conversations", "messages", "context_versions"} <= tables
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone()[0] == "0010"


def test_conversations_messages_and_frozen_context_survive_restart(tmp_path: Path, monkeypatch: Any) -> None:
    from fastapi.testclient import TestClient

    from app.core import config
    from app.main import create_app

    monkeypatch.setenv("LKG_DATA_DIR", str(tmp_path / "restart-data"))
    monkeypatch.setenv("LKG_SEED_DEMO_PROJECT", "false")
    config.get_settings.cache_clear()
    try:
        first_settings = config.get_settings()
        assert first_settings.launch_token is not None
        first_headers = {"Authorization": f"Bearer {first_settings.launch_token.get_secret_value()}"}
        with TestClient(create_app(), headers=first_headers) as first:
            project = _create_project(first, "Restart Fixture")
            conversation = _conversation(first, project["id"], "Restart conversation")
            message = _message(first, project["id"], conversation["id"], "Persisted local note.")
            evidence = _evidence(first, project["id"], "Restart evidence")
            created = _context_version(first, project["id"], conversation["id"], [message["id"]], [evidence["id"]])
            assert created.status_code == 201, created.text
            frozen = created.json()

        config.get_settings.cache_clear()
        second_settings = config.get_settings()
        assert second_settings.launch_token is not None
        second_headers = {"Authorization": f"Bearer {second_settings.launch_token.get_secret_value()}"}
        with TestClient(create_app(), headers=second_headers) as second:
            conversations = second.get(f"/api/v1/projects/{project['id']}/conversations").json()
            assert [item["id"] for item in conversations] == [conversation["id"]]
            messages = second.get(f"/api/v1/projects/{project['id']}/conversations/{conversation['id']}/messages").json()
            assert [item["content"] for item in messages] == ["Persisted local note."]
            fetched = second.get(f"/api/v1/projects/{project['id']}/conversations/{conversation['id']}/context-versions/{frozen['id']}")
            assert fetched.status_code == 200
            assert fetched.json()["snapshot"] == frozen["snapshot"]
            assert fetched.json()["digest"] == frozen["digest"]
    finally:
        config.get_settings.cache_clear()


def test_paginated_conversations_messages_and_snapshot_metadata(client: Any, project: Any) -> None:
    project_id = project["id"]
    first = _conversation(client, project_id, "First")
    second = _conversation(client, project_id, "Second")
    base = f"/api/v1/projects/{project_id}/conversations"
    assert [r["id"] for r in client.get(f"{base}?limit=1").json()] == [second["id"]]
    assert [r["id"] for r in client.get(f"{base}?limit=1&before_id={second['id']}").json()] == [first["id"]]
    message1 = _message(client, project_id, first["id"], "Old message")
    message2 = _message(client, project_id, first["id"], "New message")
    messages = f"{base}/{first['id']}/messages"
    assert [r["id"] for r in client.get(f"{messages}?limit=1").json()] == [message1["id"]]
    assert [r["id"] for r in client.get(f"{messages}?limit=1&after_id={message1['id']}").json()] == [message2["id"]]
    v1 = _context_version(client, project_id, first["id"], [message1["id"]]).json()
    v2 = _context_version(client, project_id, first["id"], [message2["id"]]).json()
    versions = f"{base}/{first['id']}/context-versions"
    recent = client.get(f"{versions}?limit=1").json()
    assert [r["id"] for r in recent] == [v2["id"]]
    assert "snapshot" not in recent[0]
    previous = client.get(f"{versions}?limit=1&before_id={v2['id']}").json()
    assert [r["id"] for r in previous] == [v1["id"]]
    assert client.get(f"{versions}/{v1['id']}").json()["snapshot"] == v1["snapshot"]


def test_context_version_serialized_size_is_bounded(client: Any, project: Any) -> None:
    project_id = project["id"]
    conversation = _conversation(client, project_id)
    ids = [_message(client, project_id, conversation["id"], "😀" * 8000)["id"] for _ in range(11)]
    result = _context_version(client, project_id, conversation["id"], ids)
    assert result.status_code == 422
    assert "size limit" in result.json()["detail"]


def test_preexisting_0009_receipts_migrate_without_losing_history(tmp_path: Path) -> None:
    settings = _settings(tmp_path / "old-receipts")
    path = _seed_minimal_project(settings)
    with sqlite3.connect(path) as connection:
        connection.execute("ALTER TABLE diagnosis_request_receipts DROP COLUMN reserved_job_id")
        connection.execute("ALTER TABLE diagnosis_request_receipts DROP COLUMN dispatch_claimed_at")
        connection.execute(
            "INSERT INTO diagnosis_request_receipts (request_key,project_id,context_digest,created_at) "
            "VALUES ('old-request',1,'old-digest',CURRENT_TIMESTAMP)"
        )
        connection.execute("UPDATE alembic_version SET version_num='0009'")
    prepared = prepare_database(settings)
    assert prepared.previous_revision == "0009" and prepared.current_revision == "0010"
    assert prepared.backup_path is not None
    with sqlite3.connect(path) as connection:
        assert connection.execute(
            "SELECT request_key,context_digest,reserved_job_id,dispatch_claimed_at FROM diagnosis_request_receipts"
        ).fetchone() == ("old-request", "old-digest", None, None)
