from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.models import Application, AuditLog, Candidate, JobRole, Resume
from app.repositories.hiring import HiringRepository
from app.schemas.hiring import ApplicationCreate, CandidateWrite, JobWrite, Status


class HiringService:
    def __init__(self, repo: HiringRepository):
        self.repo = repo

    async def get(self, model, key: UUID, *, lock=False):
        record = await self.repo.get(model, key, lock=lock)
        if record is None:
            raise HTTPException(404, f"{model.__name__} not found")
        return record

    async def save(self, record, *related):
        try:
            return await self.repo.save(record, *related)
        except IntegrityError as exc:
            await self.repo.db.rollback()
            raise HTTPException(409, "Duplicate record or conflicting reference") from exc

    async def create_job(self, data: JobWrite, actor: UUID):
        return await self.save(JobRole(**data.model_dump(), created_by=actor))

    async def jobs(self):
        return await self.repo.jobs()

    async def replace(self, model, key: UUID, data: CandidateWrite | JobWrite):
        record = await self.get(model, key, lock=True)
        for name, value in data.model_dump().items():
            setattr(record, name, value)
        return await self.save(record)

    async def delete_job(self, key: UUID):
        try:
            if not await self.repo.delete_job(key):
                raise HTTPException(404, "Job not found")
        except IntegrityError as exc:
            await self.repo.db.rollback()
            raise HTTPException(409, "Job has applications") from exc

    async def create_candidate(self, data: CandidateWrite):
        return await self.save(Candidate(**data.model_dump()))

    async def candidates(self, page, page_size, search, min_experience, max_experience):
        if (
            min_experience is not None
            and max_experience is not None
            and min_experience > max_experience
        ):
            raise HTTPException(422, "Invalid experience range")
        return await self.repo.candidates(page, page_size, search, min_experience, max_experience)

    async def applications(self, candidate_id=None, job_role_id=None, status=None):
        if candidate_id:
            await self.get(Candidate, candidate_id)
        return await self.repo.applications(candidate_id, job_role_id, status)

    async def apply(self, data: ApplicationCreate, actor: UUID):
        await self.get(Candidate, data.candidate_id)
        await self.get(JobRole, data.job_role_id)
        if data.resume_id:
            resume = await self.get(Resume, data.resume_id)
            if resume.candidate_id != data.candidate_id:
                raise HTTPException(422, "Resume belongs to another candidate")
        application = Application(id=uuid4(), **data.model_dump(), status="applied")
        return await self.save(application, self._audit(application, actor, None))

    @staticmethod
    def _audit(application, actor, previous):
        return AuditLog(
            user_id=actor,
            entity_type="application",
            entity_id=application.id,
            action="application.status_changed",
            details={"old_status": previous, "new_status": application.status},
        )

    async def change_status(self, key: UUID, status: Status, actor: UUID):
        application = await self.get(Application, key, lock=True)
        previous = application.status
        if previous == status:
            return application
        application.status = status
        return await self.save(application, self._audit(application, actor, previous))

    async def stats(self):
        counts = await self.repo.counts()
        return dict(
            total_applications=sum(counts.values()),
            new=counts.get("applied", 0),
            shortlisted=counts.get("shortlisted", 0),
            scheduled=counts.get("interview_scheduled", 0),
            completed=counts.get("interview_completed", 0),
            pending_reviews=counts.get("under_review", 0),
            selected=counts.get("selected", 0),
            rejected=counts.get("rejected", 0),
        )
