"""US-03 through the real routes, templates, and PostgreSQL."""

from datetime import date

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_engine
from app.models import Patient, Role
from app.patients import DUPLICATE_NATIONAL_ID, MESSAGES


@pytest.fixture
def form(unique):
    """A valid form. Every test gets another identification number."""
    return {
        "full_name": "Ivan Marić",
        "date_of_birth": "1990-02-28",
        "national_id": unique.upper(),
        "phone": "+385912345678",
        "email": "ivan@example.com",
        "address": "Ilica 1, 10000 Zagreb",
    }


def count_patients():
    with Session(get_engine()) as db:
        return db.scalar(select(func.count()).select_from(Patient))


@pytest.mark.parametrize("role", [Role.RECEPTIONIST, Role.ADMINISTRATOR])
def test_the_front_desk_registers_a_patient(client, make_user, log_in, form, role):
    log_in(make_user(role))

    response = client.post("/patients", data=form)

    assert response.status_code == 303
    with Session(get_engine()) as db:
        patient = db.scalars(
            select(Patient).where(Patient.national_id == form["national_id"])
        ).one()
        assert patient.full_name == "Ivan Marić"
        assert patient.date_of_birth == date(1990, 2, 28)
        assert patient.address == "Ilica 1, 10000 Zagreb"
    page = client.get(response.headers["location"]).text
    assert "Ivan Marić is registered" in page
    assert form["national_id"] in page


def test_the_api_returns_the_newest_patient_first(client, make_user, log_in, form):
    log_in(make_user(Role.RECEPTIONIST))
    client.post("/patients", data=form)

    newest = client.get("/api/patients").json()[0]

    assert newest.pop("id") > 0
    assert newest == form


def test_two_patients_without_identification_number_are_accepted(client, make_user, log_in, form):
    log_in(make_user(Role.RECEPTIONIST))
    form |= {"national_id": "", "email": ""}

    assert client.post("/patients", data=form).status_code == 303
    assert client.post("/patients", data=form).status_code == 303


def test_an_invalid_form_explains_itself_keeps_the_values_and_saves_nothing(
    client, make_user, log_in, form
):
    log_in(make_user(Role.RECEPTIONIST))
    before = count_patients()

    response = client.post("/patients", data=form | {"date_of_birth": "2999-01-01", "phone": ""})

    assert response.status_code == 422
    assert MESSAGES["date_of_birth"] in response.text
    assert MESSAGES["phone"] in response.text
    assert MESSAGES["address"] not in response.text
    assert 'value="Ilica 1, 10000 Zagreb"' in response.text
    assert count_patients() == before


def test_the_same_identification_number_is_not_registered_twice(client, make_user, log_in, form):
    log_in(make_user(Role.RECEPTIONIST))
    client.post("/patients", data=form)
    before = count_patients()

    response = client.post(
        "/patients", data=form | {"national_id": form["national_id"].lower() + " "}
    )

    assert response.status_code == 409
    assert DUPLICATE_NATIONAL_ID in response.text
    assert count_patients() == before


def test_a_doctor_gets_403_and_nothing_is_saved(client, make_user, log_in, form):
    log_in(make_user(Role.DOCTOR))
    before = count_patients()

    assert client.post("/patients", data=form).status_code == 403
    for path in ("/patients", "/patients/new", "/api/patients"):
        assert client.get(path).status_code == 403
    assert count_patients() == before


def test_a_visitor_gets_401_is_sent_to_the_login_form_and_nothing_is_saved(client, form):
    before = count_patients()

    assert client.post("/patients", data=form).status_code == 401
    assert client.get("/patients").status_code == 401
    response = client.get("/api/patients")
    assert response.status_code == 401
    assert response.headers["refresh"] == "0; url=/login"
    assert count_patients() == before
