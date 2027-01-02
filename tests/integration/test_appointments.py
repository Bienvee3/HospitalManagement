"""US-05 and US-13 through the real routes, templates, and PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, time
from threading import Barrier

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.appointments import (
    MESSAGES,
    OUTDATED,
    SLOT_TAKEN,
    NotChangeable,
    Outdated,
    SlotTaken,
    book,
    cancel,
    change,
    read_booking,
    read_change,
    version_of,
)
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


# US-13: changing and cancelling


@pytest.fixture
def booked(form):
    """An appointment at 10:00 on Monday."""
    with Session(get_engine(), expire_on_commit=False) as db:
        return book(db, read_booking(form, NOW.date()), NOW)


@pytest.fixture
def new_time(form, booked):
    """The form that moves it to 11:00 on the same day."""
    return {key: form[key] for key in ("doctor_id", "day", "reason")} | {
        "time": "11:00",
        "version": version_of(booked),
    }


def page_of(appointment, action):
    return f"/appointments/{appointment.id}/{action}"


def set_status(appointment, status):
    with Session(get_engine()) as db:
        db.get(Appointment, appointment.id).status = status
        db.commit()


@pytest.mark.parametrize("role", [Role.RECEPTIONIST, Role.ADMINISTRATOR])
def test_a_new_time_moves_the_appointment_and_frees_the_earlier_one(
    client, make_user, log_in, form, booked, new_time, role
):
    log_in(make_user(role))

    response = client.post(page_of(booked, "change"), data=new_time | {"reason": "Check-up"})

    assert response.status_code == 303
    assert calendar_of(form) == [
        (booked.patient_id, TEN_IN_ZAGREB.replace(hour=10), AppointmentStatus.SCHEDULED)
    ]
    page = client.get(response.headers["location"]).text
    assert "Ivan Marić is now booked with Ana " in page
    assert "on Monday 4 January 2027 at 11:00" in page
    assert "<td>Check-up</td>" in page
    assert client.post("/appointments", data=form).status_code == 303


def test_it_can_move_to_another_doctor(client, make_user, log_in, booked, new_time, unique):
    log_in(make_user(Role.RECEPTIONIST))
    other = save(
        Doctor(
            full_name="Marko Babić",
            specialisation="Surgery",
            phone="+38512345678",
            email=f"other-{unique}@example.com",
            availability=[AvailabilityWindow(weekday=0, starts_at=time(9), ends_at=time(12))],
        )
    )

    response = client.post(
        page_of(booked, "change"), data=new_time | {"doctor_id": str(other.id), "time": "10:00"}
    )

    assert response.status_code == 303
    assert len(calendar_of({"doctor_id": other.id})) == 1
    assert calendar_of(new_time) == []


def test_a_taken_time_is_refused_and_the_appointment_stays(
    client, make_user, log_in, form, booked, new_time, make_patient
):
    log_in(make_user(Role.RECEPTIONIST))
    other = {"time": "11:00", "patient_id": str(make_patient("Maja Novak"))}
    client.post("/appointments", data=form | other)
    before = calendar_of(form)

    response = client.post(page_of(booked, "change"), data=new_time | {"reason": "Check-up"})

    assert response.status_code == 409
    assert SLOT_TAKEN in response.text
    assert 'value="Check-up"' in response.text
    assert '<option value="11:00"' not in response.text
    assert calendar_of(form) == before


def test_two_people_moving_two_appointments_to_the_same_time(form, booked, new_time, make_patient):
    with Session(get_engine(), expire_on_commit=False) as db:
        other = {"time": "09:30", "patient_id": str(make_patient("Maja Novak"))}
        second = book(db, read_booking(form | other, NOW.date()), NOW)
    start = Barrier(2)

    def attempt(appointment):
        with Session(get_engine()) as db:
            found = db.get(Appointment, appointment.id)
            start.wait(timeout=10)
            try:
                change(db, found, read_change(new_time, NOW.date()), version_of(appointment), NOW)
            except SlotTaken:
                return "refused"
            return "moved"

    with ThreadPoolExecutor(2) as people:
        results = list(people.map(attempt, [booked, second]))

    assert sorted(results) == ["moved", "refused"]


def test_the_change_form_starts_with_the_current_values(
    client, make_user, log_in, form, booked, make_patient
):
    log_in(make_user(Role.RECEPTIONIST))
    other = {"time": "10:30", "patient_id": str(make_patient("Maja Novak"))}
    client.post("/appointments", data=form | other)

    first = client.get(page_of(booked, "change")).text
    assert f'<option value="{form["doctor_id"]}" selected>' in first
    assert 'value="2027-01-04"' in first

    chosen = {key: form[key] for key in ("doctor_id", "day")}
    second = client.get(page_of(booked, "change"), params=chosen).text
    assert '<option value="10:00" selected>' in second  # its own time is not taken
    assert '<option value="10:30"' not in second
    assert 'value="Chest pain"' in second


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"time": "09:00"}, "time"),  # already past
        ({"time": "12:00"}, "time"),  # the doctor has finished
        ({"day": "2027-01-03"}, "day"),
        ({"doctor_id": "2147483647"}, "doctor_id"),
        ({"reason": " "}, "reason"),
    ],
)
def test_an_invalid_change_explains_itself_and_changes_nothing(
    client, make_user, log_in, form, booked, new_time, changes, field
):
    log_in(make_user(Role.RECEPTIONIST))
    before = calendar_of(form)

    response = client.post(page_of(booked, "change"), data=new_time | changes)

    assert response.status_code == 422
    assert MESSAGES[field] in response.text
    assert calendar_of(form) == before


def test_cancelling_asks_first_and_then_frees_the_time(client, make_user, log_in, form, booked):
    log_in(make_user(Role.RECEPTIONIST))

    question = client.get(page_of(booked, "cancel"))
    assert question.status_code == 200
    assert "Cancel this appointment?" in question.text
    assert calendar_of(form)[0].status == AppointmentStatus.SCHEDULED

    response = client.post(page_of(booked, "cancel"), data={"version": version_of(booked)})
    assert response.status_code == 303
    assert calendar_of(form)[0].status == AppointmentStatus.CANCELLED
    page = client.get(response.headers["location"]).text
    assert "Ivan Marić is no longer booked with Ana " in page
    assert "<td>Cancelled</td>" in page
    assert page_of(booked, "cancel") not in page
    assert client.post("/appointments", data=form).status_code == 303


@pytest.mark.parametrize("action", ["change", "cancel"])
def test_the_same_form_sent_twice_is_confirmed_twice(
    client, make_user, log_in, form, booked, new_time, action
):
    log_in(make_user(Role.RECEPTIONIST))

    first, second = (client.post(page_of(booked, action), data=new_time) for _ in range(2))

    assert (first.status_code, second.status_code) == (303, 303)
    assert first.headers["location"] == second.headers["location"]
    assert len(calendar_of(form)) == 1


@pytest.mark.parametrize("action", ["change", "cancel"])
def test_an_appointment_moved_meanwhile_is_not_touched(
    client, make_user, log_in, form, booked, new_time, action
):
    log_in(make_user(Role.RECEPTIONIST))
    client.post(page_of(booked, "change"), data=new_time | {"time": "11:30"})
    before = calendar_of(form)

    response = client.post(page_of(booked, action), data=new_time)

    assert response.status_code == 409
    assert OUTDATED in response.text
    assert "Monday 4 January 2027 at 11:30" in response.text
    assert calendar_of(form) == before


def test_a_change_and_a_cancellation_at_the_same_moment_leave_one_result(form, booked, new_time):
    start = Barrier(2)

    def attempt(action):
        with Session(get_engine()) as db:
            found = db.get(Appointment, booked.id)
            start.wait(timeout=10)
            try:
                action(db, found)
            except (Outdated, NotChangeable):
                return "refused"
            return "done"

    version = version_of(booked)
    actions = [
        lambda db, found: change(db, found, read_change(new_time, NOW.date()), version, NOW),
        lambda db, found: cancel(db, found, version, NOW),
    ]
    with ThreadPoolExecutor(2) as people:
        results = list(people.map(attempt, actions))

    assert sorted(results) == ["done", "refused"]


@pytest.mark.parametrize("action", ["change", "cancel"])
@pytest.mark.parametrize("method", ["get", "post"])
def test_a_completed_appointment_cannot_be_changed(
    client, make_user, log_in, form, booked, new_time, action, method
):
    log_in(make_user(Role.RECEPTIONIST))
    set_status(booked, AppointmentStatus.COMPLETED)
    before = calendar_of(form)

    data = {"data": new_time} if method == "post" else {}
    response = client.request(method, page_of(booked, action), **data)

    assert response.status_code == 409
    assert "It is completed." in response.text
    assert calendar_of(form) == before


@pytest.mark.parametrize("action", ["change", "cancel"])
def test_an_appointment_that_has_started_cannot_be_changed(
    client, make_user, log_in, form, booked, new_time, action
):
    log_in(make_user(Role.RECEPTIONIST))
    app.dependency_overrides[get_now] = lambda: TEN_IN_ZAGREB

    response = client.post(page_of(booked, action), data=new_time)

    assert response.status_code == 409
    assert "It has already started." in response.text
    assert calendar_of(form)[0][1:] == (TEN_IN_ZAGREB, AppointmentStatus.SCHEDULED)
    assert page_of(booked, action) not in client.get("/appointments").text


@pytest.mark.parametrize(("role", "expected"), [(Role.DOCTOR, 403), (None, 401)])
@pytest.mark.parametrize("action", ["change", "cancel"])
def test_others_cannot_change_anything(
    client, make_user, log_in, form, booked, new_time, role, expected, action
):
    if role:
        log_in(make_user(role))
    before = calendar_of(form)

    assert client.get(page_of(booked, action)).status_code == expected
    assert client.post(page_of(booked, action), data=new_time).status_code == expected
    assert client.get(f"/appointments/2147483647/{action}").status_code == expected
    assert calendar_of(form) == before


@pytest.mark.parametrize("number", ["0", "2147483647", "2147483648", "ana"])
def test_an_unknown_appointment_is_a_page_that_does_not_exist(client, make_user, log_in, number):
    log_in(make_user(Role.RECEPTIONIST))

    response = client.get(f"/appointments/{number}/cancel")

    assert response.status_code == 404
    assert "This page does not exist" in response.text
