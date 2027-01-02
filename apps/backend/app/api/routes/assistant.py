"""Project-scoped local conversation, append-only user message, and frozen context version routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ApplicationError
from app.db.models.entities import ContextVersion, Conversation, DiagnosisRequestReceipt, Message
from app.db.session import get_db
from app.domain.workflow import WorkflowEvent, WorkflowState, can
from app.schemas.contracts import (
    ContextVersionCreate,
    ContextVersionOut,
    ContextVersionSummary,
    ConversationCreate,
    ConversationOut,
    DiagnosisOutboundCandidatePreview,
    DiagnosisOutboundCandidateRequest,
    DiagnosisReviewPreview,
    DiagnosisReviewRequest,
    FrozenDiagnosisJobPayload,
    FrozenDiagnosisSubmissionRequest,
    JobOut,
    MessageCreate,
    MessageOut,
)
from app.services import assistant as assistant_service
from app.services import projects as project_service
from app.services.diagnosis.outbound_candidate import (
    build_diagnosis_outbound_candidate_preview,
    frozen_request_key,
    verify_diagnosis_outbound_candidate,
)
from app.services.diagnosis.review_bridge import build_diagnosis_review_preview, parse_frozen_snapshot
from app.services.jobs import JobQueueError, get_job_manager, serialize_job

assistant_router = APIRouter(tags=["assistant"])


@assistant_router.get("/projects/{project_id}/conversations", response_model=list[ConversationOut])
def list_conversations(
    project_id: int,
    limit: int = Query(default=100, ge=1, le=assistant_service.MAX_CONVERSATIONS),
    before_id: int | None = Query(default=None, ge=1),
    db: Session = Depends(get_db, scope="function"),
) -> list[Conversation]:
    project_service.get_project_or_404(db, project_id)
    return assistant_service.list_conversations(db, project_id, limit=limit, before_id=before_id)


@assistant_router.post("/projects/{project_id}/conversations", response_model=ConversationOut, status_code=201)
def create_conversation(
    project_id: int,
    payload: ConversationCreate,
    db: Session = Depends(get_db, scope="function"),
) -> Conversation:
    project = project_service.get_project_or_404(db, project_id)
    return assistant_service.create_conversation(db, project, payload)


@assistant_router.get(
    "/projects/{project_id}/conversations/{conversation_id}/messages",
    response_model=list[MessageOut],
)
def list_messages(
    project_id: int,
    conversation_id: int,
    limit: int = Query(default=200, ge=1, le=assistant_service.MAX_MESSAGES),
    after_id: int | None = Query(default=None, ge=1),
    db: Session = Depends(get_db, scope="function"),
) -> list[Message]:
    project_service.get_project_or_404(db, project_id)
    assistant_service.get_conversation_or_404(db, project_id, conversation_id)
    return assistant_service.list_messages(db, project_id, conversation_id, limit=limit, after_id=after_id)


@assistant_router.post(
    "/projects/{project_id}/conversations/{conversation_id}/messages",
    response_model=MessageOut,
    status_code=201,
)
def append_message(
    project_id: int,
    conversation_id: int,
    payload: MessageCreate,
    db: Session = Depends(get_db, scope="function"),
) -> Message:
    project = project_service.get_project_or_404(db, project_id)
    conversation = assistant_service.get_conversation_or_404(db, project_id, conversation_id)
    return assistant_service.append_message(db, project, conversation, payload)


@assistant_router.get(
    "/projects/{project_id}/conversations/{conversation_id}/context-versions",
    response_model=list[ContextVersionSummary],
)
def list_context_versions(
    project_id: int,
    conversation_id: int,
    limit: int = Query(default=50, ge=1, le=assistant_service.MAX_CONTEXT_VERSIONS),
    before_id: int | None = Query(default=None, ge=1),
    db: Session = Depends(get_db, scope="function"),
) -> list[ContextVersion]:
    project_service.get_project_or_404(db, project_id)
    assistant_service.get_conversation_or_404(db, project_id, conversation_id)
    return assistant_service.list_context_versions(db, project_id, conversation_id, limit=limit, before_id=before_id)


@assistant_router.post(
    "/projects/{project_id}/conversations/{conversation_id}/context-versions",
    response_model=ContextVersionOut,
    status_code=201,
)
def create_context_version(
    project_id: int,
    conversation_id: int,
    payload: ContextVersionCreate,
    db: Session = Depends(get_db, scope="function"),
) -> ContextVersion:
    project = project_service.get_project_or_404(db, project_id)
    conversation = assistant_service.get_conversation_or_404(db, project_id, conversation_id)
    return assistant_service.create_context_version(db, project, conversation, payload)


@assistant_router.get(
    "/projects/{project_id}/conversations/{conversation_id}/context-versions/{context_version_id}",
    response_model=ContextVersionOut,
)
def get_context_version(
    project_id: int,
    conversation_id: int,
    context_version_id: int,
    db: Session = Depends(get_db, scope="function"),
) -> ContextVersion:
    project = project_service.get_project_or_404(db, project_id)
    conversation = assistant_service.get_conversation_or_404(db, project_id, conversation_id)
    version = assistant_service.get_context_version_or_404(db, project_id, conversation_id, context_version_id)
    # History remains readable after evidence deletion, but a corrupt or wrongly
    # scoped record must never be rendered as the reviewed frozen snapshot.
    parse_frozen_snapshot(version, project, conversation)
    return version


@assistant_router.post(
    "/projects/{project_id}/conversations/{conversation_id}/context-versions/{context_version_id}/diagnosis-review",
    response_model=DiagnosisReviewPreview,
)
def preview_context_version_diagnosis_review(
    project_id: int,
    conversation_id: int,
    context_version_id: int,
    payload: DiagnosisReviewRequest,
    db: Session = Depends(get_db, scope="function"),
) -> DiagnosisReviewPreview:
    project = project_service.get_project_or_404(db, project_id)
    conversation = assistant_service.get_conversation_or_404(db, project_id, conversation_id)
    version = assistant_service.get_context_version_or_404(db, project_id, conversation_id, context_version_id)
    return build_diagnosis_review_preview(db, project, conversation, version, payload)


@assistant_router.post(
    "/projects/{project_id}/conversations/{conversation_id}/context-versions/{context_version_id}/diagnosis-outbound-preview",
    response_model=DiagnosisOutboundCandidatePreview,
)
def preview_context_version_diagnosis_outbound_candidate(
    project_id: int,
    conversation_id: int,
    context_version_id: int,
    payload: DiagnosisOutboundCandidateRequest,
    db: Session = Depends(get_db, scope="function"),
) -> DiagnosisOutboundCandidatePreview:
    project = project_service.get_project_or_404(db, project_id)
    conversation = assistant_service.get_conversation_or_404(db, project_id, conversation_id)
    version = assistant_service.get_context_version_or_404(db, project_id, conversation_id, context_version_id)
    return build_diagnosis_outbound_candidate_preview(db, project, conversation, version, payload)


@assistant_router.post(
    "/projects/{project_id}/conversations/{conversation_id}/context-versions/{context_version_id}/diagnosis-jobs",
    response_model=JobOut,
    status_code=202,
)
def submit_frozen_context_diagnosis_job(
    project_id: int,
    conversation_id: int,
    context_version_id: int,
    payload: FrozenDiagnosisSubmissionRequest,
    db: Session = Depends(get_db, scope="function"),
) -> JobOut:
    project = project_service.get_project_or_404(db, project_id)
    conversation = assistant_service.get_conversation_or_404(db, project_id, conversation_id)
    version = assistant_service.get_context_version_or_404(db, project_id, conversation_id, context_version_id)
    if not payload.approved:
        raise ApplicationError(status_code=409, detail="Explicit approval of the exact frozen diagnosis candidate is required.")
    if not can(WorkflowState(project.workflow_state), WorkflowEvent.DIAGNOSIS_REQUESTED):
        raise ApplicationError(status_code=409, detail="Finish the active workflow or report a new symptom before diagnosis.")
    candidate = verify_diagnosis_outbound_candidate(
        db,
        project,
        conversation,
        version,
        symptom_observation_id=payload.symptom_observation_id,
        include_serial=payload.include_serial,
        candidate_approval_digest=payload.candidate_approval_digest,
    )
    key = frozen_request_key(project_id, payload.request_id)
    if db.get(DiagnosisRequestReceipt, key) is not None:
        raise ApplicationError(
            status_code=409, detail="This frozen diagnosis request ID was already accepted. Review a fresh candidate before another run."
        )
    job_payload = FrozenDiagnosisJobPayload(**payload.model_dump(), conversation_id=conversation.id, context_version_id=version.id)
    # The receipt and queued job commit together. The one-use request ID is
    # reserved even if the job is later cancelled, blocked or interrupted.
    receipt = DiagnosisRequestReceipt(request_key=key, project_id=project.id, context_digest=candidate.candidate_approval_digest)
    db.add(receipt)
    try:
        job = get_job_manager().create(db, "diagnosis", project_id, {"frozen_submission": job_payload.model_dump()}, receipt=receipt)
    except IntegrityError as error:
        db.rollback()
        raise ApplicationError(status_code=409, detail="This frozen diagnosis request was already accepted.") from error
    except JobQueueError as error:
        raise ApplicationError(status_code=error.status_code, detail=str(error)) from error
    return serialize_job(job)
