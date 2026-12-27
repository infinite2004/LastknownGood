"""Verified immutable checkpoints and non-destructive restore dry runs."""

from __future__ import annotations

import errno
import hashlib
import json
import os
import platform
import shutil
import tempfile
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.core.archive_safety import safe_zip_members
from app.core.config import get_settings
from app.core.errors import ApplicationError
from app.core.paths import project_dir
from app.db.models.entities import Checkpoint, Component, Evidence, PinAssignment, Project, SerialEntry, SerialSession
from app.domain.comparison import compare_snapshots
from app.domain.hashing import combined_hash, hash_firmware_tree, is_tracked_firmware_file
from app.domain.workflow import WorkflowEvent
from app.schemas.contracts import CheckpointCreate, CheckpointOut
from app.services.firmware.git_tracker import get_dirty_diff, get_git_state
from app.services.projects import apply_workflow_event
from app.services.timeline import record_event

MANIFEST_VERSION = 1
GENERATED_DIRECTORIES = {".git", ".pio", "build", "dist", "node_modules", "target", "__pycache__"}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _payload_digest(files: list[dict[str, Any]]) -> str:
    digest = hashlib.sha256()
    for item in sorted(files, key=lambda entry: str(entry["relative_path"])):
        digest.update(f"{item['relative_path']}\0{item['sha256']}\0{item['size']}\n".encode())
    return digest.hexdigest()


def _successful_serial_excerpt(db: Session, project_id: int, limit: int | None = None) -> list[str]:
    bounded_limit = get_settings().serial_excerpt_lines if limit is None else limit
    rows = (
        db.query(SerialEntry)
        .join(SerialSession, SerialEntry.session_id == SerialSession.id)
        .filter(SerialSession.project_id == project_id)
        .order_by(SerialEntry.id.desc())
        .limit(bounded_limit)
        .all()
    )
    return [row.content for row in reversed(rows)]


def _dependency_metadata(root: Path | None) -> tuple[list[dict[str, str]], dict[str, Any]]:
    dependencies: list[dict[str, str]] = []
    toolchain: dict[str, Any] = {
        "python": platform.python_version(),
        "host": platform.platform(),
        "platformio": {"status": "not_detected"},
        "arduino_cli": {"status": "not_detected"},
    }
    if root:
        platformio = root / "platformio.ini"
        if platformio.is_file():
            toolchain["platformio"] = {"status": "configuration_captured", "file": "platformio.ini"}
            for line in platformio.read_text(encoding="utf-8", errors="replace").splitlines():
                stripped = line.strip()
                if (
                    stripped.startswith("lib_deps")
                    or stripped.startswith("platform")
                    or stripped.startswith("board")
                    or stripped.startswith("framework")
                ):
                    key, _, value = stripped.partition("=")
                    dependencies.append({"name": key.strip(), "version_or_value": value.strip(), "source": "platformio.ini"})
        arduino = root / "arduino-cli.yaml"
        if arduino.is_file():
            toolchain["arduino_cli"] = {"status": "configuration_captured", "file": "arduino-cli.yaml"}
    return dependencies, toolchain


def build_snapshot(db: Session, project: Project) -> dict[str, Any]:
    pins = db.query(PinAssignment).filter(PinAssignment.project_id == project.id).all()
    components = db.query(Component).filter(Component.project_id == project.id).all()
    evidence_ids = [
        row.id for row in db.query(Evidence.id).filter(Evidence.deleted_at.is_(None)).filter(Evidence.project_id == project.id).all()
    ]
    firmware_hashes = hash_firmware_tree(project.firmware_path) if project.firmware_path else {}
    git = get_git_state(project.git_repository_path or project.firmware_path)
    root = Path(project.firmware_path) if project.firmware_path else None
    dependencies, toolchain = _dependency_metadata(root if root and root.is_dir() else None)
    return {
        "board": project.board_profile.name if project.board_profile else None,
        "power_source": project.power_source,
        "serial": {"port": project.active_serial_port, "baud_rate": project.baud_rate},
        "pins": [
            {
                "signal_name": p.signal_name,
                "board_pin": p.board_pin,
                "direction": p.direction,
                "voltage": p.voltage,
                "component": p.component_id,
            }
            for p in pins
        ],
        "components": [{"model": c.model, "type": c.type, "quantity": c.quantity, "voltage": c.voltage} for c in components],
        "firmware_hashes": firmware_hashes,
        "dependencies": dependencies,
        "toolchain": toolchain,
        "git": {
            "commit": git["commit"],
            "branch": git["branch"],
            "dirty": git["dirty"],
            "dirty_diff": get_dirty_diff(project.git_repository_path or project.firmware_path) if git and git["dirty"] else None,
        }
        if git
        else None,
        "serial_excerpt": _successful_serial_excerpt(db, project.id),
        "evidence_ids": evidence_ids,
    }


def _inventory(root: Path | None, budget: int) -> tuple[list[tuple[Path, dict[str, Any]]], list[dict[str, Any]], str]:
    included: list[tuple[Path, dict[str, Any]]] = []
    excluded: list[dict[str, Any]] = []
    if root is None or not root.is_dir():
        return included, excluded, "missing_required_data"
    written = 0
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if path.is_symlink():
            excluded.append({"relative_path": relative.as_posix(), "size": 0, "reason": "symlink", "restoration_affected": True})
            continue
        if not path.is_file():
            continue
        size = path.stat().st_size
        if any(part in GENERATED_DIRECTORIES for part in relative.parts):
            excluded.append(
                {"relative_path": relative.as_posix(), "size": size, "reason": "generated_build_output", "restoration_affected": False}
            )
            continue
        if not is_tracked_firmware_file(relative):
            excluded.append(
                {"relative_path": relative.as_posix(), "size": size, "reason": "unsupported_type", "restoration_affected": False}
            )
            continue
        if written + size > budget:
            excluded.append(
                {"relative_path": relative.as_posix(), "size": size, "reason": "exceeds_size_limit", "restoration_affected": True}
            )
            continue
        try:
            stat = path.stat()
            item = {
                "relative_path": f"firmware/{relative.as_posix()}",
                "size": size,
                "sha256": _sha256(path),
                "modified_at": datetime.fromtimestamp(stat.st_mtime, UTC).isoformat(),
                "category": "firmware",
            }
            included.append((path, item))
            written += size
        except OSError:
            excluded.append({"relative_path": relative.as_posix(), "size": size, "reason": "read_failed", "restoration_affected": True})
    completeness = "partial" if any(item["restoration_affected"] for item in excluded) else "complete"
    return included, excluded, completeness


def _safe_members(archive: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    return safe_zip_members(archive, max_bytes=get_settings().max_firmware_archive_bytes + 4 * 1024 * 1024)


def verify_checkpoint_archive(path: Path) -> dict[str, Any]:
    with zipfile.ZipFile(path, "r") as archive:
        members = _safe_members(archive)
        names = {member.filename for member in members}
        if "manifest.json" not in names:
            raise ValueError("Checkpoint manifest.json is missing")
        if archive.getinfo("manifest.json").file_size > 4 * 1024 * 1024:
            raise ValueError("Checkpoint manifest is too large")
        manifest = json.loads(archive.read("manifest.json"))
        if manifest.get("manifest_version") != MANIFEST_VERSION:
            raise ValueError("Unsupported checkpoint manifest version")
        expected = {str(item["relative_path"]): item for item in manifest.get("firmware_files", [])}
        if len(expected) != len(manifest.get("firmware_files", [])):
            raise ValueError("Duplicate manifest payload paths")
        if any(not name.startswith("firmware/") for name in expected):
            raise ValueError("Unexpected checkpoint payload layout")
        if names != set(expected) | {"manifest.json"}:
            raise ValueError("Checkpoint payload is incomplete")
        with tempfile.TemporaryDirectory(prefix="lkg-checkpoint-verify-") as temporary:
            root = Path(temporary)
            archive.extractall(root, members)
            for relative, item in expected.items():
                extracted = root / relative
                if not extracted.is_file() or extracted.stat().st_size != item["size"] or _sha256(extracted) != item["sha256"]:
                    raise ValueError(f"Checkpoint file verification failed: {relative}")
        if _payload_digest(list(expected.values())) != manifest.get("archive_sha256"):
            raise ValueError("Checkpoint payload checksum does not match the manifest")
        return manifest


def _build_archive(db: Session, project: Project, checkpoint: Checkpoint, snapshot: dict[str, Any]) -> tuple[Path, dict[str, Any]]:
    root = Path(project.firmware_path) if project.firmware_path else None
    included, excluded, completeness = _inventory(root, get_settings().max_firmware_archive_bytes)
    manifest = {
        "manifest_version": MANIFEST_VERSION,
        "checkpoint_id": str(checkpoint.id),
        "project_id": str(project.id),
        "project_name": project.name,
        "created_at": checkpoint.created_at.isoformat(),
        "application_version": get_settings().app_version,
        "completeness": completeness,
        "archive_sha256": _payload_digest([item for _, item in included]),
        "payload_sha256": _payload_digest([item for _, item in included]),
        "archive_sha256_scope": "all payload entries listed in firmware_files; manifest excluded",
        "sections": {
            "firmware": "complete" if completeness == "complete" else "partial" if included else "missing",
            "board": "complete" if snapshot["board"] else "missing",
            "pins": "complete" if snapshot["pins"] else "not_applicable",
            "dependencies": "complete" if snapshot["dependencies"] else "partial",
            "toolchain": "partial",
            "serial_evidence": "complete" if snapshot["serial_excerpt"] else "not_applicable",
        },
        "board": {"name": snapshot["board"]},
        "components": snapshot["components"],
        "pins": snapshot["pins"],
        "power": {"source": snapshot["power_source"]},
        "serial": snapshot["serial"],
        "git": snapshot["git"],
        "dependencies": snapshot["dependencies"],
        "toolchain": snapshot["toolchain"],
        "firmware_files": [item for _, item in included],
        "excluded_files": excluded,
        "evidence_references": snapshot["evidence_ids"],
        "successful_serial_excerpt": snapshot["serial_excerpt"],
    }
    destination = project_dir(project.id, "checkpoints") / f"checkpoint-{checkpoint.id}.zip"
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="lkg-checkpoint-build-", dir=destination.parent) as temporary:
        staged = Path(temporary) / destination.name
        with zipfile.ZipFile(staged, "w", zipfile.ZIP_DEFLATED) as archive:
            for source, item in included:
                archive.write(source, str(item["relative_path"]))
            archive.writestr("manifest.json", json.dumps(manifest, indent=2, sort_keys=True))
        verified = verify_checkpoint_archive(staged)
        if verified != manifest:
            raise ValueError("The reopened checkpoint manifest changed during verification")
        os.replace(staged, destination)
    return destination, manifest


def create_checkpoint(db: Session, project: Project, payload: CheckpointCreate) -> Checkpoint:
    if project.status != "working":
        raise ApplicationError(status_code=409, detail="Mark the project Working before saving a known-good checkpoint.")
    snapshot = build_snapshot(db, project)
    git = snapshot.get("git") or {}
    checkpoint = Checkpoint(
        project_id=project.id,
        name=payload.name,
        description=payload.description,
        status="verifying",
        snapshot_json=json.dumps(snapshot),
        firmware_hash=combined_hash(snapshot["firmware_hashes"]) if snapshot["firmware_hashes"] else None,
        git_commit=git.get("commit"),
        immutable=True,
    )
    db.add(checkpoint)
    db.flush()
    try:
        archive_path, manifest = _build_archive(db, project, checkpoint, snapshot)
    except Exception as error:
        checkpoint.status = "verification_failed"
        raise ApplicationError(status_code=422, detail=f"Checkpoint verification failed: {error}") from error
    snapshot["checkpoint_manifest"] = manifest
    snapshot["archive_file_sha256"] = _sha256(archive_path)
    checkpoint.snapshot_json = json.dumps(snapshot)
    checkpoint.firmware_archive_path = str(archive_path)
    checkpoint.status = "known_good" if manifest["completeness"] == "complete" else str(manifest["completeness"])
    apply_workflow_event(db, project, WorkflowEvent.CHECKPOINT_SAVED)
    record_event(
        db,
        project.id,
        "checkpoint_saved",
        f"Verified checkpoint saved: {payload.name}",
        related_entity_type="checkpoint",
        related_entity_id=checkpoint.id,
        metadata={"completeness": manifest["completeness"], "archive_sha256": manifest["archive_sha256"]},
    )
    return checkpoint


def serialize_checkpoint(checkpoint: Checkpoint, *, include_snapshot: bool = False) -> CheckpointOut:
    snapshot = json.loads(checkpoint.snapshot_json)
    manifest = snapshot.get("checkpoint_manifest") or {}
    return CheckpointOut(
        id=checkpoint.id,
        project_id=checkpoint.project_id,
        name=checkpoint.name,
        description=checkpoint.description,
        status=checkpoint.status,
        firmware_hash=checkpoint.firmware_hash,
        git_commit=checkpoint.git_commit,
        created_at=checkpoint.created_at,
        immutable=checkpoint.immutable,
        snapshot=snapshot if include_snapshot else None,
        manifest=manifest or None,
        archive_file_sha256=snapshot.get("archive_file_sha256"),
        verification_status="passed" if manifest else "not_verified",
    )


def compare(db: Session, left_id: int, right_id: int) -> dict[str, Any]:
    left = db.get(Checkpoint, left_id)
    right = db.get(Checkpoint, right_id)
    if left is None or right is None or left.project_id != right.project_id:
        raise ApplicationError(status_code=404, detail="Both checkpoints must belong to the same project.")
    if left.id == right.id:
        raise ApplicationError(status_code=422, detail="Choose two distinct checkpoints.")
    diff = compare_snapshots(json.loads(left.snapshot_json), json.loads(right.snapshot_json))
    return {"left": serialize_checkpoint(left).model_dump(), "right": serialize_checkpoint(right).model_dump(), "differences": diff}


def _bound_archive(checkpoint: Checkpoint, archive: Path) -> tuple[dict[str, Any], str]:
    expected = json.loads(checkpoint.snapshot_json).get("archive_file_sha256")
    try:
        if not isinstance(expected, str) or len(expected) != 64 or _sha256(archive) != expected:
            raise ValueError("Archive differs from the immutable checkpoint checksum")
        manifest = verify_checkpoint_archive(archive)
        if manifest.get("checkpoint_id") != str(checkpoint.id) or manifest.get("project_id") != str(checkpoint.project_id):
            raise ValueError("Archive identity does not match the checkpoint")
        if _sha256(archive) != expected:
            raise ValueError("Archive changed during verification")
    except (OSError, ValueError, zipfile.BadZipFile) as error:
        raise ApplicationError(status_code=422, detail=f"Archive verification failed: {error}") from error
    return manifest, expected


def restore_dry_run(db: Session, checkpoint: Checkpoint, destination: Path) -> dict[str, Any]:
    if not checkpoint.firmware_archive_path:
        raise ApplicationError(status_code=409, detail="This checkpoint has no verified archive.")
    archive_path = Path(checkpoint.firmware_archive_path)
    if not archive_path.is_file():
        raise ApplicationError(status_code=404, detail="The checkpoint archive is missing from disk.")
    destination = destination.expanduser()
    if any(parent.is_symlink() for parent in (destination, *destination.parents)):
        raise ApplicationError(status_code=422, detail="The extraction destination cannot contain symbolic links.")
    destination = destination.resolve()
    if destination.exists() and (not destination.is_dir() or any(destination.iterdir())):
        raise ApplicationError(status_code=409, detail="Choose a new or empty destination folder; restore dry run never overwrites files.")
    parent = destination if destination.exists() else destination.parent
    if not parent.exists() or not os.access(parent, os.W_OK):
        raise ApplicationError(status_code=422, detail="The destination is not writable.")
    if shutil.disk_usage(parent).free < archive_path.stat().st_size * 3:
        raise ApplicationError(status_code=507, detail="There is not enough free space for verified extraction.")
    # Copy verified bytes into private temporary storage; extraction never reopens
    # a mutable original whose contents could have changed after preview.
    staging_root = get_settings().data_dir
    limit = get_settings().max_firmware_archive_bytes + 4 * 1024 * 1024
    try:
        size = archive_path.stat().st_size
        if size > limit:
            raise ApplicationError(status_code=413, detail="Checkpoint ZIP exceeds the restore size limit.")
        if shutil.disk_usage(staging_root).free < size:
            raise ApplicationError(status_code=507, detail="There is not enough private staging space for verified extraction.")
        with tempfile.TemporaryDirectory(prefix="lkg-restore-", dir=staging_root) as temporary:
            pinned = Path(temporary) / "archive.zip"
            total = 0
            with archive_path.open("rb") as source, pinned.open("xb") as output:
                while chunk := source.read(1024 * 1024):
                    total += len(chunk)
                    if total > limit:
                        raise ApplicationError(status_code=413, detail="Checkpoint ZIP exceeds the restore size limit.")
                    output.write(chunk)
            manifest, _ = _bound_archive(checkpoint, pinned)
            return _extract_verified(db, checkpoint, destination, pinned, manifest)
    except OSError as error:
        raise ApplicationError(
            status_code=507 if error.errno == errno.ENOSPC else 422,
            detail="Verified restore staging failed. Inspect the destination before retrying.",
        ) from error


def _extract_verified(
    db: Session, checkpoint: Checkpoint, destination: Path, archive_path: Path, manifest: dict[str, Any]
) -> dict[str, Any]:
    created = not destination.exists()
    destination.mkdir(parents=False, exist_ok=True)
    try:
        with zipfile.ZipFile(archive_path, "r") as archive:
            members = [member for member in _safe_members(archive) if member.filename.startswith("firmware/")]
            for member in members:
                relative = Path(member.filename.removeprefix("firmware/"))
                target = destination / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(member, "r") as source, target.open("xb") as output:
                    shutil.copyfileobj(source, output)
        for item in manifest["firmware_files"]:
            restored_relative = str(item["relative_path"]).removeprefix("firmware/")
            path = destination / restored_relative
            if not path.is_file() or _sha256(path) != item["sha256"]:
                raise ValueError(f"Restored file verification failed: {restored_relative}")
    except Exception as error:
        if created:
            shutil.rmtree(destination, ignore_errors=True)
        raise ApplicationError(status_code=422, detail=f"Restore verification failed: {error}") from error
    project = db.get(Project, checkpoint.project_id)
    current = build_snapshot(db, project) if project else {}
    checkpoint_snapshot = json.loads(checkpoint.snapshot_json)
    differences = compare_snapshots(checkpoint_snapshot, current) if current else {}
    instructions = [
        f"Verified checkpoint {checkpoint.id} and extracted {len(manifest['firmware_files'])} firmware file(s) into {destination}.",
        "Review the comparison before changing your active firmware folder.",
        "Close serial monitors before reconnecting the restored project.",
        "Select the restored folder manually; LastKnownGood did not overwrite or flash anything.",
    ]
    return {
        "checkpoint_id": checkpoint.id,
        "destination": str(destination),
        "verification": "passed",
        "archive_sha256": manifest["archive_sha256"],
        "files_extracted": len(manifest["firmware_files"]),
        "conflicts": [],
        "differences": differences,
        "restoration_instructions": instructions,
    }


def preview_restore(db: Session, checkpoint: Checkpoint, destination: Path) -> dict[str, Any]:
    if not checkpoint.firmware_archive_path:
        raise ApplicationError(status_code=409, detail="This checkpoint has no archive.")
    archive = Path(checkpoint.firmware_archive_path)
    manifest, archive_hash = _bound_archive(checkpoint, archive)
    destination = destination.expanduser()
    if any(parent.is_symlink() for parent in (destination, *destination.parents)) or (
        destination.exists() and (not destination.is_dir() or any(destination.iterdir()))
    ):
        raise ApplicationError(status_code=409, detail="Choose a new or empty destination directory.")
    destination = destination.resolve()
    parent = destination if destination.exists() else destination.parent
    if not parent.is_dir() or not os.access(parent, os.W_OK):
        raise ApplicationError(status_code=422, detail="The destination is not writable.")
    project = db.get(Project, checkpoint.project_id)
    return {
        "checkpoint_id": checkpoint.id,
        "destination": str(destination),
        "writes_performed": False,
        "archive_file_sha256": archive_hash,
        "archive_integrity": "passed",
        "restoration_completeness": manifest["completeness"],
        "physical_functionality": "not_verified",
        "files": manifest["firmware_files"],
        "exclusions": manifest["excluded_files"],
        "differences": compare_snapshots(json.loads(checkpoint.snapshot_json), build_snapshot(db, project)) if project else {},
    }
