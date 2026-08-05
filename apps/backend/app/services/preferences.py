"""Privacy-safe local preferences. API keys remain in the OS keychain."""

from __future__ import annotations

import json
import os
import uuid
from pathlib import Path
from typing import Literal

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
    if "LKG_AI_PROVIDER" in os.environ:
        return
    path = _preferences_path(settings)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        return
    mode = payload.get("diagnosis_mode")
    if mode in _MODE_TO_PROVIDER:
        settings.ai_provider = _MODE_TO_PROVIDER[mode]  # type: ignore[assignment]


def set_diagnosis_mode(settings: Settings, mode: DiagnosisMode) -> None:
    """Persist one validated mode with an atomic, owner-readable replacement."""
    settings_dir = settings.data_dir / "settings"
    settings_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    settings_dir.chmod(0o700)
    path = _preferences_path(settings)
    staging = settings_dir / f".preferences.{uuid.uuid4().hex}.tmp"
    descriptor = os.open(staging, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            json.dump({"diagnosis_mode": mode}, output, sort_keys=True)
            output.write("\n")
            output.flush()
            os.fsync(output.fileno())
        staging.replace(path)
        path.chmod(0o600)
    except Exception:
        staging.unlink(missing_ok=True)
        raise
    settings.ai_provider = _MODE_TO_PROVIDER[mode]  # type: ignore[assignment]


def diagnosis_mode(settings: Settings) -> DiagnosisMode:
    return _PROVIDER_TO_MODE[settings.ai_provider]  # type: ignore[return-value]
