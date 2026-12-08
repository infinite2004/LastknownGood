"""Opt-in Capture Inbox. Imported photographs never trigger cloud transmission."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.artifacts import delete_after_commit
from app.core.config import get_settings
from app.db.models.entities import CaptureItem, Evidence
from app.db.session import get_db
from app.schemas.contracts import CaptureAttachRequest, CaptureItemOut, CaptureSettingsUpdate, EvidenceOut
from app.services.capture_inbox import (
    attach_capture,
    capture_path,
    get_capture,
    ingest_photo,
    owned_capture_path,
    validate_watch_path,
    watcher,
)
from app.services.preferences import save_preferences

capture_router = APIRouter(prefix="/capture-inbox", tags=["capture-inbox"])


@capture_router.get("/status")
def capture_status() -> dict[str, Any]:
    settings = get_settings()
    return {
        "experimental": True,
        "enabled": settings.capture_inbox_enabled,
        "watch_path": settings.capture_watch_path,
        "watch_error": watcher.error,
        "max_bytes": settings.max_evidence_bytes,
        "max_pixels": settings.capture_max_pixels,
        "max_items": settings.capture_max_items,
        "max_storage_bytes": settings.capture_max_storage_bytes,
    }


@capture_router.put("/settings")
def capture_settings(payload: CaptureSettingsUpdate) -> dict[str, Any]:
    settings = get_settings()
    path = validate_watch_path(payload.watch_path, settings)
    save_preferences(settings, {"capture_inbox_enabled": payload.enabled, "capture_watch_path": path})
    settings.capture_inbox_enabled = payload.enabled
    settings.capture_watch_path = path
    watcher.error = None
    return capture_status()


@capture_router.get("/items", response_model=list[CaptureItemOut])
def list_captures(db: Session = Depends(get_db, scope="function")) -> list[CaptureItem]:
    return db.query(CaptureItem).order_by(CaptureItem.created_at.desc()).all()


@capture_router.post("/items", response_model=CaptureItemOut, status_code=201)
async def import_capture(
    file: UploadFile = File(...), source: str = Form(default="wearable_import"), db: Session = Depends(get_db, scope="function")
) -> CaptureItem:
    return await ingest_photo(db, file, source=source)


@capture_router.get("/items/{item_id}/content")
def capture_content(item_id: int, db: Session = Depends(get_db, scope="function")) -> FileResponse:
    item = get_capture(db, item_id)
    return FileResponse(capture_path(item), media_type="image/jpeg")


@capture_router.post("/items/{item_id}/attach", response_model=EvidenceOut)
async def attach(item_id: int, payload: CaptureAttachRequest, db: Session = Depends(get_db, scope="function")) -> Evidence:
    return await attach_capture(db, get_capture(db, item_id), payload)


@capture_router.delete("/items/{item_id}", status_code=204)
def remove_capture(item_id: int, db: Session = Depends(get_db, scope="function")) -> None:
    item = get_capture(db, item_id)
    delete_after_commit(db, owned_capture_path(item))
    db.delete(item)


@capture_router.post("/retry-watch", status_code=204)
def retry_watcher() -> None:
    with watcher.guard:
        watcher.attempted.clear()
        watcher.error = None
