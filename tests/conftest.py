import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def db(tmp_path, monkeypatch):
    path = str(tmp_path / "audit.sqlite3")
    monkeypatch.setenv("AUDIT_DB", path)
    from app.db import init_db

    init_db()
    return path


@pytest.fixture()
def client(db):
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client
