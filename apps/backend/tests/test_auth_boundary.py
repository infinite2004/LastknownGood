"""Phase 3 per-launch HTTP/WebSocket and origin boundary tests."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest
from starlette.websockets import WebSocketDisconnect

from app.core.config import get_settings


def _token() -> str:
    token = get_settings().launch_token
    assert token is not None
    return token.get_secret_value()


def test_health_is_unauthenticated_and_minimal(client) -> None:
    response = client.get("/api/v1/health", headers={"Authorization": ""})
    assert response.status_code == 200
    assert set(response.json()) == {"status", "app", "ready"}


def test_missing_http_token_is_rejected(client) -> None:
    response = client.get("/api/v1/boards", headers={"Authorization": ""})
    assert response.status_code == 401
    assert response.json()["code"] == "unauthorized"
    assert response.headers["www-authenticate"] == "Bearer"


def test_invalid_http_token_is_rejected(client) -> None:
    response = client.get("/api/v1/boards", headers={"Authorization": f"Bearer {'0' * 64}"})
    assert response.status_code == 401


def test_valid_http_token_is_accepted(client) -> None:
    response = client.get("/api/v1/boards", headers={"Authorization": f"Bearer {_token()}"})
    assert response.status_code == 200


def test_disallowed_origin_is_rejected_even_with_valid_token(client) -> None:
    response = client.get(
        "/api/v1/boards",
        headers={"Authorization": f"Bearer {_token()}", "Origin": "https://attacker.example"},
    )
    assert response.status_code == 403
    assert response.json()["code"] == "origin_not_allowed"


def test_allowed_origin_receives_cors_headers(client) -> None:
    response = client.get(
        "/api/v1/boards",
        headers={"Authorization": f"Bearer {_token()}", "Origin": "tauri://localhost"},
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "tauri://localhost"


def test_unauthorized_websocket_is_rejected(client, project) -> None:
    with pytest.raises(WebSocketDisconnect) as raised, client.websocket_connect(f"/api/v1/ws/projects/{project['id']}/serial"):
        pass
    assert raised.value.code == 4401


def test_invalid_websocket_token_is_rejected(client, project) -> None:
    with (
        pytest.raises(WebSocketDisconnect) as raised,
        client.websocket_connect(
            f"/api/v1/ws/projects/{project['id']}/serial",
            subprotocols=["lkg-auth", "invalid-token-that-is-long-enough-to-test"],
        ),
    ):
        pass
    assert raised.value.code == 4401


def test_authorized_websocket_handshake_is_accepted(client, project) -> None:
    with client.websocket_connect(
        f"/api/v1/ws/projects/{project['id']}/serial",
        subprotocols=["lkg-auth", _token()],
    ) as websocket:
        assert websocket.accepted_subprotocol == "lkg-auth"


def test_launch_token_is_scrubbed_from_logs_and_not_persisted(client, tmp_path: Path) -> None:
    token = _token()
    logging.getLogger("app.auth-test").warning("Authorization: Bearer %s", token)
    for handler in logging.getLogger().handlers:
        handler.flush()

    log = (tmp_path / "logs" / "backend.log").read_text(encoding="utf-8")
    assert token not in log
    assert "[REDACTED]" in log
    for path in tmp_path.rglob("*"):
        if path.is_file():
            assert token.encode() not in path.read_bytes(), f"launch token persisted in {path}"
