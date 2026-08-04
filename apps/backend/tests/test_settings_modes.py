from __future__ import annotations

import json
import stat
from typing import Any

from app.core.config import Settings, get_settings
from app.services.diagnosis import anthropic_provider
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
