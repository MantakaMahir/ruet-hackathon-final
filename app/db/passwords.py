"""Password hashing with scrypt from the Python standard library."""

import base64
import hashlib
import hmac
import os

COST, BLOCK, PARALLEL = 2**14, 8, 5  # one of the settings OWASP advises. It needs 16 MB, others need up to 128 MB


def scrypt(password: str, salt: bytes, parallel: int) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=COST, r=BLOCK, p=parallel)


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = scrypt(password, salt, PARALLEL)
    return f"scrypt${PARALLEL}${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def check_password(password: str, stored: str) -> bool:
    """Our first hashes do not name their `parallel`, which was 1. They keep working."""
    try:
        *work, salt, digest = stored.split("$")[1:]
        parallel = int(work[0]) if work else 1
        salt, digest = base64.b64decode(salt), base64.b64decode(digest)
    except ValueError:
        return False
    given = scrypt(password, salt, parallel)
    if parallel < PARALLEL:
        scrypt(password, salt, PARALLEL - parallel)  # as slow as the others, or the time tells that the email exists
    return hmac.compare_digest(given, digest)
