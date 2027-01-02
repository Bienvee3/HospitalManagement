"""US-06 to US-08: the rules for recording a consultation, reading a history, and exporting.

A doctor records their own appointments, and reads every record of their own patients.
"""

import csv
from collections.abc import Iterable, Mapping
from datetime import date, datetime, time, timedelta
from io import StringIO
from typing import Annotated

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    StringConstraints,
    ValidationInfo,
)
from sqlalchemy import Select, select
from sqlalchemy.orm import Session, contains_eager, joinedload

from app.appointments import UPCOMING_LIMIT, to_hospital_time, to_utc
from app.forms import OneLine
from app.models import Appointment, AppointmentStatus, Doctor, MedicalRecord, Patient, User
from app.patients import hospital_date, parse_date

RECENT_LIMIT = 50
MESSAGES = {
    "visit_date": "Enter a date from the day of the appointment to today",
    "diagnosis": "Enter the diagnosis, up to 200 characters",
    "notes": "Enter the notes, up to 5000 characters",
}
CSV_HEADER = (
    "Visit date",
    "Patient",
    "Date of birth",
    "Reason",
    "Diagnosis",
    "Notes",
    "Recorded at",
)


class NotRecordable(Exception):
    """The appointment is cancelled, already recorded, still to come, or of another doctor."""


def require_visit_day(day: date, info: ValidationInfo) -> date:
    if not info.context["booked"] <= day <= info.context["today"]:
        raise ValueError("the patient did not visit on that day")
    return day


def use_unix_lines(value: str) -> str:
    """Browsers send every line end as two characters, but count it as one."""
    return value.replace("\r\n", "\n")


class RecordDetails(BaseModel):
    visit_date: Annotated[date, BeforeValidator(parse_date), AfterValidator(require_visit_day)]
    diagnosis: Annotated[OneLine, StringConstraints(max_length=200)]
    notes: Annotated[
        str,
        BeforeValidator(use_unix_lines),
        StringConstraints(
            strip_whitespace=True, max_length=5000, pattern=r"^[^\x00-\x08\x0b-\x1f\x7f]+$"
        ),
    ]


def read_record(form: Mapping[str, str], booked: date, today: date) -> RecordDetails:
    return RecordDetails.model_validate(form, context={"booked": booked, "today": today})


def can_record(appointment: Appointment, now: datetime) -> bool:
    """From the day of the appointment on, because a patient can be seen before the exact time."""
    return appointment.status == AppointmentStatus.SCHEDULED and hospital_date(
        appointment.starts_at
    ) <= hospital_date(now)


def record_consultation(
    db: Session,
    appointment: Appointment,
    doctor: Doctor,
    author: User,
    details: RecordDetails,
    now: datetime,
) -> None:
    """Save the record and complete the appointment: both happen, or neither."""
    # The front desk may be moving or cancelling the same appointment at this moment.
    db.refresh(appointment, with_for_update=True)
    if appointment.doctor_id != doctor.id:
        raise NotRecordable
    saved = db.scalar(select(MedicalRecord).where(MedicalRecord.appointment_id == appointment.id))
    wanted = details.model_dump()
    if saved and all(getattr(saved, name) == value for name, value in wanted.items()):
        return  # the same form sent twice
    if not can_record(appointment, now):
        raise NotRecordable
    db.add(
        MedicalRecord(
            appointment_id=appointment.id,
            author_id=author.id,
            recorded_at=now,
            **wanted,
        )
    )
    appointment.status = AppointmentStatus.COMPLETED
    db.commit()


def doctor_of(db: Session, user: User) -> Doctor | None:
    """The doctor who uses this account. An administrator links them."""
    return db.scalar(select(Doctor).where(Doctor.user_id == user.id))


def appointments_to_record(db: Session, doctor: Doctor, today: date) -> list[Appointment]:
    """The latest day first, and each day from morning to evening."""
    rows = db.scalars(
        select(Appointment)
        .options(joinedload(Appointment.patient))
        .where(
            Appointment.doctor_id == doctor.id,
            Appointment.status == AppointmentStatus.SCHEDULED,
            Appointment.starts_at < to_utc(today + timedelta(days=1), time.min),
        )
        .order_by(Appointment.starts_at.desc())
        .limit(UPCOMING_LIMIT)
    )
    return sorted(rows, key=lambda row: (-hospital_date(row.starts_at).toordinal(), row.starts_at))


def records_query() -> Select[tuple[MedicalRecord]]:
    """Every record with its appointment, patient, and doctor. Newest visit first."""
    return (
        select(MedicalRecord)
        .join(MedicalRecord.appointment)
        .options(
            contains_eager(MedicalRecord.appointment).options(
                joinedload(Appointment.patient), joinedload(Appointment.doctor)
            )
        )
        .order_by(MedicalRecord.visit_date.desc(), MedicalRecord.id.desc())
    )


def records_by(db: Session, doctor: Doctor, limit: int | None = None) -> list[MedicalRecord]:
    """What the doctor may export: their own consultations."""
    query = records_query().where(Appointment.doctor_id == doctor.id).limit(limit)
    return list(db.scalars(query))


def find_own_patient(db: Session, doctor: Doctor, patient_id: int) -> Patient | None:
    """A patient belongs to a doctor through an appointment that was not cancelled."""
    return db.scalar(
        select(Patient).where(
            Patient.id == patient_id,
            select(Appointment.id)
            .where(
                Appointment.patient_id == Patient.id,
                Appointment.doctor_id == doctor.id,
                Appointment.status != AppointmentStatus.CANCELLED,
            )
            .exists(),
        )
    )


def history_of(db: Session, patient: Patient) -> list[MedicalRecord]:
    """The records of every doctor: a diagnosis needs the whole history."""
    return list(db.scalars(records_query().where(Appointment.patient_id == patient.id)))


def safe_cell(text: str) -> str:
    """A spreadsheet runs a cell that starts like this as a formula. The apostrophe stops it."""
    return f"'{text}" if text.startswith(("=", "+", "-", "@")) else text


def to_csv(records: Iterable[MedicalRecord]) -> bytes:
    file = StringIO()
    writer = csv.writer(file)
    writer.writerow(CSV_HEADER)
    for record in records:
        appointment = record.appointment
        writer.writerow(
            (
                record.visit_date,
                safe_cell(appointment.patient.full_name),
                appointment.patient.date_of_birth,
                safe_cell(appointment.reason),
                safe_cell(record.diagnosis),
                safe_cell(record.notes),
                f"{to_hospital_time(record.recorded_at):%Y-%m-%d %H:%M}",
            )
        )
    return file.getvalue().encode("utf-8-sig")  # without the mark, Excel breaks "Marić"
