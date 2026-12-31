"""The patient list, its search, and the registration form, for the front desk."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import RedirectResponse
from pydantic import ValidationError

from app.auth import Db, Now, require_role
from app.forms import AlreadyRegistered, Errors, SubmittedForm, field_errors
from app.models import Patient, Role, User
from app.pages import templates
from app.patients import (
    DUPLICATE_NATIONAL_ID,
    MESSAGES,
    SEARCH_LIMIT,
    SEARCH_MESSAGES,
    PatientRecord,
    PatientSearch,
    hospital_date,
    latest_patients,
    read_details,
    register_patient,
    search_patients,
)
from app.submissions import submission_key

router = APIRouter()
FrontDesk = Annotated[User, Depends(require_role(Role.RECEPTIONIST, Role.ADMINISTRATOR))]


def show_form(
    request: Request,
    user: User,
    now: Now,
    form: dict[str, str] | None = None,
    errors: Errors | None = None,
    status_code: int = status.HTTP_200_OK,
) -> Response:
    return templates.TemplateResponse(
        request,
        "patient_form.html",
        {"user": user, "form": form or {}, "errors": errors or {}, "today": hospital_date(now)},
        status_code=status_code,
    )


@router.get("/api/patients", response_model=list[PatientRecord])
def patients_api(user: FrontDesk, db: Db) -> list[Patient]:
    """The 50 patients registered last, newest first."""
    return latest_patients(db)


@router.get("/patients", include_in_schema=False)
def patients(request: Request, user: FrontDesk, db: Db, registered: int | None = None) -> Response:
    return templates.TemplateResponse(
        request,
        "patients.html",
        {
            "user": user,
            "patients": latest_patients(db),
            "registered": registered,
            "form": {},
            "errors": {},
        },
    )


@router.post("/patients/search", include_in_schema=False)
def find_patients(request: Request, user: FrontDesk, db: Db, form: SubmittedForm) -> Response:
    """A POST, because an address with a patient's name would stay in the access log."""
    errors: Errors = {}
    found = []
    try:
        term = PatientSearch.model_validate(form).search
    except ValidationError as error:
        term = None
        errors = field_errors(error, SEARCH_MESSAGES)
    else:
        found = search_patients(db, term)
    return templates.TemplateResponse(
        request,
        "patients.html",
        {
            "user": user,
            "patients": found,
            "form": form,
            "errors": errors,
            "term": term,
            "limit": SEARCH_LIMIT,
        },
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT if errors else status.HTTP_200_OK,
    )


@router.get("/patients/search", include_in_schema=False)
def leave_search(user: FrontDesk) -> RedirectResponse:
    """Opening the address of the results without a search shows the list."""
    return RedirectResponse("/patients", 303)


@router.get("/patients/new", include_in_schema=False)
def patient_form(request: Request, user: FrontDesk, now: Now) -> Response:
    return show_form(request, user, now)


@router.post("/patients", include_in_schema=False)
def submit_patient(
    request: Request, user: FrontDesk, db: Db, now: Now, form: SubmittedForm
) -> Response:
    try:
        patient = register_patient(db, read_details(form, hospital_date(now)), submission_key(form))
    except ValidationError as error:
        errors = field_errors(error, MESSAGES)
        return show_form(request, user, now, form, errors, status.HTTP_422_UNPROCESSABLE_CONTENT)
    except AlreadyRegistered:
        errors = {"national_id": DUPLICATE_NATIONAL_ID}
        return show_form(request, user, now, form, errors, status.HTTP_409_CONFLICT)
    return RedirectResponse(f"/patients?registered={patient.id}", 303)
