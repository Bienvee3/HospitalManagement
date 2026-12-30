from datetime import time

import pytest
from pydantic import ValidationError

from app.doctors import MESSAGES, SPECIALISATIONS, read_details
from app.forms import field_errors

FORM = {
    "full_name": "Ana Horvat",
    "specialisation": "Cardiology",
    "phone": "+385 1 234 5678",
    "email": "ana.horvat@example.com",
    "starts_at_0": "08:00",
    "ends_at_0": "14:00",
}


def errors_of(**changes):
    with pytest.raises(ValidationError) as error:
        read_details(FORM | changes)
    return field_errors(error.value, MESSAGES)


def test_a_complete_form_is_accepted_and_normalised():
    details = read_details(FORM | {"full_name": " Ana Horvat ", "email": "Ana.Horvat@Example.com"})

    assert details.full_name == "Ana Horvat"
    assert details.email == "ana.horvat@example.com"
    assert details.phone == "+38512345678"
    assert list(details.availability) == [0]
    assert details.availability[0].starts_at == time(8)


@pytest.mark.parametrize("field", ["full_name", "specialisation", "phone", "email"])
@pytest.mark.parametrize("empty", ["", "   "])
def test_every_field_is_required(field, empty):
    assert errors_of(**{field: empty}) == {field: MESSAGES[field]}


def test_an_empty_request_reports_every_field():
    with pytest.raises(ValidationError) as error:
        read_details({})

    assert field_errors(error.value, MESSAGES) == MESSAGES


def test_a_specialisation_outside_the_list_is_rejected():
    assert "Astrology" not in SPECIALISATIONS
    assert list(errors_of(specialisation="Astrology")) == ["specialisation"]


@pytest.mark.parametrize(
    ("field", "longest"),
    [("full_name", "a" * 100), ("phone", "1" * 15), ("email", "a" * 242 + "@example.com")],
)
def test_the_longest_value_fits_and_one_more_character_does_not(field, longest):
    assert getattr(read_details(FORM | {field: longest}), field) == longest
    assert list(errors_of(**{field: "1" + longest})) == [field]


@pytest.mark.parametrize("email", ["ana", "ana@example", "@example.com", "ana @example.com"])
def test_a_malformed_email_is_rejected(email):
    assert list(errors_of(email=email)) == ["email"]


@pytest.mark.parametrize("phone", ["12345", "+", "call me", "123456x"])
def test_a_malformed_phone_is_rejected(phone):
    assert list(errors_of(phone=phone)) == ["phone"]


@pytest.mark.parametrize(
    ("starts_at", "ends_at"),
    [
        ("08:00", ""),
        ("", "14:00"),
        ("14:00", "08:00"),
        ("08:00", "08:00"),  # exact limit: no time at all
        ("25:00", "26:00"),
    ],
)
def test_a_day_needs_a_start_and_a_later_end(starts_at, ends_at):
    assert list(errors_of(starts_at_2=starts_at, ends_at_2=ends_at)) == ["availability.2"]


def test_one_minute_is_enough():
    details = read_details(FORM | {"starts_at_6": "23:58", "ends_at_6": "23:59"})

    assert list(details.availability) == [0, 6]


def test_at_least_one_day_is_required():
    assert errors_of(starts_at_0="", ends_at_0="") == {"availability": MESSAGES["availability"]}
