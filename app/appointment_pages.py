"""The calendar and the forms to book, change, and cancel, for receptionists and administrators."""

from datetime import date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from sqlalchemy import select

from app.appointments import (
    FILTER_MESSAGES,
    MAX_DAYS_AHEAD,
    MESSAGES,
    OUTDATED,
    SLOT_TAKEN,
    UPCOMING_LIMIT,
    CalendarFilter,
    NotBookable,
    NotChangeable,
    Outdated,
    SlotTaken,
    book,
    can_change,
    cancel,
    change,
    free_slots,
    list_appointments,
    read_booking,
    read_change,
    read_search,
    taken_slots,
    to_hospital_time,
    version_of,
)
from app.auth import Db, Now
from app.doctors import WEEKDAYS
from app.forms import Errors, SubmittedForm, field_errors
from app.models import Appointment, Doctor, Patient, User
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
templates.env.filters["version_of"] = version_of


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


def current_values(appointment: Appointment) -> dict[str, str]:
    return {
        "doctor_id": str(appointment.doctor_id),
        "day": str(hospital_date(appointment.starts_at)),
        "time": clock_time(appointment.starts_at),
        "reason": appointment.reason,
    }


def find_appointment(appointment_id: int, _: FrontDesk, db: Db) -> Appointment:
    fits_the_column = appointment_id < 2**31
    appointment = db.get(Appointment, appointment_id) if fits_the_column else None
    if appointment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return appointment


FoundAppointment = Annotated[Appointment, Depends(find_appointment)]


def open_calendar(appointment: Appointment, event: str) -> RedirectResponse:
    """The doctor's calendar of that day, with a message about what was done."""
    day = hospital_date(appointment.starts_at)
    return RedirectResponse(
        f"/appointments?doctor_id={appointment.doctor_id}&day={day}&{event}={appointment.id}", 303
    )


def show_appointment(
    request: Request,
    user: User,
    now: Now,
    appointment: Appointment,
    error: str | None = None,
) -> Response:
    """Asks before cancelling, or says why nobody can change the appointment any more."""
    changeable = can_change(appointment, now)
    return templates.TemplateResponse(
        request,
        "appointment_cancel.html",
        {"user": user, "appointment": appointment, "changeable": changeable, "error": error},
        status_code=status.HTTP_200_OK if changeable and not error else status.HTTP_409_CONFLICT,
    )


def show_form(
    request: Request,
    user: User,
    db: Db,
    now: Now,
    form: dict[str, str],
    errors: Errors | None = None,
    status_code: int = status.HTTP_200_OK,
    appointment: Appointment | None = None,
) -> Response:
    """First the doctor and the date. Once both are valid, the free times and the rest.

    To change an appointment, both steps start with its current values.
    """
    today = hospital_date(now)
    page = {
        "user": user,
        "form": current_values(appointment) | form if appointment else form,
        "appointment": appointment,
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
                taken = taken_slots(db, doctor.id, search.day, ignored=appointment)
                page |= {
                    "doctor": doctor,
                    "day": search.day,
                    "times": [
                        (clock_time(slot), clock_time(slot))
                        for slot in free_slots(doctor.availability, search.day, taken, now)
                    ],
                    "patients": [] if appointment else patient_options(db),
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
            "changeable": {row.id for row in rows if can_change(row, now)},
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
        return open_calendar(appointment, "booked")
    return show_form(request, user, db, now, form, errors, status_code)


@router.get("/appointments/{appointment_id:int}/change")
def change_form(
    request: Request, user: FrontDesk, db: Db, now: Now, appointment: FoundAppointment
) -> Response:
    if not can_change(appointment, now):
        return show_appointment(request, user, now, appointment)
    return show_form(request, user, db, now, dict(request.query_params), appointment=appointment)


@router.post("/appointments/{appointment_id:int}/change")
def submit_change(
    request: Request,
    user: FrontDesk,
    db: Db,
    now: Now,
    appointment: FoundAppointment,
    form: SubmittedForm,
) -> Response:
    try:
        change(db, appointment, read_change(form, hospital_date(now)), form.get("version"), now)
    except ValidationError as error:
        errors = field_errors(error, MESSAGES)
        status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    except NotBookable as error:
        errors = {error.field: MESSAGES[error.field]}
        status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    except SlotTaken:
        errors = {"time": SLOT_TAKEN}
        status_code = status.HTTP_409_CONFLICT
    except Outdated:
        errors = {"version": OUTDATED}
        status_code = status.HTTP_409_CONFLICT
    except NotChangeable:
        return show_appointment(request, user, now, appointment)
    else:
        return open_calendar(appointment, "changed")
    return show_form(request, user, db, now, form, errors, status_code, appointment)


@router.get("/appointments/{appointment_id:int}/cancel")
def cancel_form(
    request: Request, user: FrontDesk, now: Now, appointment: FoundAppointment
) -> Response:
    return show_appointment(request, user, now, appointment)


@router.post("/appointments/{appointment_id:int}/cancel")
def submit_cancellation(
    request: Request,
    user: FrontDesk,
    db: Db,
    now: Now,
    appointment: FoundAppointment,
    form: SubmittedForm,
) -> Response:
    try:
        cancel(db, appointment, form.get("version"), now)
    except NotChangeable:
        return show_appointment(request, user, now, appointment)
    except Outdated:
        return show_appointment(request, user, now, appointment, OUTDATED)
    return open_calendar(appointment, "cancelled")
