"""US-05 as one journey over HTTP, against the running container.

It leaves a doctor, two patients, and an appointment behind: never run it against production.
"""

import os
from contextlib import contextmanager
from datetime import date, timedelta
from uuid import uuid4

import httpx2

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8000")


@contextmanager
def log_in(username):
    credentials = {"username": username, "password": os.environ["SEED_PASSWORD"]}
    with httpx2.Client(base_url=BASE_URL, timeout=10) as client:
        client.post("/login", data=credentials)
        yield client


def new_id(response):
    """The list opens with ?registered=<id> after a registration."""
    assert response.status_code == 303
    return response.headers["location"].partition("registered=")[2]


def test_a_receptionist_books_and_a_clashing_booking_is_refused():
    with log_in("administrator") as administrator:
        doctor = {
            "full_name": "Doctor Journey",
            "specialisation": "Cardiology",
            "phone": "+38512345678",
            "email": f"{uuid4().hex}@example.com",
        }
        for weekday in range(7):
            doctor |= {f"starts_at_{weekday}": "08:00", f"ends_at_{weekday}": "14:00"}
        doctor_id = new_id(administrator.post("/doctors", data=doctor))

    with log_in("receptionist") as receptionist:
        names = [f"Patient {uuid4().hex}" for _ in range(2)]
        first, second = (
            new_id(
                receptionist.post(
                    "/patients",
                    data={
                        "full_name": name,
                        "date_of_birth": "1990-02-28",
                        "phone": "+385912345678",
                        "address": "Ilica 1, 10000 Zagreb",
                    },
                )
            )
            for name in names
        )
        booking = {
            "doctor_id": doctor_id,
            "day": str(date.today() + timedelta(days=7)),
            "time": "10:00",
            "patient_id": first,
            "reason": "Chest pain",
        }

        accepted = receptionist.post("/appointments", data=booking)
        assert accepted.status_code == 303
        refused = receptionist.post("/appointments", data=booking | {"patient_id": second})
        assert refused.status_code == 409

        calendar = receptionist.get(accepted.headers["location"]).text
        assert names[0] in calendar
        assert names[1] not in calendar
