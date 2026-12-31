"""US-04 through the real routes, templates, and PostgreSQL."""

import re
from datetime import date
from html import unescape
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.database import get_engine
from app.models import Patient, Role
from app.patients import SEARCH_LIMIT, SEARCH_MESSAGES


@pytest.fixture
def unique():
    """A search finds parts of a name, so no other word may contain this one."""
    return uuid4().hex[:12]


@pytest.fixture
def register():
    """Saves patients directly: these tests are about finding them."""

    def save(*names, national_id=None):
        with Session(get_engine()) as db:
            for name in names:
                db.add(
                    Patient(
                        full_name=name,
                        date_of_birth=date(1990, 2, 28),
                        national_id=national_id,
                        phone="+385912345678",
                        address="Ilica 1, 10000 Zagreb",
                    )
                )
            db.commit()

    return save


@pytest.fixture
def search(client, make_user, log_in):
    """The names in the result, in the order of the page."""
    log_in(make_user(Role.RECEPTIONIST))

    def submit(term):
        response = client.post("/patients/search", data={"search": term})
        assert response.status_code == 200
        return [unescape(name) for name in re.findall(r"<tr>\s*<td>(.*?)</td>", response.text)]

    return submit


@pytest.mark.parametrize("role", [Role.RECEPTIONIST, Role.ADMINISTRATOR])
def test_the_front_desk_finds_a_patient_and_sees_the_details(
    client, make_user, log_in, register, unique, role
):
    register(f"Ivan {unique}", national_id=unique.upper())
    log_in(make_user(role))

    page = client.post("/patients/search", data={"search": unique}).text

    assert f"1 patient found for “{unique}”" in page
    for detail in (f"Ivan {unique}", "1990-02-28", unique.upper(), "+385912345678", "Ilica 1"):
        assert detail in page


@pytest.mark.parametrize(
    "written",
    ["Željko Đurić-{}", "željko đurić-{}", "ZELJKO DURIC-{}", "duric-{} zeljko", "  elj   {} "],
)
def test_case_accents_order_and_missing_letters_do_not_matter(search, register, unique, written):
    register(f"Željko Đurić-{unique}", f"Ana Horvat-{unique}")

    assert search(written.format(unique)) == [f"Željko Đurić-{unique}"]


def test_every_word_must_match(search, register, unique):
    register(f"Ivan {unique}")

    assert search(f"Ivan {unique}") == [f"Ivan {unique}"]
    assert search(f"Marko {unique}") == []


def test_the_identification_number_is_found_as_people_write_it(search, register, unique):
    number = f"ID-{unique}".upper()
    register("Ivan Marić", national_id=number)

    assert search(f" {number[:4].lower()} {number[4:]} ") == ["Ivan Marić"]


def test_part_of_an_identification_number_reveals_nobody(search, register, unique):
    number = f"ID-{unique}".upper()
    register("Ivan Marić", national_id=number)

    assert search(number[:-1]) == []


@pytest.mark.parametrize("symbol", ["%", "_", "'", "\\"])
def test_symbols_have_no_special_meaning(search, register, unique, symbol):
    register(f"Ivan {unique}", f"Ana {symbol}{unique}")

    assert search(f"{symbol}{unique}") == [f"Ana {symbol}{unique}"]


def test_no_result_repeats_the_search_without_running_it_as_html(client, make_user, log_in):
    log_in(make_user(Role.RECEPTIONIST))

    page = client.post("/patients/search", data={"search": "<b>nobody</b>"}).text

    assert "No patients found for “&lt;b&gt;nobody&lt;/b&gt;”" in page
    assert "<b>nobody" not in page


def test_a_long_result_is_cut_and_says_so(client, search, register, unique):
    register(*(f"{unique} {number:03}" for number in range(SEARCH_LIMIT + 1)))

    found = search(unique)

    assert found == [f"{unique} {number:03}" for number in range(SEARCH_LIMIT)]
    page = client.post("/patients/search", data={"search": unique}).text
    assert f"The first {SEARCH_LIMIT} patients" in page


@pytest.mark.parametrize("form", [{}, {"search": "  "}, {"search": "a" * 101}])
def test_an_invalid_search_explains_itself_and_shows_nobody(
    client, make_user, log_in, register, unique, form
):
    register(f"Ivan {unique}")
    log_in(make_user(Role.RECEPTIONIST))

    response = client.post("/patients/search", data=form)

    assert response.status_code == 422
    assert SEARCH_MESSAGES["search"] in response.text
    assert unique not in response.text


def test_the_address_of_the_results_opens_the_list(client, make_user, log_in):
    log_in(make_user(Role.RECEPTIONIST))

    assert client.get("/patients/search").headers["location"] == "/patients"


def test_a_doctor_and_a_visitor_find_nobody(client, make_user, log_in, register, unique):
    register(f"Ivan {unique}")

    visitor = client.post("/patients/search", data={"search": unique})
    log_in(make_user(Role.DOCTOR))
    doctor = client.post("/patients/search", data={"search": unique})

    assert (visitor.status_code, doctor.status_code) == (401, 403)
    assert unique not in visitor.text + doctor.text
