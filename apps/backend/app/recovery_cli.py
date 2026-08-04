"""Offline recovery actions used by the packaged startup window."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import tempfile
import zipfile
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from app.core.config import Settings, get_settings
from app.core.instance_lock import InstanceLock
from app.core.paths import ensure_data_dirs
from app.db.migrations import restore_database_backup


class RecoveryActionError(RuntimeError):
    pass


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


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
        files = [
            path
            for path in root.rglob("*")
            if path.is_file()
            and not path.is_symlink()
            and path.name not in {"application.lock", "startup-status.tmp"}
            and "exports" not in path.relative_to(root).parts
        ]
        created_at = datetime.now(UTC)
        archive_name = f"LastKnownGood-recovery-{created_at:%Y%m%dT%H%M%SZ}.zip"
        with tempfile.TemporaryDirectory(prefix="lkg-recovery-export-") as temporary:
            staging = Path(temporary)
            manifest = {
                "schema_version": 1,
                "kind": "startup-recovery-export",
                "created_at": created_at.isoformat(),
                "app_version": settings.app_version,
                "files": {path.relative_to(root).as_posix(): _sha256(path) for path in files},
            }
            manifest_path = staging / "manifest.json"
            manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            archive_path = staging / archive_name
            with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
                archive.write(manifest_path, "manifest.json")
                for path in files:
                    archive.write(path, f"data/{path.relative_to(root).as_posix()}")
            destination = root / "exports" / archive_name
            shutil.copy2(archive_path, destination)
    return {"action": "export", "archive": str(destination)}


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
    parser.add_argument("--recovery-action", required=True, choices=("restore-latest", "export", "safe-reset"))
    parser.add_argument("--confirm", default="")
    args = parser.parse_args(argv)
    settings = get_settings()
    try:
        if args.recovery_action == "restore-latest":
            result = restore_latest(settings)
        elif args.recovery_action == "export":
            result = export_existing_data(settings)
        else:
            result = safe_reset(settings, args.confirm)
    except Exception as error:
        print(json.dumps({"status": "failed", "error": str(error)}))  # noqa: T201 - CLI protocol
        return 1
    print(json.dumps({"status": "ok", **result}))  # noqa: T201 - CLI protocol
    return 0
