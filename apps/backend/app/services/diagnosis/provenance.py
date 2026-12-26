"""Read-only, project-scoped historical citation metadata.

Never return evidence bytes, paths, or extracted content here. The immutable
review describes what was used then; current availability is a separate fact.
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from app.db.models.entities import ContextVersion, Conversation, Diagnosis, DiagnosisRequestReceipt, Evidence, Job, Project
from app.schemas.contracts import DiagnosisCitation, DiagnosisOut, DiagnosisProvenance


def positive_id(value: Any) -> int | None:
    return value if type(value) is int and value > 0 else None


def build_diagnosis_provenance(db: Session, project: Project, row: Diagnosis, diagnosis: DiagnosisOut) -> DiagnosisProvenance:
    if row.project_id != project.id or diagnosis.project_id != project.id or diagnosis.id != row.id:
        raise ValueError("Diagnosis does not belong to this project.")
    context = json.loads(row.input_context_json)
    reviewed = {
        item["id"]: item
        for item in context.get("evidence_summary", [])
        if isinstance(item, dict) and positive_id(item.get("id")) is not None
    }
    cited = set(diagnosis.visual_inspection.image_evidence_ids)
    for hypothesis in diagnosis.hypotheses:
        cited.update(hypothesis.supporting_evidence_ids)
        cited.update(hypothesis.contradicting_evidence_ids)
    ids = sorted(cited | set(reviewed))
    available = {item.id: item for item in db.query(Evidence).filter(Evidence.project_id == project.id, Evidence.id.in_(ids)).all()}
    citations = []
    for evidence_id in ids:
        item = available.get(evidence_id)
        was_reviewed = evidence_id in reviewed
        if item is None or not was_reviewed:
            # Never reveal metadata from a foreign or unreviewed record.
            citations.append(DiagnosisCitation(evidence_id=evidence_id, availability="unavailable", reviewed=was_reviewed))
            continue
        reviewed_checksum = reviewed[evidence_id].get("image_checksum")
        citations.append(
            DiagnosisCitation(
                evidence_id=evidence_id,
                availability="removed" if item.deleted_at else "current",
                reviewed=True,
                title=item.title,
                source=item.source,
                created_at=item.created_at,
                deleted_at=item.deleted_at,
                checksum=item.checksum,
                currently_included=item.include_in_ai_context,
                checksum_matches_review=(item.checksum == reviewed_checksum) if reviewed_checksum else None,
            )
        )
    provenance = DiagnosisProvenance(
        diagnosis_id=row.id,
        project_id=project.id,
        reviewed_revision=positive_id(context.get("project", {}).get("revision")),
        current_revision=project.revision,
        citations=citations,
    )
    receipts = db.query(DiagnosisRequestReceipt).filter_by(project_id=project.id, diagnosis_id=row.id).all()
    for receipt in receipts:
        if receipt.reserved_job_id is None or receipt.dispatch_claimed_at is None:
            continue
        job = db.get(Job, receipt.reserved_job_id)
        if job is None or job.project_id != project.id or job.kind != "diagnosis" or job.status != "completed":
            continue
        result = json.loads(job.result_json or "{}")
        payload = json.loads(job.payload_json).get("frozen_submission")
        if not isinstance(payload, dict) or result.get("diagnosis_id") != row.id:
            continue
        conversation_id = positive_id(payload.get("conversation_id"))
        version_id = positive_id(payload.get("context_version_id"))
        if conversation_id is None or version_id is None:
            continue
        if result.get("conversation_id") != conversation_id or result.get("context_version_id") != version_id:
            continue
        conversation = db.get(Conversation, conversation_id)
        version = db.get(ContextVersion, version_id)
        if conversation is None or conversation.project_id != project.id or version is None:
            continue
        if version.project_id != project.id or version.conversation_id != conversation.id:
            continue
        provenance.conversation_id = conversation.id
        provenance.context_version_id = version.id
        provenance.context_version_digest = version.digest
        provenance.job_id = job.id
        break
    return provenance
