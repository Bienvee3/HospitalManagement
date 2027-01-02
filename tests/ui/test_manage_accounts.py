"""US-10 in a real browser, against the running container."""

from uuid import uuid4

import pytest
from pages import Accounts, LoginPage
from playwright.sync_api import Page, expect

PASSWORD = "correct horse battery"


@pytest.mark.smoke
@pytest.mark.signed_in_as("administrator")
def test_a_new_account_is_corrected_created_and_used(page: Page):
    username = f"ui-{uuid4().hex}"  # the database keeps the accounts of earlier runs
    accounts = Accounts(page)
    accounts.open()

    accounts.start(username, "Receptionist")
    accounts.submit(PASSWORD, "correct horse buttery")
    expect(page.get_by_text("Enter the same password again")).to_be_visible()
    expect(page.get_by_label("Username")).to_have_value(username)
    expect(accounts.password).to_have_value("")

    accounts.submit(PASSWORD, PASSWORD)
    expect(accounts.message).to_have_text(f"{username} can log in as receptionist.")

    page.context.clear_cookies()  # the session of the other tests stays open
    login = LoginPage(page)
    login.open()
    login.log_in(username, PASSWORD)
    expect(page.get_by_role("heading", name="Receptionist dashboard")).to_be_visible()


@pytest.mark.signed_in_as("administrator")
def test_an_administrator_changes_the_role_of_an_account_but_not_their_own(page: Page, records):
    username = records.account("receptionist")
    accounts = Accounts(page)
    accounts.open()

    accounts.change_role(username, "Doctor")

    expect(accounts.message).to_have_text(f"{username} now works as doctor.")
    expect(accounts.row(username)).to_contain_text("Doctor")
    expect(page.get_by_role("link", name="Change the role of administrator")).to_have_count(0)
