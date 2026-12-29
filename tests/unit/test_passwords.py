import pytest

from app.passwords import COST, hash_password, verify_password

PASSWORD = "correct horse"


@pytest.fixture(scope="module")
def password_hash():
    return hash_password(PASSWORD)


def test_the_hash_hides_the_password_and_uses_the_required_cost(password_hash):
    assert PASSWORD not in password_hash
    assert password_hash.startswith(f"$2b${COST}$")
    assert COST >= 10  # NFR-03


def test_equal_passwords_get_different_hashes(password_hash):
    assert hash_password(PASSWORD) != password_hash


@pytest.mark.parametrize(
    ("attempt", "accepted"),
    [(PASSWORD, True), ("Correct horse", False), (PASSWORD + " ", False), ("", False)],
)
def test_only_the_exact_password_is_accepted(password_hash, attempt, accepted):
    assert verify_password(attempt, password_hash) is accepted


def test_the_longest_password_is_72_bytes():
    longest = "ñ" * 36  # two bytes per letter

    password_hash = hash_password(longest)

    assert verify_password(longest, password_hash)
    assert not verify_password(longest + "a", password_hash)
    with pytest.raises(ValueError, match="72 bytes"):
        hash_password(longest + "a")
