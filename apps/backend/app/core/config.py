"""Application settings. No secrets are ever stored here or logged."""

from __future__ import annotations

import os
import secrets
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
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
    port: int = Field(default=8724, ge=0, le=65535)
    data_dir: Path = Field(default_factory=default_data_dir)
    database_url: str | None = None  # derived from data_dir when unset
    enable_fake_serial: bool = True  # expose FAKE-ESP32 port for demo mode
    seed_demo_project: bool = True
    ai_provider: Literal["mock", "anthropic", "openai", "gemini"] = "mock"
    ai_model: str = "claude-sonnet-4-6"
    openai_model: str = "gpt-5.6-sol"
    gemini_model: str = "gemini-3.6-flash"
    provider_timeout_seconds: float = Field(default=30.0, ge=1.0, le=120.0)
    provider_max_retries: int = Field(default=2, ge=0, le=4)
    provider_context_max_characters: int = Field(default=60_000, ge=4_000, le=500_000)
    provider_retry_base_seconds: float = Field(default=0.25, ge=0.01, le=5.0)
    job_worker_count: int = Field(default=2, ge=1, le=4)
    job_queue_capacity: int = Field(default=50, ge=5, le=500)
    job_max_attempts: int = Field(default=3, ge=1, le=5)
    serial_websocket_queue_messages: int = Field(default=1_000, ge=100, le=10_000)
    serial_visible_buffer_lines: int = Field(default=5_000, ge=100, le=50_000)
    serial_paused_buffer_lines: int = Field(default=5_000, ge=100, le=50_000)
    serial_websocket_max_total_subscribers: int = Field(default=64, ge=1, le=256)
    serial_websocket_max_subscribers: int = Field(default=8, ge=1, le=32)
    serial_log_rotate_bytes: int = Field(default=25 * 1024 * 1024, ge=1024 * 1024)
    serial_max_retained_sessions: int = Field(default=100, ge=1, le=1_000)
    serial_max_retained_bytes: int = Field(default=500 * 1024 * 1024, ge=10 * 1024 * 1024)
    serial_batch_lines: int = Field(default=100, ge=1, le=1_000)
    serial_batch_interval_seconds: float = Field(default=0.25, ge=0.01, le=5.0)
    serial_reconnect_attempts: int = Field(default=4, ge=0, le=4)
    serial_excerpt_lines: int = Field(default=200, ge=0, le=200)
    max_evidence_bytes: int = Field(default=10 * 1024 * 1024, ge=1024)
    max_evidence_extracted_characters: int = Field(default=12_000, ge=1000, le=100_000)
    max_evidence_extracted_lines: int = Field(default=4_000, ge=100, le=10_000)
    max_evidence_pdf_pages: int = Field(default=20, ge=1, le=20)
    max_firmware_archive_bytes: int = 100 * 1024 * 1024
    log_level: str = "INFO"
    backup_retention: int = Field(default=5, ge=1, le=50)
    app_version: str = "0.1.0-alpha.5"
    native_test_mode: bool = False
    capture_inbox_enabled: bool = False
    capture_watch_path: str | None = None
    capture_max_pixels: int = Field(default=20_000_000, ge=10000, le=40_000_000)
    capture_max_items: int = Field(default=100, ge=1, le=1000)
    capture_max_storage_bytes: int = Field(default=200 * 1024 * 1024, ge=1024 * 1024)
    parent_pid: int | None = Field(default=None, ge=1)
    launch_token: SecretStr | None = Field(default_factory=lambda: SecretStr(secrets.token_urlsafe(32)), repr=False)

    @field_validator("host")
    @classmethod
    def require_loopback_host(cls, value: str) -> str:
        if value != "127.0.0.1":
            raise ValueError("LastKnownGood must bind to the IPv4 loopback address 127.0.0.1")
        return value

    @field_validator("data_dir")
    @classmethod
    def normalize_data_dir(cls, value: Path) -> Path:
        return value.expanduser().resolve()

    @field_validator("launch_token")
    @classmethod
    def validate_launch_token(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None and len(value.get_secret_value()) < 32:
            raise ValueError("The per-launch token must contain at least 32 characters")
        return value

    @property
    def resolved_database_url(self) -> str:
        if self.database_url:
            return self.database_url
        return f"sqlite:///{self.data_dir / 'database' / 'last-known-good.db'}"

    @property
    def active_ai_model(self) -> str:
        if self.ai_provider == "openai":
            return self.openai_model
        if self.ai_provider == "gemini":
            return self.gemini_model
        if self.ai_provider == "anthropic":
            return self.ai_model
        return "mock-diagnosis-1"


@lru_cache
def get_settings() -> Settings:
    return Settings()
