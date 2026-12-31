"""US-05 in a real browser, against the running container."""

import pytest
from playwright.sync_api import Page, Route, expect
from records import next_week

pytestmark = pytest.mark.signed_in_as("receptionist")
BOOKINGS = "**/appointments"  # where the form is sent


@pytest.fixture
def doctor(records):
    return records.doctor()


@pytest.fixture
def patient(records):
    return records.patient()


@pytest.fixture
def filled_form(doctor, patient, booking_form):
    """Everything is ready to book 10:00."""
    booking_form.choose_day(doctor.id, next_week())
    booking_form.fill("10:00", patient.id, "Chest pain")
    return booking_form


@pytest.mark.smoke
def test_a_free_time_is_booked_and_appears_in_the_calendar(page: Page, patient, filled_form):
    filled_form.submit()

    expect(filled_form.confirmation).to_contain_text(f"{patient.name} is booked with")
    expect(page.get_by_role("row", name=patient.name)).to_contain_text("10:00")


def test_a_time_taken_meanwhile_is_explained_and_another_one_is_booked(
    page: Page, records, doctor, patient, filled_form
):
    records.book(doctor, records.patient(), next_week(), "10:00")

    filled_form.submit()
    expect(page.get_by_text("Another appointment already has this time")).to_be_visible()
    expect(filled_form.time.get_by_role("option", name="10:00")).to_have_count(0)
    expect(filled_form.reason).to_have_value("Chest pain")

    filled_form.time.select_option("10:30")
    filled_form.submit()
    expect(filled_form.confirmation).to_contain_text(f"{patient.name} is booked with")
    expect(page.get_by_role("row", name=patient.name)).to_contain_text("10:30")


def test_after_a_server_error_the_form_is_still_filled_and_books_once(
    page: Page, patient, filled_form
):
    page.route(BOOKINGS, lambda route: route.fulfill(status=503, body="Unavailable"), times=1)
    filled_form.submit()
    expect(page.get_by_text("Unavailable")).to_be_visible()

    page.go_back()
    expect(filled_form.time).to_have_value("10:00")
    expect(filled_form.patient).to_have_value(patient.id)
    expect(filled_form.reason).to_have_value("Chest pain")

    filled_form.submit()
    expect(filled_form.confirmation).to_contain_text(f"{patient.name} is booked with")
    expect(page.get_by_role("row", name=patient.name)).to_have_count(1)


# Strict: when the bug is fixed, this test fails until the mark is removed.
@pytest.mark.xfail(raises=AssertionError, strict=True, reason="issue 170: it is sent twice")
def test_a_second_click_on_a_slow_server_still_confirms_the_appointment(
    page: Page, patient, filled_form
):
    # A click with the mouse, because Playwright's own click waits for the first answer.
    box = filled_form.button.bounding_box()
    button = (box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)

    def click_again_before_the_answer(route: Route) -> None:
        route.fetch(max_redirects=0)  # the server books the appointment
        page.mouse.click(*button)

    page.route(BOOKINGS, click_again_before_the_answer, times=1)
    page.mouse.click(*button)

    expect(page.get_by_role("status")).to_contain_text(f"{patient.name} is booked with")
