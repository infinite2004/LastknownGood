"""Diagnosis orchestration.

Flow: build context -> provider -> Pydantic contract validation -> deterministic
safety validation (independent of the provider) -> persist diagnosis, hypotheses,
and the single proposed experiment -> timeline event -> workflow transitions.
Invalid or unsafe provider output is rejected and recorded, never shown as a test.
"""

from __future__ import annotations

import json
from typing import cast

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models.entities import Diagnosis, Experiment, Hypothesis, Observation, Project
from app.domain.safety import validate_test
from app.domain.workflow import WorkflowEvent
from app.schemas.contracts import (
    DiagnosisContextPreview,
    DiagnosisContextPreviewRequest,
    DiagnosisOut,
    DiagnosisRequest,
    DiagnosisResponse,
    ExperimentOut,
    HypothesisOut,
    HypothesisStatus,
    RiskLiteral,
)
from app.services.diagnosis.anthropic_provider import AnthropicDiagnosisProvider
from app.services.diagnosis.context_builder import build_context_preview
from app.services.diagnosis.mock_provider import MockDiagnosisProvider
from app.services.diagnosis.provider import DiagnosisProvider, DiagnosisProviderError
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
    return MockDiagnosisProvider()


def _latest_symptom(db: Session, project_id: int, observation_id: int | None) -> Observation:
    query = db.query(Observation).filter(Observation.project_id == project_id, Observation.type == "symptom")
    symptom = (
        query.filter(Observation.id == observation_id).first() if observation_id else query.order_by(Observation.created_at.desc()).first()
    )
    if symptom is None:
        raise HTTPException(status_code=409, detail="Record a symptom before requesting a diagnosis.")
    return symptom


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


async def run_diagnosis(db: Session, project: Project, request: DiagnosisRequest | None) -> DiagnosisOut:
    symptom = _latest_symptom(db, project.id, request.symptom_observation_id if request else None)
    apply_workflow_event(db, project, WorkflowEvent.DIAGNOSIS_REQUESTED)
    project.status = "broken" if project.status in ("setup", "unknown", "working") else project.status

    preview = build_context_preview(
        db,
        project,
        symptom,
        included_evidence_ids=request.included_evidence_ids if request else None,
        include_serial=request.include_serial if request else True,
    )
    if preview.transmission_required:
        if request is None or not request.approved_for_cloud:
            raise HTTPException(status_code=409, detail="Review and explicitly approve the exact outbound context before cloud diagnosis.")
        if request.preview_digest != preview.preview_digest:
            raise HTTPException(status_code=409, detail="The diagnosis context changed after preview. Review it again before sending.")
    context = preview.context
    provider = get_provider()
    record_event(db, project.id, "diagnosis_requested", f"Diagnosis requested from {provider.name}/{provider.model}")

    try:
        response: DiagnosisResponse = await provider.diagnose(context)
    except DiagnosisProviderError as error:
        record_event(db, project.id, "diagnosis_failed", "Diagnosis failed", description=str(error))
        raise HTTPException(
            status_code=502,
            detail=str(error),
            headers={
                "X-LKG-Suggestion": "Retry, or switch to Offline Demo Mode in Settings.",
                "X-LKG-Error-Code": error.code,
            },
        ) from error

    board_voltage = project.board_profile.voltage_level if project.board_profile else None
    verdict = validate_test(response.next_test.model_dump(), board_voltage=board_voltage)
    if not verdict.allowed:
        record_event(
            db, project.id, "diagnosis_rejected", "Proposed test rejected by safety validator", description="; ".join(verdict.reasons)
        )
        raise HTTPException(
            status_code=422,
            detail="The proposed test was rejected by the safety validator: " + "; ".join(verdict.reasons),
        )

    diagnosis = Diagnosis(
        project_id=project.id,
        symptom_observation_id=symptom.id,
        model_provider=provider.name,
        model_name=provider.model,
        prompt_version="v1",
        input_context_json=context.model_dump_json(),
        summary=response.summary,
        missing_information_json=json.dumps(response.missing_information),
        warnings_json=json.dumps(response.warnings),
    )
    db.add(diagnosis)
    db.flush()

    hypothesis_rows: list[Hypothesis] = []
    for rank, hypothesis in enumerate(response.hypotheses, start=1):
        row = Hypothesis(
            diagnosis_id=diagnosis.id,
            rank=rank,
            cause=hypothesis.cause,
            confidence=hypothesis.confidence,
            supporting_evidence_json=json.dumps(hypothesis.supporting_evidence),
            contradicting_evidence_json=json.dumps(hypothesis.contradicting_evidence),
            status=hypothesis.status,
        )
        db.add(row)
        hypothesis_rows.append(row)
    db.flush()

    test = response.next_test
    experiment = Experiment(
        project_id=project.id,
        diagnosis_id=diagnosis.id,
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
                status=cast(HypothesisStatus, h.status),
                supporting_evidence=json.loads(h.supporting_evidence_json or "[]"),
                contradicting_evidence=json.loads(h.contradicting_evidence_json or "[]"),
            )
            for h in diagnosis.hypotheses
        ],
        missing_information=json.loads(diagnosis.missing_information_json or "[]"),
        warnings=json.loads(diagnosis.warnings_json or "[]"),
        input_context=json.loads(diagnosis.input_context_json) if include_context else None,
        proposed_experiment_id=proposed_experiment_id,
    )


def serialize_experiment(experiment: Experiment) -> ExperimentOut:
    return ExperimentOut(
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
