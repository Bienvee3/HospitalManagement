"""US-05 through the real routes, templates, and PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, time
from threading import Barrier

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.appointments import MESSAGES, SLOT_TAKEN, SlotTaken, book, read_booking
from app.auth import get_now
from app.database import get_engine
from app.main import app
from app.models import (
    Appointment,
    AppointmentStatus,
    AvailabilityWindow,
    Doctor,
    Patient,
    Role,
)

NOW = datetime(2027, 1, 4, 8, 15, tzinfo=UTC)  # Monday, 09:15 in Zagreb
TEN_IN_ZAGREB = datetime(2027, 1, 4, 9, tzinfo=UTC)


@pytest.fixture(autouse=True)
def fixed_clock():
    app.dependency_overrides[get_now] = lambda: NOW


def save(record):
    with Session(get_engine(), expire_on_commit=False) as db:
        db.add(record)
        db.commit()
    return record


@pytest.fixture
def make_patient():
    def create(name="Ivan Marić"):
        return save(
            Patient(
                full_name=name,
                date_of_birth=date(1990, 2, 28),
                phone="+385912345678",
                address="Ilica 1, 10000 Zagreb",
            )
        ).id

    return create


@pytest.fixture
def doctor_id(unique):
    """A new doctor with an empty calendar, who works on Mondays from 09:00 to 12:00."""
    return save(
        Doctor(
            full_name=f"Ana {unique}",
            specialisation="Cardiology",
            phone="+38512345678",
            email=f"{unique}@example.com",
            availability=[AvailabilityWindow(weekday=0, starts_at=time(9), ends_at=time(12))],
        )
    ).id


@pytest.fixture
def form(doctor_id, make_patient):
    return {
        "doctor_id": str(doctor_id),
        "day": "2027-01-04",
        "time": "10:00",
        "patient_id": str(make_patient()),
        "reason": "Chest pain",
    }


def calendar_of(form):
    with Session(get_engine()) as db:
        return db.execute(
            select(Appointment.patient_id, Appointment.starts_at, Appointment.status)
            .where(Appointment.doctor_id == int(form["doctor_id"]))
            .order_by(Appointment.starts_at, Appointment.id)
        ).all()


def count_appointments():
    with Session(get_engine()) as db:
        return db.scalar(select(func.count()).select_from(Appointment))


@pytest.mark.parametrize("role", [Role.RECEPTIONIST, Role.ADMINISTRATOR])
def test_the_front_desk_books_and_sees_it_on_the_doctors_calendar(
    client, make_user, log_in, form, role
):
    log_in(make_user(role))

    response = client.post("/appointments", data=form)

    assert response.status_code == 303
    assert calendar_of(form) == [
        (int(form["patient_id"]), TEN_IN_ZAGREB, AppointmentStatus.SCHEDULED)
    ]
    page = client.get(response.headers["location"]).text
    assert "Ivan Marić is booked with Ana " in page
    assert "on Monday 4 January 2027 at 10:00" in page
    assert "<td>Scheduled</td>" in page
    assert "<td>Chest pain</td>" in page


def test_the_same_slot_is_refused_and_nothing_changes(
    client, make_user, log_in, form, make_patient
):
    log_in(make_user(Role.RECEPTIONIST))
    client.post("/appointments", data=form)
    before = calendar_of(form)
    other = str(make_patient("Maja Novak"))

    response = client.post("/appointments", data=form | {"patient_id": other, "reason": "Cough"})

    assert response.status_code == 409
    assert SLOT_TAKEN in response.text
    assert calendar_of(form) == before
    # The rest of the form stays, and the taken time is no longer offered.
    assert f'<option value="{other}" selected>' in response.text
    assert 'value="Cough"' in response.text
    assert '<option value="10:00"' not in response.text
    assert '<option value="10:30"' in response.text


def test_the_last_free_time_taken_meanwhile_asks_for_another_date(client, make_user, log_in, form):
    log_in(make_user(Role.RECEPTIONIST))
    for slot in ("09:30", "10:00", "10:30", "11:00", "11:30"):
        assert client.post("/appointments", data=form | {"time": slot}).status_code == 303

    response = client.post("/appointments", data=form)

    assert response.status_code == 409
    assert SLOT_TAKEN in response.text
    assert "No free times on this day" in response.text


def test_two_people_booking_at_the_same_moment_get_one_appointment(form):
    start = Barrier(2)

    def attempt(_):
        with Session(get_engine()) as db:
            start.wait(timeout=10)
            try:
                book(db, read_booking(form, NOW.date()), NOW)
            except SlotTaken:
                return "refused"
            return "booked"

    with ThreadPoolExecutor(2) as people:
        results = list(people.map(attempt, range(2)))

    assert sorted(results) == ["booked", "refused"]
    assert len(calendar_of(form)) == 1


def test_the_next_slot_and_another_doctor_are_no_conflict(client, make_user, log_in, form, unique):
    log_in(make_user(Role.RECEPTIONIST))
    other_doctor = save(
        Doctor(
            full_name="Marko Babić",
            specialisation="Surgery",
            phone="+38512345678",
            email=f"other-{unique}@example.com",
            availability=[AvailabilityWindow(weekday=0, starts_at=time(9), ends_at=time(12))],
        )
    ).id

    for changes in ({}, {"time": "10:30"}, {"doctor_id": str(other_doctor)}):
        assert client.post("/appointments", data=form | changes).status_code == 303


def test_a_cancelled_appointment_frees_its_slot(client, make_user, log_in, form):
    log_in(make_user(Role.RECEPTIONIST))
    save(
        Appointment(
            doctor_id=int(form["doctor_id"]),
            patient_id=int(form["patient_id"]),
            starts_at=TEN_IN_ZAGREB,
            reason="Cancelled earlier",
            status=AppointmentStatus.CANCELLED,
        )
    )

    page = client.get("/appointments/new", params={k: form[k] for k in ("doctor_id", "day")})

    assert '<option value="10:00"' in page.text
    assert client.post("/appointments", data=form).status_code == 303


@pytest.mark.parametrize("starts_at", [TEN_IN_ZAGREB, TEN_IN_ZAGREB.replace(minute=15)])
def test_the_database_itself_refuses_a_clash_or_a_time_between_slots(form, starts_at):
    ids = {"doctor_id": int(form["doctor_id"]), "patient_id": int(form["patient_id"])}
    save(Appointment(**ids, starts_at=TEN_IN_ZAGREB, reason="First"))

    with pytest.raises(IntegrityError):
        save(Appointment(**ids, starts_at=starts_at, reason="Second"))


def test_the_form_offers_only_the_times_still_to_come(client, make_user, log_in, form):
    log_in(make_user(Role.RECEPTIONIST))

    page = client.get("/appointments/new", params={k: form[k] for k in ("doctor_id", "day")}).text

    offered = [f"{hour:02}:{minute:02}" for hour in range(24) for minute in (0, 30)]
    offered = [slot for slot in offered if f'<option value="{slot}"' in page]
    assert offered == ["09:30", "10:00", "10:30", "11:00", "11:30"]


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"time": "09:00"}, "time"),  # already past
        ({"time": "12:00"}, "time"),  # the doctor has finished
        ({"time": "10:15"}, "time"),  # not the start of a slot
        ({"day": "2027-01-03"}, "day"),
        ({"patient_id": "2147483647"}, "patient_id"),
        ({"doctor_id": "2147483647"}, "doctor_id"),
        ({"reason": " "}, "reason"),
    ],
)
def test_an_invalid_booking_explains_itself_and_saves_nothing(
    client, make_user, log_in, form, changes, field
):
    log_in(make_user(Role.RECEPTIONIST))
    before = count_appointments()

    response = client.post("/appointments", data=form | changes)

    assert response.status_code == 422
    assert MESSAGES[field] in response.text
    assert count_appointments() == before


def test_a_day_off_shows_the_weekly_hours(client, make_user, log_in, form):
    log_in(make_user(Role.RECEPTIONIST))

    page = client.get(
        "/appointments/new", params={"doctor_id": form["doctor_id"], "day": "2027-01-05"}
    )

    assert page.status_code == 200
    assert "No free times on this day" in page.text
    assert "Monday 09:00–12:00" in page.text


def test_the_calendar_filters_by_doctor_and_day(client, make_user, log_in, form, unique):
    log_in(make_user(Role.RECEPTIONIST))
    client.post("/appointments", data=form | {"reason": unique})

    def shown(**params):
        response = client.get("/appointments", params=params)
        assert response.status_code == 200
        return f"<td>{unique}</td>" in response.text

    doctor = form["doctor_id"]
    assert shown(doctor_id=doctor, day="2027-01-04")
    assert shown(doctor_id=doctor, day="")
    assert not shown(doctor_id=doctor, day="2027-01-05")
    assert not shown(doctor_id="2147483647", day="")
    assert client.get("/appointments", params={"day": "never"}).status_code == 422


def test_a_doctor_gets_403_and_nothing_is_saved(client, make_user, log_in, form):
    log_in(make_user(Role.DOCTOR))
    before = count_appointments()

    assert client.post("/appointments", data=form).status_code == 403
    assert client.get("/appointments").status_code == 403
    assert client.get("/appointments/new").status_code == 403
    assert count_appointments() == before


def test_a_visitor_gets_401_and_nothing_is_saved(client, form):
    before = count_appointments()

    assert client.post("/appointments", data=form).status_code == 401
    assert client.get("/appointments").status_code == 401
    assert count_appointments() == before
