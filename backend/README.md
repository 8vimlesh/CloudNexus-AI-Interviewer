# Cloud Nexus AI Interviewer backend

Requires Python 3.13, uv and PostgreSQL 16. Resume uploads also need Redis and S3-compatible storage. Run these PowerShell commands from the repository root.

~~~powershell
docker compose up -d postgres redis
docker compose up -d minio
Set-Location backend
uv sync --locked
~~~

If the MinIO image is unavailable, use an existing MinIO instance or an AWS bucket as described below. The hiring API runs independently of MinIO and Redis.

Keep the existing .env private. For a fresh checkout, copy .env.example to .env, generate a JWT secret with the command in the example, and set JWT_SECRET_KEY. Use the same PostgreSQL database for DATABASE_URL (asyncpg) and SYNC_DATABASE_URL (psycopg2). The latter is used by Alembic and Celery.

~~~powershell
uv run alembic upgrade head
uv run python -m app.scripts.create_admin --email hr@example.org --name "HR Admin" --role hr_admin
uv run uvicorn app.main:app --reload
~~~

The CLI prompts twice for a password of at least 12 characters. Use sys_admin for a system administrator. The CLI creates an account and rejects an existing address. Both roles can manage hiring and review resumes.

## API usage

Visit http://127.0.0.1:8000/docs. Paths below are relative to /api/v1.

1. POST /auth/login with JSON containing email and password. Enter the returned access_token in Swagger's Authorize dialog. HTTP clients should send the Authorization header with the Bearer scheme.
2. POST /auth/refresh with JSON containing refresh_token. Replace both tokens after each refresh. POST /auth/logout with the access token revokes that session. GET /auth/me returns the active profile.
3. POST /jobs with title and description. Optional assessment_weights must provide technical, problem_solving, practical, project and communication as fractions totaling 1.0. Defaults are 0.30, 0.25, 0.20, 0.15 and 0.10. The migration rescales legacy maps totaling 100.
4. POST /candidates with full_name and email. GET /candidates supports page, page_size, search (name, phone or email), min_experience and max_experience. PUT replaces writable fields for both candidates and jobs.
5. POST /applications with candidate_id, job_role_id and optionally a resume_id belonging to that candidate. PATCH /applications/{id}/status with a status. Initial submission and subsequent changes are audited. Jobs with applications cannot be deleted.
6. GET /dashboard/stats counts applications by current status. New corresponds to applied, pending_reviews to under_review, scheduled and completed to their interview statuses. Withdrawn applications are included in total_applications.

## Resume processing

For local MinIO, set S3_ENDPOINT_URL to the endpoint reachable by both worker and browser, plus MINIO_ACCESS_KEY and MINIO_SECRET_KEY. The first upload creates S3_BUCKET if missing. For AWS, leave S3_ENDPOINT_URL empty, provision a private bucket, set S3_BUCKET and S3_REGION and use the standard boto3 credential chain. Grant the appropriate object read, write and cleanup permissions.

Resume PDFs are parsed with PyMuPDF and DOCX files with python-docx. Extracted text is marked as untrusted and sent through the configured structured-output `LLM_PROVIDER` (Ollama by default using `OLLAMA_BASE_URL` and `OLLAMA_MODEL`; OpenAI is used if explicitly selected, and is the fallback when `OPENAI_API_KEY` is configured and Ollama fails). Review all generated explicit/inferred facts before using them in hiring decisions. The worker stores extracted text even if model analysis fails. No OCR is performed.

Start a second PowerShell terminal in backend. Use the solo worker pool on Windows.

~~~powershell
uv run celery -A app.workers.celery_app:celery_app worker --pool=solo --loglevel=INFO
~~~

POST /resumes/upload accepts multipart fields candidate_id and file (PDF or DOCX, at most 5 MiB). A 202 response includes the resume id. Poll GET /resumes/{id} for pending, processing, completed or failed. This endpoint includes a private preview/download link valid for five minutes. With `RESUME_SYNC_FALLBACK=true` (the local default), a failed queue submission or missing Celery worker runs parsing synchronously so the resume does not remain pending; set it to `false` for production deployments that must remain asynchronous.

PATCH /resumes/{id}/extracted-data merges supplied personal fields and replaces only supplied lists. Example body follows.

~~~json
{
  "personal_info": {"email": {"value": "candidate@example.org", "source": "explicit"}},
  "languages": [{"value": "Python", "source": "explicit"}],
  "frameworks": [{"value": "FastAPI", "source": "inferred"}]
}
~~~

POST /resumes/{id}/analyze retries failed jobs or requests a fresh extraction. A successful reanalysis replaces earlier corrections. Pending or processing tasks can be requeued after 15 minutes.

## Verification

Run uv run pytest -q for offline checks. Integration tests insert synthetic rows, create admins, and consume queued tasks. Use dedicated disposable PostgreSQL and Redis instances only. Set DATABASE_URL, SYNC_DATABASE_URL and REDIS_URL to point to them, run uv run alembic upgrade head, then set RUN_DB_TESTS=1 and RUN_QUEUE_TESTS=1 in the test environment. Run uv run pytest -q and uv run alembic check. Storage and model calls use test doubles.

## Scheduling and email

Set `ALLOW_EARLY_INTERVIEW_START=true` only in development to let candidates start scheduled interviews early. It is disabled by default in application configuration and can be set to `false` in production.

Run uv run alembic upgrade head and restart the API and Celery worker. Both use the same Redis URL and JWT secret. POST /api/v1/interviews/schedule takes application_id, scheduled_at (ISO 8601 including offset), and optional IANA timezone, duration_minutes, candidate_id, interview_type and difficulty_level. Reschedule accepts a new scheduled_at and optional timezone and duration. HR can copy the generated candidate link and reschedule or cancel scheduled interviews from the candidate detail page. Each application can have only one scheduled or in-progress interview. Links expire at the end of the slot. Cancellation returns a scheduled application to shortlisted.

The worker receives the invitation secret through an encrypted task header. The default console transport prints the complete link locally, so use only synthetic recipients in development. Set EMAIL_PROVIDER=smtp for local Mailpit or ses for production. Set FROM_EMAIL, SES_REGION, AWS credentials and INTERVIEW_URL as applicable. INTERVIEW_URL points to the frontend route that accepts the appended token. A 503 after queue failure includes the saved interview ID. Reschedule to issue a fresh invitation. Failed provider calls retry four times with exponential backoff.

## Interview graph

Use `LLM_PROVIDER=ollama` by default with `OLLAMA_BASE_URL=http://localhost:11434`, `OLLAMA_MODEL=qwen2.5:7b`, and `OLLAMA_TIMEOUT_SECONDS=60`. Pull that model with `ollama pull qwen2.5:7b` before running interviews. In Docker Compose, the backend and worker default to `http://host.docker.internal:11434`; set the root `.env` variable `OLLAMA_BASE_URL` to use another Ollama host. If Ollama fails after its configured retries and `OPENAI_API_KEY` is set, the service falls back to the configured `OPENAI_MODEL`. Set `LLM_PROVIDER=openai` to select OpenAI directly. Build one graph per service process and use a unique thread_id per interview. InMemorySaver is process-local. Inject a durable checkpointer for restart recovery. Run this synchronous example on the trusted server after checking admission and interview timing.

~~~python
from ai_engine.graphs.interview_graph import build_graph, load_interview
from langgraph.types import Command

graph = build_graph()
config = {"configurable": {"thread_id": str(interview_id)}}
state = graph.invoke(load_interview(interview_id), config)
while state.get("__interrupt__"):
    public = state["__interrupt__"][0].value
    answer = input(public["question"] + " ")
    state = graph.invoke(Command(resume=answer), config)
~~~

Only expose the interrupt payload to the candidate. Resume with an empty string on timeout. The graph never sends the answer rubric to the public interface. The final report is inserted once for human review. Competencies without supported answers are excluded from the weighted mean and listed for follow-up. Coverage is the sum of scored weights. A confidence below 0.5, missing evidence or an unverified quote leaves a score unset.

## Candidate portal and HR review

Run uv sync --locked and uv run alembic upgrade head in backend. Start the API with uv run uvicorn app.main:app --reload --no-access-log. Invitation URLs contain bearer secrets. Redact the public interview path in proxy logs too. Run the worker as above and one additional scheduler in its own terminal.

~~~powershell
uv run celery -A app.workers.celery_app:celery_app beat --loglevel=INFO
~~~

Beat checks every 30 seconds for abandoned interviews past the deadline. A configured LLM is required for interview and report generation. Start the frontend in frontend with npm ci and npm run dev. The default URL is http://localhost:3000 and /api is proxied to port 8000. For deployment use HTTPS, configure INTERVIEW_URL, VITE_API_URL and CORS_ORIGINS, and route SPA paths to index.html.

Portal state is persisted transactionally in PostgreSQL at each question. Reload restores submitted answers and the current question, not an unsent draft. The scheduled time window starts at scheduled_at. Consent covers AI processing and recording the written transcript. Raw audio is not stored unless the operator explicitly enables `STORE_INTERVIEW_AUDIO`; when enabled, the consent screen says clips may be stored privately and a storage reference is written to the interview audit log. Optional speech recognition may involve a browser provider. The HR review changes the overall score and recommendation with a reason, preserving original per-question evaluations.

## Real-time voice and production stack

The candidate portal connects to `/ws/interviews/{token}` using the invitation token as a bearer credential. On connect or reconnect, the server sends the persisted interview state and current question; response, progress, completion, transcript, and disconnect events are sent over the same socket. Candidate answers still require explicit submission, so dictated transcripts can be reviewed and edited first.

Set `STT_PROVIDER=openai` (default) to use the Whisper API, or set `STT_PROVIDER=local` and build with `LOCAL_VOICE=true` to install the optional CPU `faster-whisper` adapter. Set `TTS_PROVIDER=browser` (default) for browser speech synthesis, or `TTS_PROVIDER=openai` for server-generated speech. OpenAI-backed voice providers use `OPENAI_API_KEY`; `WHISPER_MODEL`, `LOCAL_WHISPER_MODEL`, `TTS_MODEL`, and `TTS_VOICE` select their models. Voice clips are size-checked and processed in memory. Persisting them requires explicit `STORE_INTERVIEW_AUDIO=true`; it is disabled by default.

Set `EMAIL_PROVIDER=auto` (default) to use configured SMTP settings automatically and otherwise log local invitation emails. Local email delivery writes a `.txt` and `.html` copy under `backend/sent_emails/`, logs both rendered bodies to the console and stores them on the corresponding `email_logs` row. Set `EMAIL_PROVIDER=smtp` or `EMAIL_PROVIDER=ses` to select those transports explicitly. SMTP can be configured with a host/port, TLS, and optional credentials; SES uses the AWS credential chain and `SES_REGION`. Use `EMAIL_PROVIDER=console` to force local delivery. The local email files and database bodies contain bearer invitation links; protect and remove them according to your retention policy.

The S3 bucket is checked and created at API startup and rechecked before uploads if it is missing. For AWS, the configured principal needs bucket inspection/creation rights as well as object access if the bucket does not already exist. For MinIO, the API needs access to the configured endpoint and credentials.

For the complete production stack, copy `backend/.env.example` to `backend/.env`, set a private `JWT_SECRET_KEY`, production credentials, and deployment URLs/origins, then run `docker compose up --build -d` from the repository root. Compose starts PostgreSQL, Redis, MinIO, the API, Celery worker and scheduler, and the Nginx-served frontend. The backend image uses a non-root runtime user; the frontend is built separately and served by Nginx. To exercise the full HR-login-to-final-decision flow, from `backend/` point the test environment at a disposable migrated PostgreSQL database, set `$env:RUN_DB_TESTS = "1"` in PowerShell, and run `uv run pytest -q tests/test_recruitment_e2e.py`.
