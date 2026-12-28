import bcrypt

COST = 12  # NFR-03 requires at least 10
MAX_BYTES = 72  # bcrypt cannot process more


def hash_password(password: str) -> str:
    encoded = password.encode()
    if len(encoded) > MAX_BYTES:
        raise ValueError(f"The password is longer than {MAX_BYTES} bytes")
    return bcrypt.hashpw(encoded, bcrypt.gensalt(COST)).decode()


def verify_password(password: str, password_hash: str) -> bool:
    encoded = password.encode()
    return len(encoded) <= MAX_BYTES and bcrypt.checkpw(encoded, password_hash.encode())
