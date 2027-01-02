# Monitoring

Prometheus reads numbers from each environment every 15 seconds and keeps them for 30 days.
Grafana draws them. Why these tools were chosen is in the
[README](../README.md#15-monitoring-and-observability-report).

```mermaid
flowchart LR
  P[Prometheus] -->|every 15 s| A["production /metrics"]
  P --> B["test /metrics"]
  P --> C["local /metrics"]
  R[alerts.yml] --> P
  G[Grafana] -->|queries| P
  D[hospital.json] --> G
```

## Start and stop

```bash
docker compose -f monitoring/compose.yml up -d --wait
docker compose -f monitoring/compose.yml down       # with -v, the history is deleted too
```

- **Dashboard:** <http://localhost:3000>. Choose the environment and the period at the top.
- **Alerts and free queries:** <http://localhost:9090>.

Both open only on this computer. Grafana has **no account and no password**: whoever can open
it may look, and nobody can change it. The dashboard is
[a file](../monitoring/grafana/dashboards/hospital.json), so a change goes through a pull
request like any other.

It is a separate Compose project. It keeps running during a deployment, which is when it is
needed most, and stopping it does not touch the application.

**On Linux,** a container cannot reach a port that listens only on `127.0.0.1`. Forward it, as
the [pipeline](../.github/workflows/ci.yml) does. Docker Desktop needs nothing.

## What is measured

| Metric | Labels | Answers |
| :--- | :--- | :--- |
| `up` (from Prometheus) | `environment` | Does the application answer? |
| `hospital_database_up` | – | Does the application reach its database? |
| `http_requests_total` | `method`, `route`, `status` | How much is it used, and how much fails? |
| `http_request_duration_seconds` | `method`, `route` | How long does an answer take? |
| `hospital_build_info` | `version` | Which commit is running? |
| `process_*` | – | Memory, processor, and start time |

The figures about the hospital come from the same counter. A refused double booking is a
`POST /appointments` with status 409; a clash while changing an appointment is counted under
its own route, where 409 can also mean that the page was out of date. A failed
login is a `POST /login` with 401.

Decisions in [`app/metrics.py`](../app/metrics.py):

- **Nothing identifies a person.** The label is the pattern of the route, such as
  `/patients`, never the address or what was typed. An unknown address is counted as
  `unknown`, so a stranger cannot fill the memory with invented ones.
- **Rare answers start at zero.** Prometheus only sees a counter grow if it saw it before, so
  the first error after a deployment would be missing from every chart.
- **Health checks are not counted.** Docker asks every 10 seconds and would hide real use.
- **2 seconds is a limit of the histogram,** because NFR-01 is written with that number.
- **`/metrics` answers without a database.** That is when it is needed.
- **`/metrics` needs no login,** like `/health`. The ports listen only on this computer. Behind
  a public address, the proxy would have to block it.

A reading takes about 15 ms.

## Alerts

| Alert | Condition | Why |
| :--- | :--- | :--- |
| `ApplicationDown` | No answer for 1 minute | A deployment interrupts for about 2 seconds, so it raises none |
| `DatabaseDown` | The application answers but its database does not, for 1 minute | The page opens and everything else fails |
| `ManyErrors` | Over 1% of the answers of the last 5 minutes are 5xx, for 2 minutes | The ten requests of the [smoke test](deployment.md) do not see one fault in a hundred |
| `SlowAnswers` | 5% of the requests take over 2 seconds, for 5 minutes | NFR-01 |

A refusal (4xx) is not an error: the application did its job. The local environment raises no
alert, because it is often stopped. The rules are in
[`alerts.yml`](../monitoring/alerts.yml), and each says what to do first.

## Rehearsal

On 31 December 2026, a copy of the application received continuous requests from a script and
from the UI tests, and its database was stopped.

![Dashboard during the failure: the application is up, the database is down, 4.88% of the requests fail, and the alert DatabaseDown is firing](images/monitoring-database-down.jpg)

| Time | What was seen |
| :--- | :--- |
| 21:35:20 | The database stops |
| 21:35:38 | Prometheus notices, and `DatabaseDown` waits for its minute |
| 21:35:53 | `ManyErrors` starts to wait too |
| Before 21:36:58 | `DatabaseDown` is firing |

- **The application was up and did not work.** Only the second light says so.
- **Failing was slow.** Half of the answers took over 3 seconds, because each one waited for
  the database before giving up. The chart shows it; the log does not.
- **The average hides it.** Over the 5 minutes, 95% of the answers took under 0.5 seconds. The
  chart over time shows the 5 seconds of the last minute.

## Tests

| What | How | Where |
| :--- | :--- | :--- |
| Labels, zeros, no personal data | `tests/unit/test_metrics.py` | Unit job |
| When each alert fires and when it must not | `promtool test rules` with [`alerts_test.yml`](../monitoring/alerts_test.yml) | Image job |
| Prometheus reads the built image, and **every query of the dashboard** has an answer | `tests/monitoring`, after the other tests have made some traffic | Image job |

A renamed metric breaks a dashboard in silence: it only shows "No data". The last row turns
that into a red job.

```bash
docker run --rm --entrypoint promtool -v "$PWD/monitoring:/m:ro" -w /m \
  prom/prometheus:v3.17.0 test rules alerts_test.yml
```

## Limits

- **Alerts are only shown.** Sending them by email or chat needs Alertmanager and a credential.
- **It lives on the computer that it watches.** If the computer is off, nobody notices. That
  takes a check from outside.
- **A version before the metrics counts as down,** because it has no `/metrics`. This includes
  `v0.5.0` and going back to it.
- **Few visits make big percentages.** One error in twenty requests is 5%.
- **Restarting resets the counters.** Prometheus corrects that, but loses what happened after
  its last reading.
- **Numbers say that something fails, not why.** The reason is in the log:
  `docker logs --since 10m hospital-production-app-1`.
