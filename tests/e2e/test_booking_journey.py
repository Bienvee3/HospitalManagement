"""US-05 as one journey over HTTP, against the running container."""

from datetime import date, timedelta
from uuid import uuid4

from journeys import log_in, register_doctor, register_patient


def test_a_receptionist_books_and_a_clashing_booking_is_refused():
    with log_in("administrator") as administrator:
        doctor_id = register_doctor(administrator)

    with log_in("receptionist") as receptionist:
        names = [f"Patient {uuid4().hex}" for _ in range(2)]
        first, second = (register_patient(receptionist, name) for name in names)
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
