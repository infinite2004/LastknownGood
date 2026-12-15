"""API routes, /api/v1. Routers are grouped per concern and mounted in main."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.startup import StartupPhase, startup_status
from app.db.models.entities import (
    BoardProfile,
)
from app.db.session import get_db
from app.schemas.contracts import (
    BoardProfileOut,
)

health_router = APIRouter(tags=["health"])


@health_router.get("/health")
def health() -> dict[str, Any]:
    snapshot = startup_status.snapshot()
    return {
        "status": "ok" if snapshot.phase is StartupPhase.READY else snapshot.phase.value,
        "app": "last-known-good",
        "ready": snapshot.phase is StartupPhase.READY,
    }


@health_router.get("/boards", response_model=list[BoardProfileOut])
def list_boards(db: Session = Depends(get_db, scope="function")) -> list[BoardProfile]:
    return db.query(BoardProfile).filter(BoardProfile.supported.is_(True)).all()
