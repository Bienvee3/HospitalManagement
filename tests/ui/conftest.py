import os

import pytest
from pages import LoginPage


@pytest.fixture(scope="session")
def base_url():
    return os.environ.get("BASE_URL", "http://localhost:8000")


@pytest.fixture
def log_in(page):
    def submit(username):
        login = LoginPage(page)
        login.open()
        login.log_in(username, os.environ["SEED_PASSWORD"])

    return submit


@pytest.fixture
def administrator(playwright, base_url):
    """Prepares records over HTTP, as another person at another computer."""
    context = playwright.request.new_context(base_url=base_url)
    password = os.environ["SEED_PASSWORD"]
    context.post("/login", form={"username": "administrator", "password": password})
    yield context
    context.dispose()
