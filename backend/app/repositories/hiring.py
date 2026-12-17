from uuid import UUID

from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Application, Candidate, JobRole


class HiringRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get(self, model, key: UUID, *, lock=False):
        return await self.db.get(model, key, with_for_update=lock)

    async def save(self, record, *related):
        self.db.add_all([record, *related])
        await self.db.flush()
        await self.db.refresh(record)
        await self.db.commit()
        return record

    async def delete_job(self, key: UUID):
        deleted = await self.db.scalar(
            delete(JobRole).where(JobRole.id == key).returning(JobRole.id)
        )
        await self.db.commit()
        return deleted

    async def jobs(self):
        return (
            await self.db.scalars(select(JobRole).order_by(JobRole.created_at.desc(), JobRole.id))
        ).all()

    async def candidates(self, page, page_size, search, min_experience, max_experience):
        query = select(Candidate)
        if search:
            query = query.where(
                or_(
                    Candidate.full_name.icontains(search, autoescape=True),
                    Candidate.email.icontains(search, autoescape=True),
                    Candidate.phone.icontains(search, autoescape=True),
                )
            )
        if min_experience is not None:
            query = query.where(Candidate.total_experience >= min_experience)
        if max_experience is not None:
            query = query.where(Candidate.total_experience <= max_experience)
        total = await self.db.scalar(select(func.count()).select_from(query.subquery()))
        query = query.order_by(Candidate.created_at.desc(), Candidate.id)
        items = await self.db.scalars(query.offset((page - 1) * page_size).limit(page_size))
        return dict(items=items.all(), total=total, page=page, page_size=page_size)

    async def applications(self, candidate_id=None, job_role_id=None, status=None):
        query = select(Application)
        if candidate_id:
            query = query.where(Application.candidate_id == candidate_id)
        if job_role_id:
            query = query.where(Application.job_role_id == job_role_id)
        if status:
            query = query.where(Application.status == status)
        return (
            await self.db.scalars(query.order_by(Application.created_at.desc(), Application.id))
        ).all()

    async def counts(self):
        result = await self.db.execute(
            select(Application.status, func.count()).group_by(Application.status)
        )
        return dict(result.all())
