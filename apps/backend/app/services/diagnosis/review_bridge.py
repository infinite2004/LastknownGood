"""Local-only diagnosis review bridge for a frozen conversation context version.

The bridge validates the immutable snapshot against current local records and
reuses the existing diagnosis preview builder with an explicit evidence list.
It never writes project/consent records, queues jobs, or calls a provider.

The validated preparation is shared with the exact outbound candidate preview
in ``outbound_candidate`` so both paths revalidate identical snapshot, message,
evidence, file/image and budget-bound data.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ApplicationError
from app.core.paths import project_dir
from app.db.models.entities import ContextVersion, Conversation, Evidence, Message, Observation, Project
from app.domain.redaction import is_within_directory, redact_secrets
from app.schemas.contracts import (
    DiagnosisContextPreview,
    DiagnosisReviewMessage,
    DiagnosisReviewPreview,
    DiagnosisReviewRequest,
)
from app.services.assistant import (
    CONTEXT_SNAPSHOT_SCHEMA_VERSION,
    MAX_CONTEXT_EVIDENCE,
    MAX_CONTEXT_MESSAGES,
    MAX_CONTEXT_SNAPSHOT_BYTES,
    MAX_MESSAGE_CHARS,
    canonical_snapshot_json,
    snapshot_digest,
)
from app.services.diagnosis.context_builder import build_context_preview

_SNAPSHOT_KEYS = {"schema_version", "project_id", "conversation_id", "messages", "evidence"}
_MESSAGE_KEYS = {"id", "kind", "author_type", "content"}
_EVIDENCE_KEYS = {"id", "checksum"}
_CHECKSUM_PATTERN = re.compile(r"^[0-9a-f]{64}$")
_MAX_REFERENCE_ID = 2**63 - 1


def _invalid_snapshot(detail: str = "The frozen context snapshot failed integrity validation.") -> ApplicationError:
    return ApplicationError(status_code=409, detail=detail)


def _is_reference_id(value: Any) -> bool:
    return type(value) is int and 1 <= value <= _MAX_REFERENCE_ID


def parse_frozen_snapshot(
    version: ContextVersion, project: Project, conversation: Conversation
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Validate the immutable stored record, independent of current evidence eligibility."""
    try:
        snapshot = json.loads(version.snapshot_json)
    except (TypeError, json.JSONDecodeError) as error:
        raise _invalid_snapshot() from error
    if not isinstance(snapshot, dict) or set(snapshot) != _SNAPSHOT_KEYS:
        raise _invalid_snapshot()
    try:
        canonical = canonical_snapshot_json(snapshot)
    except (TypeError, ValueError) as error:
        raise _invalid_snapshot() from error
    if len(canonical.encode("utf-8")) > MAX_CONTEXT_SNAPSHOT_BYTES:
        raise _invalid_snapshot("The frozen context snapshot exceeds the serialized size limit.")
    if canonical != version.snapshot_json or snapshot_digest(snapshot) != version.digest:
        raise _invalid_snapshot("The stored context version does not match its canonical snapshot digest.")
    if (
        type(snapshot["schema_version"]) is not int
        or snapshot["schema_version"] != CONTEXT_SNAPSHOT_SCHEMA_VERSION
        or type(snapshot["project_id"]) is not int
        or snapshot["project_id"] != project.id
        or type(snapshot["conversation_id"]) is not int
        or snapshot["conversation_id"] != conversation.id
    ):
        raise _invalid_snapshot("The frozen context snapshot does not belong to this project conversation.")

    raw_messages = snapshot["messages"]
    raw_evidence = snapshot["evidence"]
    if not isinstance(raw_messages, list) or not (1 <= len(raw_messages) <= MAX_CONTEXT_MESSAGES):
        raise _invalid_snapshot()
    if not isinstance(raw_evidence, list) or len(raw_evidence) > MAX_CONTEXT_EVIDENCE:
        raise _invalid_snapshot()

    messages: list[dict[str, Any]] = []
    previous_message_id = 0
    for item in raw_messages:
        if not isinstance(item, dict) or set(item) != _MESSAGE_KEYS:
            raise _invalid_snapshot()
        message_id = item["id"]
        kind = item["kind"]
        if (
            not _is_reference_id(message_id)
            or message_id <= previous_message_id
            or not isinstance(kind, str)
            or kind not in {"note", "draft"}
            or item["author_type"] != "user"
            or not isinstance(item["content"], str)
            or len(item["content"]) > MAX_MESSAGE_CHARS
        ):
            raise _invalid_snapshot()
        previous_message_id = message_id
        messages.append(item)

    evidence: list[dict[str, Any]] = []
    previous_evidence_id = 0
    for item in raw_evidence:
        if not isinstance(item, dict) or set(item) != _EVIDENCE_KEYS:
            raise _invalid_snapshot()
        evidence_id = item["id"]
        checksum = item["checksum"]
        if (
            not _is_reference_id(evidence_id)
            or evidence_id <= previous_evidence_id
            or (checksum is not None and (not isinstance(checksum, str) or _CHECKSUM_PATTERN.fullmatch(checksum) is None))
        ):
            raise _invalid_snapshot()
        previous_evidence_id = evidence_id
        evidence.append(item)
    return messages, evidence


def _validate_current_messages(
    db: Session,
    project: Project,
    conversation: Conversation,
    snapshot_messages: list[dict[str, Any]],
) -> None:
    message_ids = [int(item["id"]) for item in snapshot_messages]
    rows = (
        db.query(Message)
        .filter(
            Message.project_id == project.id,
            Message.conversation_id == conversation.id,
            Message.id.in_(message_ids),
        )
        .all()
    )
    current = {row.id: row for row in rows}
    if len(current) != len(message_ids):
        raise ApplicationError(
            status_code=409,
            detail="The frozen context references a message that is no longer available in this conversation.",
        )
    for item in snapshot_messages:
        message = current[int(item["id"])]
        if message.kind != item["kind"] or message.author_type != item["author_type"] or message.content != item["content"]:
            raise ApplicationError(
                status_code=409,
                detail=f"Selected message #{message.id} no longer matches the frozen context snapshot.",
            )


def _validate_selected_file(evidence: Evidence) -> None:
    """Reject changed or missing file-backed evidence before preview extraction is used."""
    if evidence.file_path is None and evidence.checksum is None:
        return  # Explicitly recorded local evidence without a source artifact.
    label = "image" if (evidence.mime_type or "").startswith("image/") else "file"
    prefix = f"Selected {label} evidence #{evidence.id}"
    if not evidence.file_path or not evidence.checksum:
        raise _invalid_snapshot(f"{prefix} could not be read with a verified checksum.")
    path = Path(evidence.file_path)
    root = project_dir(evidence.project_id, "evidence")
    if not is_within_directory(str(root), str(path)) or path.is_symlink():
        raise _invalid_snapshot(f"{prefix} failed the project-boundary check.")
    limit = get_settings().max_evidence_bytes
    try:
        if not path.is_file():
            raise OSError("Not a regular file")
        with path.open("rb") as source:
            data = source.read(limit + 1)
    except OSError as error:
        raise _invalid_snapshot(f"{prefix} could not be read.") from error
    if len(data) > limit or hashlib.sha256(data).hexdigest() != evidence.checksum:
        raise _invalid_snapshot(f"{prefix} changed after upload or exceeds the evidence size limit.")


def _validate_current_evidence(
    db: Session,
    project: Project,
    snapshot_evidence: list[dict[str, Any]],
) -> list[Evidence]:
    evidence_ids = [int(item["id"]) for item in snapshot_evidence]
    if not evidence_ids:
        return []
    rows = db.query(Evidence).filter(Evidence.id.in_(evidence_ids)).all()
    current = {row.id: row for row in rows}
    selected: list[Evidence] = []
    for item in snapshot_evidence:
        evidence_id = int(item["id"])
        evidence = current.get(evidence_id)
        if evidence is None:
            raise ApplicationError(
                status_code=409,
                detail=f"Selected evidence #{evidence_id} is no longer available.",
            )
        if evidence.project_id != project.id:
            raise ApplicationError(
                status_code=409,
                detail=f"Selected evidence #{evidence_id} no longer belongs to this project.",
            )
        if evidence.deleted_at is not None:
            raise ApplicationError(
                status_code=409,
                detail=f"Selected evidence #{evidence_id} was deleted; create a new context version without it.",
            )
        if evidence.checksum != item["checksum"]:
            raise ApplicationError(
                status_code=409,
                detail=f"Selected evidence #{evidence_id} no longer matches the frozen checksum; create a new context version.",
            )
        if not evidence.include_in_ai_context:
            raise ApplicationError(
                status_code=409,
                detail=(
                    f"Selected evidence #{evidence_id} is no longer eligible for diagnosis (excluded in evidence settings). "
                    "Re-enable it or create a new context version; it is not silently omitted."
                ),
            )
        _validate_selected_file(evidence)
        selected.append(evidence)
    return selected


def _validate_preview_selection(
    preview: DiagnosisContextPreview,
    selected_evidence_ids: list[int],
    selected_rows: list[Evidence],
) -> None:
    summaries = {int(item["id"]): item for item in preview.context.evidence_summary}
    included_ids = {item.id for item in preview.included_evidence if item.included}
    for evidence_id in selected_evidence_ids:
        if evidence_id not in summaries or evidence_id not in included_ids:
            raise ApplicationError(
                status_code=409,
                detail=f"Selected evidence #{evidence_id} could not be included in the diagnosis review preview.",
            )
    for row in selected_rows:
        if not (row.mime_type or "").startswith("image/"):
            continue
        summary = summaries[row.id]
        if summary.get("image_attached") is not True:
            reason = summary.get("image_reason") or "omitted by diagnosis safety or budget limits"
            raise ApplicationError(
                status_code=409,
                detail=(
                    f"Selected image evidence #{row.id} could not be attached: {reason} "
                    "Create a new context version that excludes it before review."
                ),
            )


@dataclass(frozen=True)
class ValidatedFrozenContext:
    """Shared revalidated frozen-context data for review and candidate previews."""

    snapshot_messages: list[dict[str, Any]]
    snapshot_evidence: list[dict[str, Any]]
    selected_evidence_rows: list[Evidence]
    symptom: Observation
    base_preview: DiagnosisContextPreview
    review_messages: list[DiagnosisReviewMessage]
    review_redactions_applied: int


def prepare_frozen_context(
    db: Session,
    project: Project,
    conversation: Conversation,
    version: ContextVersion,
    *,
    symptom_observation_id: int,
    include_serial: bool,
) -> ValidatedFrozenContext:
    """Revalidate frozen snapshot/current references and build shared preview data."""
    if project.archived_at is not None or conversation.project_id != project.id:
        raise ApplicationError(status_code=404, detail="Project conversation not found.")
    if version.project_id != project.id or version.conversation_id != conversation.id:
        raise ApplicationError(status_code=404, detail="Context version not found.")
    snapshot_messages, snapshot_evidence = parse_frozen_snapshot(version, project, conversation)
    _validate_current_messages(db, project, conversation, snapshot_messages)
    selected_rows = _validate_current_evidence(db, project, snapshot_evidence)

    symptom = (
        db.query(Observation)
        .filter(
            Observation.id == symptom_observation_id,
            Observation.project_id == project.id,
            Observation.type == "symptom",
        )
        .first()
    )
    if symptom is None:
        raise ApplicationError(
            status_code=409,
            detail="Select an existing symptom observation for this project before reviewing frozen context.",
        )

    selected_evidence_ids = [int(item["id"]) for item in snapshot_evidence]
    base = build_context_preview(
        db,
        project,
        symptom,
        included_evidence_ids=selected_evidence_ids,
        include_serial=include_serial,
    )
    _validate_preview_selection(base, selected_evidence_ids, selected_rows)

    review_messages: list[DiagnosisReviewMessage] = []
    review_redactions = 0
    for item in snapshot_messages:
        content, hits = redact_secrets(str(item["content"]))
        review_redactions += hits
        review_messages.append(
            DiagnosisReviewMessage(
                id=int(item["id"]),
                kind=item["kind"],
                author_type=item["author_type"],
                content=content,
            )
        )
    return ValidatedFrozenContext(
        snapshot_messages=snapshot_messages,
        snapshot_evidence=snapshot_evidence,
        selected_evidence_rows=selected_rows,
        symptom=symptom,
        base_preview=base,
        review_messages=review_messages,
        review_redactions_applied=review_redactions,
    )


def review_digest(
    base: DiagnosisContextPreview,
    version: ContextVersion,
    review_messages: list[DiagnosisReviewMessage],
) -> str:
    material = {
        "review_kind": "conversation_context_version_local_diagnosis_review",
        "local_only": True,
        "consent_for_diagnosis": False,
        "submission_allowed": False,
        "context_version_id": version.id,
        "context_version_digest": version.digest,
        "base_preview_digest": base.preview_digest,
        "review_input_authority": "user_authored_context_only",
        "review_messages": [message.model_dump() for message in review_messages],
    }
    canonical = json.dumps(material, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_diagnosis_review_preview(
    db: Session,
    project: Project,
    conversation: Conversation,
    version: ContextVersion,
    payload: DiagnosisReviewRequest,
) -> DiagnosisReviewPreview:
    prepared = prepare_frozen_context(
        db,
        project,
        conversation,
        version,
        symptom_observation_id=payload.symptom_observation_id,
        include_serial=payload.include_serial,
    )
    base = prepared.base_preview
    data = base.model_dump()
    data.update(
        {
            "preview_digest": review_digest(base, version, prepared.review_messages),
            "redactions_applied": base.redactions_applied + prepared.review_redactions_applied,
            "local_only": True,
            "consent_for_diagnosis": False,
            "submission_allowed": False,
            "context_version_id": version.id,
            "context_version_digest": version.digest,
            "review_input_authority": "user_authored_context_only",
            "review_messages": [message.model_dump() for message in prepared.review_messages],
            "review_redactions_applied": prepared.review_redactions_applied,
        }
    )
    return DiagnosisReviewPreview.model_validate(data)
