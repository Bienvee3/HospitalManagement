import pytest
from fastapi.testclient import TestClient

from app import database
from app.main import app

# Nothing listens on port 1, so connections are refused at once.
UNREACHABLE = "postgresql+psycopg://user:password@127.0.0.1:1/hospital"


@pytest.fixture(autouse=True)
def isolated_app(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", UNREACHABLE)
    monkeypatch.setenv("APP_VERSION", "1.2.3")
    database.get_engine.cache_clear()
    yield
    app.dependency_overrides.clear()
    database.get_engine.cache_clear()


def test_health_is_ok_when_the_database_answers():
    app.dependency_overrides[database.database_is_available] = lambda: True

    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body.pop("uptime_seconds") >= 0
    assert body == {"status": "ok", "version": "1.2.3", "database": "ok"}


def test_health_is_503_when_the_database_is_unreachable():
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 503
    assert response.json()["status"] == "unavailable"
    assert response.json()["database"] == "unreachable"


def test_startup_fails_without_a_database_url(monkeypatch):
    monkeypatch.delenv("DATABASE_URL")

    with pytest.raises(KeyError, match="DATABASE_URL"), TestClient(app):
        pass
