"""Password hashing with scrypt from the Python standard library."""

import base64
import hashlib
import hmac
import os

COST, BLOCK, PARALLEL = 2**14, 8, 1


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=COST, r=BLOCK, p=PARALLEL)
    return "scrypt$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(digest).decode()


def check_password(password: str, stored: str) -> bool:
    try:
        salt, digest = (base64.b64decode(part) for part in stored.split("$")[1:])
    except ValueError:
        return False
    given = hashlib.scrypt(password.encode(), salt=salt, n=COST, r=BLOCK, p=PARALLEL)
    return hmac.compare_digest(given, digest)
