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
