from datetime import date, timedelta
from typing import NamedTuple
from uuid import uuid4

from playwright.sync_api import APIRequestContext, APIResponse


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

    def doctor(self) -> Record:
        """A doctor who works every day, so any date can be booked."""
        name = f"Doctor {uuid4().hex}"
        form = {
            "full_name": name,
            "specialisation": "Cardiology",
            "phone": "+38512345678",
            "email": f"{uuid4().hex}@example.com",
        }
        for weekday in range(7):
            form |= {f"starts_at_{weekday}": "08:00", f"ends_at_{weekday}": "14:00"}
        return Record(new_id(self.http.post("/doctors", form=form)), name)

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
