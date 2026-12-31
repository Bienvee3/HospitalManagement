import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from prometheus_client import REGISTRY

from app import database, metrics
from app.main import app

# Nothing listens on port 1, so connections are refused at once.
UNREACHABLE = "postgresql+psycopg://user:password@127.0.0.1:1/hospital"


@pytest.fixture(autouse=True)
def no_database(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", UNREACHABLE)
    database.get_engine.cache_clear()
    yield
    database.get_engine.cache_clear()


@pytest.fixture
def client():
    """A small application, so that the test decides what every route does."""
    small = FastAPI()
    small.add_middleware(metrics.MeasureRequests)
    small.include_router(metrics.router)

    @small.get("/patients/{number}")
    def patient(number: int) -> int:
        return number

    @small.get("/broken")
    def broken() -> None:
        raise RuntimeError("deliberate")

    return TestClient(small, raise_server_exceptions=False)


def value(name, **labels):
    return REGISTRY.get_sample_value(name, labels) or 0


def counted(method, route, status):
    return value("http_requests_total", method=method, route=route, status=status)


@pytest.mark.parametrize(
    ("method", "path", "labels"),
    [
        ("GET", "/patients/7", ("GET", "/patients/{number}", "200")),
        ("GET", "/patients/Marić", ("GET", "/patients/{number}", "422")),
        ("GET", "/broken", ("GET", "/broken", "500")),
        ("GET", "/wp-login.php", ("GET", "unknown", "404")),
        ("BREW", "/wp-login.php", ("other", "unknown", "404")),
    ],
)
def test_a_request_is_counted_by_route_and_status(client, method, path, labels):
    before = counted(*labels)

    client.request(method, path)

    assert counted(*labels) == before + 1


def test_the_duration_is_measured_with_the_limit_of_nfr_01(client):
    labels = {"method": "GET", "route": "/patients/{number}"}
    before = value("http_request_duration_seconds_bucket", le="2.0", **labels)

    client.get("/patients/7")

    assert value("http_request_duration_seconds_bucket", le="2.0", **labels) == before + 1


def test_the_address_itself_never_appears(client):
    client.get("/patients/Marić?name=Ivan")

    page = client.get("/metrics").text

    assert "Mari" not in page
    assert "Ivan" not in page


def test_monitoring_does_not_measure_itself(client):
    client.get("/metrics")

    assert 'route="/metrics"' not in client.get("/metrics").text


def test_what_seldom_happens_starts_at_zero():
    for status in ("303", "409", "500"):
        labels = {"method": "POST", "route": "/appointments", "status": status}
        assert REGISTRY.get_sample_value("http_requests_total", labels) == 0


@pytest.mark.parametrize(("available", "expected"), [(True, 1), (False, 0)])
def test_the_database_is_checked_at_every_reading(monkeypatch, available, expected):
    monkeypatch.setattr(metrics, "database_is_available", lambda: available)

    assert value("hospital_database_up") == expected


def test_the_application_serves_its_metrics_without_a_database():
    with TestClient(app) as client:
        client.get("/login")
        response = client.get("/metrics")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    assert 'http_requests_total{method="GET",route="/login",status="200"}' in response.text
    assert "hospital_database_up 0.0" in response.text
