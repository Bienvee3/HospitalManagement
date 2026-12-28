"""Create one demonstration account per role, with the password in SEED_PASSWORD.

Existing accounts are left alone, so running it again is safe.
"""

import os

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_engine
from app.models import Role, User
from app.passwords import hash_password


def seed(db: Session, password: str) -> list[str]:
    existing = set(db.scalars(select(User.username)))
    missing = [role for role in Role if role.value not in existing]
    db.add_all(
        User(username=role.value, password_hash=hash_password(password), role=role)
        for role in missing
    )
    db.commit()
    return [role.value for role in missing]


if __name__ == "__main__":
    if seed_password := os.environ.get("SEED_PASSWORD"):
        with Session(get_engine()) as session:
            print("Created accounts:", seed(session, seed_password) or "none")
    else:
        print("SEED_PASSWORD is empty: no demonstration accounts created")
