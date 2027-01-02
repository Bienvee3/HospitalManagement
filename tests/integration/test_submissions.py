"""A form sent twice saves one record, whatever the form creates."""

import re
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, time
from threading import Barrier

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth import get_now
from app.database import get_engine
from app.main import app
from app.models import Appointment, AvailabilityWindow, Doctor, Patient, Role, User
from app.patients import read_details, register_patient

PATIENT = {
    "full_name": "Ivan Marić",
    "date_of_birth": "1990-02-28",
    "phone": "+385912345678",
    "address": "Ilica 1, 10000 Zagreb",
}


@pytest.fixture
def patient_form():
    """Without an identification number, only the key can tell that it is the same patient."""
    return "/patients/new", "/patients", Patient, PATIENT


@pytest.fixture
def doctor_form(unique):
    form = {
        "full_name": "Ana Horvat",
        "specialisation": "Cardiology",
        "phone": "+38512345678",
        "email": f"{unique}@example.com",
        "starts_at_0": "08:00",
        "ends_at_0": "14:00",
    }
    return "/doctors/new", "/doctors", Doctor, form


@pytest.fixture
def appointment_form(unique):
    app.dependency_overrides[get_now] = lambda: datetime(2027, 1, 11, 6, tzinfo=UTC)
    monday = date(2027, 1, 11)
    with Session(get_engine()) as db:
        doctor = Doctor(
            full_name="Ana Horvat",
            specialisation="Cardiology",
            phone="+38512345678",
            email=f"{unique}@example.com",
            availability=[AvailabilityWindow(weekday=0, starts_at=time(8), ends_at=time(14))],
        )
        patient = Patient(**PATIENT)
        db.add_all([doctor, patient])
        db.commit()
        form = {"doctor_id": doctor.id, "patient_id": patient.id, "day": str(monday)}
    page = f"/appointments/new?doctor_id={form['doctor_id']}&day={monday}"
    return page, "/appointments", Appointment, form | {"time": "10:00", "reason": "Chest pain"}


@pytest.fixture
def account_form(unique):
    password = "correct horse battery"
    form = {"username": unique, "role": "doctor", "password": password, "repeated": password}
    return "/accounts/new", "/accounts", User, form


@pytest.fixture(params=["patient_form", "doctor_form", "appointment_form", "account_form"])
def case(request, client, make_user, log_in):
    form = request.getfixturevalue(request.param)  # first, because one of them sets the clock
    log_in(make_user(Role.ADMINISTRATOR))
    return form


def open_form(client, page):
    return re.search(r'name="form_id" value="(\w+)"', client.get(page).text)[1]


def count(model):
    with Session(get_engine()) as db:
        return db.scalar(select(func.count()).select_from(model))


def test_the_same_form_sent_twice_saves_one_record_and_confirms_it_twice(client, case):
    page, path, model, form = case
    form = form | {"form_id": open_form(client, page)}
    before = count(model)

    first, second = client.post(path, data=form), client.post(path, data=form)

    assert (first.status_code, second.status_code) == (303, 303)
    assert first.headers["location"] == second.headers["location"]
    assert count(model) == before + 1


def test_every_opened_form_is_another_one(client, case):
    page = case[0]

    assert open_form(client, page) != open_form(client, page)


def test_two_patients_with_the_same_details_need_two_forms(client, make_user, log_in):
    log_in(make_user(Role.RECEPTIONIST))
    before = count(Patient)

    for _ in range(2):
        form = PATIENT | {"form_id": open_form(client, "/patients/new")}
        assert client.post("/patients", data=form).status_code == 303

    assert count(Patient) == before + 2


def test_going_back_to_change_the_form_saves_another_record(client, make_user, log_in):
    log_in(make_user(Role.RECEPTIONIST))
    form = PATIENT | {"form_id": open_form(client, "/patients/new")}
    before = count(Patient)

    client.post("/patients", data=form)
    page = client.get(
        client.post("/patients", data=form | {"full_name": "Marko Marić"}).headers["location"]
    )

    assert "Marko Marić is registered" in page.text
    assert count(Patient) == before + 2


def test_a_corrected_form_is_saved_after_an_error(client, make_user, log_in):
    log_in(make_user(Role.RECEPTIONIST))
    form = PATIENT | {"form_id": open_form(client, "/patients/new")}

    assert client.post("/patients", data=form | {"phone": "12"}).status_code == 422
    assert client.post("/patients", data=form).status_code == 303


def test_both_requests_at_the_same_moment_save_one_record(unique):
    details = read_details(PATIENT, date(2027, 1, 11))
    before = count(Patient)
    start = Barrier(2)

    def send(_):
        with Session(get_engine()) as db:
            start.wait()
            return register_patient(db, details, key=unique).id

    with ThreadPoolExecutor(2) as clicks:
        ids = set(clicks.map(send, range(2)))

    assert len(ids) == 1
    assert count(Patient) == before + 1
