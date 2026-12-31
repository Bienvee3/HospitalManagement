"""The list of doctors and the registration form, for administrators only."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.auth import Db, require_role
from app.doctors import (
    DUPLICATE_EMAIL,
    MESSAGES,
    SPECIALISATIONS,
    WEEKDAYS,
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
    request: Request, user: Administrator, db: Db, registered: int | None = None
) -> Response:
    rows = db.scalars(
        select(Doctor)
        .options(selectinload(Doctor.availability))
        .order_by(Doctor.full_name, Doctor.id)
    ).all()
    return templates.TemplateResponse(
        request,
        "doctors.html",
        {"user": user, "doctors": rows, "registered": registered, "weekdays": WEEKDAYS},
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
