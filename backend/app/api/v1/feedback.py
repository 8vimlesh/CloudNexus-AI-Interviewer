from uuid import UUID
from typing import Literal
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import Field
from sqlalchemy.orm import Session
from app.api.dependencies import Staff
from app.models import Interview, AuditLog
from app.repositories.resumes import worker_engine
from app.schemas.hiring import Input

router = APIRouter(prefix="/interviews/{id}/feedback", tags=["Feedback"])


class Review(Input):
    hr_comments: str = Field(max_length=5000)
    overall_score: float | None = Field(None, ge=0, le=100)
    recommendation: str | None = Field(None, min_length=1, max_length=2000)
    reason: str | None = Field(None, max_length=2000)
    final_status: Literal["selected", "rejected", "on_hold", "additional_interview_required"]


def get(db, id, lock=False):
    item = db.get(Interview, id, with_for_update=lock)
    if not item or not item.feedback_report:
        raise HTTPException(404, "Assessment not available")
    return item


def serialize(item):
    transcript = []
    for q in sorted(item.questions, key=lambda q: q.position):
        r = q.response
        e = r.evaluation if r else None
        transcript.append(
            dict(
                question=q.question_text,
                competency=q.category,
                answer=r.answer_text if r else None,
                score=e.score if e else None,
                confidence=e.confidence if e else None,
                evidence=e.evidence if e else None,
            )
        )
    report = item.feedback_report
    return dict(
        candidate=item.application.candidate.full_name,
        role=item.application.job_role.title,
        final_status=item.application.status,
        transcript=transcript,
        report={c.name: getattr(report, c.name) for c in report.__table__.columns},
    )


@router.get("")
def feedback(id: UUID, user: Staff):
    with Session(worker_engine) as db:
        return serialize(get(db, id))


@router.put("/review")
def review(id: UUID, data: Review, user: Staff):
    with Session(worker_engine) as db, db.begin():
        item = get(db, id, True)
        report = item.feedback_report
        app = item.application
        db.refresh(app, with_for_update=True)
        changes = {}
        for field in ("overall_score", "recommendation", "hr_comments"):
            val = getattr(data, field)
            old = getattr(report, field)
            if val is not None and old != val:
                if field != "hr_comments" and not data.reason:
                    raise HTTPException(422, "Document the reason for the override")
                changes[field] = dict(before=old, after=val)
                setattr(report, field, val)
        report.reviewed_by = user.id
        report.report_status = "finalized"
        if app.status != data.final_status:
            db.add(
                AuditLog(
                    user_id=user.id,
                    action="application.status_changed",
                    entity_type="application",
                    entity_id=app.id,
                    details=dict(old_status=app.status, new_status=data.final_status),
                )
            )
            app.status = data.final_status
        db.add(
            AuditLog(
                user_id=user.id,
                action="feedback.review",
                entity_type="interview",
                entity_id=id,
                details=dict(changes=changes, reason=data.reason, decision=data.final_status),
            )
        )
        db.flush()
        return serialize(item)


@router.get("/export")
def export(id: UUID, user: Staff):
    from app.services.assessment_pdf import render_pdf

    return StreamingResponse(
        render_pdf(feedback(id, user)),
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'attachment; filename="cloud-nexus-assessment.pdf"',
            "Cache-Control": "no-store",
        },
    )
