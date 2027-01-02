"""US-10: the rules for creating a login account and changing its role."""

from collections.abc import Mapping
from typing import Annotated

from pydantic import AfterValidator, BaseModel, BeforeValidator, StringConstraints, ValidationInfo
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth import normalise_username
from app.forms import AlreadyRegistered
from app.models import Doctor, Role, User
from app.passwords import MAX_BYTES, hash_password, verify_password
from app.submissions import save_once, submission_key

MIN_PASSWORD_LENGTH = 12
PASSWORD_FIELDS = {"password", "repeated"}
MESSAGES = {
    "username": "Enter 3 to 50 characters: letters from a to z, digits, dots, hyphens, "
    "or underscores. The first one is a letter",
    "role": "Choose a role from the list",
    "password": f"Enter {MIN_PASSWORD_LENGTH} to {MAX_BYTES} characters. "
    "A letter with an accent counts as two",
    "repeated": "Enter the same password again",
}
DUPLICATE_USERNAME = "Another account already has this username"
OWN_ROLE = "It is your own account. Another administrator has to change it"


def require_usable_length(value: str) -> str:
    if len(value) < MIN_PASSWORD_LENGTH or len(value.encode()) > MAX_BYTES:
        raise ValueError("too short or too long")
    return value


def require_same_password(value: str, info: ValidationInfo) -> str:
    """Nobody sees what they type, so a mistake would leave an account that nobody can use."""
    if value != info.data.get("password", value):  # an invalid password has its own message
        raise ValueError("the passwords differ")
    return value


class AccountDetails(BaseModel):
    username: Annotated[
        str,
        BeforeValidator(normalise_username),
        StringConstraints(pattern=r"^[a-z][a-z0-9._-]{2,49}$"),
    ]
    role: Role
    password: Annotated[
        str,
        StringConstraints(pattern=r"^[^\x00-\x1f\x7f]+$"),
        AfterValidator(require_usable_length),
    ]
    repeated: Annotated[str, AfterValidator(require_same_password)]


class RoleNotChangeable(Exception):
    """The account is the administrator's own, or a doctor still uses it."""


class NotAdministrator(Exception):
    """Somebody else changed the role of this administrator a moment before."""


def without_passwords(form: Mapping[str, str]) -> dict[str, str]:
    return {name: value for name, value in form.items() if name not in PASSWORD_FIELDS}


def create_account(db: Session, form: Mapping[str, str]) -> User:
    """Save the account. The same form sent twice creates one."""
    details = AccountDetails.model_validate(form)
    account = User(
        username=details.username,
        role=details.role,
        password_hash=hash_password(details.password),
    )
    # The key is a fast hash, which must not contain a password. So the password of an
    # account that this form saved before is compared here.
    saved = save_once(db, account, submission_key(without_passwords(form)), AlreadyRegistered)
    if saved is not account and not verify_password(details.password, saved.password_hash):
        raise AlreadyRegistered
    return saved


def why_role_is_fixed(db: Session, administrator: User, account: User) -> str | None:
    """Nobody changes their own role, so there is always an administrator left."""
    if account.id == administrator.id:
        return OWN_ROLE
    doctor = db.scalar(select(Doctor).where(Doctor.user_id == account.id))
    if doctor:
        return f"{doctor.full_name} logs in with it. Take it away from the doctor first"
    return None


def change_role(db: Session, administrator: User, account: User, role: Role) -> None:
    """The new role counts from the next request on, because every request reads it."""
    # Both rows are locked, so two administrators cannot take the role from each other,
    # and nobody gives the account to a doctor meanwhile. The order avoids a deadlock.
    db.scalars(
        select(User)
        .where(User.id.in_([administrator.id, account.id]))
        .order_by(User.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    if administrator.role != Role.ADMINISTRATOR:
        raise NotAdministrator
    if why_role_is_fixed(db, administrator, account):
        raise RoleNotChangeable
    account.role = role
    db.commit()
