from datetime import UTC, datetime, timedelta
from uuid import uuid4
from fastapi import HTTPException
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool
from app.core.security import generate_interview_token, hash_interview_token
from app.integrations.email_provider import envelope
from app.models import Application, Candidate, Interview, AuditLog
from app.services.hiring import HiringService
from app.workers.email import send_interview_email_task


class InterviewService:
    def __init__(self, db):
        self.db = db

    async def get(self, key):
        item = await self.db.get(Interview, key)
        if not item:
            raise HTTPException(404, "Interview not found")
        return item

    async def list(self, application_id):
        query = select(Interview).order_by(Interview.scheduled_at)
        if application_id:
            query = query.where(Interview.application_id == application_id)
        return (await self.db.scalars(query)).all()

    async def change(self, actor, data=None, key=None):
        app_id = (await self.get(key)).application_id if key else data.application_id
        # Serialize scheduling and status changes on the parent application.
        app = await self.db.get(Application, app_id, with_for_update=True)
        if not app or not await self.db.get(Candidate, app.candidate_id):
            raise HTTPException(404, "Application or candidate missing")
        if key:
            item = await self.get(key)
            await self.db.refresh(item, with_for_update=True)
            if item.interview_status != "scheduled":
                raise HTTPException(409, "Interview is no longer scheduled")
        else:
            if data.candidate_id and data.candidate_id != app.candidate_id:
                raise HTTPException(422, "Candidate mismatch")
            item = Interview(
                id=uuid4(),
                application_id=app.id,
                interview_status="scheduled",
                difficulty_level=data.difficulty_level,
                interview_type=data.interview_type,
            )
        active = (
            await self.db.scalars(
                select(Interview).where(
                    Interview.application_id == app.id,
                    Interview.id != item.id,
                    Interview.interview_status.in_(["scheduled", "in_progress"]),
                )
            )
        ).all()
        now = datetime.now(UTC)
        previous = app.status
        before = item.scheduled_at
        headers = {}
        if active and data:
            raise HTTPException(409, "Application already has an active interview")
        if data:
            if app.status in {"selected", "rejected", "withdrawn"}:
                raise HTTPException(409, "Application closed")
            start = data.scheduled_at.astimezone(UTC)
            if start <= now:
                raise HTTPException(422, "Choose a future time")
            minutes = data.duration_minutes or item.duration_minutes
            end = start + timedelta(minutes=minutes)
            item.scheduled_at = start
            item.duration_minutes = minutes
            item.timezone = data.timezone or item.timezone or "UTC"
            item.token_expiry = end
            token = generate_interview_token()
            item.token_hash = hash_interview_token(token)
            item.invitation_token_encrypted = envelope().encrypt(token.encode()).decode()
            app.status = "interview_scheduled"
            event = "rescheduled" if key else "invitation"
            headers["ticket"] = envelope().encrypt(token.encode()).decode()
        else:
            event = "cancelled"
            item.interview_status = event
            item.token_expiry = now
            item.invitation_token_encrypted = None
            if not active and app.status == "interview_scheduled":
                app.status = "shortlisted"
        if previous != app.status:
            self.db.add(HiringService._audit(app, actor, previous))
        self.db.add_all(
            [
                item,
                AuditLog(
                    user_id=actor,
                    action="interview." + event,
                    entity_type="interview",
                    entity_id=item.id,
                    details={
                        "application_id": str(app.id),
                        "previous_time": before.isoformat() if before else None,
                        "scheduled_at": item.scheduled_at.isoformat(),
                    },
                ),
            ]
        )
        await self.db.flush()
        await self.db.refresh(item)
        await self.db.commit()
        try:
            await run_in_threadpool(
                send_interview_email_task.apply_async, args=(str(item.id), event), headers=headers
            )
        except Exception as exc:
            raise HTTPException(
                503,
                {
                    "interview_id": str(item.id),
                    "message": "Change saved but notification could not be queued",
                },
            ) from exc
        return item
