"""US-01 in a real browser, against the running container."""

import os
import re

import pytest
from pages import LoginPage
from playwright.sync_api import Page, expect


@pytest.fixture(scope="session")
def base_url():
    return os.environ.get("BASE_URL", "http://localhost:8000")


def test_a_failed_login_explains_itself_and_the_next_one_succeeds(page: Page):
    login = LoginPage(page)
    login.open()

    login.log_in("receptionist", "wrong")
    expect(login.error).to_have_text("Incorrect username or password")

    login.log_in("receptionist", os.environ["SEED_PASSWORD"])
    expect(page.get_by_role("heading", name="Receptionist dashboard")).to_be_visible()

    page.get_by_role("button", name="Log out").click()
    expect(page).to_have_url(re.compile("/login$"))


def test_a_visitor_is_taken_from_a_protected_page_to_the_login_form(page: Page):
    response = page.goto("/doctor/dashboard")

    assert response.status == 401
    expect(page).to_have_url(re.compile("/login$"))
