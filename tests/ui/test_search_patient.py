"""US-04 in a real browser, against the running container."""

import re

import pytest
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.signed_in_as("receptionist")


@pytest.mark.smoke
def test_a_surname_without_its_accent_finds_the_patient_and_stays_out_of_the_address(
    page: Page, records, patient_list
):
    patient = records.patient("Ivan Marić")

    patient_list.search(patient.name.replace("ć", "c").upper())

    expect(patient_list.row(patient.name)).to_contain_text("1990-02-28")
    expect(page).to_have_url(re.compile("/patients/search$"))


def test_a_search_without_result_shows_the_empty_state(page: Page, patient_list):
    patient_list.search("Nobody has this name")

    expect(page.get_by_text("No patients found for “Nobody has this name”")).to_be_visible()
    expect(patient_list.table).to_have_count(0)
