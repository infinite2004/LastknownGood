"""Structured logging with an API-key scrubber on every record."""

from __future__ import annotations

import json
import logging
import logging.handlers
from datetime import UTC, datetime
from pathlib import Path

from app.domain.redaction import redact_secrets


class SecretScrubFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        scrubbed, hits = redact_secrets(message)
        if hits:
            record.msg, record.args = scrubbed, ()
        return True


class PrivacySafeJsonFormatter(logging.Formatter):
    """Stable JSON-lines output without environment variables or arguments."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def configure_logging(level: str, log_dir: Path) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(log_dir / "backend.log", maxBytes=2_000_000, backupCount=3)
    console = logging.StreamHandler()
    formatter = PrivacySafeJsonFormatter()
    for h in (handler, console):
        h.setFormatter(formatter)
        h.addFilter(SecretScrubFilter())
    root = logging.getLogger()
    root.setLevel(level.upper())
    root.handlers = [handler, console]
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
