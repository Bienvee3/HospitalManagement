"""What the registration forms share: field types, error messages, and reading the request."""

import re
from collections.abc import Mapping
from typing import Annotated

from fastapi import Depends, Request
from pydantic import BeforeValidator, StringConstraints, ValidationError

type Errors = dict[str, str]


class AlreadyRegistered(Exception):
    """The database already holds a record with the same unique value."""


def remove_phone_separators(value: str) -> str:
    return re.sub(r"[\s()/.-]", "", value)


OneLine = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[^\x00-\x1f\x7f]+$")]
Name = Annotated[OneLine, StringConstraints(max_length=100)]
Phone = Annotated[
    str,
    BeforeValidator(remove_phone_separators),
    StringConstraints(pattern=r"^\+?[0-9]{6,15}$"),
]
Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        to_lower=True,
        max_length=254,
        pattern=r"^[^@\s\x00-\x1f]+@[^@\s\x00-\x1f]+\.[^@\s\x00-\x1f]+$",
    ),
]


def field_errors(error: ValidationError, messages: Mapping[str, str]) -> Errors:
    """One message per invalid field. An invalid part of a field is named `field.part`."""
    return {
        ".".join(str(part) for part in item["loc"][:2]): messages[str(item["loc"][0])]
        for item in error.errors()
    }


async def get_form(request: Request) -> dict[str, str]:
    """The submitted text fields. The rules decide what is missing, not the framework."""
    form = await request.form()
    return {name: value for name, value in form.items() if isinstance(value, str)}


SubmittedForm = Annotated[dict[str, str], Depends(get_form)]
