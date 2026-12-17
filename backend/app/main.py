from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from botocore.exceptions import BotoCoreError, ClientError
from starlette.concurrency import run_in_threadpool

from app.core.config import settings
from app.api.v1.router import router
from app.api.realtime import realtime
from app.database.session import engine

logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        from app.integrations.storage import get_storage

        try:
            await run_in_threadpool(get_storage().ensure_bucket)
        except (BotoCoreError, ClientError):
            logger.exception(
                "S3 bucket initialization failed; uploads will retry bucket creation"
            )
        yield
    finally:
        await engine.dispose()


app = FastAPI(title="Cloud Nexus AI Interviewer", lifespan=lifespan)
app.include_router(router)
app.include_router(realtime)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/", include_in_schema=False)
def root() -> RedirectResponse:
    return RedirectResponse(url="/docs")

