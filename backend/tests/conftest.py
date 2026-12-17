import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hash_password
from app.main import app
from app.models import User


@pytest.fixture
def staff():
    if os.getenv("RUN_DB_TESTS") != "1":
        pytest.skip("Requires a disposable migrated PostgreSQL database")
    db = create_engine(settings.sync_database_url)
    credentials = {"email": f"{uuid4()}@example.org", "password": "some-password"}
    with Session(db) as session:
        admin = User(
            full_name="Admin",
            email=credentials["email"],
            password_hash=hash_password(credentials["password"]),
            role="hr_admin",
        )
        session.add(admin)
        session.commit()
        uid = admin.id
    with TestClient(app, base_url="http://testserver/api/v1/") as client:
        assert client.get("jobs").status_code == 401
        pair = client.post("auth/login", json=credentials).raise_for_status().json()
        client.headers["Authorization"] = "Bearer " + pair["access_token"]
        yield client, db, uid, pair
    db.dispose()


@pytest.fixture
def storage(monkeypatch):
    """Local S3 HTTP test double. Never allow integration tests to hit a real bucket."""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Thread
    from urllib.parse import urlsplit
    from app.integrations.storage import get_storage
    from app.integrations.storage import Storage
    from pydantic import SecretStr

    objects = {}

    class Handler(BaseHTTPRequestHandler):
        def do_PUT(self):
            assert "AWS4-HMAC-SHA256" in self.headers["Authorization"]
            objects[self.path] = self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(200)
            self.end_headers()

        def do_GET(self):
            data = objects[urlsplit(self.path).path]
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        monkeypatch.setattr(settings, "s3_endpoint_url", f"http://127.0.0.1:{server.server_port}")
        monkeypatch.setattr(settings, "s3_public_endpoint", None)
        monkeypatch.setattr(settings, "minio_access_key", "test")
        monkeypatch.setattr(settings, "minio_secret_key", SecretStr("fake-secret"))
        monkeypatch.setattr(Storage, "ensure_bucket", staticmethod(lambda: None))
        get_storage.cache_clear()
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield get_storage()
        finally:
            server.shutdown()
            thread.join()
            get_storage.cache_clear()
