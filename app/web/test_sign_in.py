"""Signing up, being let in, and signing in. Uses the made-up banks of test_privacy.py."""
import re
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.db.connection import connect
from app.db.sample import insert
from app.web.main import TRIES_PER_EMAIL, TRIES_PER_IP, app
from app.web.test_privacy import PASSWORD, PASSWORD_HASH, form_token, records, try_password  # noqa: F401

ADMIN_EMAIL = "admin@test.invalid"


@pytest.fixture
def admin(records: None) -> Iterator[TestClient]:  # noqa: F811
    """An admin who is signed in."""
    with connect() as db:
        db.execute("DELETE FROM users WHERE email = %s", [ADMIN_EMAIL])
        insert(db, "users", dict(email=ADMIN_EMAIL, password_hash=PASSWORD_HASH, role="ADMIN", approved=True))
    client = TestClient(app)
    assert try_password(client, PASSWORD, ADMIN_EMAIL) == 303
    yield client
    with connect() as db:
        db.execute("DELETE FROM users WHERE email = %s", [ADMIN_EMAIL])


def sign_up(email: str, bank: str) -> TestClient:
    client = TestClient(app)
    answer = client.post("/signup", data={"email": email, "password": PASSWORD, "bank": bank, "csrf": form_token(client)},
                         follow_redirects=False)
    assert answer.status_code == 303
    return client


def click(client: TestClient, path: str) -> None:
    """Press the button of the form that posts to this path."""
    page = client.get("/admin").text
    assert f'action="{path}"' in page
    token = re.search(r'name="csrf" value="([^"]+)"', page)
    assert token and client.post(path, data={"csrf": token[1]}, follow_redirects=False).status_code == 303


def user_id(email: str) -> int:
    with connect() as db:
        return db.execute("SELECT id FROM users WHERE email = %s", [email]).fetchall()[0]["id"]


def test_the_admin_lets_in_the_person_they_choose_and_not_who_came_first(admin: TestClient) -> None:
    with connect() as db:
        insert(db, "banks", dict(bank="TEST-N"))
    stranger = sign_up("stranger@test.invalid", "TEST-N")
    officer = sign_up("officer@test.invalid", "TEST-N")
    assert officer.get("/cases").status_code == 403
    assert "Approve TEST-N and let in stranger@test.invalid" in admin.get("/admin").text
    click(admin, f"/admin/users/{user_id('officer@test.invalid')}/approve")  # one click opens the bank too
    assert officer.get("/cases").status_code == 200
    assert stranger.get("/cases").status_code == 403


def test_approving_a_bank_lets_nobody_in_and_an_officer_does_not_open_a_suspended_bank(admin: TestClient) -> None:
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


def test_many_addresses_cannot_guess_one_password_and_cannot_lock_out_its_owner(records: None) -> None:  # noqa: F811
    owner = TestClient(app)
    assert try_password(owner, PASSWORD) == 303  # this browser is known from now on
    with connect() as db:
        for n in range(TRIES_PER_EMAIL):
            insert(db, "door_tries", dict(ip=f"test-{n}", what="a@test.invalid"))
        for _ in range(TRIES_PER_IP):
            insert(db, "door_tries", dict(ip="testclient", what="someone@test.invalid"))
    stranger = TestClient(app, client=("test-new", 1))
    assert try_password(stranger, PASSWORD) == 429
    assert try_password(stranger, PASSWORD, "b@test.invalid") == 303  # other accounts still work
    assert try_password(owner, PASSWORD) == 303


def test_a_known_browser_has_a_limit_too_and_its_mark_cannot_be_made_up(records: None) -> None:  # noqa: F811
    owner = TestClient(app)
    assert try_password(owner, PASSWORD) == 303
    name, = (cookie for cookie in owner.cookies if cookie.startswith("known_"))
    forger = TestClient(app, client=("test-new", 1), cookies={name: "0" * 64})
    assert [try_password(forger, "wrong") for _ in range(6)] == [422] * 5 + [429]
    assert [try_password(owner, "wrong") for _ in range(6)] == [422] * 5 + [429]
