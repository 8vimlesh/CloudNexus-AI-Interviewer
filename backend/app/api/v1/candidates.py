from uuid import UUID

from fastapi import APIRouter, Query

from app.api.dependencies import Hiring
from app.models import Candidate
from app.schemas.hiring import ApplicationRead, CandidateRead, CandidateWrite, Page

router = APIRouter(prefix="/candidates", tags=["Candidates"])


@router.post("", response_model=CandidateRead, status_code=201)
async def create_candidate(data: CandidateWrite, service: Hiring):
    return await service.create_candidate(data)


@router.get("", response_model=Page[CandidateRead])
async def list_candidates(
    service: Hiring,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: str | None = Query(None, max_length=200),
    min_experience: float | None = Query(None, ge=0, allow_inf_nan=False),
    max_experience: float | None = Query(None, ge=0, allow_inf_nan=False),
):
    return await service.candidates(page, page_size, search, min_experience, max_experience)


@router.get("/{id}", response_model=CandidateRead)
async def get_candidate(id: UUID, service: Hiring):
    return await service.get(Candidate, id)


@router.put("/{id}", response_model=CandidateRead)
async def replace_candidate(id: UUID, data: CandidateWrite, service: Hiring):
    return await service.replace(Candidate, id, data)


@router.get("/{id}/applications", response_model=list[ApplicationRead])
async def candidate_applications(id: UUID, service: Hiring):
    return await service.applications(candidate_id=id)


@router.get("/{id}/resumes")
async def resumes(id: UUID, service: Hiring):
    from sqlalchemy import select
    from app.models import Resume

    await service.get(Candidate, id)
    return list(
        await service.repo.db.scalars(
            select(Resume.id).where(Resume.candidate_id == id).order_by(Resume.created_at.desc())
        )
    )
