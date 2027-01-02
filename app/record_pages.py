"""The doctor's pages: consultations, the form to record one, histories, and the CSV file."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from pydantic import ValidationError

from app.auth import Db, Now, require_role
from app.forms import Errors, SubmittedForm, field_errors
from app.models import Appointment, Doctor, Role, User
from app.pages import templates
from app.patients import hospital_date
from app.records import (
    MESSAGES,
    RECENT_LIMIT,
    NotRecordable,
    appointments_to_record,
    can_record,
    doctor_of,
    find_own_patient,
    history_of,
    read_record,
    record_consultation,
    records_by,
    to_csv,
)

router = APIRouter(include_in_schema=False)
DoctorUser = Annotated[User, Depends(require_role(Role.DOCTOR))]
# A shared computer must not show clinical data from its cache after the doctor logs out.
NOT_STORED = {"Cache-Control": "no-store"}


def find_profile(user: DoctorUser, db: Db) -> Doctor:
    doctor = doctor_of(db, user)
    if doctor is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return doctor


Profile = Annotated[Doctor, Depends(find_profile)]


def find_own_appointment(appointment_id: int, doctor: Profile, db: Db) -> Appointment:
    """404 for another doctor's appointment too, so the answer does not reveal that it exists."""
    appointment = db.get(Appointment, appointment_id) if appointment_id < 2**31 else None
    if appointment is None or appointment.doctor_id != doctor.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return appointment


OwnAppointment = Annotated[Appointment, Depends(find_own_appointment)]


def show_form(
    request: Request,
    user: User,
    now: Now,
    appointment: Appointment,
    form: dict[str, str] | None = None,
    errors: Errors | None = None,
) -> Response:
    """The form, or why the consultation cannot be recorded."""
    recordable = can_record(appointment, now)
    booked = hospital_date(appointment.starts_at)
    if not recordable:
        status_code = status.HTTP_409_CONFLICT
    else:
        status_code = status.HTTP_422_UNPROCESSABLE_CONTENT if errors else status.HTTP_200_OK
    return templates.TemplateResponse(
        request,
        "record_form.html",
        {
            "user": user,
            "appointment": appointment,
            "recordable": recordable,
            "form": form or {"visit_date": booked},
            "errors": errors or {},
            "booked": booked,
            "today": hospital_date(now),
        },
        status_code=status_code,
    )


@router.get("/consultations")
def consultations(
    request: Request, user: DoctorUser, db: Db, now: Now, recorded: int | None = None
) -> Response:
    doctor = doctor_of(db, user)
    return templates.TemplateResponse(
        request,
        "consultations.html",
        {
            "user": user,
            "doctor": doctor,
            "to_record": appointments_to_record(db, doctor, hospital_date(now)) if doctor else [],
            "records": records_by(db, doctor, RECENT_LIMIT) if doctor else [],
            "limit": RECENT_LIMIT,
            "recorded": recorded,
        },
        headers=NOT_STORED,
    )


@router.get("/consultations.csv")
def export(doctor: Profile, db: Db, now: Now) -> Response:
    today = hospital_date(now)
    return Response(
        to_csv(records_by(db, doctor)),
        media_type="text/csv; charset=utf-8",
        headers=NOT_STORED
        | {"Content-Disposition": f'attachment; filename="consultations-{today}.csv"'},
    )


@router.get("/appointments/{appointment_id:int}/record")
def record_form(
    request: Request, user: DoctorUser, now: Now, appointment: OwnAppointment
) -> Response:
    return show_form(request, user, now, appointment)


@router.post("/appointments/{appointment_id:int}/record")
def submit_record(
    request: Request,
    user: DoctorUser,
    doctor: Profile,
    db: Db,
    now: Now,
    appointment: OwnAppointment,
    form: SubmittedForm,
) -> Response:
    booked = hospital_date(appointment.starts_at)
    try:
        details = read_record(form, booked, hospital_date(now))
        record_consultation(db, appointment, doctor, user, details, now)
    except ValidationError as error:
        return show_form(request, user, now, appointment, form, field_errors(error, MESSAGES))
    except NotRecordable:
        return show_form(request, user, now, appointment)
    return RedirectResponse(f"/consultations?recorded={appointment.id}", 303)


@router.get("/patients/{patient_id:int}/history")
def history(
    request: Request, user: DoctorUser, doctor: Profile, db: Db, patient_id: int
) -> Response:
    patient = find_own_patient(db, doctor, patient_id) if patient_id < 2**31 else None
    if patient is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return templates.TemplateResponse(
        request,
        "history.html",
        {"user": user, "patient": patient, "records": history_of(db, patient)},
        headers=NOT_STORED,
    )
