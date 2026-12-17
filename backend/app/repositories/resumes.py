from datetime import datetime
from uuid import UUID

from sqlalchemy import create_engine, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.pool import NullPool

from app.core.config import settings
from app.models import Candidate, Resume


class ResumeRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def candidate_exists(self, candidate_id: UUID) -> bool:
        return await self.db.get(Candidate, candidate_id) is not None

    async def get(self, resume_id: UUID, *, lock=False):
        return await self.db.get(Resume, resume_id, with_for_update=lock)

    async def refresh(self, resume: Resume):
        await self.db.refresh(resume)
        return resume

    async def save(self, resume: Resume):
        self.db.add(resume)
        await self.db.flush()
        await self.db.refresh(resume)
        await self.db.commit()

    async def dispatch_failed(self, resume_id: UUID):
        await self.db.execute(
            update(Resume)
            .where(Resume.id == resume_id, Resume.parsing_status == "pending")
            .values(parsing_status="failed")
        )
        await self.db.commit()


# Celery runs synchronous tasks. No pooled connections cross process or event-loop boundaries.
worker_engine = create_engine(settings.sync_database_url, poolclass=NullPool)


def claim(resume_id: UUID):
    with worker_engine.begin() as conn:
        return conn.execute(
            update(Resume)
            .where(Resume.id == resume_id, Resume.parsing_status == "pending")
            .values(parsing_status="processing")
            .returning(Resume.file_key, Resume.updated_at)
        ).one_or_none()


def finish(resume_id: UUID, started: datetime, text: str | None, profile: dict | None):
    values = {"parsing_status": "completed" if profile is not None else "failed"}
    if text is not None:
        values["extracted_text"] = text
    if profile is not None:
        values["extracted_data"] = profile
    with worker_engine.begin() as conn:
        # A timed-out worker cannot write over the result of a newer analysis.
        conn.execute(
            update(Resume)
            .where(
                Resume.id == resume_id,
                Resume.parsing_status == "processing",
                Resume.updated_at == started,
            )
            .values(**values)
        )
