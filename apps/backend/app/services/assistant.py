"""Project-owned local conversation storage and immutable frozen context snapshots.

This slice stores owner-authored notes/drafts and canonical JSON references only.
It never calls a provider, reads artifact bytes, or writes file paths into a snapshot.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from sqlalchemy.orm import Session, defer

from app.core.errors import ApplicationError
from app.db.models.entities import ContextVersion, Conversation, Evidence, Message, Project
from app.schemas.contracts import ContextVersionCreate, ConversationCreate, MessageCreate

CONTEXT_SNAPSHOT_SCHEMA_VERSION = 1
MAX_CONVERSATION_TITLE_CHARS = 200
MAX_MESSAGE_CHARS = 8_000
MAX_CONTEXT_MESSAGES = 100
MAX_CONTEXT_EVIDENCE = 20
MAX_CONVERSATIONS = 200
MAX_MESSAGES = 500
MAX_CONTEXT_VERSIONS = 200
MAX_CONTEXT_SNAPSHOT_BYTES = 1_048_576


def canonical_snapshot_json(snapshot: dict[str, Any]) -> str:
    return json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def snapshot_digest(snapshot: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_snapshot_json(snapshot).encode("utf-8")).hexdigest()


def list_conversations(db: Session, project_id: int, *, limit: int, before_id: int | None = None) -> list[Conversation]:
    query = db.query(Conversation).filter(Conversation.project_id == project_id)
    if before_id is not None:
        query = query.filter(Conversation.id < before_id)
    return query.order_by(Conversation.id.desc()).limit(min(limit, MAX_CONVERSATIONS)).all()


def create_conversation(db: Session, project: Project, payload: ConversationCreate) -> Conversation:
    conversation = Conversation(project_id=project.id, title=payload.title)
    db.add(conversation)
    db.flush()
    return conversation


def get_conversation_or_404(db: Session, project_id: int, conversation_id: int) -> Conversation:
    conversation = db.query(Conversation).filter(Conversation.id == conversation_id, Conversation.project_id == project_id).first()
    if conversation is None:
        raise ApplicationError(status_code=404, detail="Conversation not found.")
    return conversation


def list_messages(db: Session, project_id: int, conversation_id: int, *, limit: int, after_id: int | None = None) -> list[Message]:
    query = db.query(Message).filter(Message.project_id == project_id, Message.conversation_id == conversation_id)
    if after_id is not None:
        query = query.filter(Message.id > after_id)
    return query.order_by(Message.id.asc()).limit(min(limit, MAX_MESSAGES)).all()


def append_message(db: Session, project: Project, conversation: Conversation, payload: MessageCreate) -> Message:
    message = Message(
        project_id=project.id,
        conversation_id=conversation.id,
        kind=payload.kind,
        author_type="user",
        content=payload.content,
    )
    db.add(message)
    db.flush()
    return message


def list_context_versions(
    db: Session, project_id: int, conversation_id: int, *, limit: int, before_id: int | None = None
) -> list[ContextVersion]:
    query = (
        db.query(ContextVersion)
        .options(defer(ContextVersion.snapshot_json))
        .filter(ContextVersion.project_id == project_id, ContextVersion.conversation_id == conversation_id)
    )
    if before_id is not None:
        query = query.filter(ContextVersion.id < before_id)
    return query.order_by(ContextVersion.id.desc()).limit(min(limit, MAX_CONTEXT_VERSIONS)).all()


def create_context_version(
    db: Session,
    project: Project,
    conversation: Conversation,
    payload: ContextVersionCreate,
) -> ContextVersion:
    message_ids = list(payload.message_ids)
    evidence_ids = list(payload.evidence_ids)
    if len(message_ids) > MAX_CONTEXT_MESSAGES or len(evidence_ids) > MAX_CONTEXT_EVIDENCE:
        raise ApplicationError(status_code=422, detail="The selected context exceeds the frozen snapshot limits.")
    if len(set(message_ids)) != len(message_ids):
        raise ApplicationError(status_code=422, detail="Duplicate message references are not allowed in a context version.")
    if len(set(evidence_ids)) != len(evidence_ids):
        raise ApplicationError(status_code=422, detail="Duplicate evidence references are not allowed in a context version.")

    messages = (
        db.query(Message)
        .filter(
            Message.project_id == project.id,
            Message.conversation_id == conversation.id,
            Message.id.in_(message_ids),
        )
        .order_by(Message.id.asc())
        .all()
    )
    if len(messages) != len(message_ids):
        raise ApplicationError(status_code=422, detail="All selected messages must belong to this conversation.")
    evidence_rows = (
        db.query(Evidence)
        .filter(
            Evidence.project_id == project.id,
            Evidence.deleted_at.is_(None),
            Evidence.id.in_(evidence_ids),
        )
        .order_by(Evidence.id.asc())
        .all()
    )
    if len(evidence_rows) != len(evidence_ids):
        raise ApplicationError(status_code=422, detail="All selected evidence must belong to this project and not be deleted.")

    snapshot: dict[str, Any] = {
        "schema_version": CONTEXT_SNAPSHOT_SCHEMA_VERSION,
        "project_id": project.id,
        "conversation_id": conversation.id,
        "messages": [
            {
                "id": message.id,
                "kind": message.kind,
                "author_type": message.author_type,
                "content": message.content,
            }
            for message in messages
        ],
        "evidence": [
            {
                "id": evidence.id,
                "checksum": evidence.checksum,
            }
            for evidence in evidence_rows
        ],
    }
    canonical = canonical_snapshot_json(snapshot)
    if len(canonical.encode("utf-8")) > MAX_CONTEXT_SNAPSHOT_BYTES:
        raise ApplicationError(status_code=422, detail="The selected context exceeds the serialized snapshot size limit.")
    version = ContextVersion(
        project_id=project.id,
        conversation_id=conversation.id,
        digest=hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
        snapshot_json=canonical,
    )
    db.add(version)
    db.flush()
    return version


def get_context_version_or_404(
    db: Session,
    project_id: int,
    conversation_id: int,
    context_version_id: int,
) -> ContextVersion:
    version = (
        db.query(ContextVersion)
        .filter(
            ContextVersion.id == context_version_id,
            ContextVersion.project_id == project_id,
            ContextVersion.conversation_id == conversation_id,
        )
        .first()
    )
    if version is None:
        raise ApplicationError(status_code=404, detail="Context version not found.")
    return version
