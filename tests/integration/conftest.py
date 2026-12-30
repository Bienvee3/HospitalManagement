from itertools import count

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app import database
from app.main import app
from app.models import Role, User
from app.passwords import hash_password

PASSWORD = "integration-password"
numbers = count(1)


@pytest.fixture(scope="session")
def alembic_config():
    return Config("app/alembic.ini")


@pytest.fixture(scope="session", autouse=True)
def migrated_database(alembic_config):
    command.upgrade(alembic_config, "head")


@pytest.fixture(scope="session")
def password_hash():
    return hash_password(PASSWORD)


@pytest.fixture(autouse=True)
def clean_application():
    database.get_engine.cache_clear()
    yield
    app.dependency_overrides.clear()
    database.get_engine.cache_clear()


@pytest.fixture
def client():
    with TestClient(app, follow_redirects=False) as test_client:
        yield test_client


@pytest.fixture
def unique():
    """A word that no other test uses."""
    return f"unique-{next(numbers)}"


@pytest.fixture
def make_user(password_hash):
    """Every call creates another username, so tests never share an account."""

    def create(role=Role.DOCTOR, is_active=True):
        username = f"user-{next(numbers)}"
        with Session(database.get_engine()) as db:
            db.add(
                User(username=username, password_hash=password_hash, role=role, is_active=is_active)
            )
            db.commit()
        return username

    return create


@pytest.fixture
def log_in(client):
    def submit(username, password=PASSWORD):
        return client.post("/login", data={"username": username, "password": password})

    return submit
