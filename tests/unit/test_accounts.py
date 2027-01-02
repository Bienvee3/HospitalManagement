from unittest.mock import Mock

import pytest
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.accounts import (
    MESSAGES,
    OWN_ROLE,
    AccountDetails,
    NotAdministrator,
    RoleNotChangeable,
    change_role,
    create_account,
    why_role_is_fixed,
)
from app.forms import AlreadyRegistered, field_errors
from app.models import Doctor, Role, User
from app.passwords import verify_password

PASSWORD = "correct horse battery"
FORM = {
    "form_id": "a1",
    "username": "ana.horvat",
    "role": "doctor",
    "password": PASSWORD,
    "repeated": PASSWORD,
}


def errors_of(**changes):
    with pytest.raises(ValidationError) as error:
        AccountDetails.model_validate(FORM | changes)
    return field_errors(error.value, MESSAGES)


def passwords(value):
    return {"password": value, "repeated": value}


# The form


@pytest.mark.parametrize("role", Role)
def test_each_of_the_three_roles_is_accepted(role):
    assert AccountDetails.model_validate(FORM | {"role": role.value}).role is role


def test_an_empty_request_reports_every_field():
    with pytest.raises(ValidationError) as error:
        AccountDetails.model_validate({})

    assert field_errors(error.value, MESSAGES) == MESSAGES


@pytest.mark.parametrize("role", ["", "Doctor", "nurse"])
def test_another_role_is_rejected(role):
    assert errors_of(role=role) == {"role": MESSAGES["role"]}


def test_the_username_is_saved_without_capitals_or_spaces_around_it():
    details = AccountDetails.model_validate(FORM | {"username": " Ana.Horvat "})

    assert details.username == "ana.horvat"


@pytest.mark.parametrize("username", ["ana", "a" * 50, "ana-2_b.c"])
def test_a_username_of_3_to_50_characters_is_accepted(username):
    assert AccountDetails.model_validate(FORM | {"username": username}).username == username


@pytest.mark.parametrize(
    "username", ["", "an", "a" * 51, "ana horvat", "marić", "2ana", ".ana", "ana\x00", "<b>ana"]
)
def test_any_other_username_is_rejected(username):
    assert errors_of(username=username) == {"username": MESSAGES["username"]}


@pytest.mark.parametrize("password", ["a" * 12, "a" * 72, "ñ" * 36, " spaces count "])
def test_a_password_of_12_to_72_bytes_is_accepted_as_it_is(password):
    details = AccountDetails.model_validate(FORM | passwords(password))

    assert details.password == password


@pytest.mark.parametrize("password", ["", "a" * 11, "a" * 73, "ñ" * 37, "a" * 12 + "\x00"])
def test_any_other_password_is_rejected_with_one_message(password):
    assert errors_of(**passwords(password)) == {"password": MESSAGES["password"]}


@pytest.mark.parametrize("repeated", ["", PASSWORD + " ", PASSWORD.upper()])
def test_the_password_is_typed_twice(repeated):
    assert errors_of(repeated=repeated) == {"repeated": MESSAGES["repeated"]}


# Saving the account


def test_the_account_is_saved_with_a_hash_and_a_key_without_the_password():
    db = Mock(spec=Session)

    account = create_account(db, FORM)

    assert (account.username, account.role) == ("ana.horvat", Role.DOCTOR)
    assert verify_password(PASSWORD, account.password_hash)
    db.add.assert_called_once_with(account)
    other = create_account(db, FORM | passwords("another password"))
    assert account.submission == other.submission


def test_a_form_sent_again_returns_its_account_only_with_the_same_password():
    db = Mock(spec=Session)
    saved = create_account(db, FORM)
    db.commit.side_effect = IntegrityError("", {}, Exception())
    db.scalar.return_value = saved

    assert create_account(db, FORM) is saved
    with pytest.raises(AlreadyRegistered):
        create_account(db, FORM | passwords("another password"))


# Changing the role


def make_user(number, role=Role.ADMINISTRATOR):
    return User(id=number, username=f"user-{number}", role=role)


def database_with(doctor=None):
    """A stub: it answers which doctor uses the account."""
    db = Mock(spec=Session)
    db.scalar.return_value = doctor
    return db


def test_an_administrator_changes_the_role_of_somebody_else():
    db, account = database_with(), make_user(2, Role.RECEPTIONIST)

    change_role(db, make_user(1), account, Role.DOCTOR)

    assert account.role is Role.DOCTOR
    db.commit.assert_called_once()


def test_nobody_changes_their_own_role():
    db, administrator = database_with(), make_user(1)

    assert why_role_is_fixed(db, administrator, administrator) == OWN_ROLE
    with pytest.raises(RoleNotChangeable):
        change_role(db, administrator, administrator, Role.DOCTOR)
    assert administrator.role is Role.ADMINISTRATOR
    db.commit.assert_not_called()


def test_the_account_of_a_doctor_keeps_its_role():
    db, account = database_with(Doctor(full_name="Ana Horvat")), make_user(2, Role.DOCTOR)

    assert "Ana Horvat" in why_role_is_fixed(db, make_user(1), account)
    with pytest.raises(RoleNotChangeable):
        change_role(db, make_user(1), account, Role.RECEPTIONIST)
    assert account.role is Role.DOCTOR
    db.commit.assert_not_called()


def test_somebody_who_is_no_longer_an_administrator_changes_nothing():
    db, account = database_with(), make_user(2)

    with pytest.raises(NotAdministrator):
        change_role(db, make_user(1, Role.RECEPTIONIST), account, Role.DOCTOR)
    db.commit.assert_not_called()
