"""Known-good checkpoints: firmware archive + hashes, Git state, hardware
snapshot, serial excerpt. Immutable after creation — there is no update or
delete path anywhere in the API."""

from __future__ import annotations

import json
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.paths import project_dir
from app.db.models.entities import Checkpoint, Component, Evidence, PinAssignment, Project, SerialEntry, SerialSession
from app.domain.comparison import compare_snapshots
from app.domain.hashing import combined_hash, hash_firmware_tree, is_tracked_firmware_file
from app.domain.workflow import WorkflowEvent
from app.schemas.contracts import CheckpointCreate, CheckpointOut
from app.services.firmware.git_tracker import get_dirty_diff, get_git_state
from app.services.projects import apply_workflow_event
from app.services.timeline import record_event


def _archive_firmware(project: Project, checkpoint_dir: Path, stamp: str) -> str | None:
    if not project.firmware_path:
        return None
    root = Path(project.firmware_path)
    if not root.is_dir():
        return None
    archive_path = checkpoint_dir / f"firmware-{stamp}.zip"
    budget = get_settings().max_firmware_archive_bytes
    written = 0
    with zipfile.ZipFile(archive_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(root.rglob("*")):
            if not path.is_file():
                continue
            relative = path.relative_to(root)
            if not is_tracked_firmware_file(relative):
                continue
            size = path.stat().st_size
            if written + size > budget:
                break
            archive.write(path, relative.as_posix())
            written += size
    return str(archive_path)


def _successful_serial_excerpt(db: Session, project_id: int, limit: int = 30) -> list[str]:
    rows = (
        db.query(SerialEntry)
        .join(SerialSession, SerialEntry.session_id == SerialSession.id)
        .filter(SerialSession.project_id == project_id)
        .order_by(SerialEntry.id.desc())
        .limit(limit)
        .all()
    )
    return [row.content for row in reversed(rows)]


def build_snapshot(db: Session, project: Project) -> dict[str, Any]:
    pins = db.query(PinAssignment).filter(PinAssignment.project_id == project.id).all()
    components = db.query(Component).filter(Component.project_id == project.id).all()
    evidence_ids = [row.id for row in db.query(Evidence.id).filter(Evidence.project_id == project.id).all()]
    firmware_hashes = hash_firmware_tree(project.firmware_path) if project.firmware_path else {}
    git = get_git_state(project.git_repository_path or project.firmware_path)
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
        "dependencies": {},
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


def create_checkpoint(db: Session, project: Project, payload: CheckpointCreate) -> Checkpoint:
    if project.status != "working":
        raise HTTPException(status_code=409, detail="Mark the project Working before saving a known-good checkpoint.")
    apply_workflow_event(db, project, WorkflowEvent.CHECKPOINT_SAVED)

    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    checkpoint_dir = project_dir(project.id, "checkpoints")
    snapshot = build_snapshot(db, project)
    archive_path = _archive_firmware(project, checkpoint_dir, stamp)
    git = snapshot.get("git") or {}

    checkpoint = Checkpoint(
        project_id=project.id,
        name=payload.name,
        description=payload.description,
        status="known_good",
        snapshot_json=json.dumps(snapshot),
        firmware_archive_path=archive_path,
        firmware_hash=combined_hash(snapshot["firmware_hashes"]) if snapshot["firmware_hashes"] else None,
        git_commit=git.get("commit"),
        immutable=True,
    )
    db.add(checkpoint)
    db.flush()
    record_event(
        db,
        project.id,
        "checkpoint_saved",
        f"Known-good checkpoint saved: {payload.name}",
        related_entity_type="checkpoint",
        related_entity_id=checkpoint.id,
    )
    return checkpoint


def serialize_checkpoint(checkpoint: Checkpoint, *, include_snapshot: bool = False) -> CheckpointOut:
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
        snapshot=json.loads(checkpoint.snapshot_json) if include_snapshot else None,
    )


def compare(db: Session, left_id: int, right_id: int) -> dict[str, Any]:
    left = db.get(Checkpoint, left_id)
    right = db.get(Checkpoint, right_id)
    if left is None or right is None:
        raise HTTPException(status_code=404, detail="One or both checkpoints were not found.")
    diff = compare_snapshots(json.loads(left.snapshot_json), json.loads(right.snapshot_json))
    return {
        "left": serialize_checkpoint(left).model_dump(),
        "right": serialize_checkpoint(right).model_dump(),
        "differences": diff,
    }
