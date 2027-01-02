"""US-05 to US-08 as one journey over HTTP: from the booking to the doctor's CSV file."""

import csv
from datetime import datetime
from io import StringIO
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from journeys import link_account, log_in, register_doctor, register_patient


def test_a_booked_patient_is_seen_and_only_the_doctor_reads_the_record():
    now = datetime.now(ZoneInfo("Europe/Zagreb"))
    if now.hour == 23:
        pytest.skip("The last appointment of today, at 23:00, can no longer be booked")
    today, name = str(now.date()), f"Patient {uuid4().hex}"
    record = {"visit_date": today, "diagnosis": "Angina", "notes": "Rest.\nBack in a week."}

    with log_in("administrator") as administrator:
        doctor_id = register_doctor(administrator, "08:00", "23:59")
        link_account(administrator, doctor_id)

    with log_in("receptionist") as receptionist:
        patient_id = register_patient(receptionist, name)
        booking = {"doctor_id": doctor_id, "patient_id": patient_id, "day": today, "time": "23:00"}
        booked = receptionist.post("/appointments", data=booking | {"reason": "Chest pain"})
        appointment_id = booked.headers["location"].partition("booked=")[2]
        form = f"/appointments/{appointment_id}/record"
        history = f"/patients/{patient_id}/history"

        assert receptionist.post(form, data=record).status_code == 403

        with log_in("doctor") as doctor:
            assert doctor.post(form, data=record).status_code == 303
            assert "Angina" in doctor.get(history).text
            file = doctor.get("/consultations.csv").content.decode("utf-8-sig")

        assert receptionist.get(history).status_code == 403
        assert receptionist.get("/consultations.csv").status_code == 403
        calendar = receptionist.get(booked.headers["location"]).text
        assert "Completed" in calendar
        assert "Angina" not in calendar

    header, *rows = csv.reader(StringIO(file, newline=""))
    assert header[:3] == ["Visit date", "Patient", "Date of birth"]
    assert [row[1:6] for row in rows] == [
        [name, "1990-02-28", "Chest pain", "Angina", "Rest.\nBack in a week."]
    ]
