from typing import Annotated
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool
from cryptography.fernet import InvalidToken
from app.api.dependencies import DB, Staff, get_db
from app.core.config import settings
from app.integrations.email_provider import envelope
from app.integrations.storage import Storage, get_storage
from app.models import AuditLog, EmailLog, Interview
from app.schemas.interviews import InterviewRead, Schedule, Reschedule
from app.services.interview_service import InterviewService

router = APIRouter(prefix="/interviews", tags=["Interviews"])


def service(db: DB):
    return InterviewService(db)


Service = Annotated[InterviewService, Depends(service)]


@router.post("/schedule", response_model=InterviewRead, status_code=201)
async def schedule(data: Schedule, user: Staff, svc: Service):
    return await svc.change(user.id, data)


@router.get("", response_model=list[InterviewRead])
async def interviews(svc: Service, user: Staff, application_id: UUID | None = None):
    return await svc.list(application_id)


@router.get("/{id}", response_model=InterviewRead)
async def detail(id: UUID, svc: Service, user: Staff):
    return await svc.get(id)


@router.patch("/{id}/reschedule", response_model=InterviewRead)
async def reschedule(id: UUID, data: Reschedule, user: Staff, svc: Service):
    return await svc.change(user.id, data, id)


@router.post("/{id}/cancel", response_model=InterviewRead)
async def cancel(id: UUID, user: Staff, svc: Service):
    return await svc.change(user.id, key=id)


@router.get("/{id}/invitation")
async def invitation(id: UUID, db: DB, user: Staff):
    item = await db.get(Interview, id)
    if not item:
        raise HTTPException(404, "Interview not found")

    log = await db.scalar(
        select(EmailLog).where(EmailLog.interview_id == id).order_by(EmailLog.created_at.desc())
    )
    candidate_url = None
    if item.invitation_token_encrypted:
        try:
            token = envelope().decrypt(item.invitation_token_encrypted.encode()).decode()
        except (InvalidToken, UnicodeDecodeError) as exc:
            raise HTTPException(503, "Interview link unavailable") from exc
        candidate_url = f"{settings.frontend_base_url.rstrip('/')}/interview/{token}"
    return {"status": log.status if log else "queued", "candidate_url": candidate_url,
            "used_at": item.used_at, "link_status": "used" if item.used_at else "unused"}


@router.get("/{id}/recordings")
async def recordings(
    id: UUID,
    user: Staff,
    db: AsyncSession = Depends(get_db),
    storage: Storage = Depends(get_storage),
):
    if not await db.get(Interview, id):
        raise HTTPException(404, "Interview not found")
    logs = await db.scalars(
        select(AuditLog).where(
            AuditLog.entity_type == "interview",
            AuditLog.entity_id == id,
            AuditLog.action == "interview.audio_stored",
        )
    )
    recordings = []
    for log in logs:
        key = log.details["storage_key"]
        url = await run_in_threadpool(storage.signed_download_url, key)
        recordings.append({"download_url": url, "expires_in": 300})
    return recordings
