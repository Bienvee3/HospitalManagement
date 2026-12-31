from playwright.sync_api import Page


class LoginPage:
    """The only place that knows how to find the elements of the login form."""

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
        self.page.get_by_role("navigation").get_by_role("link", name="Doctors").click()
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


class PatientForm:
    def __init__(self, page: Page):
        self.page = page

    def open(self) -> None:
        self.page.get_by_role("navigation").get_by_role("link", name="Patients").click()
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

    def open(self) -> None:
        self.page.get_by_role("navigation").get_by_role("link", name="Patients").click()

    def search(self, term: str) -> None:
        self.page.get_by_label("Name or identification number").fill(term)
        self.page.get_by_role("button", name="Search patients").click()


class BookingForm:
    def __init__(self, page: Page):
        self.page = page
        self.time = page.get_by_label("Time")

    def open(self) -> None:
        self.page.get_by_role("navigation").get_by_role("link", name="Appointments").click()
        self.page.get_by_role("link", name="Book appointment").click()

    def choose_day(self, doctor_id: str, day: str) -> None:
        self.page.get_by_label("Doctor").select_option(doctor_id)
        self.page.get_by_label("Date").fill(day)
        self.page.get_by_role("button", name="Show free times").click()

    def fill(self, time: str, patient_id: str, reason: str) -> None:
        self.time.select_option(time)
        self.page.get_by_label("Patient").select_option(patient_id)
        self.page.get_by_label("Reason").fill(reason)

    def submit(self) -> None:
        self.page.get_by_role("button", name="Book appointment").click()
