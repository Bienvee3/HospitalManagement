"""US-03 and US-04: the rules for registering and finding a patient."""

import re
from collections.abc import Mapping
from datetime import date, datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    StringConstraints,
    ValidationInfo,
)
from sqlalchemy import ColumnElement, and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.forms import AlreadyRegistered, Email, Name, OneLine, Phone
from app.models import Patient

HOSPITAL_TIMEZONE = ZoneInfo("Europe/Zagreb")
MAX_AGE = 130  # catches a mistyped year
MESSAGES = {
    "full_name": "Enter the full name, up to 100 characters",
    "date_of_birth": f"Enter a real date, not in the future or more than {MAX_AGE} years ago",
    "national_id": "Use 5 to 20 letters, digits, or hyphens, or leave it empty",
    "phone": "Enter a phone number with 6 to 15 digits",
    "email": "Enter an email address, like name@example.com, or leave it empty",
    "address": "Enter the address, up to 200 characters",
}
DUPLICATE_NATIONAL_ID = "Another patient is already registered with this number"
SEARCH_LIMIT = 50
SEARCH_MESSAGES = {"search": "Enter a name or an identification number, up to 100 characters"}


def hospital_date(now: datetime) -> date:
    return now.astimezone(HOSPITAL_TIMEZONE).date()


def parse_date(value: str) -> date:
    return datetime.strptime(value, "%Y-%m-%d").date()


def require_plausible_birth(born: date, info: ValidationInfo) -> date:
    today = info.context["today"]
    if born > today or today.year - born.year > MAX_AGE:
        raise ValueError("implausible date of birth")
    return born


def empty_to_none(value: str) -> str | None:
    return value if value.strip() else None


def remove_spaces(value: str | None) -> str | None:
    return re.sub(r"\s", "", value) if value else value


class PatientDetails(BaseModel):
    full_name: Name
    date_of_birth: Annotated[
        date, BeforeValidator(parse_date), AfterValidator(require_plausible_birth)
    ]
    national_id: Annotated[
        Annotated[str, StringConstraints(to_upper=True, pattern=r"^[A-Za-z0-9-]{5,20}$")] | None,
        BeforeValidator(remove_spaces),
        BeforeValidator(empty_to_none),
    ] = None
    phone: Phone
    email: Annotated[Email | None, BeforeValidator(empty_to_none)] = None
    address: Annotated[OneLine, StringConstraints(max_length=200)]


class PatientSearch(BaseModel):
    search: Name


class PatientRecord(BaseModel):
    """What the API returns."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    full_name: str
    date_of_birth: date
    national_id: str | None
    phone: str
    email: str | None
    address: str


def read_details(form: Mapping[str, str], today: date) -> PatientDetails:
    return PatientDetails.model_validate(form, context={"today": today})


def register_patient(db: Session, details: PatientDetails) -> Patient:
    patient = Patient(**details.model_dump())
    db.add(patient)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise AlreadyRegistered from error
    return patient


def latest_patients(db: Session, limit: int = 50) -> list[Patient]:
    return list(db.scalars(select(Patient).order_by(Patient.id.desc()).limit(limit)))


def fold(text: ColumnElement[str] | str) -> ColumnElement[str]:
    """Lower case and no accents, so that "maric" finds "Marić"."""
    return func.lower(func.unaccent(text))


def search_patients(db: Session, term: str) -> list[Patient]:
    """Every word is somewhere in the name, or the whole term is the identification number."""
    in_name = [func.strpos(fold(Patient.full_name), fold(word)) > 0 for word in term.split()]
    is_number = Patient.national_id == remove_spaces(term).upper()
    return list(
        db.scalars(
            select(Patient)
            .where(or_(and_(*in_name), is_number))
            .order_by(Patient.full_name, Patient.id)
            .limit(SEARCH_LIMIT)
        )
    )
