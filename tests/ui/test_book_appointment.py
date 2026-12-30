"""US-05 in a real browser, against the running container."""

import os
from datetime import date, timedelta
from uuid import uuid4

import pytest
from pages import BookingForm
from playwright.sync_api import Page, expect


@pytest.fixture
def administrator(playwright, base_url):
    """Prepares records over HTTP, as another person at another computer."""
    context = playwright.request.new_context(base_url=base_url)
    password = os.environ["SEED_PASSWORD"]
    context.post("/login", form={"username": "administrator", "password": password})
    yield context
    context.dispose()


def new_id(response):
    """The page that opens after a registration has ?registered=<id> in its address."""
    return response.url.partition("registered=")[2]


def test_a_slot_taken_meanwhile_is_explained_and_another_one_is_booked(
    page: Page, log_in, administrator
):
    doctor = {
        "full_name": f"Doctor {uuid4().hex}",
        "specialisation": "Cardiology",
        "phone": "+38512345678",
        "email": f"{uuid4().hex}@example.com",
    }
    for weekday in range(7):
        doctor |= {f"starts_at_{weekday}": "08:00", f"ends_at_{weekday}": "14:00"}
    doctor_id = new_id(administrator.post("/doctors", form=doctor))
    name = f"Patient {uuid4().hex}"
    patient = {
        "full_name": name,
        "date_of_birth": "1990-02-28",
        "phone": "+385912345678",
        "address": "Ilica 1, 10000 Zagreb",
    }
    patient_id = new_id(administrator.post("/patients", form=patient))
    day = str(date.today() + timedelta(days=7))

    log_in("receptionist")
    form = BookingForm(page)
    form.open()
    form.choose_day(doctor_id, day)
    form.fill("10:00", patient_id, "Chest pain")

    taken = {"doctor_id": doctor_id, "day": day, "time": "10:00", "patient_id": patient_id}
    administrator.post("/appointments", form=taken | {"reason": "First come, first served"})

    form.submit()
    expect(page.get_by_text("Another appointment already has this time")).to_be_visible()
    expect(form.time.get_by_role("option", name="10:00")).to_have_count(0)
    expect(page.get_by_label("Reason")).to_have_value("Chest pain")

    form.time.select_option("10:30")
    form.submit()
    expect(page.get_by_role("status")).to_contain_text(f"{name} is booked with")
    expect(page.get_by_role("row", name="Chest pain")).to_contain_text("10:30")
