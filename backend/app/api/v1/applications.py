from uuid import UUID

from fastapi import APIRouter

from app.api.dependencies import Hiring, Staff
from app.models import Application
from app.schemas.hiring import ApplicationCreate, ApplicationRead, Status, StatusUpdate

router = APIRouter(prefix="/applications", tags=["Applications"])


@router.post("", response_model=ApplicationRead, status_code=201)
async def create_application(data: ApplicationCreate, service: Hiring, user: Staff):
    return await service.apply(data, user.id)


@router.get("", response_model=list[ApplicationRead])
async def list_applications(
    service: Hiring,
    candidate_id: UUID | None = None,
    job_role_id: UUID | None = None,
    status: Status | None = None,
):
    return await service.applications(candidate_id, job_role_id, status)


@router.get("/{id}", response_model=ApplicationRead)
async def get_application(id: UUID, service: Hiring):
    return await service.get(Application, id)


@router.patch("/{id}/status", response_model=ApplicationRead)
async def change_status(id: UUID, data: StatusUpdate, service: Hiring, user: Staff):
    return await service.change_status(id, data.status, user.id)
