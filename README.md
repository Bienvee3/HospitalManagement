# Hospital Management — DevOps Project

[![CI](https://github.com/Bienvee3/HospitalManagement/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Bienvee3/HospitalManagement/actions/workflows/ci.yml)

## 1. Project overview

This project delivers a streamlined **Hospital Administration Web Application** designed to manage core healthcare operational workflows, including patient administration, doctor scheduling, appointment lifecycle management, and consultation records under role-based access control.

> **Key Architectural Principle:** The hospital web application serves as a functional vehicle; the **automated DevOps delivery pipeline is the primary deliverable**.

The system is developed and graded on the establishment of an automated, resilient engineering pipeline encompassing:

- **GitHub Issues & Projects:** Transparent backlog management, task decomposition, and Definition of Done (DoD) tracking.
- **GitHub Actions (CI/CD):** Continuous Integration automating code linting, unit testing, and end-to-end integration tests on every pull request.
- **GitHub Container Registry (GHCR):** Automated container build, tagging, and publication triggered whenever verified changes merge into the `main` branch.

---

## 2. Requirement analysis

### 2.1 Functional requirements

The system implements functional capabilities organized across six core domain groups derived from the operational scenario.

#### Group 1: Patients

- **FR-01 (Patient Registration):** The system shall allow receptionists and administrators to register new patients with mandatory attributes: full name, date of birth, contact details, and address. The national identification number is optional, because a newborn or a foreign visitor may not have one, but it cannot be repeated.
- **FR-02 (Patient Search & Profile):** The system shall allow receptionists and administrators to search for patients by full name or national identification number and display their demographic details. Part of a name is enough, and case, accents, and word order do not matter; an identification number must be complete.
- **FR-03 (Patient Record Modification):** The system shall allow receptionists and administrators to update existing patient demographic and contact information.
- **FR-04 (Patient Deactivation):** The system shall allow receptionists and administrators to deactivate a patient record while preserving all past appointments and medical history (soft deactivation; records are never purged).

#### Group 2: Doctors

- **FR-05 (Doctor Registration):** The system shall allow administrators to register medical doctors specifying their name, clinical specialisation, contact information, and availability windows.
- **FR-06 (Doctor Profile & Availability Update):** The system shall allow administrators to modify a doctor's profile, clinical specialisation, and working schedule.
- **FR-07 (Doctor Deactivation):** The system shall allow administrators to deactivate doctors who are temporarily unavailable or no longer practicing, ensuring past consultation records remain linked and intact.

#### Group 3: Appointments

- **FR-08 (Appointment Scheduling):** The system shall allow receptionists and administrators to schedule appointments by linking an active patient, an available doctor, date, time slot, and reason for consultation. An appointment lasts one slot of 30 minutes, starts on the hour or half hour within the doctor's working hours, and can be booked up to one year ahead.
- **FR-09 (Conflict Prevention / No Double-Booking):** The system shall enforce a strict validation rule preventing double-booking; no doctor may have more than one appointment scheduled at the same date and time slot. A cancelled appointment frees its slot.
- **FR-10 (Appointment Status Lifecycle):** The system shall manage appointment states across three defined values: `Scheduled`, `Completed`, and `Cancelled`.
- **FR-11 (Appointment Modification & Cancellation):** The system shall allow receptionists, administrators, and the assigned doctor to cancel or reschedule appointments to an alternative available slot. Only a scheduled appointment that has not started can be changed, and a cancellation is final.

#### Group 4: Medical Records

- **FR-12 (Clinical Entry Recording):** The system shall allow doctors to record clinical notes, visit dates, and medical diagnoses following or during an appointment. A consultation can be recorded from the day of its appointment on, only by the assigned doctor, and recording it completes the appointment.
- **FR-13 (Medical Record Retention & Access):** The system shall permanently retain medical records and restrict read access strictly to authorized clinical personnel. A record cannot be changed or deleted. A doctor reads the complete history, written by any doctor, of every patient who has an appointment with them that was not cancelled.

#### Group 5: Authentication

- **FR-14 (User Authentication):** The system shall require all users to authenticate with credentials (username/email and password) before accessing any protected feature or route.
- **FR-15 (Role Differentiation):** The system shall authenticate and distinguish between three separate staff roles: Receptionist, Doctor, and Administrator. An administrator creates each account with its role and can change the role later, except their own, so an administrator always remains, and that of an account that a doctor uses. A new role counts from the next request on.

#### Group 6: Access and Data Export

- **FR-16 (Role-Based Route Restriction):** The system shall enforce server-side and client-side authorization ensuring users only reach functions permitted by their assigned role.
- **FR-17 (Clinical Data Export):** The system shall allow doctors to export authorized clinical consultation and diagnosis summaries as a downloadable CSV report. It contains only the consultations of that doctor.

---

### 2.2 Non-functional requirements

Every non-functional requirement specifies an objective threshold, numerical target, or concrete technical mechanism.

#### Stated Requirements

- **NFR-01 (Performance):** 95% of standard web requests and API endpoints must complete within two seconds ($\le 2.0\text{ s}$) under a demonstration workload of 20 concurrent simulated users against a seeded test dataset.
- **NFR-02 (Availability & Fault Recovery):** The application service must recover automatically from an unhandled process termination or container crash within 30 seconds, enforced via Docker Compose restart policies (`restart: unless-stopped`).
- **NFR-03 (Security — Credential Storage):** Passwords must never be stored in plain text; they must be hashed using `bcrypt` with a minimum work/cost factor of 10 prior to database persistence.
- **NFR-04 (Security — Access Enforcement):** Authentication and authorization must be evaluated on every protected route; unauthenticated requests must return HTTP `401 Unauthorized`, and authenticated requests lacking sufficient role privileges must return HTTP `403 Forbidden`.

#### Pipeline-Implied DevOps Requirements

- **NFR-05 (Deployability):** Any validated commit merged into the `main` branch must trigger an automated CI/CD workflow that builds a container image and publishes it to GitHub Container Registry (GHCR) without manual intervention.
- **NFR-06 (Testability):** Automated unit and integration test suites must run in GitHub Actions on every pull request targeting `main`; branch protection rules must block merges if any test fails.
- **NFR-07 (Observability):** The application must expose a dedicated health endpoint (`/health`) returning HTTP 200 and basic runtime status metrics for operational monitoring.
- **NFR-08 (Maintainability):** The repository must enforce GitHub Flow (short-lived feature branches merged exclusively through Pull Requests) and Semantic Versioning (`vMAJOR.MINOR.PATCH`) for all published container images.

---

## 3. Roles and access control

### 3.1 Role Descriptions

- **Receptionist (Front Desk):** Owns patient records and the appointment calendar. Registers, searches, edits, and deactivates patients; schedules, updates, and cancels appointments. Never accesses or alters clinical notes.
- **Doctor (Clinical):** Manages clinical care for patients scheduled with them. Records consultation dates, clinical diagnoses, and treatment notes; reviews medical history of their patients; exports authorized clinical records to CSV.
- **Administrator (System Management):** Manages user accounts, doctor registration, and system settings. Registers, updates, and deactivates doctors; assigns role-based permissions. Does not participate in clinical care.

> **Explicit Role Boundary — The Patient is Data, Not a User:**  
> Patients do not have system credentials, cannot log in, cannot book appointments online, and cannot view their medical records directly. A separate patient user role was evaluated during requirement analysis and explicitly ruled out to maintain an internal hospital administrative scope.

### 3.2 RBAC Matrix

| Capability | Receptionist | Doctor | Administrator |
| :--- | :---: | :---: | :---: |
| Register, search and edit a patient | **Yes** | No | **Yes** |
| Deactivate a patient record (soft delete) | **Yes** | No | **Yes** |
| Register, update or deactivate a doctor | No | No | **Yes** |
| Schedule an appointment | **Yes** | No | **Yes** |
| View appointments | **All** | **Own only** | **All** |
| Update or cancel an appointment | **Yes** | **Yes** *(Decided)* | **Yes** |
| Record diagnosis and visit notes | No | **Yes** | No |
| Read a patient's medical history | No | **Own patients** | **No** *(Decided)* |
| Export authorised data to CSV | No | **Yes** | **No** *(Decided)* |
| Manage user accounts and roles | No | No | **Yes** |

### 3.3 Resolution of Ambiguous Decisions

- **Update or cancel an appointment (Doctor $\rightarrow$ Yes):** Doctors need autonomy to cancel or reschedule appointments on their own roster in case of urgent surgeries or sudden medical emergencies without depending on receptionist availability.
- **Read a patient's medical history (Administrator $\rightarrow$ No):** Administrators manage infrastructure, user accounts, and technical settings; to comply with healthcare privacy regulations (GDPR/HIPAA), non-clinical administrative staff are strictly prohibited from inspecting confidential medical histories and clinical notes.
- **Export authorised data to CSV (Administrator $\rightarrow$ No):** Clinical data exports contain sensitive diagnostic details intended exclusively for treating physicians. Administrators are restricted to system-level configuration and cannot export patient health summaries.

---

## 4. Product backlog

### 4.1 Prioritised Backlog Sequence

The backlog represents a single, strictly ordered sequence prioritized according to **Dependency**, **Risk**, and **Value**. Stories `US-01` through `US-10` follow the course's canonical benchmark decomposition, followed by extended lifecycle capabilities and required invented stories per role:

1. **US-01 (Authentication & Access):** As any staff member, I want to log in with my username and password, so that I can securely reach only the functionality permitted by my role.
2. **US-02 (Register Doctor):** As an administrator, I want to register a doctor with their medical specialisation and schedule, so that they can be assigned to clinical consultations.
3. **US-03 (Register Patient — Baseline Anchor):** As a receptionist, I want to register a new patient with their name, date of birth, contact details, and address, so that they can be booked for appointments.
4. **US-04 (Search Existing Patient):** As a receptionist, I want to search for registered patients by name or identification number, so that I can quickly retrieve their profiles and avoid creating duplicate records.
5. **US-05 (Schedule Appointment & Conflict Prevention):** As a receptionist, I want to schedule an appointment for a patient with a designated doctor and time slot, so that patient visits are arranged without double-booking conflicts.
6. **US-06 (Record Diagnosis and Visit Notes):** As a doctor, I want to record visit dates, clinical diagnoses, and consultation notes, so that an accurate and permanent medical record is preserved.
7. **US-07 (Review Patient Medical History):** As a doctor, I want to review previous consultation histories and clinical records of patients assigned to me, so that I can make informed diagnosis and treatment decisions.
8. **US-08 (Export Clinical Data to CSV):** As a doctor, I want to export my authorized consultation and diagnosis records to a CSV report, so that I can analyze patient treatment trends and satisfy reporting obligations.
9. **US-09 (Edit Patient Details):** As a receptionist, I want to edit existing patient contact details, so that hospital records remain current and communication channels valid.
10. **US-10 (Manage User Accounts & Roles):** As an administrator, I want to create user accounts and assign roles (`Receptionist`, `Doctor`, `Administrator`), so that authorized personnel receive appropriate system credentials.
11. **US-11 (View Doctor Queue):** As a doctor, I want to view my scheduled appointments for the day, so that I can organize my consultation workflow and attend to patients promptly.
12. **US-12 (Doctor Appointment Cancellation):** As a doctor, I want to cancel or reschedule an appointment on my own calendar during medical emergencies, so that affected patients are notified and clinic schedules updated.
13. **US-13 (Update or Cancel Appointment):** As a receptionist, I want to reschedule or cancel an existing appointment upon patient request, so that schedule changes are reflected in real time.
14. **US-14 (Track Appointment Status):** As a receptionist, I want to update an appointment status to `Completed` or `Cancelled`, so that reception queues accurately reflect real-time attendance.
15. **US-15 (Update Doctor Information):** As an administrator, I want to update doctor profile details and availability windows, so that scheduling reflects accurate medical staff availability.
16. **US-16 (Deactivate Doctor Record):** As an administrator, I want to deactivate an unavailable doctor while retaining their historical consultations, so that medical audits and appointment history remain valid.
17. **US-17 (Deactivate Patient Record):** As a receptionist, I want to deactivate a patient record while preserving all past appointments and clinical notes, so that inactive records are archived without violating record retention policies.
18. **US-18 (Deactivate User Accounts):** As an administrator, I want to deactivate user accounts immediately upon staff departure, so that former personnel cannot access sensitive hospital systems.
19. **US-19 (Invented — Daily Schedule Filtering):** As a receptionist, I want to filter the daily clinic schedule by doctor and medical specialisation, so that I can efficiently direct arriving patients to the correct consultation area.
20. **US-20 (Invented — Diagnosis Search & Filter):** As a doctor, I want to filter historical clinical records by diagnostic keyword or date range, so that I can quickly assess chronic illness progressions.
21. **US-21 (Invented — User Security Audit Trail):** As an administrator, I want to view an audit log of user role assignments and account status updates, so that institutional security governance and compliance can be verified.

### 4.2 Backlog Ordering Justification

> **Top Three Justification:**  
> **US-01 (Authentication)** must be delivered first because no role-based functionality can be verified or secured without an active user identity context. **US-02 (Doctor Registration)** and **US-03 (Patient Registration)** must precede scheduling because an appointment has a strict relational dependency on both an active physician and a registered patient. Establishing this "walking skeleton" vertical slice early mitigates integration risk and enables early containerized deployment testing.

### 4.3 Acceptance Criteria on Top Items

#### US-01: User Login and Role-Based Redirection

- **Scenario 1 — Successful authentication and role routing:**
  - **Given** an active user registered with the role `Doctor` and valid credentials,
  - **When** the user submits their username and password via `/login`,
  - **Then** the system authenticates the credentials, issues a session/token, and redirects the user to the `/doctor/dashboard` interface.
- **Scenario 2 — Rejection of unauthenticated protected requests:**
  - **Given** an unauthenticated visitor,
  - **When** the visitor attempts to navigate directly to `/doctor/dashboard` or perform a `GET` request to `/api/patients`,
  - **Then** the application denies access, issues an HTTP `401 Unauthorized` status, and redirects the browser to `/login`.

#### US-05: Schedule Appointment with Double-Booking Prevention

- **Scenario 1 — Successful appointment booking:**
  - **Given** Doctor Smith has no existing appointments at 10:00 on 14 October and Patient Doe is active,
  - **When** the receptionist books an appointment for Patient Doe with Doctor Smith for 10:00 on 14 October,
  - **Then** the system records the appointment with status `Scheduled` and displays it on the doctor's calendar.
- **Scenario 2 — Prevention of double-booking conflict:**
  - **Given** Doctor Smith already has an appointment scheduled at 10:00 on 14 October,
  - **When** the receptionist attempts to book another patient with Doctor Smith at 10:00 on 14 October,
  - **Then** the system rejects the booking request, displays a clear conflict warning indicating the time slot is unavailable, and makes no change to existing records.

#### US-06: Record Clinical Diagnosis and Consultation Notes

- **Scenario 1 — Clinical note entry by attending doctor:**
  - **Given** an authenticated doctor attending a scheduled appointment with Patient Doe,
  - **When** the doctor inputs the diagnosis and clinical consultation notes and clicks "Save Record",
  - **Then** the record is persisted with the current timestamp and author ID, and the appointment status transitions to `Completed`.
- **Scenario 2 — Unauthorized clinical edit prevention:**
  - **Given** an authenticated user logged in as a `Receptionist`,
  - **When** the user submits a `POST` or `PUT` request to `/api/records`,
  - **Then** the server rejects the request with an HTTP `403 Forbidden` error and creates no record.

### 4.4 Definition of Done (DoD)

A backlog item is declared **Done** and eligible for release only when all of the following conditions are satisfied:

1. **Pull Request Workflow:** Code is committed on a feature branch and merged into `main` strictly through a self-reviewed Pull Request (no direct pushes to `main`).
2. **Automated Unit Testing:** Unit tests verifying business logic and validation rules are written, executed, and passing in GitHub Actions CI.
3. **End-to-End Test Suite:** Automated end-to-end and integration tests covering the affected user flow pass green in the pipeline.
4. **Container Build and Publish:** The application container image builds successfully and is automatically pushed to GitHub Container Registry (GHCR).
5. **Documentation Alignment:** The `README.md` and related technical specifications are updated if any requirement, API contract, or architectural decision was changed.

---

### 4.5 Branch Naming Convention

Every implementation branch is created from its corresponding GitHub issue and follows this convention:

```
<issue-number>-<story-or-task-id>-<short-description>
```

For example: `3-t-05-3-conflict-rule`. One branch is used per task (or per small user story), is always created from an up-to-date `main`, and is merged back only through a pull request. Commits reference the issue number, and the pull request description uses `Closes #<issue-number>` so GitHub closes the work item after merge.

---

## 5. Process and ceremonies

### 5.1 Sprint Length and Cadence

- **Sprint Length:** 2 weeks (10 working days).
- **Number of Sprints:** 4 delivery sprints. The original Sprints 1–4 (5 October – 29 November 2026) ended without a completed story, so the same scope was re-planned as Sprints 5–8 (see section 8.2).
- **Justification:** A two-week cadence provides ample time to build and verify a complete vertical slice of functionality from database schema to containerized delivery, while allowing four iterative opportunities to inspect and adapt development before final project defense (avoiding the high process overhead of 1-week cycles and the lack of course correction of 1-month cycles).

### 5.2 Sprint Roadmap Outline

- **Sprint 5 — Walking Skeleton:** Authentication (`US-01`), doctor registration (`US-02`), patient registration (`US-03`), and the CI pipeline running linting, build, and unit tests (`CI setup`).
- **Sprint 6 — Booking and Accounts:** Patient search (`US-04`), appointment booking with double-booking prevention (`US-05`), patient modification (`US-09`), user administration (`US-10`), and container publishing to GHCR (`CD publish`).
- **Sprint 7 — Clinical Records and Lifecycle:** Clinical notes (`US-06`), medical history (`US-07`), the doctor's schedule (`US-11`), appointment changes and status (`US-12`, `US-13`, `US-14`), and doctor and patient updates or deactivation (`US-15`, `US-16`, `US-17`).
- **Sprint 8 — Harden and Observe:** CSV export (`US-08`), account deactivation (`US-18`), the invented stories (`US-19`, `US-20`, `US-21`), end-to-end tests in CI (`E2E`), and health and monitoring (`metrics`).

### 5.3 Scrum Ceremonies

As this is an individual DevOps project, ceremonies represent disciplined role transitions ("changing hats") rather than multi-person meetings:

1. **Sprint Planning:**
   - **Timing:** First day of the sprint (30 to 60 minutes).
   - **Role:** Product Owner hat.
   - **Input:** Prioritised Product Backlog.
   - **Action:** Select top priority stories based on velocity, break them into technical tasks on the GitHub Projects board, and establish a clear Sprint Goal.
   - **Output:** Sprint Goal and committed Sprint Backlog.

2. **Sprint Review:**
   - **Timing:** Last day of the sprint (approximately 30 minutes).
   - **Role:** Product Owner and Demonstrator.
   - **Input:** Running, working software deployed in containers.
   - **Action:** Demonstrate working features live to an external party (classmate or instructor).
   - **Output:** Stakeholder feedback documented as new or re-ordered backlog items.

3. **Sprint Retrospective:**
   - **Timing:** Immediately following the Sprint Review (20 minutes).
   - **Role:** Scrum Master hat.
   - **Input:** Observations on pipeline execution, test stability, and sprint velocity.
   - **Action:** Analyze what went well, what caused friction (e.g., CI failures, estimation issues), and identify workflow adjustments.
   - **Output:** Exactly one concrete, actionable improvement committed to the repository for implementation in the subsequent sprint.

> **Note on Daily Stand-up:**  
> In an individual project, daily stand-up meetings are replaced by a **dated work log** maintained in the repository commit history and GitHub Issue tracking, ensuring total transparency of daily technical progress.

### 5.4 Backlog Refinement Triggers

Backlog refinement is continuous rather than a rigid calendar event. Refinement is explicitly triggered when:

1. **New or Changed Requirement:** A course requirement or stakeholder request introduces new constraints or features.
2. **Story Too Large (Epic):** An item cannot realistically be completed inside a single sprint and must be decomposed into smaller vertical stories before sprint planning.
3. **Missing Acceptance Criteria:** A story lacks concrete, testable verification steps and cannot yet be pulled into a sprint.
4. **Spillover:** A story fails to satisfy the Definition of Done by the end of a sprint; it is re-estimated and reprioritized rather than silently rolled over.
5. **Discovery During Implementation:** A technical limitation, containerization constraint, or hidden dependency is uncovered during development.
6. **Feedback from Sprint Review:** Demonstration feedback shifts stakeholder priorities or reveals usability gaps.

---

## 6. Task decomposition and dependencies

### 6.1 Epics and Story Allocation

The scenario is grouped into six epics. E6 represents the engineering and delivery pipeline, treated as first-class backlog work:

- **E1 Authentication and access:** Login, sessions, role enforcement across every route.
  - `US-01` (Authentication & Access)
  - `US-10` (Manage User Accounts & Roles)
  - `US-18` (Deactivate User Accounts)
  - `US-21` (User Security Audit Trail)
- **E2 Patient management:** Register, search, view, edit, deactivate.
  - `US-03` (Register New Patient — Anchor)
  - `US-04` (Search Existing Patient)
  - `US-09` (Edit Patient Details)
  - `US-17` (Deactivate Patient Record)
- **E3 Doctor management:** Register, update, deactivate, specialisation and availability.
  - `US-02` (Register Doctor)
  - `US-15` (Update Doctor Information)
  - `US-16` (Deactivate Doctor Record)
- **E4 Appointment scheduling:** Create, view, update, cancel, and the no-double-booking rule.
  - `US-05` (Schedule Appointment with Double-Booking Prevention)
  - `US-11` (View Doctor Queue)
  - `US-12` (Doctor Appointment Cancellation)
  - `US-13` (Update or Cancel Appointment)
  - `US-14` (Track Appointment Status)
  - `US-19` (Daily Schedule Filtering)
- **E5 Medical records and export:** Visit notes, diagnosis, history, CSV export.
  - `US-06` (Record Diagnosis and Visit Notes)
  - `US-07` (Review Patient Medical History)
  - `US-08` (Export Clinical Data to CSV)
  - `US-20` (Diagnosis Search & Filter)
- **E6 Platform and pipeline:** Containerisation, CI, CD, tests, monitoring.
  - `CI-Setup` (Automated build, test and linting pipeline)
  - `CD-Publish` (Container build and GHCR publishing)
  - `E2E-Tests` (Playwright automated workflow execution)
  - `Metrics` (Health check endpoint and runtime observability)

---

### 6.2 Task Decomposition for Top Stories

#### US-01: As any staff member, I want to log in, so that I reach only the functionality my role permits

- **Blocked by:** None

| ID | Task | Kind | Depends on |
| :--- | :--- | :---: | :--- |
| **T-01.1** | User entity schema, password hashing with bcrypt, and seed data | Code | None |
| **T-01.2** | Authentication service and session/token handler | Code | T-01.1 |
| **T-01.3** | Role-based authorization middleware enforcing 401 and 403 status codes | Code | T-01.2 |
| **T-01.4** | Login form interface with role-based routing | Code | T-01.2 |
| **T-01.5** | Unit tests for bcrypt hashing and credential validation | Test — automated | T-01.2 |
| **T-01.6** | Integration tests asserting 401 unauthenticated and 403 unauthorized access | Test — automated | T-01.3 |
| **T-01.7** | Manual check of failed login notifications and validation feedback | Test — manual | T-01.4 |

---

#### US-02: As an administrator, I want to register a doctor with a specialisation, so that they can be assigned to consultations

- **Blocked by:** US-01

| ID | Task | Kind | Depends on |
| :--- | :--- | :---: | :--- |
| **T-02.1** | Doctor entity schema and migration (name, specialisation, availability) | Code | T-01.1 |
| **T-02.2** | Service method to register a doctor | Code | T-02.1 |
| **T-02.3** | Doctor registration form for administrators | Code | T-02.2, T-01.3 |
| **T-02.4** | Unit and route authorization tests for doctor registration | Test — automated | T-02.3 |
| **T-02.5** | Manual check of doctor form validation and specialisation picker | Test — manual | T-02.3 |

---

#### US-03: As a receptionist, I want to register a new patient, so that the patient can be booked for an appointment

- **Blocked by:** US-01

| ID | Task | Kind | Depends on |
| :--- | :--- | :---: | :--- |
| **T-03.1** | Patient entity schema and migration (name, date of birth, contact details, address) | Code | T-01.1 |
| **T-03.2** | Service method to register a patient with input validation | Code | T-03.1 |
| **T-03.3** | Patient registration form for receptionists | Code | T-03.2, T-01.3 |
| **T-03.4** | Unit tests verifying mandatory patient attributes and date-of-birth format | Test — automated | T-03.2 |
| **T-03.5** | Manual verification of form layout and validation messaging | Test — manual | T-03.3 |

---

#### US-04: As a receptionist, I want to search for an existing patient, so that I can view their details without duplicating records

- **Blocked by:** US-03

| ID | Task | Kind | Depends on |
| :--- | :--- | :---: | :--- |
| **T-04.1** | Service method to search patients by name or identifier | Code | T-03.1 |
| **T-04.2** | Patient search bar and result list interface | Code | T-04.1 |
| **T-04.3** | Automated integration tests for patient search queries | Test — automated | T-04.1 |
| **T-04.4** | Manual check of search empty state and query responsiveness | Test — manual | T-04.2 |

---

#### US-05: As a receptionist, I want to schedule an appointment, so that a patient is seen by the right doctor

- **Blocked by:** US-02, US-03

| ID | Task | Kind | Depends on |
| :--- | :--- | :---: | :--- |
| **T-05.1** | Appointment entity and migration (patient, doctor, datetime, reason, status) | Code | US-02, US-03 |
| **T-05.2** | Service method to create an appointment | Code | T-05.1 |
| **T-05.3** | Conflict rule: reject a second appointment for the same doctor and slot | Code | T-05.1 |
| **T-05.4** | Booking form with patient and doctor pickers | Code | T-05.2 |
| **T-05.5** | Unit tests for the conflict rule, including the boundary cases | Test — automated | T-05.3 |
| **T-05.6** | End-to-end test: book, then attempt a clashing booking and expect refusal | Test — automated | T-05.4 |
| **T-05.7** | Manual check of validation wording and the empty-state screen | Test — manual | T-05.4 |

---

#### US-06: As a doctor, I want to record diagnosis and visit notes, so that consultation outcomes are documented

- **Blocked by:** US-05

| ID | Task | Kind | Depends on |
| :--- | :--- | :---: | :--- |
| **T-06.1** | Medical record entity schema and migration (appointment, visit date, diagnosis, notes) | Code | T-05.1 |
| **T-06.2** | Service method to record consultation notes and mark appointment completed | Code | T-06.1 |
| **T-06.3** | Doctor consultation entry form | Code | T-06.2, T-01.3 |
| **T-06.4** | Unit and permission tests verifying only assigned doctors can add notes | Test — automated | T-06.2 |
| **T-06.5** | Manual verification of clinical note entry screen | Test — manual | T-06.3 |

---

#### US-07: As a doctor, I want to read a patient's previous records, so that I can review their clinical history

- **Blocked by:** US-06

| ID | Task | Kind | Depends on |
| :--- | :--- | :---: | :--- |
| **T-07.1** | Service method retrieving previous consultation records for authorized doctor | Code | T-06.1 |
| **T-07.2** | Clinical history view interface in doctor portal | Code | T-07.1 |
| **T-07.3** | Automated permission tests checking non-medical staff receive 403 on records | Test — automated | T-07.1 |
| **T-07.4** | Manual verification of the clinical-history interface | Test — manual | T-07.2 |

---

#### US-08: As a doctor, I want to export my authorised data to CSV, so that I have a portable clinical summary

- **Blocked by:** US-06

| ID | Task | Kind | Depends on |
| :--- | :--- | :---: | :--- |
| **T-08.1** | Service method generating CSV format from consultation data | Code | T-06.1 |
| **T-08.2** | Role-protected CSV download route and interface trigger | Code | T-08.1, T-01.3 |
| **T-08.3** | Automated tests asserting CSV header correctness and unauthorized role refusal | Test — automated | T-08.2 |
| **T-08.4** | Manual verification of the CSV download flow | Test — manual | T-08.2 |

---

#### US-09 to US-21

Each remaining story has three sub-issues on the board: `T-XX.1` (implementation), `T-XX.2` (automated tests), and `T-XX.3` (manual verification). Both testing tasks are blocked by the implementation task. A story is split further when it enters a sprint.

---

#### E6 Platform and Pipeline Tasks

- **Blocked by:** None

| ID | Task | Kind | Depends on |
| :--- | :--- | :---: | :--- |
| **T-P.1** | Continuous Integration workflow on GitHub Actions (linting, build, unit tests) | Pipeline | None |
| **T-P.2** | Multi-stage Dockerfile and GitHub Actions workflow publishing image to GHCR | Pipeline | T-P.1 |
| **T-P.3** | Playwright test setup integrated into GitHub Actions CI | Pipeline | T-P.2, US-05 |
| **T-P.4** | Application health endpoint (`/health`), metrics (`/metrics`), and [monitoring](./docs/monitoring.md) | Code | None |
| **T-P.5** | FastAPI skeleton, container image, and Compose | Code | None |
| **T-P.6** | Versioned releases, image promotion, and CI report | Pipeline | T-P.1, T-P.2 |
| **T-P.7** | Deployment script with smoke test and rollback | Pipeline | T-P.6 |
| **T-P.8** | Deployment from the pipeline, with approval for production | Pipeline | T-P.7 |
| **T-P.9** | Self-hosted runner for the deployments | Pipeline | T-P.8 |
| **T-P.10** | [Report](#16-browser-automation-report) comparing browser automation tools | Report | T-P.3 |
| **T-P.11** | Evidence of the pipeline: reports in every release and a log of every deployment | Pipeline | T-P.3, T-P.6, T-P.8 |

---

### 6.3 Dependencies

- **Between stories (decides sprint order):** `US-05` is blocked by `US-02` and `US-03` — you cannot book an appointment before doctors and patients exist. Nearly everything is blocked by `US-01`, because nothing is reachable before login.
- **Between tasks (decides branch order):** `T-05.6` is blocked by `T-05.4` — you cannot write an end-to-end test for a form that does not exist. Within a story, the order is model, then service, then interface, then tests.
- **Cycle prevention:** If A is blocked by B and B is blocked by A, split one. Authentication and the user model are decoupled so the base user entity (`T-01.1`) unblocks the app without waiting for user administration (`US-10`).

---

## 7. Estimation

### 7.1 Story Points and Why Not Hours

Points compare stories to each other. Hours commit to a calendar you do not control.

Five factors drive story point values:

1. **Amount of work:** Number of tasks, files, and volume of implementation.
2. **Technical complexity:** Difficult logic, relational queries, concurrency or security checks.
3. **Uncertainty:** New technologies, tools, or libraries not used before.
4. **Dependencies:** Blocked work carrying coordination risk.
5. **Testing effort:** Business rules with multiple boundary cases versus simple forms.

When working alone alongside other courses, available hours fluctuate wildly, but relative points remain stable: a 5-point story represents the same complexity regardless of the week, keeping velocity measurable.

---

### 7.2 The Scale and Anchor

The project uses the following scale:

- **1 (Trivial):** Understood completely, no new technology, one or two files, barely any test.
- **2 (Small):** Routine work on something that already exists. A form field, a list view.
- **3 (Standard):** Several tasks, a few tests, nothing you have not done before. **The anchor lives here.**
- **5 (Substantial):** Multiple layers, a business rule worth testing properly, some fiddly cases.
- **8 (Large or unfamiliar):** New technology, security, or something you will have to read about first.
- **13 (Too big):** Not an estimate — a signal. Split it before it enters a sprint.

**The Anchor Story:**  
`US-03: Register a new patient` is declared as **3 points**. All other estimates answer the question: *"Is this bigger or smaller than registering a patient?"*

---

### 7.3 Backlog Estimates

| ID | User story / Deliverable | Points | What drives the number |
| :---: | :--- | :---: | :--- |
| **US-01** | Log in and reach only my permitted functionality | **8** | Security, sessions, role enforcement everywhere. Uncertainty, not volume. |
| **US-02** | Register a doctor with a specialisation | **2** | Routine create form on a new but simple entity. |
| **US-03** | Register a new patient *(Anchor)* | **3** | The anchor. Several fields, validation, one test task. |
| **US-04** | Search for an existing patient | **2** | One query, one list view, little to get wrong. |
| **US-05** | Schedule an appointment without double-booking | **5** | Two foreign keys and a business rule with real boundary cases. |
| **US-06** | Record diagnosis and visit notes | **3** | Comparable to registering a patient, with an authorisation check. |
| **US-07** | Read a patient's previous records | **2** | Straightforward query and read view restricted to assigned doctor. |
| **US-08** | Export authorised data to CSV | **3** | Simple output, but the authorisation filter is easy to get wrong. |
| **US-09** | Edit patient contact details | **2** | Routine form update on an existing entity. |
| **US-10** | Manage user accounts and assign roles | **5** | Depends on US-01 and touches the permission model again. |
| **US-11** | View my scheduled appointments | **2** | Filtered query on existing appointments. |
| **US-12** | Doctor cancel or update appointment | **2** | Status update restricted to doctor's own calendar. |
| **US-13** | Receptionist update or cancel appointment | **2** | Rescheduling with conflict rule check. |
| **US-14** | Track appointment status | **1** | Simple status flag transition. |
| **US-15** | Update doctor details | **2** | Routine update form on existing doctor entity. |
| **US-16** | Deactivate an unavailable doctor | **2** | Soft deactivation flag update. |
| **US-17** | Deactivate a patient record | **2** | Soft deactivation preserving historical appointments. |
| **US-18** | Deactivate a user account | **2** | Active status toggle invalidating future logins. |
| **US-19** | Daily schedule filtering *(Invented)* | **3** | Multi-attribute search by doctor and specialisation. |
| **US-20** | Diagnosis search and filter *(Invented)* | **3** | Query filter on patient consultation notes. |
| **US-21** | User security audit trail *(Invented)* | **3** | Audit event logging and read-only administrator log view. |
| **CI setup** | Continuous Integration pipeline | **5** | Workflow setup, headless test runners, PR checks. High uncertainty. |
| **CD** | Container build and GHCR publishing | **3** | Dockerfile creation, registry authentication and tagging. |
| **E2E** | Playwright test automation | **3** | Headless browser execution wired into CI. |
| **Metrics** | Health endpoint and system metrics | **2** | Simple health check route and status metrics. |

---

## 8. Sprint backlogs

### 8.1 Velocity and Planning

The opening estimate was **12 to 15 points** per sprint. Sprints 1 to 4 completed **0 story points**: planning and workflow documentation were finished, but no story was built. There is therefore no measured velocity yet, and Sprint 5 will provide the first one. Pipeline tasks carry points and consume sprint capacity alongside application features.

---

### 8.2 Sprint Plan (re-planned on 28 December 2026)

The original plan covered 48 points and left `US-11` to `US-21` (24 points) without a sprint. Comparing this document with the GitHub Project exposed that gap. The new plan contains all 72 points:

| Sprint | Dates | Goal | Stories | Pts |
| :---: | :--- | :--- | :--- | :---: |
| **5** | 28 Dec – 10 Jan | Walking skeleton: login and registration work, CI is green | US-01, US-02, US-03, CI setup | **18** |
| **6** | 11 – 24 Jan | Booking without conflicts, accounts, image published | US-04, US-05, US-09, US-10, CD | **17** |
| **7** | 25 Jan – 7 Feb | Clinical records and the full appointment lifecycle | US-06, US-07, US-11 to US-17 | **18** |
| **8** | 8 – 21 Feb | Export, invented stories, E2E tests, monitoring | US-08, US-18 to US-21, E2E, metrics | **19** |

**Risk:** every sprint is above the opening estimate of 12 to 15 points. If Sprint 5 confirms a lower velocity, the first items to leave the plan are the `P3` stories (`US-19`, `US-20`, `US-21`; 9 points).

---

### 8.3 Dependency Verification

- Sprint 5 delivers authentication (`US-01`) and the doctor and patient entities (`US-02`, `US-03`), unblocking scheduling.
- Sprint 6 delivers booking (`US-05`) and accounts (`US-10`), unblocking clinical notes, appointment changes, and account deactivation.
- Sprint 7 delivers clinical notes (`US-06`) before the history that reads them (`US-07`).
- Sprint 8 depends only on earlier sprints: `US-08` needs `US-06`; `US-18` and `US-21` need `US-10`; `US-19` needs `US-05`; `US-20` needs `US-07`; and E2E needs `US-05` and the published image.

No story is scheduled in a sprint before its prerequisites. Within a sprint, the native *blocked by* relationships decide the order.

---

## 9. Tools and stack

- **Language — Python:** Python keeps the application code concise and is well suited to building and testing a small web service quickly.
- **Framework — FastAPI:** FastAPI provides typed request validation, straightforward route protection, and an ASGI application that containerises cleanly.
- **Pages — Jinja2 templates:** The server renders the pages, so the project needs no separate front-end build.
- **Database — PostgreSQL:** PostgreSQL supports the relational constraints required for patients, doctors, appointments, and the no-double-booking rule, and has an official container image.
- **Test runner — pytest:** pytest is lightweight, widely supported by the Python ecosystem, and runs reliably in headless GitHub Actions CI.
- **Monitoring — Prometheus and Grafana:** They measure the running application without sending data outside; the [comparison](#15-monitoring-and-observability-report) explains the choice.
- **End-to-end testing — Playwright for Python:** Playwright can exercise the browser workflows required by the Definition of Done and runs headlessly in CI; the [comparison with Selenium](#16-browser-automation-report) explains the choice.

---

## 10. GitHub Project

The product backlog is managed in the [Hospital Management GitHub Project](https://github.com/users/Bienvee3/projects/1).

The board uses the columns Backlog, Ready, In Progress, In Review, and Done, with a work-in-progress limit of 2 for In Progress and In Review. Every story has points, a priority, and a sprint.

---

## 11. Branching strategy

| Criterion | GitHub Flow (feature branching) | Git Flow | Trunk-based |
| :--- | :--- | :--- | :--- |
| Permanent branches | `main` | `main` and `develop` | `main` |
| Branch lifetime | Days, until the pull request merges | Days to a whole release | Hours, two days at most |
| Release | Tag on `main` | `release/*` branch, then a tag | Tag on `main`, unfinished work behind flags |
| Advantages | Simple; every change has an issue, a pull request, and checks | Separates released code; supports several versions and hotfixes | Constant integration; very few conflicts |
| Disadvantages | Long-lived branches bring conflicts back | Double merges, more conflicts, slower delivery | Needs a strong test suite and flag discipline |

**Chosen: GitHub Flow.**

1. **Team size:** one developer, so a `develop` branch would coordinate nobody.
2. **Release frequency:** one version in production, with no parallel maintenance.
3. **Test maturity:** the automated suite is new and small, which rules out trunk-based development for now.
4. **CI/CD fit:** a pull request runs the checks, a merge to `main` publishes a development image, and a `v*` tag publishes a release.

The full policy is in the [branching strategy](./docs/branching-strategy.md), the daily routine is in the [Git workflow](./docs/git-workflow.md), and the exercises behind this comparison are in the [Lab 5 practice log](./docs/lab5-practice.md).

---

## 12. Running and testing the application

Docker is the only requirement.

```bash
cp .env.example .env     # then set POSTGRES_PASSWORD and SEED_PASSWORD
docker compose up -d --build --wait
```

Open <http://localhost:8000> and log in as `receptionist`, `doctor`, or `administrator` with the password in `SEED_PASSWORD`. Compose creates the tables and these demonstration accounts before the application starts. An administrator can register doctors with their specialisation and weekly hours; receptionists and administrators can register patients, and book, change, or cancel appointments.

Doctors record consultations, read the history of their patients, and download their records as CSV. Each doctor needs an account for that. An administrator creates it in **Accounts** and links it to the registered doctor: **Doctors**, then **Choose** in the column **Login account**.

The API documentation is at <http://localhost:8000/docs> and the health check at <http://localhost:8000/health>. Build commands, image stages, and measurements are in [Building the container image](./docs/docker-build.md).

Lint and unit tests run with `docker build --target test .`. GitHub Actions runs them on every pull request, followed by integration tests and end-to-end tests against the built image; `main` accepts a merge only when all three jobs pass. Test levels, commands, and evidence are in [Testing and continuous integration](./docs/testing.md); the browser tests have [their own page](./docs/ui-tests.md).

Published versions are in [GitHub Releases](https://github.com/Bienvee3/HospitalManagement/releases) and at `ghcr.io/bienvee3/hospitalmanagement`. [Publishing](./docs/publishing.md) explains how to run one without building it. [Deployment](./docs/deployment.md) explains how to put one in the test or production environment.

---

## 13. Continuous integration and versioning report

### 13.1 Why this project needs continuous integration

The application stores medical data, separates three roles, and must never book a doctor twice. A mistake in any of these can go unnoticed on a developer's computer: the page still opens, but the wrong person can read it. The project also depends on parts that no single test sees together: Python code, a PostgreSQL schema, and a container image.

Without CI, checking all of that would depend on one person remembering to run every command, on one computer, before each merge. CI runs the same checks, in a clean environment, on every change.

### 13.2 What it improves

**Workflow.** Each pull request goes through three jobs, from cheapest to most expensive: lint and unit tests (about 25 seconds), integration tests against PostgreSQL (20 to 40 seconds), and the built image tested over HTTP and in a browser (1 to 4 minutes). A failed job stops the next ones, so a simple mistake is reported in seconds. A merge into `main` publishes the image that was tested; nobody builds or uploads anything by hand.

**Errors.** Each level finds mistakes that the others cannot. These are real cases from this repository:

| Problem | Found by | Why it would have been missed |
| :--- | :--- | :--- |
| Inactive accounts could log in (deliberate) | Unit tests | The login page looks the same |
| Logging out left the session valid (deliberate) | Integration tests | The browser had already deleted its cookie |
| The image listened on the wrong port (deliberate) | End-to-end tests | The source code was correct |
| Pipeline scripts were not executable (**not** deliberate) | First CI job, in 15 seconds | Windows ignores that permission, so they worked locally |
| `pip` brought five high-severity vulnerabilities into the image (**not** deliberate) | Image scan | Every test passed |

**Collaboration.** `main` accepts a change only through a pull request with the three jobs green, including from the administrator. In a team, this means that anyone can start from `main` knowing that it works, that reviewers can discuss design instead of running tests by hand, and that nobody has to ask whether a change was tested: the result is next to the code. This is an individual project, so it benefits today from the record and the blocked merges; the rest would apply as soon as a second person joined.

### 13.3 Cost and limits

CI needs maintenance and adds a few minutes to each change. It only finds what a test or a scan looks for: when all jobs pass, the known rules hold, but the application may still contain errors. That is why the tests themselves were checked by [breaking the code on purpose](./docs/testing.md#breaking-the-code-on-purpose).

**Where the jobs run.** Build, tests, and packaging run on GitHub's computers, and the deployments on the project's own [self-hosted runner](./docs/self-hosted-runner.md). The repository is public, so anyone can open a pull request, and CI runs the code it contains. The self-hosted runner can use Docker, which is access to the whole computer and to the deployed application; on GitHub's side, every job gets a clean computer that is deleted afterwards. The deployment is the part that needs the project's computer: GitHub cannot reach it from outside, and the application has to stay running there. The cost is that deployments wait while that computer is off.

### 13.4 Versioning strategy

Releases use **Semantic Versioning**: MAJOR for incompatible changes, MINOR for new functions, and PATCH for corrections. It was chosen over dates or plain build numbers because the number tells the reader whether updating is safe. While the version is `0.x`, an incompatible change increases MINOR.

| Git event | Version | Purpose |
| :--- | :--- | :--- |
| Pull request | None | Build and test only |
| Merge into `main` | `0.3.0-dev.42` | Development |
| Tag `v0.3.0-rc.1` | `0.3.0-rc.1` | Acceptance testing |
| Tag `v0.3.0` | `0.3.0` | Production |

- **The version comes from Git.** Creating a tag is the only manual step, and a malformed tag is rejected.
- **The image is built once.** A release gives a new name to the image that CI tested, so the candidate and the release have the same digest. Rebuilding could bring in different content that no test has seen.
- **Published versions never change.** A correction gets a new number. Deployments use an exact version or a digest, never `latest`.
- **It fits GitHub Flow.** There is one permanent branch and one version in production, so tags on `main` are enough and no release branches are needed.

The complete rules are in [Versioning](./docs/versioning.md). How to release, revoke a credential, or withdraw a version is in [Publishing](./docs/publishing.md).

---

## 14. Deployment

A published version reaches an environment with one command, `./deploy/deploy.sh test 0.3.0`. It updates the database, replaces the container, and runs a smoke test; if the new version fails, the previous one returns by itself. `./deploy/deploy.sh test rollback` goes back by hand.

The strategy is **regular deployment**: stop the old version, start the new one. With one person, one computer, and few users, it is the one that can be operated safely, and the interruption is short. Measured with real versions on 30 December 2026:

| Change | Users without service |
| :--- | ---: |
| `0.2.0` → `0.3.0` | 1.9 s |
| Rollback to `0.2.0` | 1.9 s |
| Version with a broken login, rejected by the smoke test | 10.5 s |
| Version that never starts, rejected by the health check | 42.2 s |

Blue-green would remove the interruption at the cost of a proxy and a second copy of the application. The reasons, the steps, the rollback rule for the database, and who decides are in [Deployment](./docs/deployment.md).

The pipeline runs the same script. Every merge into `main` is deployed to `test`; a release tag waits for the owner's approval and is then deployed to `production`; a pull request is never deployed. The deployments run on the project's own computer through a [self-hosted runner](./docs/self-hosted-runner.md), so the application stays available. The jobs, the secrets, and the steps to release and roll back are in [Pipeline](./docs/pipeline.md).

What the pipeline delivers:

| Artifact | Where | Kept |
| :--- | :--- | :--- |
| Container image, built once and tested | [GHCR](https://github.com/Bienvee3/HospitalManagement/pkgs/container/hospitalmanagement) | Always |
| Release notes with the digest of the image | [GitHub Releases](https://github.com/Bienvee3/HospitalManagement/releases) | Always |
| Test, coverage, and scan reports, and container logs of the tested image | `reports-<version>.zip` in each release since `0.6.0` | Always |
| The same reports for every pull request and merge | Artifacts of the CI run | 90 days |
| Log of each deployment and what was running afterwards | Artifact `deployment-log` | 90 days |

---

## 15. Monitoring and observability report

### 15.1 Why this project needs it

Tests and the smoke test check a version before and just after it is deployed. They cannot see what happens later: a fault in one of every hundred requests passes a smoke test of ten, and a database can stop at night. **Monitoring** answers *what is failing* with known measurements and alerts. **Observability** is being able to find out *why*, also for problems that nobody foresaw, by combining three kinds of data:

| Data | Answers | In this project |
| :--- | :--- | :--- |
| Metrics: numbers over time | How many, how fast, since when | Prometheus |
| Logs: events with their detail | What happened in this case | `docker logs` |
| Traces: the path of one request through several services | Where the time went | Not needed: there is one service |

### 15.2 Tools considered

| | Prometheus and Grafana | ELK (Elasticsearch, Logstash, Kibana) | Azure Application Insights |
| :--- | :--- | :--- | :--- |
| Best at | Metrics, alerts, and dashboards | Searching large amounts of logs | Requests, failures, and traces of an application, with little code |
| Runs | On our computer, two containers | On our computer, three services | In Azure |
| Cost | Free; under 1 GB of memory | Free to start; Elasticsearch alone usually needs more memory than this whole project | Pay for the data sent; needs an Azure account |
| Data | Stays here | Stays here | Leaves for the cloud |
| Weak at | The detail of one request | Simple numbers are expensive to keep as text | Ties the project to one provider |

**Suggested for each parameter:** Prometheus for the application (requests, errors, time to answer) and its process (memory, processor); its exporters, such as `node_exporter` and `postgres_exporter`, for the whole computer and PostgreSQL if the project grows; ELK or Grafana Loki for logs once there are several servers.

### 15.3 Decision

**Prometheus with Grafana.** The questions of this project are numbers: is it up, what percentage fails, does it answer within the two seconds of NFR-01, how many double bookings were prevented. It runs on the same computer as the application, costs nothing, and sends no hospital data to anyone. The configuration, the alerts, and the dashboard are files in this repository, so they are reviewed and tested like the code. Application Insights would be the better choice if the application already ran in Azure, and ELK if the main problem were searching logs.

### 15.4 What was implemented

`docker compose -f monitoring/compose.yml up -d --wait` starts a dashboard for the three environments at <http://localhost:3000>, with four alerts. In a rehearsal the database was stopped: the application still answered, the dashboard showed the errors and the slow answers, and the alert fired after a minute.

![Dashboard while the database is stopped](./docs/images/monitoring-database-down.jpg)

The metrics, the reasons, the rehearsal, and the limits are in [Monitoring](./docs/monitoring.md).

---

## 16. Browser automation report

### 16.1 What this project needs

Some mistakes only show in a browser: a wrong label, a missing menu entry, a form that is sent twice. The tests must run three stories in two browsers on every pull request, without a screen, and a failure must explain itself, because nobody was watching.

### 16.2 Tools compared

| | Playwright | Selenium |
| :--- | :--- | :--- |
| How it works | One library controls its own builds of the browsers | Each browser has a driver program that follows WebDriver, a W3C standard |
| Browsers | Chromium, Firefox, and WebKit builds; also the installed Chrome and Edge | The installed Chrome, Edge, Firefox, and Safari |
| Languages | JavaScript, Python, Java, .NET | Those and Ruby |
| Finding elements | By role, label, or text, as a user does; CSS and XPath too | By id, name, CSS, or XPath |
| Waiting | Actions wait until the element is ready, and checks repeat until they are true | Waits for the page to load; the test has to write the other waits |
| Separate tests | A new session inside the same browser | A new browser, or the same one after deleting its cookies |
| Answering in place of the server | `page.route`, in every browser | Newer, through WebDriver BiDi |
| After a failure | A trace: each step, the page before and after it, and the network | A screenshot and the page source, saved by the test |
| **Advantages** | Less code; waiting and evidence of failures are included | Real browsers, a standard, many years of examples, and Grid for running on many computers |
| **Disadvantages** | Not the real Safari or Firefox; tied to one project's builds | Waits and failure evidence are the work of the team; drivers behave differently |

### 16.3 Trial with this application

Two existing tests were written again with Selenium 4.55 and run against the same container. Both tools could test both scenarios; the difference was the work needed.

| Login scenario, seconds per test | Chromium / Chrome | Firefox |
| :--- | ---: | ---: |
| Playwright, new session | **0.9** | 1.6 |
| Selenium, new browser | 1.9 | 3.7 |
| Selenium, same browser without cookies | 1.5 | **1.0** |

- **Speed does not decide.** Playwright was about twice as fast with a clean start, but Selenium won in Firefox when it kept the browser open.
- **Dates:** Selenium types like a keyboard, so in Chrome `2027-01-08` became the year 0108. The test had to set the value with JavaScript. Playwright's `fill` worked in both browsers.
- **Server error:** answering 503 worked in Firefox. In Chrome, Selenium's click never returned, and the test needed a click delayed with JavaScript. With Playwright, one line worked in both.

The code, the versions, and how the times were measured are in [UI tests](./docs/ui-tests.md#trial-with-selenium).

### 16.4 Decision

**Playwright,** for reasons that this project has shown:

1. **The pages are read as a user reads them.** Tests look for the button "Log in", so a missing label fails the test.
2. **Nothing sleeps.** Every form loads a new page, and Playwright waits for it without extra code.
3. **The network is part of the tests.** Two scenarios need a failing or slow server, and one of them found [a real bug](./docs/ui-tests.md#the-bug-they-found).
4. **A failure in CI can be replayed.** The pipeline saves a trace of each one.

The cost is accepted: no requirement asks for Safari, and Playwright's Firefox is close to the real one but not the same. Selenium would be the better choice if the hospital needed the real Safari, if a large Selenium suite already existed, or if the tests had to run on many kinds of computers at once.

### 16.5 In the pipeline

The 19 tests run in Chromium and Firefox on every pull request and every merge, before the image is published, so a failure stops the publication. An example is the [run that built the image of version 0.6.0](https://github.com/Bienvee3/HospitalManagement/actions/runs/53165739921); its artifact `e2e-reports` holds the HTML reports, and [UI tests](./docs/ui-tests.md#in-the-pipeline) shows one of them.

![Successful run of the pipeline: lint and unit tests, integration tests, image and end-to-end tests, and deployment to the test environment, with three report artifacts](./docs/images/successful-run.jpg)
