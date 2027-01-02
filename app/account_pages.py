"""The list of login accounts, and the forms to create one and change its role."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from pydantic import ValidationError
from sqlalchemy import select

from app.accounts import (
    DUPLICATE_USERNAME,
    MESSAGES,
    MIN_PASSWORD_LENGTH,
    NotAdministrator,
    RoleNotChangeable,
    change_role,
    create_account,
    why_role_is_fixed,
    without_passwords,
)
from app.auth import Db
from app.doctor_pages import Administrator
from app.forms import AlreadyRegistered, Errors, SubmittedForm, field_errors
from app.models import Doctor, Role, User
from app.pages import templates

router = APIRouter(include_in_schema=False)
ROLES = [(role.value, role.value.capitalize()) for role in Role]


def show_form(
    request: Request,
    user: User,
    form: dict[str, str] | None = None,
    errors: Errors | None = None,
    status_code: int = status.HTTP_200_OK,
) -> Response:
    """After a mistake, the passwords have to be typed again: a page never contains them."""
    return templates.TemplateResponse(
        request,
        "account_form.html",
        {
            "user": user,
            "form": without_passwords(form or {}),
            "errors": errors or {},
            "roles": ROLES,
            "min_length": MIN_PASSWORD_LENGTH,
        },
        status_code=status_code,
    )


@router.get("/accounts")
def accounts(
    request: Request,
    user: Administrator,
    db: Db,
    created: int | None = None,
    changed: int | None = None,
) -> Response:
    rows = db.execute(
        select(User, Doctor.full_name)
        .outerjoin(Doctor, Doctor.user_id == User.id)
        .order_by(User.username)
    ).all()
    return templates.TemplateResponse(
        request,
        "accounts.html",
        {"user": user, "accounts": rows, "created": created, "changed": changed},
    )


@router.get("/accounts/new")
def account_form(request: Request, user: Administrator) -> Response:
    return show_form(request, user)


@router.post("/accounts")
def submit_account(request: Request, user: Administrator, db: Db, form: SubmittedForm) -> Response:
    try:
        account = create_account(db, form)
    except ValidationError as error:
        errors = field_errors(error, MESSAGES)
        return show_form(request, user, form, errors, status.HTTP_422_UNPROCESSABLE_CONTENT)
    except AlreadyRegistered:
        errors = {"username": DUPLICATE_USERNAME}
        return show_form(request, user, form, errors, status.HTTP_409_CONFLICT)
    return RedirectResponse(f"/accounts?created={account.id}", 303)


def find_account(account_id: int, _: Administrator, db: Db) -> User:
    account = db.get(User, account_id) if account_id < 2**31 else None
    if account is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    return account


FoundAccount = Annotated[User, Depends(find_account)]


def show_role(
    request: Request, user: User, db: Db, account: User, errors: Errors | None = None
) -> Response:
    """The form, or why the role cannot be changed."""
    obstacle = why_role_is_fixed(db, user, account)
    if obstacle:
        status_code = status.HTTP_409_CONFLICT
    else:
        status_code = status.HTTP_422_UNPROCESSABLE_CONTENT if errors else status.HTTP_200_OK
    return templates.TemplateResponse(
        request,
        "account_role.html",
        {
            "user": user,
            "account": account,
            "obstacle": obstacle,
            "roles": ROLES,
            "form": {"role": account.role},
            "errors": errors or {},
        },
        status_code=status_code,
    )


@router.get("/accounts/{account_id:int}/role")
def role_form(request: Request, user: Administrator, db: Db, account: FoundAccount) -> Response:
    return show_role(request, user, db, account)


@router.post("/accounts/{account_id:int}/role")
def submit_role(
    request: Request, user: Administrator, db: Db, account: FoundAccount, form: SubmittedForm
) -> Response:
    if form.get("role") not in list(Role):
        return show_role(request, user, db, account, {"role": MESSAGES["role"]})
    try:
        change_role(db, user, account, Role(form["role"]))
    except NotAdministrator as error:
        raise HTTPException(status.HTTP_403_FORBIDDEN) from error
    except RoleNotChangeable:
        return show_role(request, user, db, account)
    return RedirectResponse(f"/accounts?changed={account.id}", 303)
