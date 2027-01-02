"""US-06 to US-08 in a real browser, against the running container."""

from pathlib import Path

import pytest
from pages import Consultations
from playwright.sync_api import Page, expect
from records import LAST_SLOT, today_if_bookable


@pytest.fixture
def patient(records):
    """Somebody with an appointment today, with the doctor who uses the account."""
    day = today_if_bookable()
    doctor, patient = records.doctor(ends_at="23:59"), records.patient()
    records.link_account(doctor)
    records.book(doctor, patient, day, LAST_SLOT)
    return patient


@pytest.mark.smoke
@pytest.mark.signed_in_as("doctor")
def test_a_consultation_is_recorded_read_and_downloaded(page: Page, patient):
    consultations = Consultations(page)
    consultations.open()
    consultations.start(patient.name)
    consultations.save("Angina", "Rest.\nBack in a week.")
    expect(consultations.message).to_have_text(f"The consultation of {patient.name} is recorded.")

    with page.expect_download() as download:
        consultations.download.click()
    assert download.value.suggested_filename.startswith("consultations-")
    assert patient.name in Path(download.value.path()).read_text("utf-8-sig")

    consultations.open_history(patient.name)
    expect(page.get_by_role("heading", name=f"Medical history of {patient.name}")).to_be_visible()
    expect(page.get_by_role("article")).to_have_count(1)
    expect(page.get_by_role("article")).to_contain_text("Angina")


@pytest.mark.signed_in_as("doctor")
def test_a_missing_diagnosis_does_not_lose_the_notes(page: Page, patient):
    consultations = Consultations(page)
    consultations.open()
    consultations.start(patient.name)

    consultations.save("  ", "First line\nSecond line")  # the browser accepts spaces

    expect(page.get_by_text("Enter the diagnosis, up to 200 characters")).to_be_visible()
    expect(consultations.notes).to_have_value("First line\nSecond line")
