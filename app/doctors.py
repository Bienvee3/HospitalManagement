"""US-02: the rules for registering a doctor and choosing their login account."""

import calendar
from collections.abc import Mapping
from datetime import datetime, time
from typing import Annotated, Self

from pydantic import AfterValidator, BaseModel, BeforeValidator, Field, model_validator
from sqlalchemy import Select, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.forms import AlreadyRegistered, Email, Name, Phone
from app.models import AvailabilityWindow, Doctor, Role, User
from app.submissions import save_once

WEEKDAYS = tuple(calendar.day_name)  # Monday is 0, as in datetime.weekday()
SPECIALISATIONS = (
    "Cardiology",
    "Dermatology",
    "Emergency medicine",
    "General medicine",
    "Gynaecology",
    "Neurology",
    "Oncology",
    "Ophthalmology",
    "Orthopaedics",
    "Paediatrics",
    "Psychiatry",
    "Radiology",
    "Surgery",
    "Urology",
)
MESSAGES = {
    "full_name": "Enter the full name, up to 100 characters",
    "specialisation": "Choose a specialisation from the list",
    "phone": "Enter a phone number with 6 to 15 digits",
    "email": "Enter an email address, like name@example.com",
    "availability": "Enter the hours of at least one day",
}
UNKNOWN_ACCOUNT = "Choose an account from the list"
DUPLICATE_EMAIL = "Another doctor is already registered with this email"


def parse_time(value: str) -> time:
    return datetime.strptime(value, "%H:%M").time()


def require_known_specialisation(value: str) -> str:
    if value not in SPECIALISATIONS:
        raise ValueError("unknown specialisation")
    return value


class Hours(BaseModel):
    starts_at: Annotated[time, BeforeValidator(parse_time)]
    ends_at: Annotated[time, BeforeValidator(parse_time)]

    @model_validator(mode="after")
    def end_after_start(self) -> Self:
        if self.starts_at >= self.ends_at:
            raise ValueError("the end is not after the start")
        return self


class DoctorDetails(BaseModel):
    full_name: Name
    specialisation: Annotated[str, AfterValidator(require_known_specialisation)]
    phone: Phone
    email: Email
    availability: Annotated[dict[int, Hours], Field(min_length=1)]


def read_details(form: Mapping[str, str]) -> DoctorDetails:
    """Validate the form. A weekday with both hours empty is a day off."""
    availability = {}
    for weekday in range(len(WEEKDAYS)):
        hours = {
            "starts_at": form.get(f"starts_at_{weekday}", ""),
            "ends_at": form.get(f"ends_at_{weekday}", ""),
        }
        if any(hours.values()):
            availability[weekday] = hours
    return DoctorDetails.model_validate({**form, "availability": availability})


def register_doctor(db: Session, details: DoctorDetails, key: str | None = None) -> Doctor:
    doctor = Doctor(
        **details.model_dump(exclude={"availability"}),
        availability=[
            AvailabilityWindow(weekday=weekday, starts_at=hours.starts_at, ends_at=hours.ends_at)
            for weekday, hours in details.availability.items()
        ],
    )
    return save_once(db, doctor, key, AlreadyRegistered)


class AccountNotFree(Exception):
    """No active doctor account has this name, or another doctor uses it."""


def select_available(doctor: Doctor) -> Select[tuple[User]]:
    """The accounts that nobody uses, and the doctor's own."""
    return (
        select(User)
        .outerjoin(Doctor, Doctor.user_id == User.id)
        .where(
            User.role == Role.DOCTOR,
            User.is_active,
            (Doctor.id.is_(None)) | (Doctor.id == doctor.id),
        )
        .order_by(User.username)
    )


def available_accounts(db: Session, doctor: Doctor) -> list[User]:
    return list(db.scalars(select_available(doctor)))


def link_account(db: Session, doctor: Doctor, username: str) -> None:
    """Give the doctor an account, or take it away if the name is empty."""
    accounts = {user.username: user.id for user in available_accounts(db, doctor)}
    if username:
        # Locked, so its role cannot change before the doctor has it.
        chosen = select_available(doctor).where(User.id == accounts.get(username))
        if db.scalar(chosen.with_for_update(of=User)) is None:
            raise AccountNotFree
    doctor.user_id = accounts.get(username)
    try:
        db.commit()
    except IntegrityError as error:  # another administrator linked it at the same moment
        db.rollback()
        raise AccountNotFree from error
