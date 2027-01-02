"""US-06 to US-08 through the real routes, templates, and PostgreSQL."""

import csv
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from io import StringIO
from threading import Barrier

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.appointments import NotChangeable, cancel, version_of
from app.auth import get_now
from app.database import get_engine
from app.main import app
from app.models import (
    Appointment,
    AppointmentStatus,
    Doctor,
    MedicalRecord,
    Patient,
    Role,
    User,
)
from app.records import (
    CSV_HEADER,
    MESSAGES,
    NotRecordable,
    read_record,
    record_consultation,
)

NOW = datetime(2027, 1, 4, 8, 15, tzinfo=UTC)  # Monday, 09:15 in Zagreb
TEN_IN_ZAGREB = datetime(2027, 1, 4, 9, tzinfo=UTC)
TODAY = date(2027, 1, 4)
FORM = {"visit_date": "2027-01-04", "diagnosis": "Angina", "notes": "Rest.\r\nBack in a week."}
SCHEDULED, COMPLETED, CANCELLED = AppointmentStatus


@pytest.fixture(autouse=True)
def fixed_clock():
    app.dependency_overrides[get_now] = lambda: NOW


def save(record):
    with Session(get_engine(), expire_on_commit=False) as db:
        db.add(record)
        db.commit()
    return record


@pytest.fixture
def make_doctor(make_user):
    """A doctor with a login account. `username` is the name of the account."""

    def create(name="Ana Horvat"):
        username = make_user(Role.DOCTOR)
        with Session(get_engine()) as db:
            user_id = db.scalar(select(User.id).where(User.username == username))
        doctor = save(
            Doctor(
                full_name=name,
                specialisation="Cardiology",
                phone="+38512345678",
                email=f"{username}@example.com",
                user_id=user_id,
            )
        )
        doctor.username = username
        return doctor

    return create


@pytest.fixture
def make_patient(unique):
    def create(name="Ivan"):
        return save(
            Patient(
                full_name=f"{name} {unique}",
                date_of_birth=date(1990, 2, 28),
                phone="+385912345678",
                address="Ilica 1, 10000 Zagreb",
            )
        )

    return create


def make_appointment(doctor, patient, starts_at=TEN_IN_ZAGREB, status=SCHEDULED):
    return save(
        Appointment(
            doctor_id=doctor.id,
            patient_id=patient.id,
            starts_at=starts_at,
            reason="Chest pain",
            status=status,
        )
    )


def make_record(doctor, patient, diagnosis, days_ago=30):
    starts_at = TEN_IN_ZAGREB - timedelta(days=days_ago)
    return save(
        MedicalRecord(
            appointment_id=make_appointment(doctor, patient, starts_at, COMPLETED).id,
            author_id=doctor.user_id,
            visit_date=starts_at.date(),
            diagnosis=diagnosis,
            notes=f"Notes about {diagnosis}",
            recorded_at=starts_at,
        )
    )


@pytest.fixture
def doctor(make_doctor):
    return make_doctor()


@pytest.fixture
def patient(make_patient):
    return make_patient()


@pytest.fixture
def appointment(doctor, patient):
    """Today at 10:00, in three quarters of an hour."""
    return make_appointment(doctor, patient)


def record_page(appointment):
    return f"/appointments/{appointment.id}/record"


def saved(appointment):
    """The status of the appointment and its records."""
    with Session(get_engine(), expire_on_commit=False) as db:
        records = db.scalars(
            select(MedicalRecord).where(MedicalRecord.appointment_id == appointment.id)
        ).all()
        return db.get(Appointment, appointment.id).status, records


# US-06: recording


def test_a_record_is_saved_with_its_author_and_completes_the_appointment(
    client, log_in, doctor, patient, appointment
):
    log_in(doctor.username)
    assert record_page(appointment) in client.get("/consultations").text
    assert 'value="2027-01-04"' in client.get(record_page(appointment)).text

    response = client.post(record_page(appointment), data=FORM)

    assert response.status_code == 303
    status, [record] = saved(appointment)
    assert status == COMPLETED
    assert (record.author_id, record.recorded_at) == (doctor.user_id, NOW)
    assert (record.visit_date, record.diagnosis) == (TODAY, "Angina")
    assert record.notes == "Rest.\nBack in a week."
    page = client.get(response.headers["location"]).text
    assert f"The consultation of {patient.full_name} is recorded." in page
    assert record_page(appointment) not in page


def test_the_same_form_sent_twice_saves_one_record(client, log_in, doctor, appointment):
    log_in(doctor.username)

    answers = [client.post(record_page(appointment), data=FORM) for _ in range(2)]

    assert [answer.status_code for answer in answers] == [303, 303]
    assert len(saved(appointment)[1]) == 1


def test_a_record_is_never_replaced(client, log_in, doctor, appointment):
    log_in(doctor.username)
    client.post(record_page(appointment), data=FORM)

    response = client.post(record_page(appointment), data=FORM | {"diagnosis": "Other"})

    assert response.status_code == 409
    assert "It is already recorded." in response.text
    assert [record.diagnosis for record in saved(appointment)[1]] == ["Angina"]


@pytest.mark.parametrize(
    ("starts_at", "status", "reason"),
    [
        (TEN_IN_ZAGREB, CANCELLED, "The appointment is cancelled."),
        (TEN_IN_ZAGREB + timedelta(days=1), SCHEDULED, "from the day of the appointment on"),
    ],
)
def test_a_consultation_that_did_not_happen_is_not_recorded(
    client, log_in, doctor, patient, starts_at, status, reason
):
    appointment = make_appointment(doctor, patient, starts_at, status)
    log_in(doctor.username)

    assert record_page(appointment) not in client.get("/consultations").text
    form, sent = (
        client.get(record_page(appointment)),
        client.post(record_page(appointment), data=FORM | {"visit_date": "2027-01-04"}),
    )

    assert form.status_code == 409
    assert reason in form.text
    assert sent.status_code in (409, 422)
    assert saved(appointment) == (status, [])


def test_an_invalid_record_explains_itself_and_keeps_the_text(client, log_in, doctor, appointment):
    log_in(doctor.username)

    response = client.post(
        record_page(appointment), data={"visit_date": "2027-01-05", "notes": "A <b>long</b> text"}
    )

    assert response.status_code == 422
    assert MESSAGES["visit_date"] in response.text
    assert MESSAGES["diagnosis"] in response.text
    assert "\nA &lt;b&gt;long&lt;/b&gt; text</textarea>" in response.text
    assert saved(appointment) == (SCHEDULED, [])


def test_another_doctor_cannot_record_it_or_learn_that_it_exists(
    client, log_in, make_doctor, appointment
):
    log_in(make_doctor("Marko Babić").username)

    assert client.get(record_page(appointment)).status_code == 404
    assert client.post(record_page(appointment), data=FORM).status_code == 404
    assert client.get("/appointments/2147483648/record").status_code == 404
    assert record_page(appointment) not in client.get("/consultations").text
    assert saved(appointment) == (SCHEDULED, [])


def test_an_appointment_moved_to_another_doctor_meanwhile_is_not_recorded(
    doctor, make_doctor, appointment
):
    with Session(get_engine()) as db, Session(get_engine()) as front_desk:
        opened = db.get(Appointment, appointment.id)
        front_desk.get(Appointment, appointment.id).doctor_id = make_doctor("Marko Babić").id
        front_desk.commit()

        with pytest.raises(NotRecordable):
            record_consultation(db, opened, doctor, db.get(User, doctor.user_id), details(), NOW)

    assert saved(appointment) == (SCHEDULED, [])


def details():
    return read_record(FORM, TODAY, TODAY)


def test_recording_and_cancelling_at_the_same_moment_leave_one_result(doctor, appointment):
    start = Barrier(2)

    def attempt(action):
        with Session(get_engine()) as db:
            found = db.get(Appointment, appointment.id)
            author = db.get(User, doctor.user_id)
            start.wait(timeout=10)
            try:
                action(db, found, author)
            except (NotRecordable, NotChangeable):
                return "refused"
            return "done"

    version = version_of(appointment)
    actions = [
        lambda db, found, author: record_consultation(db, found, doctor, author, details(), NOW),
        lambda db, found, author: cancel(db, found, version, NOW),
    ]
    with ThreadPoolExecutor(2) as people:
        results = list(people.map(attempt, actions))

    assert sorted(results) == ["done", "refused"]
    status, records = saved(appointment)
    assert (status, len(records)) in [(COMPLETED, 1), (CANCELLED, 0)]


# US-07: the history


def test_the_history_has_the_records_of_every_doctor_newest_first(
    client, log_in, doctor, make_doctor, make_patient, patient, appointment
):
    make_record(make_doctor("Marko Babić"), patient, "Asthma", days_ago=60)
    make_record(doctor, patient, "Migraine", days_ago=30)
    make_record(doctor, make_patient("Maja"), "Eczema", days_ago=10)
    log_in(doctor.username)

    response = client.get(f"/patients/{patient.id}/history")

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    page = response.text
    assert patient.full_name in page
    assert "Marko Babić" in page
    assert page.index("Migraine") < page.index("Asthma")
    assert "Eczema" not in page


@pytest.mark.parametrize("status", [None, CANCELLED])
def test_the_history_of_somebody_elses_patient_does_not_exist(
    client, log_in, doctor, make_doctor, patient, status
):
    make_record(make_doctor("Marko Babić"), patient, "Asthma")
    if status:
        make_appointment(doctor, patient, status=status)
    log_in(doctor.username)

    response = client.get(f"/patients/{patient.id}/history")

    assert response.status_code == 404
    assert patient.full_name not in response.text
    assert client.get("/patients/2147483648/history").status_code == 404


# US-08: the CSV file


def test_the_file_has_every_own_record_and_no_other(client, log_in, doctor, make_doctor, patient):
    make_record(make_doctor("Marko Babić"), patient, "Asthma")
    for number in range(51):  # more than the page shows
        make_record(doctor, patient, f"Migraine {number}", days_ago=number + 1)
    log_in(doctor.username)

    response = client.get("/consultations.csv")

    assert response.status_code == 200
    assert response.headers["content-type"] == "text/csv; charset=utf-8"
    assert response.headers["cache-control"] == "no-store"
    assert (
        response.headers["content-disposition"]
        == 'attachment; filename="consultations-2027-01-04.csv"'
    )
    header, *rows = csv.reader(StringIO(response.content.decode("utf-8-sig"), newline=""))
    assert header == list(CSV_HEADER)
    assert [row[4] for row in rows] == [f"Migraine {number}" for number in range(51)]
    assert "Migraine 49" in client.get("/consultations").text
    assert "Migraine 50" not in client.get("/consultations").text


# Who may do any of this


@pytest.mark.parametrize(
    ("role", "expected"), [(Role.RECEPTIONIST, 403), (Role.ADMINISTRATOR, 403), (None, 401)]
)
def test_nobody_else_reaches_clinical_data(
    client, make_user, log_in, doctor, patient, appointment, role, expected
):
    make_record(doctor, patient, "Migraine")
    if role:
        log_in(make_user(role))

    answers = [
        client.get("/consultations"),
        client.get("/consultations.csv"),
        client.get(f"/patients/{patient.id}/history"),
        client.get(record_page(appointment)),
        client.post(record_page(appointment), data=FORM),
    ]

    assert [answer.status_code for answer in answers] == [expected] * 5
    assert all("Migraine" not in answer.text for answer in answers)
    assert saved(appointment) == (SCHEDULED, [])


def test_an_account_without_a_doctor_sees_why_it_is_empty(client, make_user, log_in, appointment):
    log_in(make_user(Role.DOCTOR))

    response = client.get("/consultations")

    assert response.status_code == 200
    assert "Your account is not linked to a doctor yet." in response.text
    assert client.get("/consultations.csv").status_code == 404
    assert client.get(record_page(appointment)).status_code == 404


def test_losing_the_account_ends_the_access_at_once(client, log_in, doctor, patient, appointment):
    log_in(doctor.username)
    assert client.get(f"/patients/{patient.id}/history").status_code == 200

    with Session(get_engine()) as db:
        db.get(Doctor, doctor.id).user_id = None
        db.commit()

    assert client.get(f"/patients/{patient.id}/history").status_code == 404
