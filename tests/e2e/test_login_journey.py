"""US-01 as one journey over HTTP, against the running container."""

import os

import httpx2

BASE_URL = os.environ.get("BASE_URL", "http://localhost:8000")


def test_a_doctor_logs_in_reaches_only_their_dashboard_and_logs_out():
    with httpx2.Client(base_url=BASE_URL, timeout=10) as client:
        assert client.get("/doctor/dashboard").status_code == 401

        credentials = {"username": "doctor", "password": os.environ["SEED_PASSWORD"]}
        login = client.post("/login", data=credentials)
        assert login.headers["location"] == "/doctor/dashboard"

        assert client.get("/doctor/dashboard").status_code == 200
        assert client.get("/administrator/dashboard").status_code == 403

        client.post("/logout")
        assert client.get("/doctor/dashboard").status_code == 401
