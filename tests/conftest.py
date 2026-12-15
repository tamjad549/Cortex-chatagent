import pytest
from fastapi.testclient import TestClient

from api import main as api_main
from src import db, ingest


@pytest.fixture()
def client(tmp_path, monkeypatch):
    """Provide a TestClient backed by an isolated temporary SQLite database and docs dir."""
    monkeypatch.setattr(api_main, "ADMIN_USERNAME", "test-admin")
    monkeypatch.setattr(api_main, "ADMIN_PASSWORD", "test-admin-password")
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "chat.db")
    monkeypatch.setattr(ingest, "DOCS_DIR", tmp_path / "docs")
    monkeypatch.setattr(ingest, "ensure_ingested", lambda: 0)
    db.init_db()
    with TestClient(api_main.app) as c:
        yield c
