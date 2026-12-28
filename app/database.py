import os
from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session


@lru_cache
def get_engine() -> Engine:
    """Create the engine once. A missing DATABASE_URL raises KeyError at startup."""
    return create_engine(
        os.environ["DATABASE_URL"],
        pool_pre_ping=True,
        connect_args={"connect_timeout": 2},
    )


def get_db() -> Iterator[Session]:
    with Session(get_engine()) as db:
        yield db


def database_is_available() -> bool:
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return False
    return True
