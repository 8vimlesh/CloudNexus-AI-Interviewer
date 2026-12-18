from datetime import UTC, datetime, timedelta
import logging
from uuid import UUID
from fastapi import APIRouter, HTTPException
from pydantic import Field, StrictBool
from sqlalchemy import select
from sqlalchemy.orm import Session
from ai_engine.graphs.interview_graph import build_graph, load_interview
from app.core.security import hash_interview_token
from app.core.config import settings
from app.models import (
    Interview,
    InterviewQuestion,
    InterviewResponse,
    ConsentRecord,
    Evaluation,
    FeedbackReport,
    AuditLog,
)
from app.repositories.resumes import worker_engine
from app.schemas.hiring import Input

router = APIRouter(prefix="/public/interviews/{token}", tags=["Candidate portal"])
logger = logging.getLogger(__name__)


class Consent(Input):
    ai_consent: StrictBool
    recording_consent: StrictBool


class Answer(Input):
    question_id: UUID
    answer: str = Field(max_length=16000)


def consent_policy_version():
    return "v2-audio-storage" if settings.store_interview_audio else "v1"


def window_closed(item, now):
    return now >= min(
        item.token_expiry,
        item.scheduled_at + timedelta(minutes=item.duration_minutes),
    )


def lookup(db, token, *, allow_expired_active=False, allow_before_start=False):
    item = db.scalar(
        select(Interview)
        .where(Interview.token_hash == hash_interview_token(token))
        .with_for_update()
    )
    now = datetime.now(UTC)
    if not item:
        raise HTTPException(404, "Invalid invitation")
    if item.interview_status in ("completed", "cancelled", "expired"):
        raise HTTPException(410, "This interview link has already been used and is no longer active.")
    if (
        item.interview_status == "scheduled"
        and not (settings.allow_early_interview_start or allow_before_start)
        and now < item.scheduled_at
    ):
        raise HTTPException(403, "Your interview has not started yet.")
    if window_closed(item, now) and not (
        allow_expired_active and item.interview_status == "in_progress"
    ):
        raise HTTPException(410, "This interview link has already been used and is no longer active.")
    return item


def public(item):
    state = item.interview_plan
    question = state.get("current")
    deadline = item.token_expiry
    if item.interview_status in ("in_progress", "completed") and isinstance(
        state.get("deadline"), (int, float)
    ):
        deadline = datetime.fromtimestamp(state["deadline"], UTC)
    audio_storage_enabled = settings.store_interview_audio
    if item.interview_status != "scheduled":
        audio_storage_enabled = any(
            record.consent_type == "recording_consent"
            and record.granted
            and record.policy_version == "v2-audio-storage"
            for record in item.consent_records
        )
    return dict(
        role=item.application.job_role.title,
        status=item.interview_status,
        scheduled_at=item.scheduled_at,
        deadline=deadline,
        duration_minutes=item.duration_minutes,
        question=question["question"] if question else None,
        question_id=state.get("question_id"),
        total=len(state.get("slots", [])),
        answered=len(state.get("history", [])),
        completed=item.interview_status == "completed",
        audio_storage_enabled=audio_storage_enabled,
    )


def advance(db, item, turn, answer=None):
    state = load_interview(item.id) if turn == "start" else dict(item.interview_plan)
    if answer:
        state["answer"] = answer.answer
    try:
        result = build_graph(turn=turn, persist=lambda *_: None).invoke(state)
    except Exception as exc:
        logger.exception(
            "Interview graph execution failed (interview_id=%s, turn=%s)",
            item.id,
            turn,
        )
        raise HTTPException(503, "Interview service unavailable. Retry this step.") from exc
    if answer:
        evaluation = result["history"][-1]["evaluation"]
        response = InterviewResponse(question_id=answer.question_id, answer_text=answer.answer)
        db.add(
            Evaluation(
                response=response,
                score=evaluation["score"],
                confidence=evaluation["confidence"],
                evidence={"quotes": evaluation["evidence"], "reasoning": evaluation["reasoning"]},
            )
        )
    if result.get("report"):
        db.add(FeedbackReport(interview_id=item.id, **result["report"]))
        item.interview_status = "completed"
        app = item.application
        if app.status == "interview_scheduled":
            db.add(
                AuditLog(
                    entity_type="application",
                    entity_id=app.id,
                    action="application.status_changed",
                    details={"old_status": app.status, "new_status": "interview_completed"},
                )
            )
            app.status = "interview_completed"
        result["current"] = None
    else:
        item.interview_status = "in_progress"
        if item.used_at is None:
            item.used_at = datetime.now(UTC)
        q = result["current"]
        row = InterviewQuestion(
            interview_id=item.id,
            question_text=q["question"],
            category=q["competency"],
            position=len(result["history"]) + 1,
        )
        db.add(row)
        db.flush()
        result["question_id"] = str(row.id)
    item.interview_plan = result
    return public(item)


@router.get("/details")
def details(token: str):
    with Session(worker_engine) as db, db.begin():
        item = lookup(db, token, allow_expired_active=True, allow_before_start=True)
        if item.interview_status == "in_progress" and window_closed(item, datetime.now(UTC)):
            return advance(db, item, "finish")
        return public(item)

def require_audio_storage_consent(token: str):
    with Session(worker_engine) as db:
        item = lookup(db, token)
        if item.interview_status != "in_progress" or not any(
            record.consent_type == "recording_consent"
            and record.granted
            and record.policy_version == "v2-audio-storage"
            for record in item.consent_records
        ):
            raise HTTPException(403, "Consent for audio storage is required")

def record_audio_storage(token: str, storage_key: str):
    with Session(worker_engine) as db, db.begin():
        item = lookup(db, token)
        if item.interview_status != "in_progress":
            raise HTTPException(409, "Interview is no longer active")
        if not any(
            record.consent_type == "recording_consent"
            and record.granted
            and record.policy_version == "v2-audio-storage"
            for record in item.consent_records
        ):
            raise HTTPException(403, "Consent for audio storage is required")
        db.add(
            AuditLog(
                entity_type="interview",
                entity_id=item.id,
                action="interview.audio_stored",
                details={"storage_key": storage_key},
            )
        )


@router.post("/consent")
def consent(token: str, data: Consent):
    with Session(worker_engine) as db, db.begin():
        item = lookup(db, token)
        if item.interview_status != "scheduled":
            raise HTTPException(409, "Interview already started")
        for name, value in data.model_dump().items():
            db.add(
                ConsentRecord(
                    candidate_id=item.application.candidate_id,
                    interview_id=item.id,
                    consent_type=name,
                    granted=value,
                    policy_version=consent_policy_version(),
                )
            )
        return data


@router.post("/start")
def start(token: str):
    with Session(worker_engine) as db, db.begin():
        item = lookup(db, token, allow_expired_active=True)
        if item.interview_status == "in_progress" and window_closed(item, datetime.now(UTC)):
            return advance(db, item, "finish")
        if item.interview_status != "scheduled":
            return public(item)
        for name in Consent.model_fields:
            if not db.scalar(
                select(ConsentRecord.granted)
                .where(
                    ConsentRecord.interview_id == item.id,
                    ConsentRecord.consent_type == name,
                    ConsentRecord.policy_version == consent_policy_version(),
                    ConsentRecord.recorded_at >= item.updated_at,
                )
                .order_by(ConsentRecord.recorded_at.desc())
                .limit(1)
            ):
                raise HTTPException(403, "Consent required")
        item.token_expiry = min(
            item.token_expiry,
            datetime.now(UTC) + timedelta(minutes=item.duration_minutes),
        )
        return advance(db, item, "start")


@router.post("/response")
def respond(token: str, data: Answer):
    with Session(worker_engine) as db, db.begin():
        item = lookup(db, token, allow_expired_active=True)
        if item.interview_status == "in_progress" and window_closed(item, datetime.now(UTC)):
            return advance(db, item, "finish")
        question = db.get(InterviewQuestion, data.question_id)
        if not question or question.interview_id != item.id:
            raise HTTPException(404, "Unknown question")
        if question.response:
            if question.response.answer_text != data.answer:
                raise HTTPException(409, "Answer already submitted")
            return public(item)
        if item.interview_status != "in_progress" or str(
            data.question_id
        ) != item.interview_plan.get("question_id"):
            raise HTTPException(409, "Question is no longer active")
        return advance(db, item, "answer", data)


@router.post("/complete")
def complete(token: str):
    with Session(worker_engine) as db, db.begin():
        item = lookup(db, token, allow_expired_active=True)
        if item.interview_status == "in_progress" and window_closed(item, datetime.now(UTC)):
            return advance(db, item, "finish")
        if item.interview_status == "completed":
            return public(item)
        if item.interview_status != "in_progress":
            raise HTTPException(409, "Start the interview first")
        return advance(db, item, "finish")
