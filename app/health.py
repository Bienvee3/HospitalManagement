import os
import time
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel

from app.database import database_is_available

router = APIRouter()
started_at = time.monotonic()


class Health(BaseModel):
    status: str
    version: str
    uptime_seconds: int
    database: str


@router.get("/health", responses={503: {"model": Health}})
def health(
    response: Response,
    database_available: Annotated[bool, Depends(database_is_available)],
) -> Health:
    """Report whether this instance can serve requests, including its database."""
    if not database_available:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return Health(
        status="ok" if database_available else "unavailable",
        version=os.environ.get("APP_VERSION", "dev"),
        uptime_seconds=int(time.monotonic() - started_at),
        database="ok" if database_available else "unreachable",
    )
