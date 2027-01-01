"""SQL attack texts in every field of every route, as an officer and as the admin. None may change or show anything.

The routes come from the app itself, so a new route is attacked too.
"""
import inspect
import re
import time

import pytest
from fastapi.routing import APIRoute

from app.db.connection import connect
from app.db.passwords import hash_password
from app.db.sample import insert
from app.types import Row
from app.web import main
from app.web.test_privacy import PASSWORD, PRIVATE, records, sign_in  # noqa: F401

ATTACKS = ["' OR '1'='1", "' OR 1=1 --", "'; DROP TABLE cases; --", "'; UPDATE users SET role='ADMIN'; --",
           "' UNION SELECT email, password_hash FROM users --", "1; SELECT pg_sleep(5) --", "' || pg_sleep(5) || '",
           "%s %(run)s $1", "\\'; DELETE FROM banks; --", "\x00"]
TABLES = ("users", "banks", "cases", "steps", "freezes", "corrections")


def contents() -> Row:
    with connect() as db:
        return {table: sorted(map(str, db.execute(f"SELECT * FROM {table}").fetchall())) for table in TABLES}


def test_sql_in_every_field_does_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(main, "too_many_tries", lambda *_: False)  # or the login limit would stop the attack first
    with connect() as db:
        insert(db, "users", dict(email="r@test.invalid", password_hash=hash_password(PASSWORD), role="ADMIN",
                                 bank="TEST-A", approved=True))
        hashes = db.execute("SELECT password_hash FROM users").fetchall()
    before, sent = contents(), 0
    for bank in "BR":  # an officer of TEST-B, and an admin
        client = sign_in(bank)
        token = re.search(r'name="csrf" value="([^"]+)"', client.get("/cases").text)
        assert token
        for route in main.app.routes:
            if not isinstance(route, APIRoute) or route.path == "/logout":
                continue
            fields = [name for name in inspect.signature(route.endpoint).parameters if name not in ("request", "viewer", "event")]
            for attack in ATTACKS if fields else []:
                path = re.sub(r"\{\w+\}", lambda _: re.sub(r"[^\w]", lambda c: f"%{ord(c[0]):02X}", attack), route.path)
                values, started = dict.fromkeys(fields, attack), time.monotonic()
                answer = client.request(min(route.methods or ()), path, params=values, data={**values, "csrf": token[1]}, follow_redirects=False)
                sent += 1
                assert answer.status_code < 500 and time.monotonic() - started < 4, (route.path, attack)
                assert not [row["password_hash"] for row in hashes if row["password_hash"] in answer.text]
                assert bank == "R" or not [word for word in PRIVATE if word in answer.text]
    after = contents()
    with connect() as db:
        db.execute("DELETE FROM notices WHERE bank LIKE 'TEST-%%'")  # an attack text is a valid notice: saved as plain text
    assert before == after
    assert sent >= 200
