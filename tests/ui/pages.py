"""The only place that knows how to find the elements of each page."""

from playwright.sync_api import Page


def open_from_menu(page: Page, name: str) -> None:
    page.goto("/")
    page.get_by_role("navigation").get_by_role("link", name=name).click()


class LoginPage:
    def __init__(self, page: Page):
        self.page = page
        self.error = page.get_by_role("alert")

    def open(self) -> None:
        self.page.goto("/login")

    def log_in(self, username: str, password: str) -> None:
        self.page.get_by_label("Username").fill(username)
        self.page.get_by_label("Password").fill(password)
        self.page.get_by_role("button", name="Log in").click()


class DoctorForm:
    def __init__(self, page: Page):
        self.page = page

    def open(self) -> None:
        open_from_menu(self.page, "Doctors")
        self.page.get_by_role("link", name="Register doctor").click()

    def fill(self, name: str, specialisation: str, phone: str, email: str) -> None:
        self.page.get_by_label("Full name").fill(name)
        self.page.get_by_label("Specialisation").select_option(specialisation)
        self.page.get_by_label("Phone").fill(phone)
        self.page.get_by_label("Email").fill(email)

    def set_hours(self, day: str, start: str, end: str) -> None:
        self.page.get_by_label(f"{day} from").fill(start)
        self.page.get_by_label(f"{day} to").fill(end)

    def submit(self) -> None:
        self.page.get_by_role("button", name="Register doctor").click()


class Accounts:
    def __init__(self, page: Page):
        self.page = page
        self.message = page.get_by_role("status")
        self.password = page.get_by_label("Password", exact=True)

    def open(self) -> None:
        open_from_menu(self.page, "Accounts")

    def row(self, username: str):
        return self.page.get_by_role("row", name=username)

    def start(self, username: str, role: str) -> None:
        self.page.get_by_role("link", name="Create account").click()
        self.page.get_by_label("Username").fill(username)
        self.page.get_by_label("Role").select_option(role)

    def submit(self, password: str, repeated: str) -> None:
        self.password.fill(password)
        self.page.get_by_label("Repeat the password").fill(repeated)
        self.page.get_by_role("button", name="Create account").click()

    def change_role(self, username: str, role: str) -> None:
        self.page.get_by_role("link", name=f"Change the role of {username}").click()
        self.page.get_by_label("Role").select_option(role)
        self.page.get_by_role("button", name="Save role").click()


class PatientForm:
    def __init__(self, page: Page):
        self.page = page

    def open(self) -> None:
        open_from_menu(self.page, "Patients")
        self.page.get_by_role("link", name="Register patient").click()

    def fill(self, name: str, date_of_birth: str, phone: str, address: str) -> None:
        self.page.get_by_label("Full name").fill(name)
        self.page.get_by_label("Date of birth").fill(date_of_birth)
        self.page.get_by_label("Phone").fill(phone)
        self.page.get_by_label("Address", exact=True).fill(address)

    def submit(self) -> None:
        self.page.get_by_role("button", name="Register patient").click()


class PatientList:
    def __init__(self, page: Page):
        self.page = page
        self.table = page.get_by_role("table")

    def open(self) -> None:
        open_from_menu(self.page, "Patients")

    def search(self, term: str) -> None:
        self.page.get_by_label("Name or identification number").fill(term)
        self.page.get_by_role("button", name="Search patients").click()

    def row(self, name: str):
        return self.page.get_by_role("row", name=name)


class BookingForm:
    def __init__(self, page: Page):
        self.page = page
        self.time = page.get_by_label("Time")
        self.patient = page.get_by_label("Patient")
        self.reason = page.get_by_label("Reason")
        self.button = page.get_by_role("button", name="Book appointment")
        self.confirmation = page.get_by_role("status")

    def open(self) -> None:
        open_from_menu(self.page, "Appointments")
        self.page.get_by_role("link", name="Book appointment").click()

    def choose_day(self, doctor_id: str, day: str) -> None:
        self.page.get_by_label("Doctor").select_option(doctor_id)
        self.page.get_by_label("Date").fill(day)
        self.page.get_by_role("button", name="Show free times").click()

    def fill(self, time: str, patient_id: str, reason: str) -> None:
        self.time.select_option(time)
        self.patient.select_option(patient_id)
        self.reason.fill(reason)

    def submit(self) -> None:
        self.button.click()


class Calendar:
    def __init__(self, page: Page):
        self.page = page
        self.message = page.get_by_role("status")

    def row(self, name: str):
        return self.page.get_by_role("row", name=name)

    def change(self, name: str, day: str, time: str) -> None:
        """The doctor and the reason stay as they are."""
        self.page.get_by_role("link", name=f"Change the appointment of {name}").click()
        self.page.get_by_label("Date").fill(day)
        self.page.get_by_role("button", name="Show free times").click()
        self.page.get_by_label("Time").select_option(time)
        self.page.get_by_role("button", name="Save changes").click()

    def cancel(self, name: str) -> None:
        self.page.get_by_role("link", name=f"Cancel the appointment of {name}").click()
        self.page.get_by_role("button", name="Cancel appointment").click()


class Consultations:
    def __init__(self, page: Page):
        self.page = page
        self.message = page.get_by_role("status")
        self.notes = page.get_by_label("Notes")
        self.download = page.get_by_role("link", name="Download all as CSV")

    def open(self) -> None:
        open_from_menu(self.page, "Consultations")

    def start(self, name: str) -> None:
        self.page.get_by_role("link", name=f"Record the consultation of {name}").click()

    def save(self, diagnosis: str, notes: str) -> None:
        """The visit date stays as the form proposes it."""
        self.page.get_by_label("Diagnosis").fill(diagnosis)
        self.notes.fill(notes)
        self.page.get_by_role("button", name="Save record").click()

    def open_history(self, name: str) -> None:
        self.page.get_by_role("link", name=f"Medical history of {name}").click()
