from datetime import UTC, datetime, timedelta
from uuid import uuid4
from sqlalchemy.orm import Session
from sqlalchemy import select
from app.core.security import hash_interview_token
from app.models import Interview, AuditLog
from tests.test_interviews import Fake
from ai_engine.graphs import interview_graph
import pytest


@pytest.mark.parametrize("finish", ["manual", "limit", "timeout"])
def test_portal(staff, monkeypatch, finish, tmp_path):
    c, db, _, _ = staff
    monkeypatch.setattr(interview_graph, "LLMService", Fake)
    cid = c.post(
        "candidates", json=dict(full_name="Alex Morgan", email=f"{uuid4()}@example.org")
    ).json()["id"]
    jid = c.post("jobs", json=dict(title="Developer", description="test")).json()["id"]
    aid = c.post("applications", json=dict(candidate_id=cid, job_role_id=jid)).json()["id"]
    token = str(uuid4())
    now = datetime.now(UTC)
    with Session(db) as session:
        item = Interview(
            application_id=aid,
            scheduled_at=now - timedelta(minutes=1),
            duration_minutes=30,
            token_hash=hash_interview_token(token),
            token_expiry=now + timedelta(minutes=29),
        )
        session.add(item)
        session.commit()
        path = f"interviews/{item.id}/feedback"
    public = f"public/interviews/{token}/"
    auth = c.headers.pop("Authorization")
    assert c.get(path).status_code == 401
    assert c.get(public + "details").json()["role"] == "Developer"
    assert c.post(public + "start").status_code == 403
    c.post(
        public + "consent", json={"ai_consent": True, "recording_consent": True}
    ).raise_for_status()
    first = c.post(public + "start").raise_for_status().json()
    with Session(db) as session:
        assert session.get(Interview, item.id).used_at is not None
    assert first == c.get(public + "details").json() and "criteria" not in str(first)
    assert c.post(public + "start").json() == first
    body = dict(question_id=first["question_id"], answer="good")
    second = c.post(public + "response", json=body).raise_for_status().json()
    assert second == c.post(public + "response", json=body).json()
    assert second == c.get(public + "details").json()
    if finish == "manual":
        assert c.post(public + "complete").json()["completed"]
    elif finish == "limit":
        while not second["completed"]:
            second = (
                c.post(
                    public + "response", json=dict(question_id=second["question_id"], answer="good")
                )
                .raise_for_status()
                .json()
            )
    else:
        from app.workers.celery_app import finish_expired

        with Session(db) as session:
            session.get(Interview, item.id).token_expiry = now
            session.commit()
        assert c.post(public + "start").raise_for_status().json()["completed"]
        assert c.post(public + "response", json=body).status_code == 410
        assert c.post(public + "complete").status_code == 410
        finish_expired()
    assert c.get(public + "details").status_code == 410
    assert c.post(public + "start").status_code == 410
    assert c.post(public + "response", json=body).status_code == 410
    c.headers["Authorization"] = auth
    assert c.get(path).raise_for_status().json()["report"]["overall_score"] == 90
    data = dict(hr_comments="Checked transcript", overall_score=85, final_status="on_hold")
    assert c.put(path + "/review", json=data).status_code == 422
    assert (
        c.put(path + "/review", json=dict(data, reason="Partial evidence"))
        .raise_for_status()
        .json()["final_status"]
        == "on_hold"
    )
    with Session(db) as session:
        assert (
            session.scalar(
                select(AuditLog).where(
                    AuditLog.entity_id == item.id, AuditLog.action == "feedback.review"
                )
            ).details["reason"]
            == "Partial evidence"
        )
    import pymupdf

    pdf = c.get(path + "/export").raise_for_status()
    with pymupdf.open(stream=pdf.content, filetype="pdf") as doc:
        assert "Alex Morgan" in doc[0].get_text()
        doc[0].get_pixmap(matrix=pymupdf.Matrix(0.65, 0.65)).save(str(tmp_path / "report.png"))
        print(tmp_path / "report.png")


def test_early_interview_start_dev_flag(staff, monkeypatch):
    from app.core.config import settings

    c, db, _, _ = staff
    monkeypatch.setattr(interview_graph, "LLMService", Fake)
    cid = c.post(
        "candidates", json=dict(full_name="Early Start", email=f"{uuid4()}@example.org")
    ).json()["id"]
    jid = c.post("jobs", json=dict(title="Developer", description="test")).json()["id"]
    aid = c.post("applications", json=dict(candidate_id=cid, job_role_id=jid)).json()["id"]
    token = str(uuid4())
    scheduled_at = datetime.now(UTC) + timedelta(days=1)
    with Session(db) as session:
        item = Interview(
            application_id=aid,
            scheduled_at=scheduled_at,
            duration_minutes=30,
            token_hash=hash_interview_token(token),
            token_expiry=scheduled_at + timedelta(minutes=30),
        )
        session.add(item)
        session.commit()

    public = f"public/interviews/{token}/"
    monkeypatch.setattr(settings, "allow_early_interview_start", False)
    assert c.get(public + "details").status_code == 200
    monkeypatch.setattr(settings, "allow_early_interview_start", True)
    assert c.get(public + "details").json()["status"] == "scheduled"
    c.post(
        public + "consent", json={"ai_consent": True, "recording_consent": True}
    ).raise_for_status()
    started = c.post(public + "start").raise_for_status().json()
    assert started["status"] == "in_progress"
    deadline = datetime.fromisoformat(started["deadline"].replace("Z", "+00:00"))
    assert deadline < scheduled_at + timedelta(minutes=30)
    assert c.post(public + "start").json() == started
