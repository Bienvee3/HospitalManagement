from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app import appointment_pages, doctor_pages, health, pages, patient_pages
from app.database import get_engine


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    engine = get_engine()
    yield
    engine.dispose()


app = FastAPI(title="Hospital Management", lifespan=lifespan)
app.include_router(health.router)
app.include_router(pages.router)
app.include_router(doctor_pages.router)
app.include_router(patient_pages.router)
app.include_router(appointment_pages.router)
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")
for access_status in pages.ERROR_MESSAGES:
    app.add_exception_handler(access_status, pages.access_error)
