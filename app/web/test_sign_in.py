"""Signing up, being let in, and signing in. Uses the made-up banks of test_privacy.py."""
import re

import pytest
from fastapi.testclient import TestClient

from app.db.connection import connect
from app.db.passwords import hash_password
from app.db.sample import insert
from app.web.main import app
from app.web.test_privacy import PASSWORD, form_token, records, try_password  # noqa: F401

ADMIN_EMAIL = "admin@test.invalid"


@pytest.fixture
def admin(records):  # noqa: F811
    """An admin who is signed in."""
    with connect() as db:
        db.execute("DELETE FROM users WHERE email = %s", [ADMIN_EMAIL])
        insert(db, "users", dict(email=ADMIN_EMAIL, password_hash=hash_password(PASSWORD), role="ADMIN", approved=True))
    client = TestClient(app)
    assert try_password(client, PASSWORD, ADMIN_EMAIL) == 303
    yield client
    with connect() as db:
        db.execute("DELETE FROM users WHERE email = %s", [ADMIN_EMAIL])


def sign_up(email, bank):
    client = TestClient(app)
    answer = client.post("/signup", data={"email": email, "password": PASSWORD, "bank": bank, "csrf": form_token(client)},
                         follow_redirects=False)
    assert answer.status_code == 303
    return client


def click(client, path):
    """Press the button of the form that posts to this path."""
    page = client.get("/admin").text
    assert f'action="{path}"' in page
    token = re.search(r'name="csrf" value="([^"]+)"', page)
    assert token and client.post(path, data={"csrf": token[1]}, follow_redirects=False).status_code == 303


def user_id(email):
    with connect() as db:
        return db.execute("SELECT id FROM users WHERE email = %s", [email]).fetchone()["id"]


def test_the_admin_lets_in_the_person_they_choose_and_not_who_came_first(admin):
    with connect() as db:
        insert(db, "banks", dict(bank="TEST-N"))
    stranger = sign_up("stranger@test.invalid", "TEST-N")
    officer = sign_up("officer@test.invalid", "TEST-N")
    assert officer.get("/cases").status_code == 403
    assert "Approve TEST-N and let in stranger@test.invalid" in admin.get("/admin").text
    click(admin, f"/admin/users/{user_id('officer@test.invalid')}/approve")  # one click opens the bank too
    assert officer.get("/cases").status_code == 200
    assert stranger.get("/cases").status_code == 403


def test_approving_a_bank_lets_nobody_in_and_an_officer_does_not_open_a_suspended_bank(admin):
    with connect() as db:
        insert(db, "banks", dict(bank="TEST-N"))
    officer = sign_up("officer@test.invalid", "TEST-N")
    token = form_token(admin)
    assert admin.post("/admin/banks/TEST-N/approve", data={"csrf": token}, follow_redirects=False).status_code == 303
    assert officer.get("/cases").status_code == 403
    click(admin, "/admin/banks/TEST-N/suspend")
    click(admin, f"/admin/users/{user_id('officer@test.invalid')}/approve")
    assert "is paused" in officer.get("/cases").text
    click(admin, "/admin/banks/TEST-N/approve")
    assert officer.get("/cases").status_code == 200
