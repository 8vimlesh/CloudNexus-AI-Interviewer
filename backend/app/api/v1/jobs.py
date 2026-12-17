from uuid import UUID

from fastapi import APIRouter

from app.api.dependencies import Hiring, Staff
from app.models import JobRole
from app.schemas.hiring import JobRead, JobWrite

router = APIRouter(prefix="/jobs", tags=["Jobs"])


@router.post("", response_model=JobRead, status_code=201)
async def create_job(data: JobWrite, service: Hiring, user: Staff):
    return await service.create_job(data, user.id)


@router.get("", response_model=list[JobRead])
async def list_jobs(service: Hiring):
    return await service.jobs()


@router.get("/{id}", response_model=JobRead)
async def get_job(id: UUID, service: Hiring):
    return await service.get(JobRole, id)


@router.put("/{id}", response_model=JobRead)
async def replace_job(id: UUID, data: JobWrite, service: Hiring):
    return await service.replace(JobRole, id, data)


@router.delete("/{id}", status_code=204)
async def delete_job(id: UUID, service: Hiring):
    await service.delete_job(id)
