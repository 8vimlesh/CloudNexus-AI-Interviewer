import asyncio
import os
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import configure_mappers

from app.database.base import Base
from app.database.session import AsyncSessionLocal, engine
from app.models import (
    Application, Candidate, Evaluation, Interview, InterviewQuestion,
    InterviewResponse, JobRole,
)


def test_mappings():
    configure_mappers()
    assert len(Base.metadata.tables) == 14


@pytest.mark.skipif(os.getenv("RUN_DB_TESTS") != "1", reason="Needs migrated test database")
def test_database_roundtrip():
    asyncio.run(_roundtrip())


async def _roundtrip():
    try:
        async with AsyncSessionLocal() as session:
            candidate = Candidate(full_name="Test", email="test@example.invalid")
            job = JobRole(title="Developer", description="Test")
            application = Application(candidate=candidate, job_role=job)
            now = datetime.now(UTC)
            interview = Interview(
                application=application, scheduled_at=now, duration_minutes=30,
                token_hash="a" * 64, token_expiry=now + timedelta(hours=1),
            )
            question = InterviewQuestion(
                interview=interview, position=1, question_text="Test?", category="technical",
            )
            evaluation = Evaluation(response=InterviewResponse(question=question))
            session.add(evaluation)
            await session.flush()
            assert evaluation.score is None
            assert application.status == "applied"
            assert candidate.created_at.utcoffset() == timedelta(0)
            assert job.assessment_weights == {
                "technical": 0.30, "problem_solving": 0.25, "practical": 0.20,
                "project": 0.15, "communication": 0.10,
            }
            session.add(Application(candidate=candidate, job_role=job))
            with pytest.raises(IntegrityError) as exc:
                await session.flush()
            assert "uq_candidate_job" in str(exc.value.orig)
            await session.rollback()
    finally:
        await engine.dispose()
