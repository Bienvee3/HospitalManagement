"""US-02 in a real browser, against the running container."""

from uuid import uuid4

import pytest
from pages import DoctorForm
from playwright.sync_api import Page, expect


@pytest.mark.signed_in_as("administrator")
def test_an_administrator_corrects_the_hours_and_registers_a_doctor(page: Page):
    name = f"Doctor {uuid4().hex}"  # the database keeps the doctors of earlier runs
    form = DoctorForm(page)
    form.open()

    form.fill(name, "Cardiology", "+385 1 234 5678", f"{uuid4().hex}@example.com")
    form.set_hours("Monday", "14:00", "08:00")
    form.submit()
    expect(page.get_by_text("Enter a start and a later end")).to_be_visible()

    form.set_hours("Monday", "08:00", "14:00")
    form.submit()
    expect(page.get_by_role("status")).to_have_text(f"{name} is registered.")
    expect(page.get_by_role("row", name=name)).to_contain_text("Monday 08:00–14:00")


@pytest.mark.signed_in_as("administrator")
def test_an_administrator_chooses_the_account_of_a_doctor(page: Page, records):
    doctor = records.doctor()
    records.free_account("doctor")
    page.goto("/doctors")

    page.get_by_role("link", name=f"Choose the account of {doctor.name}").click()
    page.get_by_label("Account").select_option("doctor")
    page.get_by_role("button", name="Save account").click()

    expect(page.get_by_role("status")).to_have_text(f"{doctor.name} logs in as doctor.")
    expect(page.get_by_role("link", name=f"Change the account of {doctor.name}")).to_be_visible()
