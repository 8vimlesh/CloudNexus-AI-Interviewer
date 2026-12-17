FROM python:3.13-slim-bookworm AS build
RUN pip install --no-cache-dir --timeout 90 uv==0.11.17
WORKDIR /srv
COPY pyproject.toml uv.lock ./
ARG LOCAL_VOICE=false
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_HTTP_TIMEOUT=120
RUN --mount=type=cache,target=/root/.cache/uv \
    if [ "$LOCAL_VOICE" = true ]; then uv sync --frozen --no-dev --no-install-project --extra local-voice; \
    else uv sync --frozen --no-dev --no-install-project; fi

FROM python:3.13-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 libstdc++6 ca-certificates tzdata && rm -rf /var/lib/apt/lists/* && useradd -m -u 10001 nexus && mkdir -p /srv/sent_emails && chown nexus:nexus /srv/sent_emails
WORKDIR /srv
ENV PATH="/srv/.venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY --from=build /srv/.venv .venv
COPY app app
COPY ai_engine ai_engine
COPY alembic alembic
COPY alembic.ini .
USER nexus
EXPOSE 8000
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000","--log-level","warning","--no-access-log","--ws-max-size","3000000"]
