import os
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog
from app.schemas.hiring import Weights


def test_invalid_weights():
    with pytest.raises(ValueError, match="add up"):
        Weights(technical=0.3, problem_solving=0.25, practical=0.2, project=0.15, communication=0.3)


def test_staff_flow(staff):
    c, db, uid, pair = staff
    profile = c.get("auth/me").raise_for_status().json()
    assert profile["id"] == str(uid) and "password_hash" not in profile
    assert c.post("auth/refresh", json={"refresh_token": pair["access_token"]}).status_code == 401
    old = {"refresh_token": pair["refresh_token"]}
    fresh = c.post("auth/refresh", json=old).raise_for_status().json()
    assert c.post("auth/refresh", json=old).status_code == 401
    assert c.get("auth/me").status_code == 401
    c.headers["Authorization"] = "Bearer " + fresh["access_token"]

    job = {"title": "Developer", "description": "Build software"}
    record = c.post("jobs", json=job).raise_for_status().json()
    jid = record["id"]
    weights = record["assessment_weights"]
    assert weights["technical"] == 0.3
    assert (
        c.put(
            f"jobs/{jid}", json=dict(job, assessment_weights={**weights, "technical": 1})
        ).status_code
        == 422
    )
    assert c.put(f"jobs/{jid}", json=dict(job, title="Dev")).json()["title"] == "Dev"
    assert c.get(f"jobs/{jid}").json()["created_by"] == str(uid)
    assert c.get("jobs").is_success
    extra = c.post("jobs", json=job).json()["id"]
    assert c.delete(f"jobs/{extra}").status_code == 204
    assert c.get(f"jobs/{extra}").status_code == 404

    person = {
        "email": f"{uuid4()}@example.org",
        "full_name": "Alice Example",
        "total_experience": 5,
    }
    cid = c.post("candidates", json=person).raise_for_status().json()["id"]
    assert c.post("candidates", json=person).status_code == 409
    assert c.get(f"candidates/{cid}").json()["email"] == person["email"]
    assert c.put(f"candidates/{cid}", json=dict(person, phone="123")).json()["phone"] == "123"
    query = {"search": person["email"], "page_size": 1, "min_experience": 4}
    assert c.get("candidates", params=query).json()["total"] == 1
    assert c.get("candidates", params=dict(query, min_experience=6)).json()["total"] == 0

    before = c.get("dashboard/stats").json()
    data = {"candidate_id": cid, "job_role_id": jid}
    aid = c.post("applications", json=data).raise_for_status().json()["id"]
    assert c.post("applications", json=data).status_code == 409
    assert c.delete(f"jobs/{jid}").status_code == 409
    assert c.get(f"applications/{aid}").json()["status"] == "applied"
    assert c.get(f"candidates/{cid}/applications").json()[0]["id"] == aid
    for status in ["under_review", "shortlisted", "shortlisted"]:
        assert c.patch(f"applications/{aid}/status", json={"status": status}).is_success
    assert (
        c.get("applications", params={"candidate_id": cid, "status": "shortlisted"}).json()[0]["id"]
        == aid
    )
    after = c.get("dashboard/stats").json()
    assert after["shortlisted"] == before["shortlisted"] + 1
    assert after["total_applications"] == before["total_applications"] + 1
    with Session(db) as session:
        logs = session.scalars(
            select(AuditLog).where(AuditLog.entity_id == aid).order_by(AuditLog.created_at)
        ).all()
        assert all(log.user_id == uid for log in logs)
        assert [log.details["new_status"] for log in logs] == [
            "applied",
            "under_review",
            "shortlisted",
        ]
    assert c.post("auth/logout").status_code == 204
    assert c.get("auth/me").status_code == 401
    assert c.post("auth/refresh", json={"refresh_token": fresh["refresh_token"]}).status_code == 401


def test_disabled(staff):
    from app.models import User

    client, db, uid, pair = staff
    with Session(db) as session:
        session.get(User, uid).is_active = False
        session.commit()
    assert client.get("auth/me").status_code == 401
    assert (
        client.post("auth/refresh", json={"refresh_token": pair["refresh_token"]}).status_code
        == 401
    )


@pytest.mark.skipif(os.getenv("RUN_DB_TESTS") != "1", reason="Needs disposable PostgreSQL")
def test_admin_cli(monkeypatch):
    from app.scripts import create_admin
    from app.main import app
    from fastapi.testclient import TestClient

    email = f"{uuid4()}@example.org"
    monkeypatch.setattr(
        "sys.argv", ["create_admin", "--email", email, "--name", "System", "--role", "sys_admin"]
    )
    monkeypatch.setattr(create_admin, "getpass", lambda prompt: "example-password")
    create_admin.main()
    credentials = {"email": email, "password": "example-password"}
    with TestClient(app, base_url="http://testserver/api/v1/") as client:
        auth = client.post("auth/login", json=credentials).raise_for_status().json()
        client.headers["Authorization"] = "Bearer " + auth["access_token"]
        assert client.get("auth/me").json()["role"] == "sys_admin"
        assert client.get("dashboard/stats").is_success


def test_staff_permissions():
    import asyncio
    from fastapi import HTTPException
    from app.api.dependencies import require_role
    from app.main import app
    from app.models import User

    operations = {
        (path, verb): spec
        for path, methods in app.openapi()["paths"].items()
        if path.startswith("/api/v1/")
        for verb, spec in methods.items()
    }
    public = {
        path
        for (path, _), spec in operations.items()
        if not spec.get("security") and "/public/" not in path
    }
    assert public == {"/api/v1/auth/login", "/api/v1/auth/refresh"}
    with pytest.raises(HTTPException) as error:
        asyncio.run(require_role("sys_admin")(User(role="hr_admin")))
    assert error.value.status_code == 403
