"""Privacy-safe local preferences. API keys remain in the OS keychain."""

from __future__ import annotations

import json
import os
import uuid
from pathlib import Path
from typing import Literal

from app.core.artifacts import artifact_barrier
from app.core.config import Settings

DiagnosisMode = Literal["offline_demo", "anthropic_cloud", "openai_cloud", "gemini_cloud"]

_MODE_TO_PROVIDER = {
    "offline_demo": "mock",
    "anthropic_cloud": "anthropic",
    "openai_cloud": "openai",
    "gemini_cloud": "gemini",
}
_PROVIDER_TO_MODE = {provider: mode for mode, provider in _MODE_TO_PROVIDER.items()}


def _preferences_path(settings: Settings) -> Path:
    return settings.data_dir / "settings" / "preferences.json"


def load_preferences(settings: Settings) -> None:
    """Load non-secret preferences unless an environment override is explicit."""
    path = _preferences_path(settings)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        return
    mode = payload.get("diagnosis_mode")
    if "LKG_AI_PROVIDER" not in os.environ and mode in _MODE_TO_PROVIDER:
        settings.ai_provider = _MODE_TO_PROVIDER[mode]  # type: ignore[assignment]
    if "LKG_CAPTURE_INBOX_ENABLED" not in os.environ:
        settings.capture_inbox_enabled = payload.get("capture_inbox_enabled") is True
    if "LKG_CAPTURE_WATCH_PATH" not in os.environ:
        settings.capture_watch_path = payload.get("capture_watch_path") if isinstance(payload.get("capture_watch_path"), str) else None


def set_diagnosis_mode(settings: Settings, mode: DiagnosisMode) -> None:
    """Persist one validated mode with an atomic, owner-readable replacement."""
    save_preferences(settings, {"diagnosis_mode": mode})
    settings.ai_provider = _MODE_TO_PROVIDER[mode]  # type: ignore[assignment]


def save_preferences(settings: Settings, changes: dict[str, object]) -> None:
    with artifact_barrier(settings.data_dir).writer():
        _save_preferences(settings, changes)


def _save_preferences(settings: Settings, changes: dict[str, object]) -> None:
    settings_dir = settings.data_dir / "settings"
    settings_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = _preferences_path(settings)
    try:
        prior = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        prior = {}
    payload = {**prior, **changes}
    staging = settings_dir / f".preferences.{uuid.uuid4().hex}.tmp"
    descriptor = os.open(staging, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            json.dump(payload, output, sort_keys=True)
            output.write("\n")
            output.flush()
            os.fsync(output.fileno())
        staging.replace(path)
        path.chmod(0o600)
    except Exception:
        staging.unlink(missing_ok=True)
        raise


def diagnosis_mode(settings: Settings) -> DiagnosisMode:
    return _PROVIDER_TO_MODE[settings.ai_provider]  # type: ignore[return-value]
