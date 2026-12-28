from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import health
from app.database import get_engine


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    engine = get_engine()
    yield
    engine.dispose()


app = FastAPI(title="Hospital Management", lifespan=lifespan)
app.include_router(health.router)
