"""US-10 through the real routes, templates, and PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from time import sleep

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.accounts import (
    DUPLICATE_USERNAME,
    MESSAGES,
    OWN_ROLE,
    NotAdministrator,
    RoleNotChangeable,
    change_role,
)
from app.database import get_engine
from app.doctors import AccountNotFree, link_account
from app.main import app
from app.models import Doctor, Role, User

PASSWORD = "correct horse battery"


@pytest.fixture
def form(unique):
    """A valid form. Every test gets another username."""
    return {
        "username": unique,
        "role": "receptionist",
        "password": PASSWORD,
        "repeated": PASSWORD,
    }


@pytest.fixture
def administrator(make_user, log_in):
    username = make_user(Role.ADMINISTRATOR)
    log_in(username)
    return username


@pytest.fixture
def other_computer():
    """A second person, with their own cookies."""
    with TestClient(app, follow_redirects=False) as client:
        yield client


@pytest.fixture
def make_doctor(unique):
    def create(username=None):
        with Session(get_engine(), expire_on_commit=False) as db:
            doctor = Doctor(
                full_name=f"Ana {unique}",
                specialisation="Cardiology",
                phone="+38512345678",
                email=f"{unique}@example.com",
                user_id=find(username).id if username else None,
            )
            db.add(doctor)
            db.commit()
        return doctor

    return create


def find(username):
    with Session(get_engine()) as db:
        return db.scalar(select(User).where(User.username == username))


def count_accounts():
    with Session(get_engine()) as db:
        return db.scalar(select(func.count()).select_from(User))


def role_path(username):
    return f"/accounts/{find(username).id}/role"


# Creating an account


@pytest.mark.parametrize("role", Role)
def test_the_new_account_logs_in_with_the_chosen_role(
    client, administrator, other_computer, form, role
):
    response = client.post("/accounts", data=form | {"role": role.value})

    assert response.status_code == 303
    page = client.get(response.headers["location"]).text
    assert f"{form['username']} can log in as {role.value}." in page
    account = find(form["username"])
    assert (account.role, account.is_active) == (role, True)
    assert PASSWORD not in account.password_hash

    login = other_computer.post("/login", data={"username": form["username"], "password": PASSWORD})
    assert login.headers["location"] == f"/{role}/dashboard"
    assert other_computer.get(f"/{role}/dashboard").status_code == 200


def test_capitals_in_the_username_do_not_matter(client, administrator, log_in, form):
    client.post("/accounts", data=form | {"username": form["username"].upper()})

    assert log_in(f" {form['username'].capitalize()} ", PASSWORD).status_code == 303
    assert log_in(form["username"], PASSWORD.upper()).status_code == 401


def test_an_invalid_form_explains_itself_and_never_returns_the_password(
    client, administrator, form
):
    before = count_accounts()

    response = client.post(
        "/accounts", data=form | {"role": "nurse", "repeated": "correct horse buttery"}
    )

    assert response.status_code == 422
    assert MESSAGES["role"] in response.text
    assert MESSAGES["repeated"] in response.text
    assert f'value="{form["username"]}"' in response.text
    assert "correct horse" not in response.text
    assert count_accounts() == before


def test_a_username_belongs_to_one_account(client, administrator, log_in, form):
    client.post("/accounts", data=form)
    before = count_accounts()

    response = client.post(
        "/accounts",
        data=form
        | {"username": form["username"].upper(), "role": "administrator"}
        | {"password": "another password", "repeated": "another password"},
    )

    assert response.status_code == 409
    assert DUPLICATE_USERNAME in response.text
    assert count_accounts() == before
    assert log_in(form["username"], PASSWORD).headers["location"] == "/receptionist/dashboard"


def test_the_same_form_with_another_password_does_not_pretend_to_save_it(
    client, administrator, log_in, form
):
    form |= {"form_id": form["username"]}
    client.post("/accounts", data=form)

    response = client.post(
        "/accounts", data=form | {"password": "another password", "repeated": "another password"}
    )

    assert response.status_code == 409
    assert DUPLICATE_USERNAME in response.text
    assert log_in(form["username"], PASSWORD).status_code == 303


# Changing the role


def test_the_new_role_counts_at_once_for_somebody_who_is_logged_in(
    client, administrator, other_computer, form
):
    client.post("/accounts", data=form)
    username = form["username"]
    other_computer.post("/login", data={"username": username, "password": PASSWORD})
    assert other_computer.get("/patients").status_code == 200
    assert '<option value="receptionist" selected>' in client.get(role_path(username)).text

    response = client.post(role_path(username), data={"role": "doctor"})

    assert response.status_code == 303
    page = client.get(response.headers["location"]).text
    assert f"{username} now works as doctor." in page
    assert other_computer.get("/patients").status_code == 403
    assert other_computer.get("/doctor/dashboard").status_code == 200


@pytest.mark.parametrize("role", ["", "nurse"])
def test_an_unknown_role_changes_nothing(client, administrator, make_user, role):
    username = make_user(Role.RECEPTIONIST)

    response = client.post(role_path(username), data={"role": role})

    assert response.status_code == 422
    assert MESSAGES["role"] in response.text
    assert find(username).role == Role.RECEPTIONIST


def test_an_administrator_cannot_change_their_own_role(client, administrator):
    path = role_path(administrator)
    assert f'href="{path}"' not in client.get("/accounts").text

    for response in (client.get(path), client.post(path, data={"role": "doctor"})):
        assert response.status_code == 409
        assert OWN_ROLE in response.text
    assert find(administrator).role == Role.ADMINISTRATOR


def test_the_account_of_a_doctor_keeps_its_role(client, administrator, make_user, make_doctor):
    username = make_user(Role.DOCTOR)
    doctor = make_doctor(username)
    path = role_path(username)
    assert doctor.full_name in client.get("/accounts").text

    for response in (client.get(path), client.post(path, data={"role": "receptionist"})):
        assert response.status_code == 409
        assert f"{doctor.full_name} logs in with it" in response.text
    assert find(username).role == Role.DOCTOR

    client.post(f"/doctors/{doctor.id}/account", data={"username": ""})
    assert client.post(path, data={"role": "receptionist"}).status_code == 303


def test_two_administrators_cannot_take_the_role_from_each_other(make_user):
    names = [make_user(Role.ADMINISTRATOR), make_user(Role.ADMINISTRATOR)]
    start = Barrier(2)

    def demote(names):
        with Session(get_engine()) as db:
            actor, account = [
                db.scalar(select(User).where(User.username == name)) for name in names
            ]
            start.wait(timeout=10)
            try:
                change_role(db, actor, account, Role.DOCTOR)
            except NotAdministrator:
                return "refused"
            return "done"

    with ThreadPoolExecutor(2) as people:
        results = sorted(people.map(demote, [names, names[::-1]]))

    assert results == ["done", "refused"]
    assert sorted(find(name).role for name in names) == [Role.ADMINISTRATOR, Role.DOCTOR]


def commit_while(db, act):
    """Save what `db` holds once the action of somebody else waits for it, or is over."""
    waiting = text("SELECT count(*) FROM pg_stat_activity WHERE wait_event_type = 'Lock'")
    with ThreadPoolExecutor(1) as person, get_engine().connect() as observer:
        result = person.submit(act)
        while not result.done() and not observer.scalar(waiting):
            observer.rollback()  # the next look has to be a new one
            sleep(0.02)
        db.commit()
        return result.result(timeout=10)


def test_an_account_that_is_losing_its_role_is_not_given_to_a_doctor(make_user, make_doctor):
    username, doctor = make_user(Role.DOCTOR), make_doctor()

    def link():
        with Session(get_engine()) as db:
            link_account(db, db.get(Doctor, doctor.id), username)

    with Session(get_engine()) as db:
        account = db.scalar(select(User).where(User.username == username).with_for_update())
        account.role = Role.RECEPTIONIST
        db.flush()
        with pytest.raises(AccountNotFree):
            commit_while(db, link)

    with Session(get_engine()) as db:
        assert db.get(Doctor, doctor.id).account is None


def test_an_account_that_a_doctor_is_receiving_keeps_its_role(make_user, make_doctor):
    administrator, username = make_user(Role.ADMINISTRATOR), make_user(Role.DOCTOR)
    doctor = make_doctor()

    def demote():
        with Session(get_engine()) as db:
            actor, account = [
                db.scalar(select(User).where(User.username == name))
                for name in (administrator, username)
            ]
            change_role(db, actor, account, Role.RECEPTIONIST)

    with Session(get_engine()) as db:
        db.get(Doctor, doctor.id).user_id = find(username).id
        db.flush()
        with pytest.raises(RoleNotChangeable):
            commit_while(db, demote)

    assert find(username).role == Role.DOCTOR


# Who manages accounts


@pytest.mark.parametrize(
    ("role", "expected"), [(Role.RECEPTIONIST, 403), (Role.DOCTOR, 403), (None, 401)]
)
def test_nobody_else_manages_accounts(client, make_user, log_in, form, role, expected):
    own = make_user(role or Role.DOCTOR)
    if role:
        log_in(own)
    before = count_accounts()

    for path in ("/accounts", "/accounts/new", role_path(own)):
        assert client.get(path).status_code == expected
    assert client.post("/accounts", data=form).status_code == expected
    assert client.post(role_path(own), data={"role": "administrator"}).status_code == expected
    assert count_accounts() == before
    assert find(own).role == (role or Role.DOCTOR)


def test_only_the_administrator_sees_the_link(client, administrator, make_user, log_in):
    assert 'href="/accounts"' in client.get("/administrator/dashboard").text

    log_in(make_user(Role.RECEPTIONIST))
    assert 'href="/accounts"' not in client.get("/receptionist/dashboard").text


def test_an_unknown_account_does_not_exist(client, administrator):
    for number in (2147483647, 2147483648):
        assert client.get(f"/accounts/{number}/role").status_code == 404
