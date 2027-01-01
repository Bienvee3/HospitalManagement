"""Prometheus and Grafana, running, with the application of `docker compose up`.

They know only the addresses. Run them after some traffic, such as the end-to-end tests.
"""

import json
import os
import re
import time
from pathlib import Path

import httpx2
import pytest

PROMETHEUS = os.environ.get("PROMETHEUS_URL", "http://localhost:9090")
GRAFANA = os.environ.get("GRAFANA_URL", "http://localhost:3000")
DASHBOARD = json.loads(
    (Path(__file__).parents[2] / "monitoring/grafana/dashboards/hospital.json").read_text("utf-8")
)
QUERIES = [
    pytest.param(target["expr"], id=f"{panel['title']}-{target['refId']}")
    for panel in DASHBOARD["panels"]
    for target in panel.get("targets", [])
]
VALUES = {"$environment": "local", "$__range": "10m", "$__rate_interval": "1m"}


def ask(expression):
    response = httpx2.get(f"{PROMETHEUS}/api/v1/query", params={"query": expression}, timeout=10)
    assert response.status_code == 200, response.text
    return response.json()["data"]["result"]


@pytest.fixture(scope="module", autouse=True)
def two_readings():
    """A rate needs two readings of the application, which happen every 15 seconds."""
    for _ in range(45):
        found = ask('count_over_time(http_requests_total{environment="local"}[1m]) >= 2')
        if found:
            return
        time.sleep(1)
    pytest.fail("Prometheus has not read the metrics of the application twice")


def test_prometheus_reads_the_application():
    [target] = ask('up{environment="local"}')

    assert target["value"][1] == "1"


def test_prometheus_has_loaded_the_alerts():
    groups = httpx2.get(f"{PROMETHEUS}/api/v1/rules", timeout=10).json()["data"]["groups"]
    rules = {rule["name"]: rule["health"] for group in groups for rule in group["rules"]}

    assert set(rules) == {"ApplicationDown", "DatabaseDown", "ManyErrors", "SlowAnswers"}


@pytest.mark.parametrize("expression", QUERIES)
def test_every_query_of_the_dashboard_has_an_answer(expression):
    for variable, value in VALUES.items():
        expression = expression.replace(variable, value)
    assert not re.search(r"\$[a-z_]", expression)

    result = ask(expression)

    # No alert is the normal situation. Everything else must have something to show.
    assert result or expression.startswith("ALERTS")


def test_grafana_shows_the_dashboard_of_the_repository_without_an_account():
    response = httpx2.get(f"{GRAFANA}/api/dashboards/uid/hospital", timeout=10)

    assert response.status_code == 200
    shown = response.json()["dashboard"]
    assert [panel["title"] for panel in shown["panels"]] == [
        panel["title"] for panel in DASHBOARD["panels"]
    ]


def test_grafana_can_ask_prometheus():
    query = {"refId": "A", "expr": "up", "instant": True, "datasource": {"uid": "prometheus"}}
    response = httpx2.post(
        f"{GRAFANA}/api/ds/query",
        json={"queries": [query], "from": "now-5m", "to": "now"},
        timeout=10,
    )

    assert response.status_code == 200
    assert response.json()["results"]["A"]["frames"]


def test_nobody_can_change_the_dashboard():
    response = httpx2.delete(f"{GRAFANA}/api/dashboards/uid/hospital", timeout=10)

    assert response.status_code in (401, 403)
