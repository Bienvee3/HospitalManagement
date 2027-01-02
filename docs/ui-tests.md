# UI tests (Lab 12)

Eight user stories, tested in Chromium and Firefox against the container that the pipeline
publishes. The plan of the first three was written before the tests.

## Plan

Elements are found as a user finds them: by role and name, or by label. The application has a
name for everything the tests need, so there are no test ids, CSS selectors, or positions.

### US-01 Log in

| Scenario | Before it starts | Main locators | It passes when |
| :--- | :--- | :--- | :--- |
| A wrong password, then the right one *(smoke)* | Signed out | Labels "Username" and "Password"; button "Log in"; the alert | The alert explains the error, the second attempt opens the dashboard, and "Log out" returns to the form |
| A visitor opens a protected page | Signed out | – | The answer is 401 and the login form opens |
| Each role sees its own menu | Signed in as each role | Links inside the navigation | The menu holds exactly the pages of that role |

### US-04 Search patient

| Scenario | Before it starts | Main locators | It passes when |
| :--- | :--- | :--- | :--- |
| Search a surname without its accent *(smoke)* | Receptionist; a new patient, prepared over HTTP | Label "Name or identification number"; the table row named after the patient | The row shows the patient's date of birth, and the name is not in the address |
| Search somebody who is not registered | Receptionist | The text "No patients found" | The empty state repeats the search, and there is no table |

### US-05 Schedule appointment

A new doctor who works every day and a new patient are prepared over HTTP.

| Scenario | Before it starts | Main locators | It passes when |
| :--- | :--- | :--- | :--- |
| Book a free time *(smoke)* | Receptionist | Labels "Doctor", "Date", "Time", "Patient", and "Reason"; button "Book appointment"; the status message | The calendar opens with the confirmation and the new row |
| Somebody takes the time first | The same; the other booking is sent over HTTP while the form is open | The option of that time | The page explains it, no longer offers the time, keeps the reason, and another time can be booked |
| The server fails while booking | The same; the test answers 503 in its place | The filled fields | After going back, nothing has to be typed again, and one appointment is booked |
| The server is slow and the user clicks twice | The same; the test holds the first answer | The status message | The page confirms the appointment, because it was booked |

### US-06 to US-08 Record, review, and export a consultation

A new patient has an appointment today with a new doctor, who gets the account `doctor`.

| Scenario | Before it starts | Main locators | It passes when |
| :--- | :--- | :--- | :--- |
| Record it, download the file, and read the history *(smoke)* | Doctor | Links "Record the consultation of …" and "Medical history of …"; labels "Diagnosis" and "Notes"; the download | The status message names the patient, the file contains them, and the history has one record |
| Forget the diagnosis | Doctor | The message under the field; label "Notes" | The message appears and the notes keep their lines |

An administrator also chooses the account of a doctor in `test_register_doctor.py`.

### US-10 Manage accounts

| Scenario | Before it starts | Main locators | It passes when |
| :--- | :--- | :--- | :--- |
| Create an account with a mistake, correct it, and use it *(smoke)* | Administrator | Labels "Username", "Role", "Password", and "Repeat the password"; button "Create account" | The message appears and the password fields are empty; the corrected account opens the dashboard of its role |
| Change the role of an account | Administrator; a new account, prepared over HTTP | Link "Change the role of …"; button "Save role" | The status message and the row show the new role, and the own account has no link |

### US-13 Change or cancel an appointment

| Scenario | Before it starts | Main locators | It passes when |
| :--- | :--- | :--- | :--- |
| Move an appointment to another day, then cancel it | Receptionist; an appointment, prepared over HTTP | Links "Change the appointment of …" and "Cancel the appointment of …"; buttons "Save changes" and "Cancel appointment" | The calendar shows the new time and the same reason; after cancelling, the status `Cancelled` and no links |

The plan changed once. The third scenario of US-05 was going to cut the connection, but the browsers
disagree about what comes next: Chromium replaces the form with its own error page, and
Firefox stays on the form. A 503 answer looks the same in both.

## Structure

| File in `tests/ui` | Contents |
| :--- | :--- |
| `pages.py` | Page objects: the locators and actions of each page. What a test expects stays in the test |
| `conftest.py` | Fixtures: one login per role, opened pages, prepared records |
| `records.py` | Accounts, doctors, patients, and appointments created over HTTP, without clicking |
| `test_*.py` | One file per story. US-06 to US-08 share one. US-02 and US-03 keep the test they already had |

- **One login per role.** `@pytest.mark.signed_in_as("receptionist")` starts the browser with
  a saved session. The first test that needs a role logs in through the form; the others
  reuse that session. It stays in memory, so no file with a live session can be committed.
- **Signed out by default.** The login test needs that, and it also logs out. With a shared
  session, it would log out the other tests too.
- **New data for every test.** Names contain a random part, so a test never depends on what
  another one left behind.
- **No sleeps.** `expect` repeats the check until it is true, for up to five seconds.

## Controlling the network

The application sends complete pages and has no JavaScript, so there are no background
requests to replace. `page.route` catches the submitted form instead:

- **Server error:** the test answers 503 and the request never reaches the application.
- **Slow server:** the test lets the application book, keeps the answer, and clicks again.

The empty state needs no mock: a search without result produces it.

## Running them

```bash
APP_PORT=8002 docker compose -p hm-test up -d --build --wait
docker build --target test -t hospital-management:test .
docker run --rm --network container:hm-test-app-1 --env-file .env \
  hospital-management:test sh -c '
    apt-get update && apt-get install -y libatomic1 &&
    playwright install --with-deps --only-shell chromium firefox &&
    pytest tests/ui --browser chromium --browser firefox'
docker compose -p hm-test down -v
```

`-m smoke` runs only the main path of each story. Never run them against `production`: they
create records.

## In the pipeline

The image job runs them after starting the container and before publishing the image, so a
failure stops the publication:

1. **Smoke tests,** 5 in each browser. If the main paths are broken, the job ends here.
2. **The other 14,** in each browser.

They run on GitHub's computers, not on the [self-hosted runner](self-hosted-runner.md), which
only deploys. The artifact `e2e-reports` holds `ui-smoke.html`, `ui.html`, and a screenshot
and a trace of every failure. To replay a trace: `playwright show-trace trace.zip`.

![Report of the 10 remaining tests in Chromium and Firefox: 20 passed, 0 failed](images/browser-report.jpg)

This `ui.html` comes from the
[run](https://github.com/Bienvee3/HospitalManagement/actions/runs/53165739921) that built the
image of version 0.6.0.

There are no automatic retries. A test that passes on the second attempt hides a problem.

## The bug they found

[Issue 170](https://github.com/Bienvee3/HospitalManagement/issues/170): a second click on a
form sends it again and hides that it was saved.

| | |
| :--- | :--- |
| **Steps** | Fill in the booking form and click "Book appointment" twice before the answer arrives. In Firefox, a normal double click is enough |
| **Expected** | The calendar confirms the appointment |
| **Actual** | "Nothing was saved" and "Another appointment already has this time", although the first click booked it |

The same double click in Firefox registers a patient without an identification number twice.

The lower levels had not shown it, because each request, on its own, gets the right answer.
While the bug was open, its test was a strict expected failure: the pipeline stayed green,
and the test would have failed as soon as the bug was fixed with the mark still there.

**The fix:** every opened form carries a random `form_id`. The application stores a key made
from it and the submitted values with the new record, and the database accepts each key once.
If the same form arrives again, the application confirms the record it already saved. A
corrected form has other values, so it has another key and is saved normally. The rule is in
`app/submissions.py` and covers doctors, patients, and appointments.

## Trial with Selenium

The [report in the README](../README.md#16-browser-automation-report) compares Playwright with
Selenium. Two tests were written again to compare them with facts: the login, and the booking
that gets a 503 answer. Selenium is not a dependency of the project, so the code is only here.

The login scenario, without page objects:

```python
import os

from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait


def log_in(driver, username, password):
    for label, value in {"Username": username, "Password": password}.items():
        field = driver.find_element(
            By.XPATH, f"//input[@id=//label[normalize-space()='{label}']/@for]"
        )
        field.clear()
        field.send_keys(value)
    driver.find_element(By.XPATH, "//button[normalize-space()='Log in']").click()


def test_login(driver):
    wait = WebDriverWait(driver, 5)
    driver.get("http://localhost:8000/login")

    log_in(driver, "receptionist", "wrong")
    alert = (By.CSS_SELECTOR, "[role=alert]")
    wait.until(EC.text_to_be_present_in_element(alert, "Incorrect username or password"))

    log_in(driver, "receptionist", os.environ["SEED_PASSWORD"])
    heading = (By.XPATH, "//h1[normalize-space()='Receptionist dashboard']")
    wait.until(EC.visibility_of_element_located(heading))

    driver.find_element(By.XPATH, "//button[normalize-space()='Log out']").click()
    wait.until(EC.url_matches("/login$"))
```

`driver` is a fixture that opens Chrome or Firefox without a screen and closes it after the
test. The same test with Playwright is the first one in `tests/ui/test_login_page.py`.

**Times.** Each variant ran the login 10 times, in two rounds, in one container with both
tools. The total, which includes starting the browser, was divided by 10:

| Seconds for 10 tests | Round 1 | Round 2 |
| :--- | ---: | ---: |
| Playwright, Chromium | 8.9 | 8.4 |
| Selenium, Chrome, new browser | 20.7 | 17.2 |
| Selenium, Chrome, same browser | 16.0 | 14.6 |
| Playwright, Firefox | 16.1 | 15.2 |
| Selenium, Firefox, new browser | 36.1 | 37.8 |
| Selenium, Firefox, same browser | 9.5 | 9.8 |

Versions: Playwright 1.66.1, Selenium 4.55.0, Chrome 159, Firefox 162. Playwright used its
smaller Chromium for running without a screen and Selenium the complete Chrome, so part of
that difference comes from the browser.

**What needed a workaround with Selenium,** in Chrome only:

- **Date field:** `send_keys("2027-01-08")` left `0108-02-02`, because Chrome expects the
  order of its own language. The test set the value with JavaScript.
- **503 answer:** the click never returned, because the handler added with
  `driver.network.add_request_handler` was still trying to answer. Another page load strategy
  and a click with JavaScript stopped in the same way. A JavaScript click delayed by 300 ms
  passed 10 times out of 10.
