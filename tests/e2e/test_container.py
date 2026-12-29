"""Black-box test of a running container. It knows only the URL."""

import os

import httpx2

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8000")


def test_the_running_container_is_healthy_and_reports_its_version():
    response = httpx2.get(f"{BASE_URL}/health", timeout=10)

    assert response.status_code == 200
    body = response.json()
    assert body["database"] == "ok"
    assert body["version"] == os.environ.get("EXPECTED_VERSION", "dev")
