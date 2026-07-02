import hashlib
import secrets
import time


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.sha256(f"{salt}:{password}".encode("utf-8")).hexdigest()
    return f"sha256${salt}${digest}"


def verify_password(password: str, password_hash: str) -> bool:
    try:
        algorithm, salt, digest = password_hash.split("$", 2)
    except ValueError:
        return False

    if algorithm != "sha256":
        return False

    expected = hashlib.sha256(f"{salt}:{password}".encode("utf-8")).hexdigest()
    return secrets.compare_digest(expected, digest)


def create_token(user_id: int) -> str:
    nonce = secrets.token_hex(8)
    return f"edu-{user_id}-{int(time.time())}-{nonce}"


def get_user_id_from_token(token: str) -> int | None:
    parts = token.split("-")
    if len(parts) < 4 or parts[0] != "edu":
        return None

    try:
        return int(parts[1])
    except ValueError:
        return None
