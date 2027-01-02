import csv
from datetime import UTC, date, datetime, timedelta
from io import StringIO

import pytest
from pydantic import ValidationError

from app.forms import field_errors
from app.models import Appointment, AppointmentStatus, Doctor, MedicalRecord, Patient, User
from app.records import (
    CSV_HEADER,
    MESSAGES,
    NotRecordable,
    can_record,
    read_record,
    record_consultation,
    safe_cell,
    to_csv,
)

MONDAY = date(2027, 1, 4)
TEN_IN_ZAGREB = datetime(2027, 1, 4, 9, tzinfo=UTC)
FORM = {"visit_date": "2027-01-04", "diagnosis": "Angina", "notes": "Rest.\r\n\r\nBack in a week."}


def read(**changes):
    return read_record(FORM | changes, booked=MONDAY, today=MONDAY + timedelta(days=2))


def invalid_fields(**changes):
    with pytest.raises(ValidationError) as error:
        read(**changes)
    return set(field_errors(error.value, MESSAGES))


# When a consultation can be recorded


@pytest.mark.parametrize(
    ("now", "allowed"),
    [
        (datetime(2027, 1, 3, 22, 59, tzinfo=UTC), False),  # Sunday 23:59 in Zagreb
        (datetime(2027, 1, 3, 23, 0, tzinfo=UTC), True),  # Monday 00:00, but Sunday in UTC
        (TEN_IN_ZAGREB, True),
        (TEN_IN_ZAGREB + timedelta(days=30), True),
    ],
)
def test_a_consultation_is_recorded_from_its_day_on(now, allowed):
    appointment = Appointment(starts_at=TEN_IN_ZAGREB, status=AppointmentStatus.SCHEDULED)

    assert can_record(appointment, now) is allowed


@pytest.mark.parametrize("status", [AppointmentStatus.COMPLETED, AppointmentStatus.CANCELLED])
def test_only_a_scheduled_appointment_is_recorded(status):
    assert not can_record(Appointment(starts_at=TEN_IN_ZAGREB, status=status), TEN_IN_ZAGREB)


# Who records it


class FakeDatabase:
    """Holds one record at most. The integration tests use the real database and its locks."""

    def __init__(self, record=None):
        self.record = record
        self.commits = 0

    def refresh(self, appointment, with_for_update):
        assert with_for_update

    def scalar(self, query):
        return self.record

    def add(self, record):
        self.record = record

    def commit(self):
        self.commits += 1


def record_as(doctor_id, db, appointment, **changes):
    doctor, author = Doctor(id=doctor_id), User(id=7)
    record_consultation(db, appointment, doctor, author, read(**changes), TEN_IN_ZAGREB)


@pytest.fixture
def appointment():
    return Appointment(
        id=3, doctor_id=1, starts_at=TEN_IN_ZAGREB, status=AppointmentStatus.SCHEDULED
    )


def test_the_assigned_doctor_signs_the_record_and_completes_the_appointment(appointment):
    db = FakeDatabase()

    record_as(1, db, appointment)

    assert (db.record.appointment_id, db.record.author_id) == (3, 7)
    assert db.record.recorded_at == TEN_IN_ZAGREB
    assert appointment.status == AppointmentStatus.COMPLETED
    assert db.commits == 1


def test_another_doctor_records_nothing(appointment):
    db = FakeDatabase()

    with pytest.raises(NotRecordable):
        record_as(2, db, appointment)

    assert (db.record, db.commits) == (None, 0)
    assert appointment.status == AppointmentStatus.SCHEDULED


def test_a_repeated_record_is_accepted_and_a_different_one_is_refused(appointment):
    db = FakeDatabase()
    record_as(1, db, appointment)

    record_as(1, db, appointment)
    with pytest.raises(NotRecordable):
        record_as(1, db, appointment, diagnosis="Other")

    assert (db.record.diagnosis, db.commits) == ("Angina", 1)


# The form


def test_notes_keep_their_lines():
    details = read(diagnosis="  Angina ", notes="  Rest.\r\n\r\nBack in a week.\r\n")

    assert details.diagnosis == "Angina"
    assert details.notes == "Rest.\n\nBack in a week."


def test_every_field_is_required():
    with pytest.raises(ValidationError) as error:
        read_record({}, MONDAY, MONDAY)

    assert set(field_errors(error.value, MESSAGES)) == set(MESSAGES)


@pytest.mark.parametrize(
    ("day", "accepted"),
    [
        ("2027-01-03", False),  # before the appointment
        ("2027-01-04", True),
        ("2027-01-06", True),  # today
        ("2027-01-07", False),
        ("4.1.2027", False),
        ("", False),
    ],
)
def test_the_visit_was_between_the_appointment_and_today(day, accepted):
    if accepted:
        assert str(read(visit_date=day).visit_date) == day
    else:
        assert invalid_fields(visit_date=day) == {"visit_date"}


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("diagnosis", " "),
        ("diagnosis", "x" * 201),
        ("diagnosis", "two\nlines"),
        ("notes", " \r\n "),
        ("notes", "x" * 5001),
        ("notes", "null\x00byte"),
    ],
)
def test_text_that_cannot_be_stored_is_refused(field, value):
    assert invalid_fields(**{field: value}) == {field}


def test_a_line_end_counts_as_one_character_as_in_the_browser():
    assert len(read(notes="x\r\n" * 2499 + "xx").notes) == 5000


# The CSV file


def record(name="Ivan Marić", **values):
    patient = Patient(full_name=name, date_of_birth=date(1990, 2, 28))
    return MedicalRecord(
        **{
            "appointment": Appointment(patient=patient, reason="Chest pain"),
            "visit_date": MONDAY,
            "diagnosis": "Angina",
            "notes": "Rest",
            "recorded_at": TEN_IN_ZAGREB,
        }
        | values
    )


def rows(data):
    return list(csv.reader(StringIO(data.decode("utf-8-sig"), newline="")))


def test_the_file_has_the_header_even_without_records():
    assert rows(to_csv([])) == [list(CSV_HEADER)]
    assert to_csv([]).startswith(b"\xef\xbb\xbfVisit date,Patient,Date of birth,Reason,")


def test_each_record_is_one_row_with_the_time_of_the_hospital():
    _, row = rows(to_csv([record()]))

    assert row == [
        "2027-01-04",
        "Ivan Marić",
        "1990-02-28",
        "Chest pain",
        "Angina",
        "Rest",
        "2027-01-04 10:00",
    ]


def test_commas_quotes_and_line_breaks_stay_in_their_cell():
    notes = 'Said "better", then left.\nBack in a week.'

    _, row = rows(to_csv([record(notes=notes)]))

    assert row[5] == notes


@pytest.mark.parametrize("start", ["=", "+", "-", "@"])
def test_no_text_runs_as_a_formula(start):
    text = f"{start}1+1"
    records = [record(name=text, diagnosis=text, notes=text)]
    records[0].appointment.reason = text

    _, row = rows(to_csv(records))

    assert [row[1], row[3], row[4], row[5]] == [f"'{text}"] * 4
    assert safe_cell("1 = 1") == "1 = 1"
