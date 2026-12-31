import os
from functools import cache

import pytest
from pages import BookingForm, LoginPage, PatientList
from playwright.sync_api import expect
from records import Records


@pytest.fixture(scope="session")
def base_url():
    return os.environ.get("BASE_URL", "http://localhost:8000")


@pytest.fixture(scope="session")
def session_of(browser, base_url):
    """Each role logs in through the form once per browser. The sessions stay in memory."""

    @cache
    def log_in(role):
        context = browser.new_context(base_url=base_url)
        page = context.new_page()
        login = LoginPage(page)
        login.open()
        login.log_in(role, os.environ["SEED_PASSWORD"])
        expect(page.get_by_role("heading", name=f"{role} dashboard")).to_be_visible()
        state = context.storage_state()
        context.close()
        return state

    return log_in


@pytest.fixture
def browser_context_args(browser_context_args, request):
    """`@pytest.mark.signed_in_as(role)` starts the page with the session of that role."""
    marker = request.node.get_closest_marker("signed_in_as")
    if marker is None:
        return browser_context_args
    session_of = request.getfixturevalue("session_of")
    return browser_context_args | {"storage_state": session_of(marker.args[0])}


@pytest.fixture
def records(playwright, base_url, session_of):
    http = playwright.request.new_context(
        base_url=base_url, storage_state=session_of("administrator")
    )
    yield Records(http)
    http.dispose()


@pytest.fixture
def patient_list(page):
    patients = PatientList(page)
    patients.open()
    return patients


@pytest.fixture
def booking_form(page):
    form = BookingForm(page)
    form.open()
    return form
