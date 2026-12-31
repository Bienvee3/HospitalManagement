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
| The connection fails while booking | The same; the test cuts the request | The filled fields | After going back, nothing has to be typed again, and one appointment is booked |
| The server is slow and the user clicks twice | The same; the test holds the first answer | The status message | The page confirms the appointment, because it was booked |
