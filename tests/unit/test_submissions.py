from app.submissions import submission_key

FORM = {"form_id": "a1", "full_name": "Ivan Marić", "phone": "+385912345678"}


def test_the_same_form_has_the_same_key_in_any_order():
    assert submission_key(FORM) == submission_key(dict(reversed(FORM.items())))


def test_a_corrected_form_and_a_newly_opened_one_have_another_key():
    keys = {
        submission_key(FORM),
        submission_key(FORM | {"phone": "+385912345679"}),
        submission_key(FORM | {"form_id": "b2"}),
    }

    assert len(keys) == 3


def test_a_request_without_form_id_has_no_key():
    assert submission_key({"full_name": "Ivan Marić"}) is None
    assert submission_key(FORM | {"form_id": ""}) is None
