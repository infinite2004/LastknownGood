"""Application settings. No secrets are ever stored here or logged."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def default_data_dir() -> Path:
    override = os.environ.get("LKG_DATA_DIR")
    if override:
        return Path(override)
    home = Path.home()
    if os.name == "nt":
        return Path(os.environ.get("APPDATA", home / "AppData" / "Roaming")) / "LastKnownGood"
    if os.uname().sysname == "Darwin":  # pragma: no cover - platform specific
        return home / "Library" / "Application Support" / "LastKnownGood"
    return home / ".local" / "share" / "LastKnownGood"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="LKG_", env_file=".env", extra="ignore")

    host: str = "127.0.0.1"
    port: int = 8724
    data_dir: Path = Field(default_factory=default_data_dir)
    database_url: str | None = None          # derived from data_dir when unset
    enable_fake_serial: bool = True          # expose FAKE-ESP32 port for demo mode
    seed_demo_project: bool = True
    ai_provider: str = "mock"                # mock | anthropic
    ai_model: str = "claude-sonnet-4-6"
    serial_excerpt_lines: int = 40
    max_evidence_bytes: int = 25 * 1024 * 1024
    max_firmware_archive_bytes: int = 100 * 1024 * 1024
    log_level: str = "INFO"

    @property
    def resolved_database_url(self) -> str:
        if self.database_url:
            return self.database_url
        return f"sqlite:///{self.data_dir / 'database' / 'last-known-good.db'}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
