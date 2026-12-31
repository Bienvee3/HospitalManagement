"""The appointment calendar and the booking form, for receptionists and administrators."""

from datetime import date, datetime, timedelta

from fastapi import APIRouter, Request, Response, status
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from sqlalchemy import select

from app.appointments import (
    FILTER_MESSAGES,
    MAX_DAYS_AHEAD,
    MESSAGES,
    SLOT_TAKEN,
    UPCOMING_LIMIT,
    CalendarFilter,
    NotBookable,
    SlotTaken,
    book,
    free_slots,
    list_appointments,
    read_booking,
    read_search,
    taken_slots,
    to_hospital_time,
)
from app.auth import Db, Now
from app.doctors import WEEKDAYS
from app.forms import Errors, SubmittedForm, field_errors
from app.models import Doctor, Patient, User
from app.pages import templates
from app.patient_pages import FrontDesk
from app.patients import hospital_date
from app.submissions import submission_key

router = APIRouter(include_in_schema=False)


def long_date(day: date) -> str:
    return f"{day:%A} {day.day} {day:%B %Y}"


def clock_time(moment: datetime) -> str:
    return f"{to_hospital_time(moment):%H:%M}"


templates.env.filters["long_date"] = long_date
templates.env.filters["clock_time"] = clock_time
templates.env.filters["hospital_time"] = to_hospital_time


def doctor_options(db: Db) -> list[tuple[int, str]]:
    doctors = db.scalars(select(Doctor).order_by(Doctor.full_name, Doctor.id))
    return [(doctor.id, f"{doctor.full_name}, {doctor.specialisation}") for doctor in doctors]


def patient_options(db: Db) -> list[tuple[int, str]]:
    """Two patients can share a name, so the date of birth and the number are shown too."""
    patients = db.scalars(select(Patient).order_by(Patient.full_name, Patient.id))
    return [
        (
            patient.id,
            f"{patient.full_name}, born {patient.date_of_birth}"
            + (f", {patient.national_id}" if patient.national_id else ""),
        )
        for patient in patients
    ]


def show_form(
    request: Request,
    user: User,
    db: Db,
    now: Now,
    form: dict[str, str],
    errors: Errors | None = None,
    status_code: int = status.HTTP_200_OK,
) -> Response:
    """First the doctor and the date. Once both are valid, the free times and the rest."""
    today = hospital_date(now)
    page = {
        "user": user,
        "form": form,
        "today": today,
        "last_day": today + timedelta(days=MAX_DAYS_AHEAD),
        "weekdays": WEEKDAYS,
    }
    errors = dict(errors or {})
    if form:
        try:
            search = read_search(form, today)
        except ValidationError as error:
            errors |= field_errors(error, MESSAGES)
        else:
            if doctor := db.get(Doctor, search.doctor_id):
                taken = taken_slots(db, doctor.id, search.day)
                page |= {
                    "doctor": doctor,
                    "day": search.day,
                    "times": [
                        (clock_time(slot), clock_time(slot))
                        for slot in free_slots(doctor.availability, search.day, taken, now)
                    ],
                    "patients": patient_options(db),
                }
            else:
                errors["doctor_id"] = MESSAGES["doctor_id"]
    if errors and status_code == status.HTTP_200_OK:
        status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    if "doctor" not in page:
        page["doctors"] = doctor_options(db)
    return templates.TemplateResponse(
        request, "appointment_form.html", page | {"errors": errors}, status_code=status_code
    )


@router.get("/appointments")
def appointments(request: Request, user: FrontDesk, db: Db, now: Now) -> Response:
    form = dict(request.query_params)
    errors: Errors = {}
    chosen = CalendarFilter()
    rows = []
    try:
        chosen = CalendarFilter.model_validate(form)
    except ValidationError as error:
        errors = field_errors(error, FILTER_MESSAGES)
    else:
        rows = list_appointments(db, hospital_date(now), chosen.doctor_id, chosen.day)
    return templates.TemplateResponse(
        request,
        "appointments.html",
        {
            "user": user,
            "form": form,
            "errors": errors,
            "chosen": chosen,
            "doctors": doctor_options(db),
            "limit": UPCOMING_LIMIT,
            "appointments": rows,
        },
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT if errors else status.HTTP_200_OK,
    )


@router.get("/appointments/new")
def appointment_form(request: Request, user: FrontDesk, db: Db, now: Now) -> Response:
    return show_form(request, user, db, now, dict(request.query_params))


@router.post("/appointments")
def submit_appointment(
    request: Request, user: FrontDesk, db: Db, now: Now, form: SubmittedForm
) -> Response:
    try:
        appointment = book(db, read_booking(form, hospital_date(now)), now, submission_key(form))
    except ValidationError as error:
        errors = field_errors(error, MESSAGES)
        status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    except NotBookable as error:
        errors = {error.field: MESSAGES[error.field]}
        status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    except SlotTaken:
        errors = {"time": SLOT_TAKEN}
        status_code = status.HTTP_409_CONFLICT
    else:
        day = hospital_date(appointment.starts_at)
        return RedirectResponse(
            f"/appointments?doctor_id={appointment.doctor_id}&day={day}&booked={appointment.id}",
            303,
        )
    return show_form(request, user, db, now, form, errors, status_code)
