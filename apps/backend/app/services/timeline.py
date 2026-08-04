"""Append-only timeline events. There is intentionally no update or delete."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from app.db.models.entities import TimelineEvent


def record_event(
    db: Session,
    project_id: int,
    event_type: str,
    title: str,
    *,
    description: str | None = None,
    related_entity_type: str | None = None,
    related_entity_id: int | None = None,
    metadata: dict[str, Any] | None = None,
) -> TimelineEvent:
    event = TimelineEvent(
        project_id=project_id,
        event_type=event_type,
        title=title,
        description=description,
        related_entity_type=related_entity_type,
        related_entity_id=related_entity_id,
        metadata_json=json.dumps(metadata) if metadata else None,
    )
    db.add(event)
    db.flush()
    return event


def list_events(db: Session, project_id: int, limit: int = 200) -> list[TimelineEvent]:
    return (
        db.query(TimelineEvent)
        .filter(TimelineEvent.project_id == project_id)
        .order_by(TimelineEvent.created_at.desc(), TimelineEvent.id.desc())
        .limit(limit)
        .all()
    )
