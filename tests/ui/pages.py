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
