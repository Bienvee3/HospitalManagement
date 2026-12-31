from datetime import UTC, date, datetime

import pytest
from pydantic import ValidationError

from app.forms import field_errors
from app.patients import MESSAGES, PatientSearch, hospital_date, read_details

TODAY = date(2027, 1, 11)
FORM = {
    "full_name": "Ivan Marić",
    "date_of_birth": "1990-02-28",
    "national_id": "12345678901",
    "phone": "+385 91 234 5678",
    "email": "ivan@example.com",
    "address": "Ilica 1, 10000 Zagreb",
}


def errors_of(**changes):
    with pytest.raises(ValidationError) as error:
        read_details(FORM | changes, TODAY)
    return field_errors(error.value, MESSAGES)


def test_a_complete_form_is_accepted_and_normalised():
    details = read_details(FORM | {"national_id": " ab 123-45 "}, TODAY)

    assert details.full_name == "Ivan Marić"
    assert details.date_of_birth == date(1990, 2, 28)
    assert details.national_id == "AB123-45"
    assert details.phone == "+385912345678"


@pytest.mark.parametrize("field", ["full_name", "date_of_birth", "phone", "address"])
@pytest.mark.parametrize("empty", ["", "   "])
def test_a_mandatory_field_cannot_be_empty(field, empty):
    assert errors_of(**{field: empty}) == {field: MESSAGES[field]}


def test_an_empty_request_reports_the_mandatory_fields():
    with pytest.raises(ValidationError) as error:
        read_details({}, TODAY)

    missing = field_errors(error.value, MESSAGES)
    assert set(missing) == {"full_name", "date_of_birth", "phone", "address"}


@pytest.mark.parametrize("empty", ["", "   "])
def test_the_number_and_the_email_are_optional(empty):
    details = read_details(FORM | {"national_id": empty, "email": empty}, TODAY)

    assert details.national_id is None
    assert details.email is None


@pytest.mark.parametrize(
    "written", ["28/02/1990", "1990-02-30", "19900228", "1990", "yesterday", "0"]
)
def test_a_date_in_another_format_or_that_does_not_exist_is_rejected(written):
    assert list(errors_of(date_of_birth=written)) == ["date_of_birth"]


@pytest.mark.parametrize("born", ["2027-01-11", "1897-01-01"])  # today, and the oldest year
def test_the_limits_of_the_date_of_birth_are_accepted(born):
    assert read_details(FORM | {"date_of_birth": born}, TODAY).date_of_birth.isoformat() == born


@pytest.mark.parametrize("born", ["2027-01-12", "1896-12-31"])
def test_a_date_of_birth_beyond_the_limits_is_rejected(born):
    assert list(errors_of(date_of_birth=born)) == ["date_of_birth"]


def test_a_baby_born_after_midnight_can_be_registered_at_once():
    just_after_midnight_in_zagreb = datetime(2027, 1, 10, 23, 30, tzinfo=UTC)

    assert hospital_date(just_after_midnight_in_zagreb) == TODAY


@pytest.mark.parametrize("number", ["1234", "1" * 21, "12345/6"])
def test_a_malformed_identification_number_is_rejected(number):
    assert list(errors_of(national_id=number)) == ["national_id"]


def test_a_malformed_optional_email_is_rejected():
    assert list(errors_of(email="ivan")) == ["email"]


def test_an_address_of_200_characters_fits_and_201_do_not():
    assert read_details(FORM | {"address": "a" * 200}, TODAY)
    assert list(errors_of(address="a" * 201)) == ["address"]


def test_a_search_loses_the_spaces_around_it_and_may_have_100_characters():
    assert PatientSearch(search="  Ivan Marić ").search == "Ivan Marić"
    assert PatientSearch(search="a" * 100)


@pytest.mark.parametrize("search", ["", "   ", "a" * 101, "Ivan\x00"])
def test_an_empty_or_impossible_search_is_rejected(search):
    with pytest.raises(ValidationError):
        PatientSearch(search=search)
