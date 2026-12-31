# UI tests (Lab 12)

Three user stories, tested in Chromium and Firefox against the container that the pipeline
publishes. This plan was written before the tests.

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

The plan changed once. The third scenario was going to cut the connection, but the browsers
disagree about what comes next: Chromium replaces the form with its own error page, and
Firefox stays on the form. A 503 answer looks the same in both.

## Structure

| File in `tests/ui` | Contents |
| :--- | :--- |
| `pages.py` | Page objects: the locators and actions of each page. What a test expects stays in the test |
| `conftest.py` | Fixtures: one login per role, opened pages, prepared records |
| `records.py` | Doctors, patients, and appointments created over HTTP, without clicking |
| `test_*.py` | One file per story. US-02 and US-03 keep the test they already had |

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

1. **Smoke tests,** 3 in each browser. If the main paths are broken, the job ends here.
2. **The other 10,** in each browser.

They run on GitHub's computers, not on the [self-hosted runner](self-hosted-runner.md), which
only deploys. The artifact `e2e-reports` holds `ui-smoke.html`, `ui.html`, and a screenshot
and a trace of every failure. To replay a trace: `playwright show-trace trace.zip`.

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
