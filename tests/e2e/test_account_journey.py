"""US-10 as one journey over HTTP: two new doctors, and each one sees only their own patients."""

from datetime import date, timedelta
from uuid import uuid4

from journeys import create_account, link_account, log_in, register_doctor, register_patient


def test_two_new_doctors_log_in_and_each_one_reads_only_about_their_own_patients():
    with log_in("receptionist") as receptionist:
        form = {"username": f"journey-{uuid4().hex}", "role": "administrator"}
        passwords = {"password": "correct horse battery", "repeated": "correct horse battery"}
        assert receptionist.post("/accounts", data=form | passwords).status_code == 403

    accounts, histories = [], []
    with log_in("administrator") as administrator:
        for _ in range(2):
            accounts.append(create_account(administrator, "doctor"))
            doctor_id = register_doctor(administrator)
            link_account(administrator, doctor_id, username=accounts[-1][0])

            patient_id = register_patient(administrator, f"Patient {uuid4().hex}")
            booking = {"doctor_id": doctor_id, "patient_id": patient_id, "reason": "Chest pain"}
            slot = {"day": str(date.today() + timedelta(days=7)), "time": "10:00"}
            assert administrator.post("/appointments", data=booking | slot).status_code == 303
            histories.append(f"/patients/{patient_id}/history")

    for account, own, other in zip(accounts, histories, reversed(histories), strict=True):
        with log_in(*account) as doctor:
            assert doctor.get(own).status_code == 200
            assert doctor.get(other).status_code == 404
            assert doctor.get("/accounts").status_code == 403
