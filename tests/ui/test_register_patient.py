"""US-03 in a real browser, against the running container."""

from uuid import uuid4

import pytest
from pages import PatientForm
from playwright.sync_api import Page, expect


@pytest.mark.signed_in_as("receptionist")
def test_a_receptionist_corrects_the_phone_and_registers_a_patient(page: Page):
    name = f"Patient {uuid4().hex}"  # the database keeps the patients of earlier runs
    form = PatientForm(page)
    form.open()

    form.fill(name, "1990-02-28", "12", "Ilica 1, 10000 Zagreb")
    form.submit()
    expect(page.get_by_text("Enter a phone number with 6 to 15 digits")).to_be_visible()

    form.fill(name, "1990-02-28", "+385 91 234 5678", "Ilica 1, 10000 Zagreb")
    form.submit()
    expect(page.get_by_role("status")).to_have_text(f"{name} is registered.")
    expect(page.get_by_role("row", name=name)).to_contain_text("1990-02-28")
