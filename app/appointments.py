"""US-05: the rules for scheduling an appointment.

Appointments last one slot of 30 minutes. Calculations use UTC; people see the hospital's time.
"""

from collections.abc import Collection, Iterable, Mapping
from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    Field,
    StringConstraints,
    ValidationInfo,
)
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.doctors import parse_time
from app.forms import OneLine
from app.models import Appointment, AppointmentStatus, AvailabilityWindow, Doctor, Patient
from app.patients import HOSPITAL_TIMEZONE, empty_to_none, parse_date

SLOT = timedelta(minutes=30)
MAX_DAYS_AHEAD = 365  # catches a mistyped year
UPCOMING_LIMIT = 100
MESSAGES = {
    "doctor_id": "Choose a doctor from the list",
    "day": "Choose a date from today to one year ahead",
    "time": "Choose one of the free times",
    "patient_id": "Choose a patient from the list",
    "reason": "Enter the reason, up to 200 characters",
}
FILTER_MESSAGES = MESSAGES | {"day": "Enter a date between 2000 and 2099"}
SLOT_TAKEN = "Another appointment already has this time. Choose another one"


class NotBookable(Exception):
    """The form is well formed, but the database or the calendar does not allow this field."""

    def __init__(self, field: str):
        super().__init__(field)
        self.field = field


class SlotTaken(Exception):
    """The doctor already has an appointment at that time."""


def require_bookable_day(day: date, info: ValidationInfo) -> date:
    today = info.context["today"]
    if not today <= day <= today + timedelta(days=MAX_DAYS_AHEAD):
        raise ValueError("the day is outside the booking period")
    return day


RecordId = Annotated[int, Field(gt=0, lt=2**31)]  # what an integer column can hold


class SlotSearch(BaseModel):
    doctor_id: RecordId
    day: Annotated[date, BeforeValidator(parse_date), AfterValidator(require_bookable_day)]


class BookingDetails(SlotSearch):
    time: Annotated[time, BeforeValidator(parse_time)]
    patient_id: RecordId
    reason: Annotated[OneLine, StringConstraints(max_length=200)]


class CalendarFilter(BaseModel):
    doctor_id: Annotated[RecordId | None, BeforeValidator(empty_to_none)] = None
    day: Annotated[
        Annotated[
            date,
            BeforeValidator(parse_date),
            Field(ge=date(2000, 1, 1), le=date(2099, 12, 31)),
        ]
        | None,
        BeforeValidator(empty_to_none),
    ] = None


def read_search(form: Mapping[str, str], today: date) -> SlotSearch:
    return SlotSearch.model_validate(form, context={"today": today})


def read_booking(form: Mapping[str, str], today: date) -> BookingDetails:
    return BookingDetails.model_validate(form, context={"today": today})


def to_utc(day: date, at: time) -> datetime:
    return datetime.combine(day, at, HOSPITAL_TIMEZONE).astimezone(UTC)


def to_hospital_time(moment: datetime) -> datetime:
    return moment.astimezone(HOSPITAL_TIMEZONE)


def working_slots(availability: Iterable[AvailabilityWindow], day: date) -> list[datetime]:
    """Every slot that fits completely in the doctor's hours of that day."""
    slots = []
    for window in availability:
        if window.weekday != day.weekday():
            continue
        start = datetime.combine(day, time.min)
        end = datetime.combine(day, window.ends_at)
        while start + SLOT <= end:
            moment = to_utc(day, start.time())
            # In March the clock skips one hour: a time that does not exist comes back changed.
            exists = to_hospital_time(moment).time() == start.time()
            if start.time() >= window.starts_at and exists:
                slots.append(moment)
            start += SLOT
    return slots


def free_slots(
    availability: Iterable[AvailabilityWindow],
    day: date,
    taken: Collection[datetime],
    now: datetime,
) -> list[datetime]:
    """The conflict rule: a slot is free if it is still to come and nobody has it."""
    return [slot for slot in working_slots(availability, day) if slot > now and slot not in taken]


def taken_slots(db: Session, doctor_id: int, day: date) -> set[datetime]:
    return set(
        db.scalars(
            select(Appointment.starts_at).where(
                Appointment.doctor_id == doctor_id,
                Appointment.status != AppointmentStatus.CANCELLED,
                Appointment.starts_at >= to_utc(day, time.min),
                Appointment.starts_at < to_utc(day + timedelta(days=1), time.min),
            )
        )
    )


def book(db: Session, details: BookingDetails, now: datetime) -> Appointment:
    doctor = db.get(Doctor, details.doctor_id)
    if doctor is None:
        raise NotBookable("doctor_id")
    if db.get(Patient, details.patient_id) is None:
        raise NotBookable("patient_id")
    starts_at = to_utc(details.day, details.time)
    if starts_at not in free_slots(doctor.availability, details.day, set(), now):
        raise NotBookable("time")
    appointment = Appointment(
        doctor_id=doctor.id,
        patient_id=details.patient_id,
        starts_at=starts_at,
        reason=details.reason,
    )
    db.add(appointment)
    # The database decides who gets the slot: checking first would leave a gap between the
    # check and the insert, in which another person can book it.
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise SlotTaken from error
    return appointment


def list_appointments(
    db: Session, today: date, doctor_id: int | None = None, day: date | None = None
) -> list[Appointment]:
    """One day, or everything from today on. Soonest first."""
    query = (
        select(Appointment)
        .options(joinedload(Appointment.patient), joinedload(Appointment.doctor))
        .where(Appointment.starts_at >= to_utc(day or today, time.min))
        .order_by(Appointment.starts_at, Appointment.id)
        .limit(UPCOMING_LIMIT)
    )
    if day:
        query = query.where(Appointment.starts_at < to_utc(day + timedelta(days=1), time.min))
    if doctor_id:
        query = query.where(Appointment.doctor_id == doctor_id)
    return list(db.scalars(query))
