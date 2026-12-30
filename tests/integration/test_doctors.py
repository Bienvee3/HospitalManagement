"""US-02 through the real routes, templates, and PostgreSQL."""

from datetime import time

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_engine
from app.doctors import DUPLICATE_EMAIL
from app.models import Doctor, Role


@pytest.fixture
def form(unique):
    """A valid form. Every test gets another email address."""
    return {
        "full_name": "Ana Horvat",
        "specialisation": "Cardiology",
        "phone": "+38512345678",
        "email": f"{unique}@example.com",
        "starts_at_0": "08:00",
        "ends_at_0": "14:00",
        "starts_at_2": "12:00",
        "ends_at_2": "20:00",
    }


def count_doctors():
    with Session(get_engine()) as db:
        return db.scalar(select(func.count()).select_from(Doctor))


def test_an_administrator_registers_a_doctor(client, make_user, log_in, form):
    log_in(make_user(Role.ADMINISTRATOR))

    response = client.post("/doctors", data=form)

    assert response.status_code == 303
    with Session(get_engine()) as db:
        doctor = db.scalars(select(Doctor).where(Doctor.email == form["email"])).one()
        assert (doctor.full_name, doctor.specialisation) == ("Ana Horvat", "Cardiology")
        assert [(day.weekday, day.starts_at, day.ends_at) for day in doctor.availability] == [
            (0, time(8), time(14)),
            (2, time(12), time(20)),
        ]
    page = client.get(response.headers["location"]).text
    assert "Ana Horvat is registered" in page
    assert form["email"] in page
    assert "Wednesday 12:00–20:00" in page


def test_an_invalid_form_explains_itself_keeps_the_values_and_saves_nothing(
    client, make_user, log_in, form
):
    log_in(make_user(Role.ADMINISTRATOR))
    before = count_doctors()

    response = client.post("/doctors", data=form | {"phone": "12", "ends_at_2": "11:00"})

    assert response.status_code == 422
    assert "Enter a phone number with 6 to 15 digits" in response.text
    assert response.text.count("Enter a start and a later end") == 1
    assert form["email"] in response.text
    assert "<option selected>Cardiology</option>" in response.text
    assert count_doctors() == before


def test_the_same_email_is_not_registered_twice(client, make_user, log_in, form):
    log_in(make_user(Role.ADMINISTRATOR))
    client.post("/doctors", data=form)
    before = count_doctors()

    response = client.post("/doctors", data=form | {"email": form["email"].upper()})

    assert response.status_code == 409
    assert DUPLICATE_EMAIL in response.text
    assert count_doctors() == before


def test_the_submitted_name_is_escaped(client, make_user, log_in, form):
    log_in(make_user(Role.ADMINISTRATOR))

    response = client.post("/doctors", data=form | {"full_name": "<script>alert(1)</script>"})

    assert "<script>" not in client.get(response.headers["location"]).text


@pytest.mark.parametrize("role", [Role.RECEPTIONIST, Role.DOCTOR])
def test_other_roles_get_403_and_nothing_is_saved(client, make_user, log_in, form, role):
    log_in(make_user(role))
    before = count_doctors()

    assert client.post("/doctors", data=form).status_code == 403
    assert client.get("/doctors").status_code == 403
    assert client.get("/doctors/new").status_code == 403
    assert count_doctors() == before


def test_a_visitor_gets_401_and_nothing_is_saved(client, form):
    before = count_doctors()

    assert client.post("/doctors", data=form).status_code == 401
    assert client.get("/doctors").status_code == 401
    assert count_doctors() == before


def test_only_the_administrator_sees_the_link(client, make_user, log_in):
    log_in(make_user(Role.ADMINISTRATOR))
    assert 'href="/doctors"' in client.get("/administrator/dashboard").text

    log_in(make_user(Role.RECEPTIONIST))
    assert 'href="/doctors"' not in client.get("/receptionist/dashboard").text
