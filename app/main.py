from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import (
    account_pages,
    appointment_pages,
    doctor_pages,
    health,
    metrics,
    pages,
    patient_pages,
    record_pages,
)
from app.database import get_engine


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    engine = get_engine()
    yield
    engine.dispose()


app = FastAPI(title="Hospital Management", lifespan=lifespan)
app.add_middleware(metrics.MeasureRequests)
app.include_router(health.router)
app.include_router(metrics.router)
for module in (
    pages,
    account_pages,
    doctor_pages,
    patient_pages,
    appointment_pages,
    record_pages,
):
    app.include_router(module.router)
    metrics.start_at_zero(module.router)
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")
for access_status in pages.ERROR_MESSAGES:
    app.add_exception_handler(access_status, pages.access_error)
