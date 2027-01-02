"""What the journeys share: logging in and preparing records over HTTP.

They leave their records behind: never run them against production.
"""

import os
import re
from contextlib import contextmanager
from uuid import uuid4

import httpx2

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8000")


@contextmanager
def log_in(username, password=None):
    """Without a password, it is a demonstration account."""
    credentials = {"username": username, "password": password or os.environ["SEED_PASSWORD"]}
    with httpx2.Client(base_url=BASE_URL, timeout=10) as client:
        client.post("/login", data=credentials)
        yield client


def new_id(response):
    """The list opens with ?registered=<id> after a registration."""
    assert response.status_code == 303
    return response.headers["location"].partition("registered=")[2]


def register_doctor(administrator, start="08:00", end="14:00"):
    """A doctor who works every day."""
    form = {
        "full_name": "Doctor Journey",
        "specialisation": "Cardiology",
        "phone": "+38512345678",
        "email": f"{uuid4().hex}@example.com",
    }
    for weekday in range(7):
        form |= {f"starts_at_{weekday}": start, f"ends_at_{weekday}": end}
    return new_id(administrator.post("/doctors", data=form))


def create_account(administrator, role):
    username, password = f"journey-{uuid4().hex}", uuid4().hex
    form = {"username": username, "role": role, "password": password, "repeated": password}
    assert administrator.post("/accounts", data=form).status_code == 303
    return username, password


def link_account(administrator, doctor_id, username="doctor"):
    """Move the demonstration account to this doctor. Earlier tests gave it to another one."""
    page = administrator.get("/doctors").text
    if holder := re.search(rf'<td>{username}<p [^>]*><a href="(/doctors/\d+/account)"', page):
        administrator.post(holder[1], data={"username": ""})
    linked = administrator.post(f"/doctors/{doctor_id}/account", data={"username": username})
    assert linked.status_code == 303


def register_patient(receptionist, name):
    form = {
        "full_name": name,
        "date_of_birth": "1990-02-28",
        "phone": "+385912345678",
        "address": "Ilica 1, 10000 Zagreb",
    }
    return new_id(receptionist.post("/patients", data=form))
