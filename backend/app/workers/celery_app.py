from uuid import UUID

from celery import Celery

from ai_engine.agents.candidate_analyzer import analyze_resume, extract_text
from app.core.config import settings
from app.integrations.storage import get_storage
from app.repositories.resumes import claim, finish

celery_app = Celery("cloudnexus", broker=settings.redis_url)
celery_app.conf.update(
    accept_content=["json"],
    task_serializer="json",
    task_ignore_result=True,
    broker_transport_options={"socket_connect_timeout": 3, "socket_timeout": 5},
    task_publish_retry=False,
    worker_prefetch_multiplier=1,
    timezone="UTC",
    task_default_queue="cloudnexus.resumes",
)


@celery_app.task(name="cloudnexus.parse_resume", soft_time_limit=240, time_limit=300)
def parse_resume_task(resume_id: str):
    key = UUID(resume_id)
    claimed = claim(key)
    if claimed is None:
        return
    file_key, started = claimed
    text = None
    try:
        data = get_storage().get_file_bytes(file_key)
        text = extract_text(data)
        profile = analyze_resume(text).model_dump(mode="json")
    except Exception as exc:
        finish(key, started, text, None)
        # Do not put resume content or provider error bodies into Celery logs.
        raise RuntimeError(f"Resume parsing failed ({type(exc).__name__})") from None
    finish(key, started, text, profile)


celery_app.conf.imports = ("app.workers.email",)

celery_app.conf.beat_schedule = {
    "finish-expired": {"task": "cloudnexus.expire", "schedule": 30.0},
}


@celery_app.task(name="cloudnexus.expire")
def finish_expired():
    from sqlalchemy import select, func
    from sqlalchemy.orm import Session
    from app.models import Interview
    from app.repositories.resumes import worker_engine
    from app.api.v1.public_interviews import advance
    import logging

    with Session(worker_engine) as db, db.begin():
        scheduled = db.scalars(
            select(Interview).where(
                Interview.interview_status == "scheduled", Interview.token_expiry <= func.now()
            ).with_for_update(skip_locked=True)
        ).all()
        for item in scheduled:
            item.interview_status = "expired"

    with Session(worker_engine) as db:
        keys = db.scalars(
            select(Interview.id).where(
                Interview.interview_status == "in_progress", Interview.token_expiry <= func.now()
            )
        ).all()
    for key in keys:
        try:
            with Session(worker_engine) as db, db.begin():
                item = db.get(Interview, key, with_for_update=True)
                if item and item.interview_status == "in_progress":
                    advance(db, item, "finish")
        except Exception:
            logging.getLogger(__name__).warning("Retrying expired interview %s next sweep", key)
