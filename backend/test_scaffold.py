import pytest
from fastapi.testclient import TestClient
from jose import JWTError

from app.core import security
from app.core.config import settings
from app.main import app


def test_health_and_cors():
    origin = settings.cors_origins[0]
    with TestClient(app) as client:
        response = client.get("/health", headers={"Origin": origin})
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
        assert response.headers["access-control-allow-origin"] == origin


def test_password():
    digest = security.hash_password("example")
    assert digest.startswith("$argon2id$")
    assert security.verify_password("example", digest)
    assert not security.verify_password("wrong", digest)


def test_jwt():
    access = security.create_access_token("42")
    refresh = security.create_refresh_token("42")
    assert security.decode_token(access)["sub"] == "42"
    assert security.decode_token(refresh, "refresh")["sub"] == "42"
    with pytest.raises(JWTError):
        security.decode_token(refresh)
    with pytest.raises(JWTError):
        security.decode_token(access + "x")


def test_interview_token():
    token = security.generate_interview_token()
    digest = security.hash_interview_token(token)
    assert len(digest) == 64
    assert security.verify_interview_token(token, digest)
    assert not security.verify_interview_token(token + "x", digest)


def test_root_opens_docs():
    with TestClient(app) as client:
        response = client.get("/")
        assert response.url.path == "/docs"
        assert response.status_code == 200
