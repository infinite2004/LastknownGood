from __future__ import annotations

import json
import stat
from typing import Any

from app.core import secrets
from app.core.config import Settings, get_settings
from app.services.diagnosis import anthropic_provider, gemini_provider, openai_provider
from app.services.preferences import load_preferences, set_diagnosis_mode


def test_diagnosis_mode_is_explicit_and_persisted_privately(client: Any) -> None:
    initial = client.get("/api/v1/settings/ai")
    assert initial.status_code == 200
    assert initial.json()["mode"] == "offline_demo"
    assert initial.json()["health"] == "ready"

    changed = client.put("/api/v1/settings/ai/mode", json={"mode": "anthropic_cloud"})
    assert changed.status_code == 204
    current = client.get("/api/v1/settings/ai").json()
    assert current["mode"] == "anthropic_cloud"
    assert current["provider"] == "anthropic"
    assert current["health"] in {"ready", "configuration_required"}

    path = get_settings().data_dir / "settings" / "preferences.json"
    assert json.loads(path.read_text(encoding="utf-8")) == {"diagnosis_mode": "anthropic_cloud"}
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_invalid_diagnosis_mode_is_rejected(client: Any) -> None:
    response = client.put("/api/v1/settings/ai/mode", json={"mode": "silent_cloud"})
    assert response.status_code == 422


def test_provider_health_is_explicit_and_does_not_require_network_offline(client: Any, monkeypatch: Any) -> None:
    offline = client.post("/api/v1/settings/ai/health")
    assert offline.status_code == 200
    assert offline.json()["code"] == "offline_ready"

    monkeypatch.setattr(anthropic_provider, "get_api_key", lambda provider: None)
    client.put("/api/v1/settings/ai/mode", json={"mode": "anthropic_cloud"})
    cloud = client.post("/api/v1/settings/ai/health")
    assert cloud.status_code == 200
    assert cloud.json()["status"] == "unavailable"
    assert cloud.json()["code"] == "api_key_missing"


def test_persisted_mode_loads_on_next_launch(tmp_path: Any, monkeypatch: Any) -> None:
    monkeypatch.delenv("LKG_AI_PROVIDER", raising=False)
    first = Settings(data_dir=tmp_path, seed_demo_project=False)
    set_diagnosis_mode(first, "anthropic_cloud")
    restarted = Settings(data_dir=tmp_path, seed_demo_project=False)
    load_preferences(restarted)
    assert restarted.ai_provider == "anthropic"

    monkeypatch.setenv("LKG_AI_PROVIDER", "mock")
    overridden = Settings(data_dir=tmp_path, seed_demo_project=False)
    load_preferences(overridden)
    assert overridden.ai_provider == "mock"


def test_openai_and_gemini_modes_are_selectable(client: Any) -> None:
    for mode, provider, model in (
        ("openai_cloud", "openai", "gpt-5.6-sol"),
        ("gemini_cloud", "gemini", "gemini-3.6-flash"),
    ):
        response = client.put("/api/v1/settings/ai/mode", json={"mode": mode})
        assert response.status_code == 204
        current = client.get("/api/v1/settings/ai").json()
        assert current["mode"] == mode
        assert current["provider"] == provider
        assert current["model"] == model


def test_cloud_provider_health_reports_each_missing_key(client: Any, monkeypatch: Any) -> None:
    monkeypatch.setattr(openai_provider, "get_api_key", lambda provider: None)
    monkeypatch.setattr(gemini_provider, "get_api_key", lambda provider: None)
    for mode in ("openai_cloud", "gemini_cloud"):
        client.put("/api/v1/settings/ai/mode", json={"mode": mode})
        health = client.post("/api/v1/settings/ai/health").json()
        assert health["status"] == "unavailable"
        assert health["code"] == "api_key_missing"


def test_provider_keys_use_separate_environment_variables(monkeypatch: Any) -> None:
    monkeypatch.setattr(secrets, "_keyring", lambda: None)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "anthropic-key")
    monkeypatch.setenv("OPENAI_API_KEY", "openai-key")
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-key")
    assert secrets.get_api_key("anthropic") == "anthropic-key"
    assert secrets.get_api_key("openai") == "openai-key"
    assert secrets.get_api_key("gemini") == "gemini-key"
    assert secrets.api_key_status("openai")["source"] == "env"


def test_provider_requests_are_bound_to_reviewed_provider(client: Any, monkeypatch: Any) -> None:
    from app.api.routes import settings

    calls: list[str] = []
    monkeypatch.setattr(settings, "delete_api_key", lambda provider: calls.append(provider) or True)
    monkeypatch.setattr(settings, "set_api_key", lambda provider, value: calls.append(provider) or True)
    monkeypatch.setattr(settings, "api_key_status", lambda provider: {"source": "keychain"})
    client.put("/api/v1/settings/ai/mode", json={"mode": "openai_cloud"})
    assert client.delete("/api/v1/settings/ai/key").status_code == 405
    assert client.delete("/api/v1/settings/ai/key/anthropic").status_code == 409
    assert client.put("/api/v1/settings/ai/key", json={"api_key": "synthetic-only"}).status_code == 422
    assert client.put("/api/v1/settings/ai/key", json={"provider": "gemini", "api_key": "synthetic-only"}).status_code == 409
    assert client.post("/api/v1/settings/ai/health?expected_provider=gemini").status_code == 409
    assert not calls
    assert client.delete("/api/v1/settings/ai/key/openai").status_code == 204
    assert calls == ["openai"]
    monkeypatch.setattr(settings, "api_key_status", lambda provider: {"source": "env"})
    assert client.delete("/api/v1/settings/ai/key/openai").status_code == 409
    monkeypatch.setattr(settings, "api_key_status", lambda provider: {"source": "keychain"})
    monkeypatch.setattr(settings, "delete_api_key", lambda provider: False)
    assert client.delete("/api/v1/settings/ai/key/openai").status_code == 503


def test_keychain_removal_requires_verified_absence(monkeypatch: Any) -> None:
    from types import SimpleNamespace

    monkeypatch.setattr(secrets, "_keyring", lambda: None)
    assert not secrets.delete_api_key("openai")
    persistent = SimpleNamespace(get_password=lambda *_: "fake", delete_password=lambda *_: None)
    monkeypatch.setattr(secrets, "_keyring", lambda: persistent)
    assert not secrets.delete_api_key("openai")
    missing = SimpleNamespace(get_password=lambda *_: None, delete_password=lambda *_: None)
    monkeypatch.setattr(secrets, "_keyring", lambda: missing)
    assert secrets.delete_api_key("openai")
