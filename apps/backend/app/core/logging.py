"""Structured logging with an API-key scrubber on every record."""
from __future__ import annotations

import logging
import logging.handlers
from pathlib import Path

from app.domain.redaction import redact_secrets


class SecretScrubFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        scrubbed, hits = redact_secrets(message)
        if hits:
            record.msg, record.args = scrubbed, ()
        return True


def configure_logging(level: str, log_dir: Path) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    handler = logging.handlers.RotatingFileHandler(log_dir / "backend.log", maxBytes=2_000_000, backupCount=3)
    console = logging.StreamHandler()
    formatter = logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")
    for h in (handler, console):
        h.setFormatter(formatter)
        h.addFilter(SecretScrubFilter())
    root = logging.getLogger()
    root.setLevel(level.upper())
    root.handlers = [handler, console]
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
