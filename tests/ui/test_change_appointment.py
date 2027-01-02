"""US-13 in a real browser, against the running container."""

import pytest
from pages import Calendar
from playwright.sync_api import Page, expect
from records import next_week


@pytest.mark.signed_in_as("receptionist")
def test_an_appointment_is_moved_to_another_day_and_then_cancelled(page: Page, records):
    doctor, patient = records.doctor(), records.patient()
    records.book(doctor, patient, next_week(), "10:00")
    page.goto(f"/appointments?doctor_id={doctor.id}&day={next_week()}")
    calendar = Calendar(page)

    calendar.change(patient.name, next_week(days_later=1), "10:30")
    expect(calendar.message).to_contain_text(f"{patient.name} is now booked with")
    expect(calendar.row(patient.name)).to_contain_text("10:30")
    expect(calendar.row(patient.name)).to_contain_text("First come, first served")

    calendar.cancel(patient.name)
    expect(calendar.message).to_contain_text(f"{patient.name} is no longer booked with")
    expect(calendar.row(patient.name)).to_contain_text("Cancelled")
    expect(calendar.row(patient.name).get_by_role("link")).to_have_count(0)
