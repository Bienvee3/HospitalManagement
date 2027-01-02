"""US-02 through the real routes, templates, and PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from datetime import time
from threading import Barrier

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_engine
from app.doctors import DUPLICATE_EMAIL, UNKNOWN_ACCOUNT, AccountNotFree, link_account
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


# The login account of a doctor


@pytest.fixture
def make_doctor(unique):
    def create(number=1):
        with Session(get_engine(), expire_on_commit=False) as db:
            doctor = Doctor(
                full_name=f"Ana {unique} {number}",
                specialisation="Cardiology",
                phone="+38512345678",
                email=f"{unique}-{number}@example.com",
            )
            db.add(doctor)
            db.commit()
        return doctor

    return create


def account_of(doctor):
    with Session(get_engine()) as db:
        account = db.get(Doctor, doctor.id).account
        return account.username if account else None


def test_an_administrator_gives_a_doctor_an_account_and_takes_it_away(
    client, make_user, log_in, make_doctor
):
    doctor, username = make_doctor(), make_user(Role.DOCTOR)
    log_in(make_user(Role.ADMINISTRATOR))
    path = f"/doctors/{doctor.id}/account"
    assert f'<option value="{username}"' in client.get(path).text

    linked = client.post(path, data={"username": username})
    assert linked.status_code == 303
    assert account_of(doctor) == username
    page = client.get(linked.headers["location"]).text
    assert f"{doctor.full_name} logs in as {username}." in page
    assert f'<option value="{username}" selected>' in client.get(path).text

    unlinked = client.post(path, data={"username": ""})
    assert unlinked.status_code == 303
    assert account_of(doctor) is None
    page = client.get(unlinked.headers["location"]).text
    assert f"{doctor.full_name} has no login account." in page


def test_only_a_free_active_doctor_account_can_be_chosen(client, make_user, log_in, make_doctor):
    first, second = make_doctor(1), make_doctor(2)
    used = make_user(Role.DOCTOR)
    log_in(make_user(Role.ADMINISTRATOR))
    client.post(f"/doctors/{first.id}/account", data={"username": used})
    path = f"/doctors/{second.id}/account"

    for username in (
        used,
        make_user(Role.RECEPTIONIST),
        make_user(Role.DOCTOR, is_active=False),
        "nobody",
    ):
        assert f'value="{username}"' not in client.get(path).text
        response = client.post(path, data={"username": username})
        assert response.status_code == 409
        assert UNKNOWN_ACCOUNT in response.text

    assert (account_of(first), account_of(second)) == (used, None)


def test_two_administrators_cannot_give_the_same_account_to_two_doctors(make_user, make_doctor):
    username = make_user(Role.DOCTOR)
    start = Barrier(2)

    def attempt(doctor):
        with Session(get_engine()) as db:
            found = db.get(Doctor, doctor.id)
            start.wait(timeout=10)
            try:
                link_account(db, found, username)
            except AccountNotFree:
                return "refused"
            return "linked"

    with ThreadPoolExecutor(2) as people:
        results = list(people.map(attempt, [make_doctor(1), make_doctor(2)]))

    assert sorted(results) == ["linked", "refused"]


@pytest.mark.parametrize(
    ("role", "expected"), [(Role.RECEPTIONIST, 403), (Role.DOCTOR, 403), (None, 401)]
)
def test_nobody_else_links_accounts(client, make_user, log_in, make_doctor, role, expected):
    doctor, username = make_doctor(), make_user(Role.DOCTOR)
    if role:
        log_in(make_user(role))
    path = f"/doctors/{doctor.id}/account"

    assert client.get(path).status_code == expected
    assert client.post(path, data={"username": username}).status_code == expected
    assert account_of(doctor) is None


def test_the_account_of_an_unknown_doctor_does_not_exist(client, make_user, log_in):
    log_in(make_user(Role.ADMINISTRATOR))

    for number in (2147483647, 2147483648):
        assert client.get(f"/doctors/{number}/account").status_code == 404
