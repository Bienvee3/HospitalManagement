"""The list of doctors and the registration form, for administrators only."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import joinedload, selectinload

from app.auth import Db, require_role
from app.doctors import (
    DUPLICATE_EMAIL,
    MESSAGES,
    SPECIALISATIONS,
    UNKNOWN_ACCOUNT,
    WEEKDAYS,
    AccountNotFree,
    available_accounts,
    link_account,
    read_details,
    register_doctor,
)
from app.forms import AlreadyRegistered, Errors, SubmittedForm, field_errors
from app.models import Doctor, Role, User
from app.pages import templates
from app.submissions import submission_key

router = APIRouter(include_in_schema=False)
Administrator = Annotated[User, Depends(require_role(Role.ADMINISTRATOR))]


def show_form(
    request: Request,
    user: User,
    form: dict[str, str] | None = None,
    errors: Errors | None = None,
    status_code: int = status.HTTP_200_OK,
) -> Response:
    return templates.TemplateResponse(
        request,
        "doctor_form.html",
        {
            "user": user,
            "form": form or {},
            "errors": errors or {},
            "specialisations": SPECIALISATIONS,
            "weekdays": WEEKDAYS,
        },
        status_code=status_code,
    )


@router.get("/doctors")
def doctors(
    request: Request,
    user: Administrator,
    db: Db,
    registered: int | None = None,
    account: int | None = None,
) -> Response:
    rows = db.scalars(
        select(Doctor)
        .options(selectinload(Doctor.availability), joinedload(Doctor.account))
        .order_by(Doctor.full_name, Doctor.id)
    ).all()
    return templates.TemplateResponse(
        request,
        "doctors.html",
        {
            "user": user,
            "doctors": rows,
            "registered": registered,
            "account": account,
            "weekdays": WEEKDAYS,
        },
    )


@router.get("/doctors/new")
def doctor_form(request: Request, user: Administrator) -> Response:
    return show_form(request, user)


@router.post("/doctors")
def submit_doctor(request: Request, user: Administrator, db: Db, form: SubmittedForm) -> Response:
    try:
        doctor = register_doctor(db, read_details(form), submission_key(form))
    except ValidationError as error:
        errors = field_errors(error, MESSAGES)
        return show_form(request, user, form, errors, status.HTTP_422_UNPROCESSABLE_CONTENT)
    except AlreadyRegistered:
        errors = {"email": DUPLICATE_EMAIL}
        return show_form(request, user, form, errors, status.HTTP_409_CONFLICT)
    return RedirectResponse(f"/doctors?registered={doctor.id}", 303)


def find_doctor(doctor_id: int, _: Administrator, db: Db) -> Doctor:
    doctor = db.get(Doctor, doctor_id) if doctor_id < 2**31 else None
    if doctor is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return doctor


FoundDoctor = Annotated[Doctor, Depends(find_doctor)]


def show_account(
    request: Request, user: User, db: Db, doctor: Doctor, error: str | None = None
) -> Response:
    return templates.TemplateResponse(
        request,
        "doctor_account.html",
        {
            "user": user,
            "doctor": doctor,
            "accounts": [(row.username,) * 2 for row in available_accounts(db, doctor)],
            "form": {"username": doctor.account.username if doctor.account else ""},
            "errors": {"username": error} if error else {},
        },
        status_code=status.HTTP_409_CONFLICT if error else status.HTTP_200_OK,
    )


@router.get("/doctors/{doctor_id:int}/account")
def account_form(request: Request, user: Administrator, db: Db, doctor: FoundDoctor) -> Response:
    return show_account(request, user, db, doctor)


@router.post("/doctors/{doctor_id:int}/account")
def submit_account(
    request: Request, user: Administrator, db: Db, doctor: FoundDoctor, form: SubmittedForm
) -> Response:
    try:
        link_account(db, doctor, form.get("username", ""))
    except AccountNotFree:
        return show_account(request, user, db, doctor, UNKNOWN_ACCOUNT)
    return RedirectResponse(f"/doctors?account={doctor.id}", 303)
