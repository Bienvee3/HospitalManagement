# Testing and continuous integration (Lab 7)

## Test levels

| Level | Folder | Tests | What is real | What only this level finds here |
| :--- | :--- | ---: | :--- | :--- |
| Unit | `tests/unit` | 225 | One process, no database | Wrong limit or condition in a rule |
| Integration | `tests/integration` | 171 | The application and PostgreSQL 17 | Wrong query, migration, route, cookie, or permission |
| End-to-end | `tests/e2e` | 5 | The built image, started with Compose | Wrong port, entry point, or missing file |
| [UI](ui-tests.md) | `tests/ui` | 19 | The same container, with Chromium and Firefox | Wrong label, message, or navigation |
| [Monitoring](monitoring.md#tests) | `tests/monitoring` | 6 | Prometheus and Grafana, reading that container | A dashboard query that no longer finds its metric |

A check belongs to the cheapest level that can catch the mistake.

- **Boundaries:** a session is valid one second before its 8 hours and invalid at
  exactly 8 hours; a new password may have 12 to 72 bytes, but not 11 or 73; a working day may last one
  minute but not zero; a patient may be born today but not tomorrow; a time can be
  booked until one second before it starts.
- **Test doubles:** `authenticate` gets a stub in place of the database, and a mock
  checks that an unknown username still costs one password check.
- **Controlled clock:** the time is passed as an argument in unit tests and replaced
  through a FastAPI dependency in integration tests. No test waits. One test fixes the
  time at half past midnight in Zagreb, when the date in UTC is still the day before.
  Tests over HTTP cannot change the clock of the container, and a consultation is recorded
  on its day. They book the last time of today, 23:00, so after that hour three tests are
  skipped until midnight.
- **Independent data:** every integration test creates its own username, so the
  order of the tests does not matter.
- **Page objects:** `tests/ui/pages.py` is the only place that knows how to find the
  elements of a page. Playwright waits by itself; no test sleeps.

## Running the tests

Docker is the only requirement. Commands are for Bash; on Windows, use Git Bash.

```bash
# Lint, format check, and unit tests with the coverage gate
docker build --target test -t hospital-management:test .

# Integration tests against a throwaway database
docker run -d --rm --name hm-test-db -e POSTGRES_PASSWORD=test postgres:17.11-alpine
until docker exec hm-test-db pg_isready -h localhost -U postgres; do sleep 1; done
docker run --rm --network container:hm-test-db \
  -e DATABASE_URL=postgresql+psycopg://postgres:test@localhost/postgres \
  hospital-management:test pytest tests/integration
docker stop hm-test-db

# End-to-end tests against a separate stack, because they leave records behind.
# SEED_PASSWORD must be set in .env
APP_PORT=8002 docker compose -p hm-test up -d --build --wait
docker run --rm --network container:hm-test-app-1 --env-file .env \
  hospital-management:test pytest tests/e2e

# UI tests: the same, after installing the browsers in the temporary container
docker run --rm --network container:hm-test-app-1 --env-file .env \
  hospital-management:test sh -c '
    apt-get update && apt-get install -y libatomic1 &&
    playwright install --with-deps --only-shell chromium firefox &&
    pytest tests/ui --browser chromium --browser firefox'
docker compose -p hm-test down -v
```

## Pipeline

[`ci.yml`](../.github/workflows/ci.yml) runs on every pull request and on every
push to `main`.

| Job | Contents | Starts when |
| :--- | :--- | :--- |
| Lint and unit tests | Ruff, unit tests, coverage gate, tests of the version script | At once |
| Integration tests | PostgreSQL service container | Unit job passed |
| Image and end-to-end tests | Builds the image, starts it with Compose, tests it over HTTP and in [two browsers](ui-tests.md), checks the [monitoring](monitoring.md#tests) and the [deployment script](deployment.md#rehearsal), scans it for vulnerabilities | Integration job passed |

A push to `main` then deploys the published image to `test`. The complete chain is in
[Pipeline](pipeline.md).

- **`needs`** chains the jobs, so a failed unit test stops the slower ones.
- **One build:** the job tests the image it built and publishes that same image,
  never a second build.
- **Publishing:** only a push to `main` publishes, after every check has passed, to
  `ghcr.io/bienvee3/hospitalmanagement` with the tags `sha-<commit>`, `0.3.0-dev.N`, and
  `main`. A pull request never publishes. A release reuses that image; see
  [Publishing](publishing.md).
- **`docker compose up --wait`** waits for the health check, so the first test
  does not run against a container that is still starting.
- **`if: always()`** uploads test reports, the coverage report, and container logs
  as artifacts, also after a failure. A failed UI test adds a screenshot and a
  Playwright trace. They last 90 days; a [release](publishing.md#what-is-published) keeps its own.
- **Least privilege:** the workflow token can only read the repository, except in
  the third job, which may also write packages.
- **Required checks:** branch protection on `main` demands these three jobs,
  including from administrators.

![Successful run: the three jobs, the deployment to test, and the three report artifacts](images/successful-run.jpg)

This is the [run](https://github.com/Bienvee3/HospitalManagement/actions/runs/53165739921) that
tested and published the image of version 0.6.0.

These jobs run on GitHub's computers. Only deployments use the
[self-hosted runner](self-hosted-runner.md).

## Coverage gate

The unit job fails below **80%** line and branch coverage; the current value is 85%.
It measures the modules that hold rules. Routes, seeding, and migrations are excluded
because they need PostgreSQL and are covered by the integration tests. The gate stops
coverage from sliding down; it does not prove that results are checked, which is what
the experiments below do.

## Breaking the code on purpose

| Change | Unit | Integration | Image, E2E, and UI | Evidence |
| :--- | :--- | :--- | :--- | :--- |
| `/health` returns 503 when the database **is** available | **Failed** | Skipped | Skipped | [Run](https://github.com/Bienvee3/HospitalManagement/actions/runs/52339226561) |
| Session limit `<` changed to `<=` | **Failed** | – | – | Local run |
| Inactive accounts may log in | **Failed** | – | – | Local run |
| `pool_pre_ping` removed | Passed | **Failed** | – | Local run |
| Logging out keeps the session in the database | Passed | **Failed** | – | Local run |
| Uvicorn listens on port 8001 inside the image | Passed | Passed | **Failed** | [Run](https://github.com/Bienvee3/HospitalManagement/actions/runs/52339372255) |
| Conflict rule removed from the list of free times | **Failed** | – | – | Local run |
| Unique index on doctor and time removed | Passed | **Failed** | – | Local run |
| Patient search without `unaccent` | Passed | **Failed** | – | Local run |
| Patient search with `LIKE` and no escaping, so `%` matches anything | Passed | **Failed** | – | Local run |
| Changing an appointment without locking its row | Passed | **Failed** | – | Local run |
| Changing an appointment without checking that somebody else moved it | Passed | **Failed** | – | Local run |
| Completed or started appointments may be changed | **Failed** | – | – | Local run |
| Recording a consultation without locking its appointment | Passed | **Failed** | – | Local run |
| A doctor may open the appointments of another doctor | Passed | **Failed** | – | Local run |
| A cancelled appointment still gives access to the history | Passed | **Failed** | – | Local run |
| The CSV file contains the records of every doctor | Passed | **Failed** | – | Local run |
| The CSV file keeps text that a spreadsheet runs as a formula | **Failed** | – | – | Local run |
| Two administrators change roles without locking the accounts | Passed | **Failed** | – | Local run |
| A doctor receives an account without locking it | Passed | **Failed** | – | Local run |
| An administrator may change their own role | **Failed** | **Failed** | – | Local run |
| The key of the account form contains the password | **Failed** | Passed | – | Local run |
| The same account form with another password is accepted | **Failed** | **Failed** | – | Local run |
| The account form returns the password after a mistake | Passed | **Failed** | – | Local run |
| Phone field renamed in the patient form but not in the rules | Passed | **Failed** | **Failed** | Local run |
| Login error message reworded | Passed | Passed | **Failed** | [Run](https://github.com/Bienvee3/HospitalManagement/actions/runs/52342698155) |

Every change was reverted. While a required job was red, GitHub refused the merge:

![Pull request 157 with a failed check and merging blocked](images/blocked-merge.jpg)

What the experiments show:

- `needs` works: after a unit failure, the slower jobs never started.
- Removing `pool_pre_ping` left the unit tests green. The line runs, but only a real
  database shows what it does.
- Without the unique index, the application still hides taken times, so the unit tests stay
  green. Only the database can stop two people who book at the same moment.
- Rewording the message breaks no rule, route, or query, so the lower levels stay green
  and are right to. Only the level that reads the page notices.

## User stories and their tests

A dash means that no test of that kind is planned: the levels below already cover the
story. US-01 to US-08, US-10, and US-13 are implemented; the rest is the plan from the
[README](../README.md#62-task-decomposition-for-top-stories).

| Story | Unit | Integration | E2E and UI | Manual | State |
| :--- | :--- | :--- | :--- | :--- | :--- |
| US-01 Log in | Hashing, credentials, session limit, role check | Login and dashboard per role, 401, 403, logout, expiry, deactivation | Login journey over HTTP; form, menu of each role, in two browsers | Error wording and empty fields | **Done** |
| US-02 Register doctor | Required fields, formats, limits, working hours | Saved doctor, repeated email, login account given, taken away, and never shared, 401, 403 | Correct the hours, then register; choose the account, in two browsers | Form and specialisation picker | **Done** |
| US-03 Register patient | Required fields, formats, limits, date of birth | Saved patient, repeated number, `/api/patients`, 401, 403 | Correct the phone, then register, in two browsers | Form and messages | **Done** |
| US-04 Search patient | Empty and too long searches | Name, accents, word order, symbols, identifier, no result, long result, 401, 403 | Search without the accent; no result, in two browsers | Empty state and response time | **Done** |
| US-05 Schedule appointment | Conflict rule and its boundaries, working hours, clock change in March | Database constraint, 409, two bookings at the same moment, 401, 403 | Book, then clash, over HTTP; a slot taken meanwhile, a server error, and a second click, in two browsers | Messages and empty states | **Done** |
| US-06 Record diagnosis | Required fields, visit date, day from which it can be recorded, only the assigned doctor | Record with its author, appointment completed, form sent twice, never replaced, cancelled at the same moment, 401, 403, 404 | From the booking to the record, over HTTP; record, and correct without losing the notes, in two browsers | Entry screen | **Done** |
| US-07 Review history | – (the rule is a permission) | Records of every doctor, own patients only, 401, 403, 404 | Read it after recording, over HTTP and in two browsers | History screen | **Done** |
| US-08 Export CSV | Header, row format, line breaks, formulas | Only own records, all of them, 401, 403 | Download, over HTTP and in two browsers | Download and contents | **Done** |
| US-09 Edit patient | Required fields | Saved change, 403 | – | Form | Planned |
| US-10 Manage accounts | Roles, username, password length, typed twice, role that cannot change | Created account can log in, repeated username, password never returned, role changed during a session, two people at the same moment, 401, 403, 404 | Two new doctors read only about their own patients, over HTTP; create one and log in, change a role, in two browsers | Form and messages | **Done** |
| US-11 View schedule | – (the rule is a query) | Own appointments of the day | – | Empty day | Planned |
| US-12 Doctor cancels or reschedules | Allowed status changes | Own appointments only | – | Confirmation | Planned |
| US-13 Receptionist reschedules or cancels | Which ones can still change, required fields | New time and doctor, slot free again, 409, two people at the same moment, form sent twice, 401, 403, 404 | Move to another day, then cancel, in two browsers | Confirmation and messages | **Done** |
| US-14 Track status | Allowed status changes | Saved status | – | Status labels | Planned |
| US-15 Update doctor | Availability window | Saved change, 403 | – | Form | Planned |
| US-16 Deactivate doctor | – (covered by the query) | History kept, no new bookings | – | Confirmation | Planned |
| US-17 Deactivate patient | – (covered by the query) | History kept, no new bookings | – | Confirmation | Planned |
| US-18 Deactivate account | Inactive account rejected (exists) | Access ends at once (exists), 403 | – | Confirmation | Planned |
| US-19 Filter schedule | – (the rule is a query) | Doctor and specialisation | – | Empty result | Planned |
| US-20 Search diagnoses | – (the rule is a query) | Keyword, dates, own patients only | – | Empty result | Planned |
| US-21 Audit log | – (the rule is a query) | Every change recorded, 403 | – | Readable entries | Planned |

The health endpoint (NFR-07) has 3 unit, 3 integration, and 1 end-to-end test.
Sending the same form twice ([issue 170](ui-tests.md#the-bug-they-found)) has 3 unit, 12
integration, and 1 UI test. The metrics have 12 unit tests.

## Manual test: login (T-01.7)

Run on 28 December 2026 in the desktop browser and at 375 pixels wide.

| Step | Expected | Result |
| :--- | :--- | :--- |
| Submit the empty form | The browser marks the username as required; nothing is sent | Pass |
| Enter `doctor` with a wrong password | "Incorrect username or password"; the username stays, the password is cleared | Pass |
| Open `/doctor/dashboard` without a session | The login form appears | Pass |
| Repeat the wrong password at 375 pixels | Form and message fit without horizontal scrolling | Pass |

## Manual test: doctor registration (T-02.5)

Run on 30 December 2026 in Chromium, driven by a script and checked on its screenshots,
at 1100 and 375 pixels wide.

| Step | Expected | Result |
| :--- | :--- | :--- |
| Submit the empty form | The browser marks the full name as required; nothing is sent | Pass |
| Open the specialisation picker | "Choose one" and 14 specialisations; free text is impossible | Pass |
| Enter phone `12`, email `ana@example`, and Monday from 14:00 to 08:00 | One message under each of the three; the other values stay | Pass |
| Correct them and submit | The list opens with "Ana Horvat is registered." and the hours in 24-hour format | Pass |
| Repeat at 375 pixels | No horizontal scrolling of the page; the hours are readable | Failed at first: the hours were hidden. Each day now has its own line; Pass |

## Manual test: patient registration (T-03.5)

Run on 30 December 2026 in the same way as the previous one.

| Step | Expected | Result |
| :--- | :--- | :--- |
| Submit the empty form | The browser marks the full name as required; nothing is sent | Pass |
| Enter a date of birth in 2999 | The browser asks for today or earlier; nothing is sent | Pass |
| Enter the year 1890, number `12/3`, and phone `12` | One message under each of the three; the other values stay | Pass |
| Correct them and submit | The list opens with "Ivan Marić is registered." | Pass |
| Register the same identification number again | "Another patient is already registered with this number"; nothing is saved | Pass |
| Empty the number and submit | The patient is registered without a number | Pass |
| Repeat at 375 pixels | No horizontal scrolling of the page; the table scrolls inside its box | Pass |

## Manual test: patient search (T-04.4)

Run on 31 December 2026 in the same way as the previous ones.

| Step | Expected | Result |
| :--- | :--- | :--- |
| Submit the empty search | The browser marks the field as required; nothing is sent | Pass |
| Search three spaces | "Enter a name or an identification number, up to 100 characters" | Pass |
| Search `maric ivan` | Both patients called Ivan Marić, told apart by their date of birth, and Ivana Marić Horvat | Pass |
| Search `hr-24680` | Željko Đurić, whose number is HR-24680 | Pass |
| Search `Ivan Marinov` | "No patients found" with the searched name and what to try next | Pass |
| Read the application log afterwards | `POST /patients/search`, without the name or the number | Pass |
| Repeat at 375 pixels | No horizontal scrolling of the page; the table scrolls inside its box | Pass |

**Response time** with 20,000 patients, on the development computer. NFR-01 allows 2 seconds:

| Simultaneous users | Searches | Median | 95% finished within |
| ---: | ---: | ---: | ---: |
| 1 | 15 | 26 ms | 29 ms |
| 20 | 300 | 176 ms | 233 ms |

## Manual test: booking an appointment (T-05.7)

Run on 30 December 2026 in the same way as the previous ones, starting from an empty database.

| Step | Expected | Result |
| :--- | :--- | :--- |
| Open the appointments without any | "No appointments from today on." | Pass |
| Book without doctors, then without patients | The form says which one is missing and what to do | Pass |
| Submit the empty form | The browser marks the doctor as required; nothing is sent | Pass |
| Open the form with a date in 2020 | "Choose a date from today to one year ahead"; the doctor stays | Pass |
| Choose the doctor's day off | "No free times on this day" and the weekly hours | Pass |
| Choose a working day, 08:00 to 14:00 | 12 times, from 08:00 to 13:30 | Pass |
| Book 10:00 after somebody else has taken it | "Another appointment already has this time"; patient and reason stay; 10:00 is no longer offered | Pass |
| Choose 10:30 and submit | The doctor's calendar opens with the date, the time, and the status `Scheduled` | Pass |
| Open the appointments as a doctor | "Your role does not have access to this page" | Pass |
| Repeat at 375 pixels | No horizontal scrolling of the page | Pass; the menu took three lines, so it now has its own row |

## Manual test: changing and cancelling an appointment (T-13.3)

Run on 2 January 2027 in the same way as the previous ones.

| Step | Expected | Result |
| :--- | :--- | :--- |
| Open the calendar of a doctor | "Change" and "Cancel" under the time of each scheduled appointment | Pass |
| Choose "Change" | The patient, the doctor, and the time as they are now; doctor and date are already filled in | Pass |
| Send a date in 2020, without the browser's own check | "Choose a date from today to one year ahead" | Pass |
| Show the free times | Its own time, 10:00, is selected; 10:30, of another patient, is missing | Pass |
| Save 11:00 after somebody else has taken it | "Another appointment already has this time"; 11:00 is no longer offered | Pass |
| Save 11:30 after somebody else has moved the appointment | "Somebody changed this appointment meanwhile"; the page shows the new time; nothing is saved | Pass |
| Save 11:30 again | The calendar opens with "Ivan Marić is now booked with Ana Horvat", the date, and the time | Pass |
| Choose "Cancel", then "Keep it" | A question with the details; back in the calendar, nothing has changed | Pass |
| Choose "Cancel" and confirm with the keyboard | "Ivan Marić is no longer booked", status `Cancelled`, without links | Pass |
| Open the address of the cancellation again | "This appointment cannot be changed. It is cancelled." | Pass |
| Repeat at 375 pixels | No horizontal scrolling of the page; the links are visible without moving the table | Pass |

## Manual test: consultations, history, and CSV (T-06.5, T-07.4, T-08.4)

Run on 2 January 2027 in the same way as the previous ones.

| Step | Expected | Result |
| :--- | :--- | :--- |
| Log in as a doctor whose account is not linked | "Your account is not linked to a doctor yet" and what to do | Pass |
| As an administrator, open the account of a doctor while another one uses it | It is not offered; "Every doctor account is already in use" | Pass |
| Free it and choose it | "Ana Horvat logs in as doctor", and the name in the list | Pass |
| As the doctor, open "Consultations" | Today's appointments of that doctor, from early to late; an appointment of another day or doctor is missing | Pass |
| Choose "Record" | The patient, the reason, and the visit date already filled in | Pass |
| Open the medical history from the form | It opens in another tab, with the record of another doctor | Pass |
| Save the empty form | The browser marks the diagnosis; nothing is sent | Pass |
| Send a visit date of tomorrow and no diagnosis, without the browser's own check | One message under each; the notes keep their lines | Pass |
| Correct them and save | "The consultation of Ivan Marić is recorded"; the appointment leaves the first table | Pass |
| Open the address of the form again | "This consultation cannot be recorded. It is already recorded." | Pass |
| Open the form of an appointment in three days | "It can be recorded from the day of the appointment on" | Pass |
| Download the CSV file | `consultations-2027-01-02.csv` with the header and one row; "Marić" and the line breaks are right, and `=Angina` starts with an apostrophe | Pass |
| As a receptionist, open the form and the file | "Your role does not have access to this page", 403 | Pass |
| Repeat at 375 pixels | No horizontal scrolling of the page; the links are visible without moving the tables | Pass |

The contents of the file were read directly, because the computer has no Excel. The file uses
commas. Where the system separates lists with semicolons, as in Croatia, Excel shows a
double-clicked file in one column: open it with **Data**, **From Text/CSV**.

## Manual test: accounts and roles (T-10.3)

Run on 2 January 2027 in the same way as the previous ones.

| Step | Expected | Result |
| :--- | :--- | :--- |
| As an administrator, open "Accounts" | Every account with its role and its doctor; no "Change" next to the own one | Pass |
| Send the empty form | The browser marks the username; nothing is sent | Pass |
| Send "marić", no role, and the password "short", without the browser's own check | One message under each; the username stays and the password fields are empty | Pass |
| Use the username "Doctor" | "Another account already has this username" | Pass |
| Create "Ivan.Maric" as a doctor | "ivan.maric can log in as doctor", and a link to choose the doctor | Pass |
| Log in as "IVAN.MARIC" on another computer | The doctor's dashboard | Pass |
| Change the role to receptionist | "ivan.maric now works as receptionist" | Pass |
| Open "Consultations" on the other computer, without logging in again | 403; the start page is the receptionist's dashboard | Pass |
| Open the role of the own account by its address | "This role cannot be changed. It is your own account" | Pass |
| Change the role of an account that a doctor uses | "This role cannot be changed", with the name of the doctor | Pass |
| As a receptionist, open "/accounts" | "Your role does not have access to this page", 403 | Pass |
| Repeat at 375 pixels | No horizontal scrolling of the page | Pass |
