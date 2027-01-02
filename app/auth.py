"""Who is making the request, and may their role do this?"""

import hashlib
import secrets
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Role, User, UserSession
from app.passwords import hash_password, verify_password

SESSION_COOKIE = "session"
SESSION_LIFETIME = timedelta(hours=8)  # one working shift


def get_now() -> datetime:
    """The clock. Tests replace this dependency instead of waiting."""
    return datetime.now(UTC)


Db = Annotated[Session, Depends(get_db)]
Now = Annotated[datetime, Depends(get_now)]
SessionToken = Annotated[str | None, Cookie(alias=SESSION_COOKIE)]


@lru_cache
def _unknown_user_hash() -> str:
    return hash_password(secrets.token_hex())


def normalise_username(value: str) -> str:
    """Capitals do not matter, because a phone starts a word with one."""
    return value.strip().lower()


def authenticate(db: Session, username: str, password: str) -> User | None:
    user = db.scalar(select(User).where(User.username == normalise_username(username)))
    # Hash even for an unknown user, so response time does not reveal which names exist.
    password_hash = user.password_hash if user else _unknown_user_hash()
    password_matches = verify_password(password, password_hash)
    return user if user and user.is_active and password_matches else None


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(db: Session, user: User, now: datetime) -> str:
    """Return the cookie value of a new session. Only its hash is stored."""
    token = secrets.token_urlsafe(32)
    db.execute(
        delete(UserSession).where(UserSession.user_id == user.id, UserSession.expires_at <= now)
    )
    db.add(
        UserSession(token_hash=_digest(token), user_id=user.id, expires_at=now + SESSION_LIFETIME)
    )
    db.commit()
    return token


def end_session(db: Session, token: str) -> None:
    db.execute(delete(UserSession).where(UserSession.token_hash == _digest(token)))
    db.commit()


def is_usable(session: UserSession, now: datetime) -> bool:
    return session.user.is_active and now < session.expires_at


def get_optional_user(db: Db, now: Now, token: SessionToken = None) -> User | None:
    session = db.get(UserSession, _digest(token)) if token else None
    return session.user if session and is_usable(session, now) else None


OptionalUser = Annotated[User | None, Depends(get_optional_user)]


def get_current_user(user: OptionalUser) -> User:
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED)
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_role(*allowed: Role) -> Callable[[User], User]:
    def check(user: CurrentUser) -> User:
        if user.role not in allowed:
            raise HTTPException(status.HTTP_403_FORBIDDEN)
        return user

    return check
