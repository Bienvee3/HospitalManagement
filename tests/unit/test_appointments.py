from datetime import UTC, date, datetime, time, timedelta

import pytest
from pydantic import ValidationError

from app.appointments import (
    FILTER_MESSAGES,
    MESSAGES,
    CalendarFilter,
    NotChangeable,
    Outdated,
    can_change,
    free_slots,
    read_booking,
    read_change,
    require_change,
    to_hospital_time,
    to_utc,
    version_of,
    working_slots,
)
from app.forms import field_errors
from app.models import Appointment, AppointmentStatus, AvailabilityWindow

MONDAY = date(2027, 1, 4)
LONG_AGO = datetime(2020, 1, 1, tzinfo=UTC)
FORM = {
    "doctor_id": "1",
    "day": "2027-01-04",
    "time": "10:00",
    "patient_id": "2",
    "reason": "Chest pain",
}


def hours(starts_at, ends_at, weekday=0):
    return [
        AvailabilityWindow(
            weekday=weekday,
            starts_at=time.fromisoformat(starts_at),
            ends_at=time.fromisoformat(ends_at),
        )
    ]


def as_text(slots):
    return [f"{to_hospital_time(slot):%H:%M}" for slot in slots]


def errors_of(**changes):
    with pytest.raises(ValidationError) as error:
        read_booking(FORM | changes, MONDAY)
    return field_errors(error.value, MESSAGES)


# The conflict rule


def test_a_taken_slot_is_not_free_and_its_neighbours_are():
    taken = {to_utc(MONDAY, time(10))}

    free = free_slots(hours("09:00", "11:30"), MONDAY, taken, LONG_AGO)

    assert as_text(free) == ["09:00", "09:30", "10:30", "11:00"]


def test_the_same_time_on_another_day_is_no_conflict():
    taken = {to_utc(MONDAY + timedelta(days=7), time(10))}

    assert as_text(free_slots(hours("10:00", "10:30"), MONDAY, taken, LONG_AGO)) == ["10:00"]


def test_a_day_with_every_slot_taken_has_no_free_time():
    taken = {to_utc(MONDAY, time(10)), to_utc(MONDAY, time(10, 30))}

    assert free_slots(hours("10:00", "11:00"), MONDAY, taken, LONG_AGO) == []


def test_a_slot_is_free_until_the_moment_it_starts():
    ten = to_utc(MONDAY, time(10))
    one_slot = hours("10:00", "10:30")

    assert free_slots(one_slot, MONDAY, set(), ten - timedelta(seconds=1)) == [ten]
    assert free_slots(one_slot, MONDAY, set(), ten) == []


# Changing and cancelling


def appointment(status=AppointmentStatus.SCHEDULED, **values):
    return Appointment(
        **{"doctor_id": 1, "starts_at": to_utc(MONDAY, time(10)), "status": status} | values
    )


@pytest.mark.parametrize(
    ("status", "allowed"),
    [
        (AppointmentStatus.SCHEDULED, True),
        (AppointmentStatus.COMPLETED, False),
        (AppointmentStatus.CANCELLED, False),
    ],
)
def test_only_a_scheduled_appointment_can_change(status, allowed):
    assert can_change(appointment(status), LONG_AGO) is allowed


def test_an_appointment_can_change_until_the_moment_it_starts():
    ten = to_utc(MONDAY, time(10))

    assert can_change(appointment(), ten - timedelta(seconds=1))
    assert not can_change(appointment(), ten)


def test_the_version_tells_another_time_or_doctor_but_not_another_time_zone():
    version = version_of(appointment())

    assert version_of(appointment(starts_at=to_hospital_time(to_utc(MONDAY, time(10))))) == version
    assert version_of(appointment(starts_at=to_utc(MONDAY, time(10, 30)))) != version
    assert version_of(appointment(doctor_id=2)) != version


def test_a_change_needs_the_latest_version_and_an_appointment_that_can_change():
    current = appointment()

    require_change(current, version_of(current), LONG_AGO)
    with pytest.raises(Outdated):
        require_change(current, version_of(appointment(doctor_id=2)), LONG_AGO)
    with pytest.raises(NotChangeable):
        require_change(current, version_of(current), current.starts_at)


# The doctor's hours


@pytest.mark.parametrize(
    ("starts_at", "ends_at", "expected"),
    [
        ("08:00", "09:00", ["08:00", "08:30"]),
        ("08:00", "08:59", ["08:00"]),  # the second slot would end one minute too late
        ("08:00", "08:29", []),
        ("08:01", "09:30", ["08:30", "09:00"]),  # slots start on the hour or half hour
        ("23:00", "23:59", ["23:00"]),
        ("00:00", "00:30", ["00:00"]),
    ],
)
def test_only_complete_slots_inside_the_hours_are_offered(starts_at, ends_at, expected):
    assert as_text(working_slots(hours(starts_at, ends_at), MONDAY)) == expected


def test_a_day_off_has_no_slots():
    assert working_slots(hours("08:00", "14:00", weekday=1), MONDAY) == []


def test_ten_in_the_hospital_is_another_utc_time_in_summer():
    assert to_utc(MONDAY, time(10)).hour == 9
    assert to_utc(date(2027, 7, 5), time(10)).hour == 8


def test_the_hour_that_the_clock_skips_in_march_is_not_offered():
    last_sunday_of_march = date(2027, 3, 28)

    slots = working_slots(hours("01:30", "04:00", weekday=6), last_sunday_of_march)

    assert as_text(slots) == ["01:30", "03:00", "03:30"]


# The form


def test_a_complete_form_is_accepted():
    details = read_booking(FORM | {"reason": " Chest pain "}, MONDAY)

    assert (details.doctor_id, details.patient_id) == (1, 2)
    assert (details.day, details.time) == (MONDAY, time(10))
    assert details.reason == "Chest pain"


def test_an_empty_request_reports_every_field():
    with pytest.raises(ValidationError) as error:
        read_booking({}, MONDAY)

    assert field_errors(error.value, MESSAGES) == MESSAGES


def test_a_change_needs_everything_except_the_patient():
    with pytest.raises(ValidationError) as error:
        read_change({}, MONDAY)

    assert set(field_errors(error.value, MESSAGES)) == set(MESSAGES) - {"patient_id"}


@pytest.mark.parametrize("field", MESSAGES)
@pytest.mark.parametrize("value", ["", "   ", "\x00"])
def test_every_field_is_required(field, value):
    assert errors_of(**{field: value}) == {field: MESSAGES[field]}


@pytest.mark.parametrize("field", ["doctor_id", "patient_id"])
@pytest.mark.parametrize("value", ["0", "-1", "ana", "2147483648"])
def test_an_impossible_record_number_is_rejected(field, value):
    assert list(errors_of(**{field: value})) == [field]


@pytest.mark.parametrize("day", ["2027-01-04", "2028-01-04"])
def test_the_first_and_the_last_day_are_accepted(day):
    assert read_booking(FORM | {"day": day}, MONDAY).day == date.fromisoformat(day)


@pytest.mark.parametrize("day", ["2027-01-03", "2028-01-05", "2027-02-30", "9999-12-31"])
def test_a_day_outside_the_booking_period_is_rejected(day):
    assert list(errors_of(day=day)) == ["day"]


def test_the_longest_reason_fits_and_one_more_character_does_not():
    assert len(read_booking(FORM | {"reason": "a" * 200}, MONDAY).reason) == 200
    assert list(errors_of(reason="a" * 201)) == ["reason"]


def test_the_calendar_filter_is_optional():
    chosen = CalendarFilter.model_validate({"doctor_id": "", "day": ""})

    assert (chosen.doctor_id, chosen.day) == (None, None)


@pytest.mark.parametrize("day", ["0001-01-01", "9999-12-31", "tomorrow"])
def test_an_impossible_filter_date_is_rejected(day):
    with pytest.raises(ValidationError) as error:
        CalendarFilter.model_validate({"day": day})

    assert field_errors(error.value, FILTER_MESSAGES) == {"day": FILTER_MESSAGES["day"]}
