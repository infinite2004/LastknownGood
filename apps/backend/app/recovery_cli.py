"""Offline recovery actions used by the packaged startup window."""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from app.core.config import Settings, get_settings
from app.core.instance_lock import InstanceLock
from app.core.paths import ensure_data_dirs
from app.db.migrations import database_restore_pending, restore_database_backup
from app.services.full_recovery import export_full_data, import_full_data


class RecoveryActionError(RuntimeError):
    pass


def _latest_backup(settings: Settings) -> Path:
    candidates: list[Path] = []
    for kind in ("pre-migration", "app-start", "pre-restore"):
        root = settings.data_dir / "backups" / kind
        if root.is_dir():
            candidates.extend(path for path in root.iterdir() if path.is_dir() and not path.name.startswith("."))
    if not candidates:
        raise RecoveryActionError("No database backup is available to restore.")
    return max(candidates, key=lambda path: path.stat().st_mtime_ns)


def restore_latest(settings: Settings) -> dict[str, str]:
    ensure_data_dirs(settings)
    with InstanceLock(settings.data_dir / "settings" / "application.lock"):
        backup = _latest_backup(settings)
        safety = restore_database_backup(settings, backup)
    return {"action": "restore-latest", "restored_from": str(backup), "safety_backup": str(safety)}


def export_existing_data(settings: Settings) -> dict[str, str]:
    root = ensure_data_dirs(settings)
    with InstanceLock(root / "settings" / "application.lock"):
        if database_restore_pending(settings):
            raise RecoveryActionError("Retry startup to complete the previously approved database restore before exporting.")
        result = export_full_data(settings)
    return {"action": "export", "archive": str(result["archive"]), "sha256": str(result["sha256"])}


def import_existing_data(settings: Settings, archive: Path, confirmation: str) -> dict[str, str]:
    if confirmation != "IMPORT":
        raise RecoveryActionError("Full-data import requires the exact confirmation IMPORT.")
    root = ensure_data_dirs(settings)
    with InstanceLock(root / "settings" / "application.lock"):
        if database_restore_pending(settings):
            raise RecoveryActionError("Retry startup to complete the previously approved database restore before importing.")
        result = import_full_data(settings, archive)
    return {"action": "import", "archive": str(result["archive"]), "safety_backup": str(result["safety_backup"])}


def safe_reset(settings: Settings, confirmation: str) -> dict[str, str]:
    if confirmation != "RESET":
        raise RecoveryActionError("Safe reset requires the exact confirmation RESET.")
    root = ensure_data_dirs(settings)
    lock = InstanceLock(root / "settings" / "application.lock")
    lock.acquire()
    archived = root.parent / f"{root.name}.reset-{datetime.now(UTC):%Y%m%dT%H%M%S.%fZ}"
    try:
        root.rename(archived)
    finally:
        lock.release()
    ensure_data_dirs(settings)
    return {"action": "safe-reset", "previous_data": str(archived), "new_data": str(root)}


def recovery_main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="lkg-backend --recovery-action")
    parser.add_argument("--recovery-action", required=True, choices=("restore-latest", "export", "import", "safe-reset"))
    parser.add_argument("--confirm", default="")
    parser.add_argument("--archive", default="")
    args = parser.parse_args(argv)
    settings = get_settings()
    from app.core.native_testing import validate_native_test

    validate_native_test(settings)
    try:
        if args.recovery_action == "restore-latest":
            result = restore_latest(settings)
        elif args.recovery_action == "export":
            result = export_existing_data(settings)
        elif args.recovery_action == "import":
            result = import_existing_data(settings, Path(args.archive), args.confirm)
        else:
            result = safe_reset(settings, args.confirm)
    except Exception as error:
        print(json.dumps({"status": "failed", "error": str(error)}))  # noqa: T201 - CLI protocol
        return 1
    print(json.dumps({"status": "ok", **result}))  # noqa: T201 - CLI protocol
    return 0
