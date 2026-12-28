"""The real application against the real PostgreSQL that DATABASE_URL points to."""

import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, make_url, text

from app import database
from app.main import app


@pytest.fixture(autouse=True)
def fresh_engine():
    database.get_engine.cache_clear()
    yield
    database.get_engine.cache_clear()


def test_health_is_ok_with_a_real_database():
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["database"] == "ok"


def test_health_is_503_when_the_database_does_not_exist(monkeypatch):
    url = make_url(os.environ["DATABASE_URL"]).set(database="missing")
    monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))

    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 503


def test_health_recovers_after_the_database_drops_the_connections():
    url = make_url(os.environ["DATABASE_URL"])
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200

        other_client = create_engine(url)
        with other_client.connect() as connection:
            dropped = connection.scalars(
                text(
                    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity"
                    " WHERE datname = current_database() AND pid <> pg_backend_pid()"
                )
            ).all()
        other_client.dispose()

        assert dropped
        assert client.get("/health").status_code == 200
