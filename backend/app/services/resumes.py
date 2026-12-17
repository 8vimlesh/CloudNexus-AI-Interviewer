import logging
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from botocore.exceptions import BotoCoreError, ClientError
from fastapi import HTTPException, UploadFile
from starlette.concurrency import run_in_threadpool

from ai_engine.agents.candidate_analyzer import DOCX, MAX_BYTES, PDF, document_type
from app.core.config import settings
from app.integrations.storage import Storage
from app.models import Resume
from app.repositories.resumes import ResumeRepository
from app.schemas.resumes import ProfilePatch, ResumeRead

logger = logging.getLogger(__name__)


class ResumeService:
    def __init__(
        self,
        repo: ResumeRepository,
        storage: Storage,
        enqueue,
        run_sync=None,
        worker_available=None,
    ):
        self.repo = repo
        self.storage = storage
        self.enqueue = enqueue
        self.run_sync = run_sync
        self.worker_available = worker_available

    async def _get(self, resume_id, *, lock=False):
        record = await self.repo.get(resume_id, lock=lock)
        if record is None:
            raise HTTPException(404, "Resume not found")
        return record

    async def _dispatch(self, record):
        response = ResumeRead.model_validate(record)
        queue_error = None
        try:
            await run_in_threadpool(self.enqueue, str(record.id))
        except Exception as exc:
            queue_error = exc

        should_run_sync = queue_error is not None
        if (
            not should_run_sync
            and settings.resume_sync_fallback
            and self.run_sync
            and self.worker_available
        ):
            try:
                should_run_sync = not await run_in_threadpool(self.worker_available)
            except Exception as exc:
                logger.warning(
                    "Could not check resume worker availability; using synchronous parsing (%s)",
                    type(exc).__name__,
                )
                should_run_sync = True

        if should_run_sync and settings.resume_sync_fallback and self.run_sync:
            try:
                await run_in_threadpool(self.run_sync, str(record.id))
            except Exception as exc:
                await self.repo.refresh(record)
                raise HTTPException(
                    503,
                    detail={
                        "message": (
                            "Resume saved but synchronous parsing failed "
                            f"({type(exc).__name__})."
                        ),
                        "resume_id": str(record.id),
                        "parsing_status": record.parsing_status,
                    },
                ) from exc
            await self.repo.refresh(record)
            if record.parsing_status in {"pending", "processing"}:
                raise HTTPException(
                    503,
                    detail={
                        "message": "Resume saved but parsing is still running.",
                        "resume_id": str(record.id),
                        "parsing_status": record.parsing_status,
                    },
                )
            return ResumeRead.model_validate(record)

        if queue_error is not None:
            await self.repo.dispatch_failed(record.id)
            raise HTTPException(
                503,
                detail={
                    "message": "Resume saved but queue unavailable. Retry with /analyze.",
                    "resume_id": str(record.id),
                },
            ) from queue_error
        return response

    async def upload(self, candidate_id: UUID, file: UploadFile):
        if file.content_type not in {PDF, DOCX}:
            raise HTTPException(415, "Only PDF and DOCX are supported")
        if file.size is not None and file.size > MAX_BYTES:
            raise HTTPException(413, "Resume exceeds 5 MiB")
        data = await file.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise HTTPException(413, "Resume exceeds 5 MiB")
        try:
            actual = await run_in_threadpool(document_type, data)
        except ValueError as exc:
            raise HTTPException(415, "Invalid resume document") from exc
        if actual != file.content_type:
            raise HTTPException(415, "Document and MIME type do not match")
        if not await self.repo.candidate_exists(candidate_id):
            raise HTTPException(404, "Candidate not found")
        suffix = "pdf" if actual == PDF else "docx"
        key = f"resumes/{candidate_id}/{uuid4()}.{suffix}"
        record = Resume(candidate_id=candidate_id, file_key=key, parsing_status="pending")
        try:
            await run_in_threadpool(self.storage.upload_file, key, data, actual)
        except (BotoCoreError, ClientError) as exc:
            raise HTTPException(503, "Resume storage unavailable") from exc
        try:
            await self.repo.save(record)
        except Exception:
            try:
                await run_in_threadpool(self.storage.delete_file, key)
            except Exception:
                logger.error("Failed to clean up unreferenced upload %s", key)
            raise
        return await self._dispatch(record)

    async def detail(self, resume_id):
        record = await self._get(resume_id)
        try:
            download_url = await run_in_threadpool(
                self.storage.signed_download_url, record.file_key
            )
            preview_url = await run_in_threadpool(
                self.storage.signed_download_url, record.file_key, inline=True
            )
        except (BotoCoreError, ClientError) as exc:
            raise HTTPException(503, "Resume storage unavailable") from exc
        return {
            **ResumeRead.model_validate(record).model_dump(),
            "download_url": download_url,
            "preview_url": preview_url,
        }

    async def analyze(self, resume_id):
        record = await self._get(resume_id, lock=True)
        if record.parsing_status in {"pending", "processing"} and record.updated_at > datetime.now(
            UTC
        ) - timedelta(minutes=15):
            raise HTTPException(409, "Analysis already queued or running")
        record.parsing_status = "pending"
        record.updated_at = datetime.now(UTC)
        await self.repo.save(record)
        return await self._dispatch(record)

    async def correct(self, resume_id, patch: ProfilePatch):
        record = await self._get(resume_id, lock=True)
        if record.parsing_status in {"pending", "processing"}:
            raise HTTPException(409, "Wait for analysis to finish before editing")
        if not patch.model_fields_set:
            raise HTTPException(422, "Supply at least one field")
        record.extracted_data = patch.merge(record.extracted_data)
        await self.repo.save(record)
        return record
