"""The passwords of everyone who signed up before must keep working."""
import base64
import hashlib

import pytest

from app.db.passwords import check_password, hash_password


def test_a_new_hash_uses_the_advised_work() -> None:
    stored = hash_password("correct horse")
    assert stored.startswith("scrypt$5$")
    assert check_password("correct horse", stored) and not check_password("wrong horse", stored)


def test_a_hash_from_before_still_works() -> None:
    salt = b"0123456789abcdef"
    digest = hashlib.scrypt(b"correct horse", salt=salt, n=2**14, r=8, p=1)
    stored = f"scrypt${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"
    assert check_password("correct horse", stored) and not check_password("wrong horse", stored)


@pytest.mark.parametrize("stored", ["", "scrypt", "scrypt$x$YQ==$YQ==", "scrypt$5$a$b"])
def test_a_broken_hash_lets_nobody_in(stored: str) -> None:
    assert not check_password("", stored)
