"""US-01 through the real routes, templates, and PostgreSQL."""

from datetime import UTC, datetime

import pytest
from alembic import command
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.auth import SESSION_LIFETIME, get_now
from app.database import get_engine
from app.main import app
from app.models import Role, User
from app.seed import seed

OTHER_ROLES = [(role, page) for role in Role for page in Role if role is not page]


@pytest.mark.parametrize("role", Role)
def test_login_opens_the_dashboard_of_the_role(client, make_user, log_in, role):
    username = make_user(role)

    response = log_in(username)

    assert response.status_code == 303
    assert response.headers["location"] == f"/{role}/dashboard"
    dashboard = client.get(response.headers["location"])
    assert dashboard.status_code == 200
    assert f"Signed in as {username}" in dashboard.text


def test_the_session_cookie_is_hidden_from_scripts_and_other_sites(make_user, log_in):
    cookie = log_in(make_user()).headers["set-cookie"]

    assert "HttpOnly" in cookie
    assert "SameSite=lax" in cookie


def test_wrong_password_and_unknown_user_get_the_same_answer(make_user, log_in):
    username = make_user()

    wrong_password = log_in(username, "wrong")
    unknown_user = log_in("nobody", "wrong")

    assert wrong_password.status_code == unknown_user.status_code == 401
    assert "set-cookie" not in wrong_password.headers
    assert wrong_password.text.replace(username, "nobody") == unknown_user.text


def test_an_empty_form_is_rejected(client):
    assert client.post("/login").status_code == 401


def test_the_rejected_username_is_escaped(log_in):
    assert "<script>" not in log_in('"><script>alert(1)</script>').text


@pytest.mark.parametrize("role", Role)
def test_a_visitor_gets_401_and_is_sent_to_the_login_form(client, role):
    response = client.get(f"/{role}/dashboard")

    assert response.status_code == 401
    assert response.headers["refresh"] == "0; url=/login"


@pytest.mark.parametrize(("role", "page"), OTHER_ROLES)
def test_a_role_gets_403_on_the_dashboard_of_another(client, make_user, log_in, role, page):
    log_in(make_user(role))

    assert client.get(f"/{page}/dashboard").status_code == 403


def test_logout_revokes_the_session_even_if_the_cookie_was_copied(client, make_user, log_in):
    log_in(make_user())
    copied = client.cookies["session"]

    assert client.post("/logout").headers["location"] == "/login"

    client.cookies.set("session", copied)
    assert client.get("/doctor/dashboard").status_code == 401


def test_the_session_expires(client, make_user, log_in):
    log_in(make_user())
    app.dependency_overrides[get_now] = lambda: datetime.now(UTC) + SESSION_LIFETIME

    assert client.get("/doctor/dashboard").status_code == 401


def test_a_deactivated_account_loses_access_at_once(client, make_user, log_in):
    username = make_user()
    log_in(username)
    with Session(get_engine()) as db:
        db.execute(update(User).where(User.username == username).values(is_active=False))
        db.commit()

    assert client.get("/doctor/dashboard").status_code == 401
    assert log_in(username).status_code == 401


def test_the_start_page_depends_on_the_session(client, make_user, log_in):
    assert client.get("/").headers["location"] == "/login"

    log_in(make_user(Role.RECEPTIONIST))

    assert client.get("/").headers["location"] == "/receptionist/dashboard"


def test_the_seed_creates_each_account_once():
    with Session(get_engine()) as db:
        seed(db, "demo")
        assert seed(db, "another") == []
        roles = db.scalars(select(User.role).where(User.username.in_(list(Role)))).all()

    assert sorted(roles) == sorted(Role)


def test_the_migrations_match_the_models(alembic_config):
    command.check(alembic_config)
