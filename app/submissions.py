"""A form sent twice, by a double click or after a lost answer, saves one record."""

import json
from collections.abc import Mapping
from hashlib import sha256

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Submitted


def submission_key(form: Mapping[str, str]) -> str | None:
    """Every opened form has another `form_id`, and a corrected form has other values.

    So only the same form, sent again without changes, has the same key.
    """
    if not form.get("form_id"):
        return None
    return sha256(json.dumps(sorted(form.items())).encode()).hexdigest()


def save_once[Record: Submitted](
    db: Session, record: Record, key: str | None, conflict: type[Exception]
) -> Record:
    """Save the record, or return the one that the same form saved before.

    The database decides, so it also works when both requests arrive at the same moment.
    Any other clash raises `conflict`.
    """
    model = type(record)
    record.submission = key
    db.add(record)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        saved = db.scalar(select(model).where(model.submission == key)) if key else None
        if saved is None:
            raise conflict from error
        return saved
    return record
