"""Login, logout, and one dashboard per role."""

from pathlib import Path
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, Form, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from app.auth import (
    SESSION_COOKIE,
    SESSION_LIFETIME,
    Db,
    Now,
    OptionalUser,
    SessionToken,
    authenticate,
    end_session,
    require_role,
    start_session,
)
from app.models import Role, User

router = APIRouter(include_in_schema=False)
templates = Jinja2Templates(Path(__file__).parent / "templates")

# Tells one opened form from another. See app/submissions.py.
templates.env.globals["new_form_id"] = lambda: uuid4().hex

# The pages each role may open. The pages themselves enforce it with require_role.
templates.env.globals["TOOLS"] = {
    Role.ADMINISTRATOR: {
        "/appointments": "Appointments",
        "/patients": "Patients",
        "/doctors": "Doctors",
        "/accounts": "Accounts",
    },
    Role.RECEPTIONIST: {"/appointments": "Appointments", "/patients": "Patients"},
    Role.DOCTOR: {"/consultations": "Consultations"},
}

ERROR_MESSAGES = {
    status.HTTP_401_UNAUTHORIZED: "Log in to continue",
    status.HTTP_403_FORBIDDEN: "Your role does not have access to this page",
    status.HTTP_404_NOT_FOUND: "This page does not exist",
}


def dashboard_path(role: Role) -> str:
    return f"/{role}/dashboard"


def access_error(request: Request, error: HTTPException) -> Response:
    """Show 401, 403, and 404 as a page. After a 401, the browser moves on to the login form."""
    headers = {"Refresh": "0; url=/login"} if error.status_code == 401 else None
    return templates.TemplateResponse(
        request,
        "error.html",
        {"message": ERROR_MESSAGES[error.status_code]},
        status_code=error.status_code,
        headers=headers,
    )


@router.get("/")
def home(user: OptionalUser) -> RedirectResponse:
    return RedirectResponse(dashboard_path(user.role) if user else "/login", 303)


@router.get("/login")
def login_form(request: Request) -> Response:
    return templates.TemplateResponse(request, "login.html")


@router.post("/login")
def login(
    request: Request,
    db: Db,
    now: Now,
    username: Annotated[str, Form()] = "",
    password: Annotated[str, Form()] = "",
) -> Response:
    user = authenticate(db, username, password)
    if user is None:
        return templates.TemplateResponse(
            request,
            "login.html",
            {"error": "Incorrect username or password", "username": username},
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    response = RedirectResponse(dashboard_path(user.role), 303)
    response.set_cookie(
        SESSION_COOKIE,
        start_session(db, user, now),
        max_age=int(SESSION_LIFETIME.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
    )
    return response


@router.post("/logout")
def logout(db: Db, token: SessionToken = None) -> RedirectResponse:
    if token:
        end_session(db, token)
    response = RedirectResponse("/login", 303)
    response.delete_cookie(SESSION_COOKIE)
    return response


def add_dashboard(role: Role) -> None:
    @router.get(dashboard_path(role))
    def dashboard(request: Request, user: Annotated[User, Depends(require_role(role))]) -> Response:
        return templates.TemplateResponse(request, "dashboard.html", {"user": user})


for each_role in Role:
    add_dashboard(each_role)
