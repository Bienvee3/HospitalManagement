"""US-04 in a real browser, against the running container."""

from uuid import uuid4

from pages import PatientList
from playwright.sync_api import Page, expect


def test_a_receptionist_finds_a_patient_and_the_name_stays_out_of_the_address(
    page: Page, log_in, administrator
):
    surname = f"Marić{uuid4().hex}"
    patient = {
        "full_name": f"Ivan {surname}",
        "date_of_birth": "1990-02-28",
        "phone": "+385912345678",
        "address": "Ilica 1, 10000 Zagreb",
    }
    administrator.post("/patients", form=patient)
    log_in("receptionist")
    patients = PatientList(page)
    patients.open()

    patients.search(f"{surname} nobody")
    expect(page.get_by_text("No patients found")).to_be_visible()

    patients.search(surname.replace("ć", "c").upper())
    expect(page.get_by_role("row", name=surname)).to_contain_text("1990-02-28")
    expect(page).to_have_url("/patients/search")
