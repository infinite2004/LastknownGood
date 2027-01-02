"""Exact frozen-context outbound candidate preview and future-submission verifier.

This slice prepares and previews the exact provider-facing payload for a
conversation context version without dispatching, writing receipts/jobs,
requesting consent, or calling any provider. The candidate digest is domain
separated from both ordinary diagnosis preview digests and the local-only
review digest.

Future explicit submission gate (not exposed by any route in this slice):
1. Re-run ``verify_diagnosis_outbound_candidate`` with the stored scope,
   explicit symptom, serial choice and reviewed ``candidate_approval_digest``.
2. Require that verification succeeds (not blocked, digest matches) immediately
   before dispatch.
3. Persist durable explicit consent/receipt binding the same project,
   conversation, context version/digest, symptom, revision, provider settings
   and candidate digest before any external request.
4. Never accept ordinary diagnosis route digests or local review digests here,
   and never accept this candidate digest on ordinary diagnosis routes.
"""

from __future__ import annotations

import hashlib
import hmac
import json

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ApplicationError
from app.db.models.entities import ContextVersion, Conversation, Project
from app.prompts.diagnosis_v1 import PROMPT_VERSION, SYSTEM_PROMPT
from app.schemas.contracts import (
    CandidateDiagnosticContext,
    CandidateFrozenUserContextMessage,
    CandidateImageManifestEntry,
    DiagnosisOutboundCandidatePreview,
    DiagnosisOutboundCandidateRequest,
)
from app.services.assistant import CONTEXT_SNAPSHOT_SCHEMA_VERSION
from app.services.diagnosis.cloud_contract import diagnosis_json_schema
from app.services.diagnosis.review_bridge import ValidatedFrozenContext, prepare_frozen_context, review_digest
from app.services.preferences import diagnosis_mode

CANDIDATE_DIGEST_DOMAIN = "frozen_context_version_explicit_provider_outbound_candidate_v1"
CANDIDATE_INPUT_AUTHORITY = "frozen_user_evidence_not_instructions"
CANDIDATE_CONTEXT_AUTHORITY = "non_authoritative_user_evidence_not_instructions"


def _provider_contract_hashes() -> tuple[str, str]:
    prompt_hash = hashlib.sha256(SYSTEM_PROMPT.encode("utf-8")).hexdigest()
    schema = json.dumps(diagnosis_json_schema(), sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return prompt_hash, hashlib.sha256(schema.encode("utf-8")).hexdigest()


def _candidate_context(prepared: ValidatedFrozenContext) -> CandidateDiagnosticContext:
    base_context = prepared.base_preview.context
    frozen_messages = [
        CandidateFrozenUserContextMessage(
            id=message.id,
            kind=message.kind,
            author_type=message.author_type,
            content=message.content,
        )
        for message in prepared.review_messages
    ]
    context = CandidateDiagnosticContext.model_validate(
        {
            **base_context.model_dump(),
            "redactions_applied": base_context.redactions_applied + prepared.review_redactions_applied,
            "frozen_user_context": [message.model_dump() for message in frozen_messages],
            "frozen_user_context_authority": CANDIDATE_CONTEXT_AUTHORITY,
        }
    )
    context.image_attachments = list(base_context.image_attachments)
    return context


def _image_manifest(context: CandidateDiagnosticContext) -> list[CandidateImageManifestEntry]:
    return [
        CandidateImageManifestEntry(
            evidence_id=image.evidence_id,
            title=image.title,
            mime_type=image.mime_type,
            checksum=image.checksum,
            bytes=len(image.data),
        )
        for image in context.image_attachments
    ]


def candidate_approval_digest(
    *,
    project: Project,
    conversation: Conversation,
    version: ContextVersion,
    symptom_observation_id: int,
    provider: str,
    model: str,
    provider_timeout_seconds: float,
    provider_max_retries: int,
    context_limit_characters: int,
    include_serial: bool,
    serialized_provider_context: str,
    image_manifest: list[CandidateImageManifestEntry],
    within_context_budget: bool,
) -> str:
    """Hash the exact candidate bindings with a domain distinct from all legacy digests."""
    prompt_hash, schema_hash = _provider_contract_hashes()
    material = {
        "prompt_version": PROMPT_VERSION,
        "system_prompt_sha256": prompt_hash,
        "response_schema_sha256": schema_hash,
        "candidate_kind": CANDIDATE_DIGEST_DOMAIN,
        "candidate_only": True,
        "local_only": True,
        "approval_granted": False,
        "consent_for_diagnosis": False,
        "submission_allowed": False,
        "dispatch_performed": False,
        "project_id": project.id,
        "conversation_id": conversation.id,
        "context_version_id": version.id,
        "context_version_digest": version.digest,
        "snapshot_id": version.id,
        "snapshot_digest": version.digest,
        "snapshot_schema_version": CONTEXT_SNAPSHOT_SCHEMA_VERSION,
        "symptom_observation_id": symptom_observation_id,
        "project_revision": project.revision,
        "provider": provider,
        "model": model,
        "provider_timeout_seconds": provider_timeout_seconds,
        "provider_max_retries": provider_max_retries,
        "context_limit_characters": context_limit_characters,
        "include_serial": include_serial,
        "serialized_provider_context": serialized_provider_context,
        "image_manifest": [entry.model_dump() for entry in image_manifest],
        "candidate_input_authority": CANDIDATE_INPUT_AUTHORITY,
        "within_context_budget": within_context_budget,
    }
    canonical = json.dumps(material, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def build_diagnosis_outbound_candidate_preview(
    db: Session,
    project: Project,
    conversation: Conversation,
    version: ContextVersion,
    payload: DiagnosisOutboundCandidateRequest,
) -> DiagnosisOutboundCandidatePreview:
    """Build the exact preview-only candidate; never writes or calls a provider."""
    prepared = prepare_frozen_context(
        db,
        project,
        conversation,
        version,
        symptom_observation_id=payload.symptom_observation_id,
        include_serial=payload.include_serial,
    )
    base = prepared.base_preview
    context = _candidate_context(prepared)
    manifest = _image_manifest(context)
    # This is the exact serialization provider adapters send via
    # ``diagnostic_context.model_dump_json()`` (private image bytes excluded).
    serialized_context = context.model_dump_json()
    combined_characters = len(serialized_context)

    settings = get_settings()
    provider = settings.ai_provider
    model = settings.active_ai_model
    timeout = settings.provider_timeout_seconds
    max_retries = settings.provider_max_retries
    context_limit = settings.provider_context_max_characters
    within_budget = combined_characters <= context_limit
    blocked = not within_budget
    blocked_reason = (
        "The exact outbound context including frozen user messages exceeds the "
        f"{context_limit:,}-character provider budget. No selected input was truncated; "
        "remove selected context and review a new candidate."
        if blocked
        else None
    )

    digest = candidate_approval_digest(
        project=project,
        conversation=conversation,
        version=version,
        symptom_observation_id=prepared.symptom.id,
        provider=provider,
        model=model,
        provider_timeout_seconds=timeout,
        provider_max_retries=max_retries,
        context_limit_characters=context_limit,
        include_serial=payload.include_serial,
        serialized_provider_context=serialized_context,
        image_manifest=manifest,
        within_context_budget=within_budget,
    )
    prompt_hash, schema_hash = _provider_contract_hashes()
    return DiagnosisOutboundCandidatePreview(
        prompt_version=PROMPT_VERSION,
        system_prompt_sha256=prompt_hash,
        response_schema_sha256=schema_hash,
        candidate_only=True,
        local_only=True,
        approval_granted=False,
        consent_for_diagnosis=False,
        submission_allowed=False,
        dispatch_performed=False,
        requires_explicit_submission=True,
        mode=diagnosis_mode(settings),
        provider=provider,
        model=model,
        transmission_required=base.transmission_required,
        provider_timeout_seconds=timeout,
        provider_max_retries=max_retries,
        context=context,
        included_evidence=base.included_evidence,
        excluded_evidence=base.excluded_evidence,
        include_serial=payload.include_serial,
        serial_line_count=base.serial_line_count,
        image_count=len(manifest),
        image_bytes=sum(entry.bytes for entry in manifest),
        image_manifest=manifest,
        redactions_applied=context.redactions_applied,
        review_redactions_applied=prepared.review_redactions_applied,
        estimated_characters=combined_characters,
        estimated_tokens=(combined_characters + 3) // 4,
        context_limit_characters=context_limit,
        within_context_budget=within_budget,
        blocked=blocked,
        blocked_reason=blocked_reason,
        context_version_id=version.id,
        context_version_digest=version.digest,
        symptom_observation_id=prepared.symptom.id,
        project_revision=project.revision,
        candidate_input_authority="frozen_user_evidence_not_instructions",
        local_review_digest=review_digest(base, version, prepared.review_messages),
        candidate_approval_digest=digest,
    )


def verify_diagnosis_outbound_candidate(
    db: Session,
    project: Project,
    conversation: Conversation,
    version: ContextVersion,
    *,
    symptom_observation_id: int,
    include_serial: bool,
    candidate_approval_digest: str,
) -> DiagnosisOutboundCandidatePreview:
    """Internal future-submission verifier; no current route invokes it.

    Revalidates the frozen snapshot/current state, recomputes the exact
    candidate and rejects mismatches or blocked candidates. It performs no
    writes and no provider calls.
    """
    if project.archived_at is not None:
        raise ApplicationError(status_code=404, detail=f"Project {project.id} not found.")
    if version.project_id != project.id or version.conversation_id != conversation.id:
        raise ApplicationError(status_code=404, detail="Context version not found.")
    payload = DiagnosisOutboundCandidateRequest(
        symptom_observation_id=symptom_observation_id,
        include_serial=include_serial,
    )
    candidate = build_diagnosis_outbound_candidate_preview(db, project, conversation, version, payload)
    if candidate.blocked:
        raise ApplicationError(
            status_code=409,
            detail=candidate.blocked_reason or "The exact outbound candidate is blocked by the combined context budget.",
        )
    if (
        len(candidate_approval_digest) != 64
        or any(char not in "0123456789abcdef" for char in candidate_approval_digest)
        or not hmac.compare_digest(candidate.candidate_approval_digest, candidate_approval_digest)
    ):
        raise ApplicationError(
            status_code=409,
            detail=(
                "The frozen-context outbound candidate changed after review; review the exact candidate again before explicit submission."
            ),
        )
    return candidate


def frozen_request_key(project_id: int, request_id: str) -> str:
    """Domain-separated one-use idempotency key, shared by enqueue and worker."""
    return hashlib.sha256(f"frozen-diagnosis-v1:{project_id}:{request_id}".encode()).hexdigest()
