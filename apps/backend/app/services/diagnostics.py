"""Privacy-safe diagnostics bundle with a reviewable manifest."""

from __future__ import annotations

import hashlib
import json
import platform
import zipfile
from datetime import UTC, datetime
from typing import Any

from app.core.config import get_settings
from app.core.startup import startup_status
from app.db.migrations import current_revision, database_path, verify_database_integrity
from app.domain.redaction import redact_secrets


def create_diagnostics_bundle() -> dict[str, Any]:
    settings = get_settings()
    created_at = datetime.now(UTC)
    filename = f"LastKnownGood-diagnostics-{created_at:%Y%m%dT%H%M%S.%fZ}.zip"
    destination = settings.data_dir / "exports" / filename
    destination.parent.mkdir(parents=True, exist_ok=True)
    database = database_path(settings)
    integrity = "not_present"
    if database.exists():
        try:
            verify_database_integrity(database)
            integrity = "ok"
        except Exception:
            integrity = "failed"
    diagnostics = {
        "application_version": settings.app_version,
        "created_at": created_at.isoformat(),
        "platform": {"system": platform.system(), "release": platform.release(), "machine": platform.machine()},
        "database": {"integrity": integrity, "revision": current_revision(database)},
        "startup": startup_status.snapshot().as_dict(),
        "limits": {
            "serial_websocket_queue_messages": settings.serial_websocket_queue_messages,
            "serial_log_rotate_bytes": settings.serial_log_rotate_bytes,
            "serial_max_retained_sessions": settings.serial_max_retained_sessions,
            "serial_max_retained_bytes": settings.serial_max_retained_bytes,
        },
    }
    log_path = settings.data_dir / "logs" / "backend.log"
    log_text = ""
    redactions = 0
    if log_path.is_file():
        tail = log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-500:]
        log_text, redactions = redact_secrets("\n".join(tail))
    manifest = {
        "format_version": 1,
        "review_required_before_sharing": True,
        "included": ["diagnostics.json", "redacted-backend-log-tail.txt"],
        "excluded": [
            "API keys",
            "launch tokens",
            "environment variables",
            "database contents",
            "firmware",
            "evidence",
            "serial session contents",
            "full paths",
            "usernames",
        ],
        "redactions_applied": redactions,
    }
    with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps(manifest, indent=2, sort_keys=True))
        archive.writestr("diagnostics.json", json.dumps(diagnostics, indent=2, sort_keys=True))
        archive.writestr("redacted-backend-log-tail.txt", log_text)
    return {"filename": filename, "manifest": manifest, "sha256": hashlib.sha256(destination.read_bytes()).hexdigest()}
