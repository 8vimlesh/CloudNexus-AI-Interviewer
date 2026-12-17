from datetime import datetime
from math import fsum, isclose
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.schemas.auth import Email

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Fraction = Annotated[float, Field(strict=True, ge=0, le=1)]
Status = Literal[
    "applied",
    "under_review",
    "shortlisted",
    "interview_scheduled",
    "interview_completed",
    "selected",
    "rejected",
    "on_hold",
    "additional_interview_required",
    "withdrawn",
]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class Record(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    created_at: datetime
    updated_at: datetime


class Weights(Input):
    technical: Fraction
    problem_solving: Fraction
    practical: Fraction
    project: Fraction
    communication: Fraction

    @model_validator(mode="after")
    def check_sum(self) -> Self:
        if not isclose(fsum(self.model_dump().values()), 1.0, abs_tol=1e-9, rel_tol=0):
            raise ValueError("Assessment weights must add up to 1.0")
        return self


class JobWrite(Input):
    title: Name
    description: str = Field(min_length=1, max_length=50000)
    required_skills: list[Name] = Field(default_factory=list)
    preferred_skills: list[Name] = Field(default_factory=list)
    assessment_weights: Weights = Field(
        default_factory=lambda: Weights(
            technical=0.30, problem_solving=0.25, practical=0.20, project=0.15, communication=0.10
        )
    )


class JobRead(JobWrite, Record):
    created_by: UUID | None


class CandidateWrite(Input):
    full_name: Name
    email: Email
    phone: str | None = Field(None, max_length=40)
    education: list[dict | str] = Field(default_factory=list)
    total_experience: float = Field(default=0, ge=0)


class CandidateRead(CandidateWrite, Record):
    pass


class ApplicationCreate(Input):
    candidate_id: UUID
    job_role_id: UUID
    resume_id: UUID | None = None


class ApplicationRead(ApplicationCreate, Record):
    status: Status


class StatusUpdate(Input):
    status: Status


class Page[T](BaseModel):
    items: list[T]
    total: int
    page: int
    page_size: int


class DashboardStats(BaseModel):
    total_applications: int
    new: int
    shortlisted: int
    scheduled: int
    completed: int
    pending_reviews: int
    selected: int
    rejected: int
