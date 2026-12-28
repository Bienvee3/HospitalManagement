from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app import auth
from app.models import Role, User, UserSession
from app.passwords import hash_password

LOGIN = datetime(2027, 1, 11, 8, 0, tzinfo=UTC)
SECOND = timedelta(seconds=1)
PASSWORD_HASH = hash_password("secret")


def make_user(**changes):
    values = {"id": 1, "username": "ana", "role": Role.DOCTOR, "is_active": True}
    return User(**values | {"password_hash": PASSWORD_HASH} | changes)


def database_returning(user):
    """A stub: it answers the user lookup without a database."""
    db = Mock(spec=Session)
    db.scalar.return_value = user
    return db


def test_valid_credentials_return_the_user():
    user = make_user()

    assert auth.authenticate(database_returning(user), "ana", "secret") is user


def test_a_wrong_password_is_rejected():
    assert auth.authenticate(database_returning(make_user()), "ana", "wrong") is None


def test_an_inactive_account_is_rejected_with_the_right_password():
    db = database_returning(make_user(is_active=False))

    assert auth.authenticate(db, "ana", "secret") is None


def test_an_unknown_username_still_costs_one_password_check(monkeypatch):
    verify = Mock(return_value=False)
    monkeypatch.setattr(auth, "verify_password", verify)

    assert auth.authenticate(database_returning(None), "nobody", "secret") is None
    verify.assert_called_once()


@pytest.mark.parametrize(
    ("elapsed", "usable"),
    [
        (timedelta(0), True),
        (auth.SESSION_LIFETIME - SECOND, True),  # last valid second
        (auth.SESSION_LIFETIME, False),  # exact limit
        (auth.SESSION_LIFETIME + SECOND, False),
    ],
)
def test_a_session_ends_after_its_lifetime(elapsed, usable):
    session = UserSession(user=make_user(), expires_at=LOGIN + auth.SESSION_LIFETIME)

    assert auth.is_usable(session, LOGIN + elapsed) is usable


def test_deactivating_the_account_ends_its_open_session():
    session = UserSession(user=make_user(is_active=False), expires_at=LOGIN + SECOND)

    assert not auth.is_usable(session, LOGIN)


def test_only_the_hash_of_a_new_session_token_is_stored():
    db = Mock(spec=Session)

    token = auth.start_session(db, make_user(), LOGIN)

    stored = db.add.call_args.args[0]
    assert token not in stored.token_hash
    assert stored.expires_at == LOGIN + timedelta(hours=8)
    db.commit.assert_called_once()


@pytest.mark.parametrize("role", Role)
def test_require_role_admits_only_the_listed_role(role):
    check = auth.require_role(Role.DOCTOR)
    user = make_user(role=role)

    if role is Role.DOCTOR:
        assert check(user) is user
    else:
        with pytest.raises(HTTPException) as error:
            check(user)
        assert error.value.status_code == 403
