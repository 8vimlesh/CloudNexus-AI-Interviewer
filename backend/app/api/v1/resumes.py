from typing import Annotated

from fastapi import APIRouter, Depends, Form, UploadFile
from uuid import UUID

from app.api.dependencies import DB
from app.integrations.storage import Storage, get_storage
from app.repositories.resumes import ResumeRepository
from app.schemas.resumes import ProfilePatch, ResumeDetail, ResumeRead
from app.services.resumes import ResumeService
from app.workers.celery_app import parse_resume_task

router = APIRouter(prefix="/resumes", tags=["Resumes"])


def resume_service(db: DB, storage: Annotated[Storage, Depends(get_storage)]):
    return ResumeService(
        ResumeRepository(db),
        storage,
        parse_resume_task.delay,
        parse_resume_task.run,
        resume_worker_available,
    )


def resume_worker_available() -> bool:
    return bool(parse_resume_task.app.control.inspect(timeout=1).ping())


Resumes = Annotated[ResumeService, Depends(resume_service)]


@router.post("/upload", status_code=202, response_model=ResumeRead)
async def upload_resume(candidate_id: Annotated[UUID, Form()], file: UploadFile, service: Resumes):
    return await service.upload(candidate_id, file)


@router.get("/{id}", response_model=ResumeDetail)
async def get_resume(id: UUID, service: Resumes):
    return await service.detail(id)


@router.post("/{id}/analyze", status_code=202, response_model=ResumeRead)
async def analyze_resume(id: UUID, service: Resumes):
    """Queue a fresh extraction. Success replaces the current profile, including HR edits."""
    return await service.analyze(id)


@router.patch("/{id}/extracted-data", response_model=ResumeRead)
async def correct_resume(id: UUID, data: ProfilePatch, service: Resumes):
    """Replace submitted lists and merge submitted personal fields, preserving omitted data."""
    return await service.correct(id, data)
