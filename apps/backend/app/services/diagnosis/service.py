"""Diagnosis orchestration.

Flow: build context -> provider -> Pydantic contract validation -> deterministic
safety validation (independent of the provider) -> persist diagnosis, hypotheses,
and the single proposed experiment -> timeline event -> workflow transitions.
Invalid or unsafe provider output is rejected and recorded, never shown as a test.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import weakref
from datetime import UTC, datetime
from typing import cast

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ApplicationError
from app.db.models.entities import Diagnosis, DiagnosisRequestReceipt, Experiment, Hypothesis, Job, Observation, Project
from app.domain.safety import validate_test
from app.domain.workflow import WorkflowEvent, WorkflowState, can
from app.prompts.diagnosis_v1 import PROMPT_VERSION
from app.schemas.actions import DiagnosticAction
from app.schemas.contracts import (
    DiagnosisContextPreview,
    DiagnosisContextPreviewRequest,
    DiagnosisOut,
    DiagnosisOutboundCandidatePreview,
    DiagnosisRequest,
    DiagnosisResponse,
    DiagnosticContext,
    ExperimentOut,
    ExperimentRecordedResult,
    FrozenDiagnosisJobPayload,
    HypothesisEffect,
    HypothesisOut,
    HypothesisStatus,
    RiskLiteral,
)
from app.services.assistant import get_context_version_or_404, get_conversation_or_404
from app.services.diagnosis.actions import ActionDecision, compile_action
from app.services.diagnosis.anthropic_provider import AnthropicDiagnosisProvider
from app.services.diagnosis.context_builder import build_context_preview
from app.services.diagnosis.gemini_provider import GeminiDiagnosisProvider
from app.services.diagnosis.mock_provider import MockDiagnosisProvider
from app.services.diagnosis.openai_provider import OpenAIDiagnosisProvider
from app.services.diagnosis.outbound_candidate import frozen_request_key, verify_diagnosis_outbound_candidate
from app.services.diagnosis.provider import DiagnosisProvider, DiagnosisProviderError
from app.services.experiments import proposal_digest
from app.services.projects import apply_workflow_event
from app.services.timeline import record_event

_provider_override: DiagnosisProvider | None = None


def set_provider_for_tests(provider: DiagnosisProvider | None) -> None:
    global _provider_override
    _provider_override = provider


def get_provider() -> DiagnosisProvider:
    if _provider_override is not None:
        return _provider_override
    settings = get_settings()
    if settings.ai_provider == "anthropic":
        return AnthropicDiagnosisProvider(settings.ai_model)
    if settings.ai_provider == "openai":
        return OpenAIDiagnosisProvider(settings.openai_model)
    if settings.ai_provider == "gemini":
        return GeminiDiagnosisProvider(settings.gemini_model)
    return MockDiagnosisProvider()


def _latest_symptom(db: Session, project_id: int, observation_id: int | None) -> Observation:
    query = db.query(Observation).filter(Observation.project_id == project_id, Observation.type == "symptom")
    symptom = (
        query.filter(Observation.id == observation_id).first() if observation_id else query.order_by(Observation.created_at.desc()).first()
    )
    if symptom is None:
        raise ApplicationError(status_code=409, detail="Record a symptom before requesting a diagnosis.")
    return symptom


def _validate_visual_inspection(response: DiagnosisResponse, context: DiagnosticContext, provider_name: str) -> None:
    if provider_name == "mock":
        return
    attachments = context.image_attachments
    attached_ids = {image.evidence_id for image in attachments}
    inspected_ids = set(response.visual_inspection.image_evidence_ids)
    if inspected_ids != attached_ids:
        raise DiagnosisProviderError(
            "The AI response did not identify the exact circuit images it inspected.",
            code="invalid_visual_inspection",
        )
    if attached_ids and response.visual_inspection.quality == "not_analyzed":
        raise DiagnosisProviderError(
            "The AI response skipped the required circuit-photo inspection.",
            code="invalid_visual_inspection",
        )
    if response.visual_inspection.quality == "unusable" and not response.visual_inspection.retake_guidance:
        raise DiagnosisProviderError(
            "The AI marked the circuit photo unusable without explaining how to retake it.",
            code="invalid_visual_inspection",
        )


def _validate_grounding(response: DiagnosisResponse, context: DiagnosticContext) -> None:
    eligible = {
        int(item["id"])
        for item in context.evidence_summary
        if not str(item.get("mime_type", "")).startswith("image/") or item.get("image_attached")
    }
    for hypothesis in response.hypotheses:
        supporting = set(hypothesis.supporting_evidence_ids)
        contradicting = set(hypothesis.contradicting_evidence_ids)
        if not (supporting | contradicting).issubset(eligible) or supporting & contradicting:
            raise DiagnosisProviderError(
                "Hypothesis evidence references must identify distinct evidence actually included in this diagnosis.",
                code="invalid_evidence_reference",
            )
        if not supporting and not contradicting:
            hypothesis.uncertainties.append("No file evidence references were supplied; this explanation is not file-grounded.")


def _previous_matching_action(
    db: Session, project: Project, action: DiagnosticAction, fingerprint: str, context: DiagnosticContext
) -> Experiment | None:
    previous = (
        db.query(Experiment)
        .filter(
            Experiment.project_id == project.id,
            Experiment.status == "completed",
            Experiment.project_revision == project.revision,
            Experiment.proposal_digest == fingerprint,
        )
        .order_by(Experiment.id.desc())
        .limit(100)
        .all()
    )
    requested = action.model_dump(exclude={"project_revision"})
    for item in previous:
        if (
            item.action_json
            and DiagnosticAction.model_validate_json(item.action_json).model_dump(exclude={"project_revision"}) == requested
        ):
            prior_diagnosis = db.get(Diagnosis, item.diagnosis_id)
            if prior_diagnosis is None:
                continue
            prior_context = json.loads(prior_diagnosis.input_context_json)
            current = context.model_dump()
            fields = ("symptom", "serial_excerpt", "evidence_summary", "recent_changes", "frozen_user_context")
            if all(prior_context.get(field) == current.get(field) for field in fields):
                return item
    return None


def preview_diagnosis(
    db: Session,
    project: Project,
    request: DiagnosisContextPreviewRequest | DiagnosisRequest | None,
) -> DiagnosisContextPreview:
    symptom = _latest_symptom(db, project.id, request.symptom_observation_id if request else None)
    return build_context_preview(
        db,
        project,
        symptom,
        included_evidence_ids=request.included_evidence_ids if request else None,
        include_serial=request.include_serial if request else True,
    )


_inflight: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, set[tuple[str, int]]] = weakref.WeakKeyDictionary()


async def run_diagnosis(
    db: Session,
    project: Project,
    request: DiagnosisRequest | None,
    *,
    frozen_job: FrozenDiagnosisJobPayload | None = None,
    job_id: int | None = None,
) -> DiagnosisOut:
    active = _inflight.setdefault(asyncio.get_running_loop(), set())
    key = (str(get_settings().data_dir.resolve()), project.id)
    if key in active:
        raise ApplicationError(status_code=409, detail="A diagnosis is already in progress for this project.")
    active.add(key)
    try:
        return await _run_diagnosis(db, project, request, frozen_job=frozen_job, job_id=job_id)
    finally:
        active.discard(key)


def _prepare_frozen_diagnosis(
    db: Session,
    project: Project,
    payload: FrozenDiagnosisJobPayload,
    job_id: int | None,
    *,
    claimed: bool = False,
) -> tuple[DiagnosisOutboundCandidatePreview, str]:
    job = db.get(Job, job_id) if job_id is not None else None
    if (
        not payload.approved
        or job is None
        or job.project_id != project.id
        or job.kind != "diagnosis"
        or job.status != "running"
        or job.cancel_requested
        or job.attempts != 1
        or json.loads(job.payload_json) != {"frozen_submission": payload.model_dump()}
    ):
        raise ApplicationError(status_code=409, detail="A running, explicitly approved frozen diagnosis job is required.")
    receipt_key = frozen_request_key(project.id, payload.request_id)
    receipt = db.get(DiagnosisRequestReceipt, receipt_key)
    if (
        receipt is None
        or receipt.project_id != project.id
        or receipt.diagnosis_id is not None
        or receipt.reserved_job_id != job.id
        or (receipt.dispatch_claimed_at is not None) != claimed
        or receipt.context_digest != payload.candidate_approval_digest
    ):
        raise ApplicationError(status_code=409, detail="The frozen diagnosis receipt is missing, mismatched or already consumed.")
    conversation = get_conversation_or_404(db, project.id, payload.conversation_id)
    version = get_context_version_or_404(db, project.id, conversation.id, payload.context_version_id)
    candidate = verify_diagnosis_outbound_candidate(
        db,
        project,
        conversation,
        version,
        symptom_observation_id=payload.symptom_observation_id,
        include_serial=payload.include_serial,
        candidate_approval_digest=payload.candidate_approval_digest,
    )
    return candidate, receipt_key


async def _run_diagnosis(
    db: Session,
    project: Project,
    request: DiagnosisRequest | None,
    *,
    frozen_job: FrozenDiagnosisJobPayload | None = None,
    job_id: int | None = None,
) -> DiagnosisOut:
    if project.archived_at is not None:
        raise ApplicationError(status_code=409, detail="Archived projects cannot request diagnosis.")
    if not can(WorkflowState(project.workflow_state), WorkflowEvent.DIAGNOSIS_REQUESTED):
        raise ApplicationError(status_code=409, detail="Finish the active workflow or report a new symptom before diagnosis.")
    receipt_key: str | None = None
    context: DiagnosticContext
    frozen_candidate: DiagnosisOutboundCandidatePreview | None = None
    if frozen_job is not None:
        if request is not None:
            raise ApplicationError(status_code=409, detail="Frozen and ordinary diagnosis requests cannot be combined.")
        symptom = _latest_symptom(db, project.id, frozen_job.symptom_observation_id)
        frozen_candidate, receipt_key = _prepare_frozen_diagnosis(db, project, frozen_job, job_id)
        claimed = (
            db.query(DiagnosisRequestReceipt)
            .filter(
                DiagnosisRequestReceipt.request_key == receipt_key,
                DiagnosisRequestReceipt.reserved_job_id == job_id,
                DiagnosisRequestReceipt.dispatch_claimed_at.is_(None),
                DiagnosisRequestReceipt.diagnosis_id.is_(None),
            )
            .update({DiagnosisRequestReceipt.dispatch_claimed_at: datetime.now(UTC)}, synchronize_session=False)
        )
        if claimed != 1:
            db.rollback()
            raise ApplicationError(status_code=409, detail="This frozen diagnosis was already claimed. Fresh approval is required.")
        db.commit()  # durable one-use claim, even if process/network fails next
        # Revalidate once more after claiming and before any external call.
        frozen_candidate, receipt_key = _prepare_frozen_diagnosis(db, project, frozen_job, job_id, claimed=True)
        context = frozen_candidate.context
    else:
        symptom = _latest_symptom(db, project.id, request.symptom_observation_id if request else None)
        preview = build_context_preview(
            db,
            project,
            symptom,
            included_evidence_ids=request.included_evidence_ids if request else None,
            include_serial=request.include_serial if request else True,
        )
        if preview.transmission_required:
            if request is None or not request.approved_for_cloud:
                raise ApplicationError(
                    status_code=409, detail="Review and explicitly approve the exact outbound context before cloud diagnosis."
                )
            if request.preview_digest != preview.preview_digest:
                raise ApplicationError(
                    status_code=409, detail="The diagnosis context changed after preview. Review it again before sending."
                )
        context = preview.context
    provider = get_provider()
    revision = project.revision
    fingerprint = proposal_digest(db, project)
    # Release the read transaction before external I/O; compare again before persistence.
    db.rollback()
    settings = get_settings()
    binding = (
        settings.ai_provider,
        settings.active_ai_model,
        settings.provider_timeout_seconds,
        settings.provider_max_retries,
        settings.provider_context_max_characters,
    )
    if frozen_candidate is not None:
        if binding != (
            frozen_candidate.provider,
            frozen_candidate.model,
            frozen_candidate.provider_timeout_seconds,
            frozen_candidate.provider_max_retries,
            frozen_candidate.context_limit_characters,
        ) or (_provider_override is None and (provider.name != frozen_candidate.provider or provider.model != frozen_candidate.model)):
            raise ApplicationError(status_code=409, detail="Provider changed after frozen approval. Review again before sending.")
        # Receipt was committed with the queue admission, before any provider invocation.
    elif preview.transmission_required:
        assert request is not None
        if _provider_override is None and (provider.name != preview.provider or provider.model != preview.model):
            raise ApplicationError(status_code=409, detail="Provider changed after approval. Review context again.")
        receipt_key = hashlib.sha256(f"{project.id}:{request.request_id or preview.preview_digest}".encode()).hexdigest()
        db.add(DiagnosisRequestReceipt(request_key=receipt_key, project_id=project.id, context_digest=preview.preview_digest))
        try:
            db.commit()
        except IntegrityError as error:
            db.rollback()
            raise ApplicationError(
                status_code=409,
                detail=(
                    "This approved request was already submitted. Review a fresh preview with a new request ID before another paid request."
                ),
            ) from error
    try:
        response: DiagnosisResponse = await provider.diagnose(context)
        _validate_visual_inspection(response, context, provider.name)
        _validate_grounding(response, context)
    except DiagnosisProviderError as error:
        record_event(db, project.id, "diagnosis_failed", "Diagnosis failed", description=str(error))
        raise ApplicationError(
            status_code=502,
            detail=str(error),
            headers={
                "X-LKG-Suggestion": "Retry, or switch to Offline Demo Mode in Settings.",
                "X-LKG-Error-Code": error.code,
            },
        ) from error

    if binding != (
        settings.ai_provider,
        settings.active_ai_model,
        settings.provider_timeout_seconds,
        settings.provider_max_retries,
        settings.provider_context_max_characters,
    ):
        raise ApplicationError(
            status_code=409, detail="Provider settings changed during diagnosis; the result was withheld. Review before any new request."
        )
    db.refresh(project)
    if project.revision != revision or proposal_digest(db, project) != fingerprint:
        raise ApplicationError(status_code=409, detail="The project changed during diagnosis. Review it and request a fresh diagnosis.")
    if frozen_job is not None:
        _prepare_frozen_diagnosis(db, project, frozen_job, job_id, claimed=True)
    apply_workflow_event(db, project, WorkflowEvent.DIAGNOSIS_REQUESTED)
    project.status = "broken"
    record_event(db, project.id, "diagnosis_requested", f"Diagnosis requested from {provider.name}/{provider.model}")
    if response.action is None:
        raise ApplicationError(
            status_code=422, detail="The safety validator requires a typed action v1; free-text instructions cannot authorize a test."
        )
    decision = compile_action(db, project, response.action)
    repeated = _previous_matching_action(db, project, response.action, fingerprint, context)
    if decision.test is not None and repeated is not None:
        outcome = repeated.result.hypothesis_effect if repeated.result else "unknown"
        decision = ActionDecision(
            None,
            clarification=(
                f"Supported action already completed in experiment #{repeated.id} ({outcome}). "
                "Review its result and add new evidence or a new symptom before repeating it.",
            ),
        )
        response.warnings.append("A redundant experiment was withheld; the previous result remains authoritative history.")
    test = decision.test
    verdict = (
        validate_test(test.model_dump(), board_voltage=project.board_profile.voltage_level if project.board_profile else None)
        if test
        else None
    )
    if verdict is not None and not verdict.allowed:
        raise ApplicationError(status_code=422, detail="The backend action failed the safety validator: " + "; ".join(verdict.reasons))

    diagnosis = Diagnosis(
        project_id=project.id,
        symptom_observation_id=symptom.id,
        model_provider=provider.name,
        model_name=provider.model,
        prompt_version=PROMPT_VERSION,
        input_context_json=context.model_dump_json(),
        summary=response.summary,
        visual_inspection_json=response.visual_inspection.model_dump_json(),
        missing_information_json=json.dumps(list(decision.clarification) or response.missing_information),
        warnings_json=json.dumps(response.warnings),
    )
    db.add(diagnosis)
    db.flush()

    if receipt_key is not None:
        receipt = db.get(DiagnosisRequestReceipt, receipt_key)
        if receipt is not None:
            receipt.diagnosis_id = diagnosis.id
    hypothesis_rows: list[Hypothesis] = []
    for rank, hypothesis in enumerate(response.hypotheses, start=1):
        row = Hypothesis(
            diagnosis_id=diagnosis.id,
            rank=rank,
            cause=hypothesis.cause,
            confidence=hypothesis.confidence,
            grounding_json=json.dumps(
                {
                    "supporting_evidence_ids": hypothesis.supporting_evidence_ids,
                    "contradicting_evidence_ids": hypothesis.contradicting_evidence_ids,
                    "uncertainties": hypothesis.uncertainties,
                }
            ),
            supporting_evidence_json=json.dumps(hypothesis.supporting_evidence),
            contradicting_evidence_json=json.dumps(hypothesis.contradicting_evidence),
            status="unconfirmed",  # Only recorded experiment results can confirm/reject a hypothesis.
        )
        db.add(row)
        hypothesis_rows.append(row)
    db.flush()

    if test is None:
        project.workflow_state = WorkflowState.OBSERVING.value
        record_event(db, project.id, "diagnosis_clarification_requested", "More information required; no experiment authorized")
        return serialize_diagnosis(diagnosis)
    assert verdict is not None
    experiment = Experiment(
        project_id=project.id,
        diagnosis_id=diagnosis.id,
        action_json=response.action.model_dump_json(),
        project_revision=project.revision,
        proposal_digest=proposal_digest(db, project),
        hypothesis_id=hypothesis_rows[0].id,
        title=test.title,
        rationale=test.rationale,
        instructions_json=json.dumps(test.instructions),
        allowed_changes_json=json.dumps(test.allowed_changes),
        risk_level=verdict.risk.value,
        requires_confirmation=verdict.requires_confirmation,
        expected_outcomes_json=json.dumps([o.model_dump() for o in test.expected_outcomes]),
        status="proposed",
    )
    db.add(experiment)
    db.flush()

    apply_workflow_event(db, project, WorkflowEvent.TEST_PROPOSED)
    record_event(
        db,
        project.id,
        "diagnosis_completed",
        f"Diagnosis complete: {response.summary[:120]}",
        related_entity_type="diagnosis",
        related_entity_id=diagnosis.id,
    )
    record_event(
        db, project.id, "test_proposed", f"Test proposed: {test.title}", related_entity_type="experiment", related_entity_id=experiment.id
    )
    return serialize_diagnosis(diagnosis, proposed_experiment_id=experiment.id)


def serialize_diagnosis(diagnosis: Diagnosis, *, proposed_experiment_id: int | None = None, include_context: bool = False) -> DiagnosisOut:
    return DiagnosisOut(
        id=diagnosis.id,
        project_id=diagnosis.project_id,
        model_provider=diagnosis.model_provider,
        model_name=diagnosis.model_name,
        prompt_version=diagnosis.prompt_version,
        summary=diagnosis.summary,
        status=diagnosis.status,
        created_at=diagnosis.created_at,
        hypotheses=[
            HypothesisOut(
                id=h.id,
                rank=h.rank,
                cause=h.cause,
                confidence=h.confidence,
                **json.loads(h.grounding_json or "{}"),
                status=cast(HypothesisStatus, h.status),
                supporting_evidence=json.loads(h.supporting_evidence_json or "[]"),
                contradicting_evidence=json.loads(h.contradicting_evidence_json or "[]"),
            )
            for h in diagnosis.hypotheses
        ],
        visual_inspection=json.loads(diagnosis.visual_inspection_json or "{}"),
        missing_information=json.loads(diagnosis.missing_information_json or "[]"),
        warnings=json.loads(diagnosis.warnings_json or "[]"),
        input_context=json.loads(diagnosis.input_context_json) if include_context else None,
        proposed_experiment_id=proposed_experiment_id,
    )


def serialize_experiment(experiment: Experiment) -> ExperimentOut:
    action = DiagnosticAction.model_validate_json(experiment.action_json) if experiment.action_json else None
    power_off = action is not None and action.kind in {"inspect_pin", "inspect_component", "inspect_power"}
    result = experiment.result if experiment.status == "completed" else None
    recorded = (
        ExperimentRecordedResult(
            outcome=result.outcome,
            notes=result.notes,
            hypothesis_effect=cast(HypothesisEffect, result.hypothesis_effect),
            evidence_ids=json.loads(result.evidence_ids_json or "[]"),
            recorded_at=result.created_at,
            after_state_recorded=bool(result.after_state_json),
        )
        if result is not None
        else None
    )
    return ExperimentOut(
        action=action,
        prerequisites=["Disconnect board and peripheral power before inspection."] if power_off else [],
        power_disconnected=power_off,
        reversible=True,
        before_state_recorded=bool(experiment.before_state_json),
        confirmation_acknowledged_at=experiment.confirmation_acknowledged_at,
        recorded_result=recorded,
        id=experiment.id,
        project_id=experiment.project_id,
        diagnosis_id=experiment.diagnosis_id,
        hypothesis_id=experiment.hypothesis_id,
        title=experiment.title,
        rationale=experiment.rationale,
        instructions=json.loads(experiment.instructions_json or "[]"),
        allowed_changes=json.loads(experiment.allowed_changes_json or "[]"),
        risk_level=cast(RiskLiteral, experiment.risk_level),
        requires_confirmation=experiment.requires_confirmation,
        expected_outcomes=json.loads(experiment.expected_outcomes_json or "[]"),
        status=experiment.status,
        started_at=experiment.started_at,
        completed_at=experiment.completed_at,
        cancelled_at=experiment.cancelled_at,
        created_at=experiment.created_at,
    )
