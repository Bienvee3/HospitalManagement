"""What Prometheus reads from /metrics. No label or value may identify a person."""

import os
import time

from fastapi import APIRouter, Response
from fastapi.routing import APIRoute
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.database import database_is_available

REQUESTS = Counter("http_requests_total", "Answered requests", ["method", "route", "status"])
DURATION = Histogram(
    "http_request_duration_seconds",
    "Time to answer a request",
    ["method", "route"],
    # NFR-01 allows 2 seconds, so 2 is a limit of its own.
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10),
)
BUILD = Gauge("hospital_build_info", "Always 1. The label says which commit runs", ["version"])
BUILD.labels(os.environ.get("APP_VERSION", "dev")).set(1)
DATABASE = Gauge("hospital_database_up", "1 if the database answers, otherwise 0")
DATABASE.set_function(lambda: database_is_available())

# Docker and Prometheus ask for these all the time. They would hide what people do.
NOT_MEASURED = {"/health", "/metrics"}
# Prometheus sees a counter grow only if it saw it before. Without these zeros, the first
# double booking or the first error of a version would not appear in any chart.
FROM_ZERO = (303, 401, 403, 409, 500)
METHODS = {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"}

router = APIRouter(include_in_schema=False)


@router.get("/metrics")
def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


def start_at_zero(measured: APIRouter) -> None:
    for route in measured.routes:
        if isinstance(route, APIRoute) and route.path not in NOT_MEASURED:
            for method in route.methods:
                for status in FROM_ZERO:
                    REQUESTS.labels(method, route.path, status)


def route_of(scope: Scope) -> str:
    """The pattern of the route, never the address that was typed.

    An address can contain anything, and each new label value costs memory for good.
    """
    if route := scope.get("route"):
        return route.path
    return "/static" if scope["path"].startswith("/static/") else "unknown"


class MeasureRequests:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] in NOT_MEASURED:
            await self.app(scope, receive, send)
            return
        status = 500  # what the visitor gets if the application fails before answering

        async def remember_status(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
            await send(message)

        start = time.perf_counter()
        try:
            await self.app(scope, receive, remember_status)
        finally:
            method = scope["method"] if scope["method"] in METHODS else "other"
            route = route_of(scope)
            REQUESTS.labels(method, route, status).inc()
            DURATION.labels(method, route).observe(time.perf_counter() - start)
