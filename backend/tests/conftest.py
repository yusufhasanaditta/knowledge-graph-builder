import base64
import os
import secrets
import tempfile

import pytest

# Isolated, offline, deterministic environment - set BEFORE importing the app.
_TMP = tempfile.mkdtemp(prefix="kgb_test_")
os.environ.update(
    DATA_DIR=_TMP,
    JWT_SECRET=secrets.token_urlsafe(48),
    DATA_ENCRYPTION_KEY=base64.b64encode(secrets.token_bytes(32)).decode(),
    SEED_PASSWORD="test-pass-123",
    EMBEDDINGS="hash",
    LLM_PROVIDER="offline",
    GROQ_API_KEY="",
    GEMINI_API_KEY="",
)

PASSWORD = "test-pass-123"
H = {"X-Requested-With": "kgb"}


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app, base_url="http://localhost:8000") as c:
        yield c


def login(client, username):
    client.cookies.clear()
    r = client.post("/api/auth/login", json={"username": username, "password": PASSWORD}, headers=H)
    assert r.status_code == 200, r.text
    return r
