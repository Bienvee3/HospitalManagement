import re
from datetime import date, datetime, timedelta
from typing import NamedTuple
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from playwright.sync_api import APIRequestContext, APIResponse

LAST_SLOT = "23:00"


class Record(NamedTuple):
    id: str
    name: str


def new_id(response: APIResponse) -> str:
    """The page that opens after a registration has ?registered=<id> in its address."""
    return response.url.partition("registered=")[2]


class Records:
    """Prepares data over HTTP, as an administrator at another computer.

    Every name is new, because the database keeps the records of earlier runs.
    """

    def __init__(self, http: APIRequestContext):
        self.http = http

    def doctor(self, ends_at: str = "14:00") -> Record:
        """A doctor who works every day, so any date can be booked."""
        name = f"Doctor {uuid4().hex}"
        form = {
            "full_name": name,
            "specialisation": "Cardiology",
            "phone": "+38512345678",
            "email": f"{uuid4().hex}@example.com",
        }
        for weekday in range(7):
            form |= {f"starts_at_{weekday}": "08:00", f"ends_at_{weekday}": ends_at}
        return Record(new_id(self.http.post("/doctors", form=form)), name)

    def account(self, role: str) -> str:
        username, password = f"ui-{uuid4().hex}", uuid4().hex
        form = {"username": username, "role": role, "password": password, "repeated": password}
        self.http.post("/accounts", form=form)
        return username

    def free_account(self, username: str = "doctor") -> None:
        """Earlier tests gave the demonstration account to another doctor."""
        page = self.http.get("/doctors").text()
        if holder := re.search(rf'<td>{username}<p [^>]*><a href="(/doctors/\d+/account)"', page):
            self.http.post(holder[1], form={"username": ""})

    def link_account(self, doctor: Record, username: str = "doctor") -> None:
        self.free_account(username)
        self.http.post(f"/doctors/{doctor.id}/account", form={"username": username})

    def patient(self, name: str = "Patient") -> Record:
        name += uuid4().hex
        form = {
            "full_name": name,
            "date_of_birth": "1990-02-28",
            "phone": "+385912345678",
            "address": "Ilica 1, 10000 Zagreb",
        }
        return Record(new_id(self.http.post("/patients", form=form)), name)

    def book(self, doctor: Record, patient: Record, day: str, time: str) -> None:
        form = {"doctor_id": doctor.id, "patient_id": patient.id, "day": day, "time": time}
        self.http.post("/appointments", form=form | {"reason": "First come, first served"})


def next_week(days_later: int = 0) -> str:
    return str(date.today() + timedelta(days=7 + days_later))


def today_if_bookable() -> str:
    """A consultation is recorded on its day, so its appointment has to be later today."""
    now = datetime.now(ZoneInfo("Europe/Zagreb"))
    if now.hour == 23:
        pytest.skip(f"The last appointment of today, at {LAST_SLOT}, can no longer be booked")
    return str(now.date())
