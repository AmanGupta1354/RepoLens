"""Turns passwords, recovery codes and session tokens into hashes, so the database never holds the real ones."""

import hashlib
import hmac
import secrets

# scrypt is slow and needs 16 MB for each try, which makes guessing expensive. These numbers follow the advice of OWASP.
N, R, P = 2**14, 8, 5
CODE_LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # without I, L, O, 0 and 1, which look alike


def scrypt(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode("utf-8", "surrogatepass"), salt=salt, n=N, r=R, p=P)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"{salt.hex()}:{scrypt(password, salt).hex()}"


NOBODY = hash_password(secrets.token_hex())  # compared when an email is unknown, so that this takes as long as a wrong password


def is_password(password: str, stored: str) -> bool:
    salt, expected = stored.split(":")
    return hmac.compare_digest(scrypt(password, bytes.fromhex(salt)).hex(), expected)


def hash_token(token: str) -> str:
    """Enough for long random texts. Nobody can guess them, so they need no slow hash."""
    return hashlib.sha256(token.encode("utf-8", "surrogatepass")).hexdigest()


def new_recovery_code() -> str:
    """Such as K7QM-2XPA-9RTE-WH4C."""
    return "-".join("".join(secrets.choice(CODE_LETTERS) for _ in range(4)) for _ in range(4))


def hash_code(code: str) -> str:
    """Small letters, spaces and missing dashes are all fine when someone types the code."""
    return hash_token("".join(char for char in code.upper() if char.isalnum()))
