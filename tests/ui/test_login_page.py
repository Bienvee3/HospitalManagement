"""US-01 in a real browser, against the running container."""

import os
import re

import pytest
from pages import LoginPage
from playwright.sync_api import Page, expect


@pytest.mark.smoke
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


@pytest.mark.parametrize(
    "menu",
    [
        pytest.param(menu, id=role, marks=pytest.mark.signed_in_as(role))
        for role, menu in {
            "receptionist": ["Dashboard", "Appointments", "Patients"],
            "administrator": ["Dashboard", "Appointments", "Patients", "Doctors", "Accounts"],
            "doctor": ["Dashboard", "Consultations"],
        }.items()
    ],
)
def test_each_role_sees_only_its_own_menu(page: Page, menu):
    page.goto("/")

    expect(page.get_by_role("navigation").get_by_role("link")).to_have_text(menu)
