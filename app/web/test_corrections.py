"""Who may mark a decision as wrong. Uses the made-up banks of test_privacy.py."""
import re

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from psycopg.types.json import Jsonb

from app.db.connection import connect
from app.db.sample import insert
from app.types import Row
from app.web import page_data
from app.web.test_privacy import RUN, form_token, records, sign_in, viewer  # noqa: F401

CASE = f"/cases/{RUN}/K-1"
WHY = "PRIVATE-WHY <b>he</b> sells phones to TC-444444"


@pytest.fixture(autouse=True)
def decided(records: None) -> None:  # noqa: F811
    """We decided about an account of TEST-B, in the case of a TEST-A customer."""
    with connect() as db:
        insert(db, "steps", dict(run_key=RUN, case_id="K-1", bank="TEST-B", type="ACCOUNT_SCORE", title="Freeze: TB-222222",
                                 reason="Score", shared_text="Short", about=Jsonb({
                                     "account_id": "TB-222222", "first_receiver": True, "signs": ["is_new"], "correction_id": None})))


def mark(client: TestClient, **changes: str) -> Response:
    data = {"account_id": "TB-222222", "verdict": "HONEST", "why": WHY, "csrf": form_token(client), **changes}
    return client.post(f"{CASE}/corrections", data=data, follow_redirects=False)


def made() -> list[Row]:
    with connect() as db:
        return db.execute("SELECT c.*, u.email FROM corrections c JOIN users u ON u.id = c.user_id WHERE run_key = %s"
                          " ORDER BY c.id", [RUN]).fetchall()


def test_an_officer_marks_and_takes_back_a_decision_of_the_own_bank() -> None:
    client = sign_in("B")
    assert "Is this decision wrong?" in client.get(CASE).text
    assert mark(client).status_code == 303
    row, = made()
    assert (row["bank"], row["email"], row["signs"], row["verdict"]) == ("TEST-B", "b@test.invalid", ["is_new"], "HONEST")
    page = client.get(CASE).text
    assert page.count("A bank officer says that TB-222222 is honest") == 1  # the case is closed, so no later step says it
    with connect() as db:
        db.execute("UPDATE steps SET unsure_about = 'New; A bank officer says that TB-222222 is honest' WHERE run_key = %s"
                   " AND bank = 'TEST-B' AND about IS NOT NULL", [RUN])
    assert client.get(CASE).text.count("What we are unsure about") == 1
    assert client.get(CASE).text.count("<li>A bank officer says that TB-222222 is honest") == 0  # said by the step now
    assert "Marked as wrong" in page and "PRIVATE-WHY &lt;b&gt;" in page and "TC-***44" in page and "TC-444444" not in page

    assert mark(client, verdict="FREEZE").status_code == 303                 # a second one replaces the first
    assert [row["taken_back_at_real"] is None for row in made()] == [False, True]
    found = re.search(r'action="([^"]+/take-back)"', client.get(CASE).text)
    assert found and client.post(found[1]).status_code == 403                # no form token
    assert client.post(found[1], data={"csrf": form_token(client)}, follow_redirects=False).status_code == 303
    assert "Is this decision wrong?" in client.get(CASE).text and "PRIVATE-WHY" not in client.get(CASE).text


def test_another_bank_cannot_mark_read_or_take_back() -> None:
    assert mark(sign_in("B")).status_code == 303
    path = f"{CASE}/corrections/{made()[0]['id']}/take-back"
    for bank in "AD":  # A is the customer's bank and sees the case. D has nothing to do with it
        client = sign_in(bank)
        assert mark(client).status_code == 404
        assert client.post(path, data={"csrf": form_token(client)}).status_code == 404
        page = client.get(CASE).text
        assert "PRIVATE-WHY" not in page and "Marked as wrong" not in page and "Is this decision wrong?" not in page
    assert len(made()) == 1 and made()[0]["taken_back_at_real"] is None


def test_a_bad_form_is_shown_again_and_saves_nothing() -> None:
    client = sign_in("B")
    assert mark(client, csrf="wrong").status_code == 403
    assert mark(client, account_id="TC-444444").status_code == 404
    answer = mark(client, verdict="")
    assert answer.status_code == 422 and "Choose what is wrong." in answer.text and "PRIVATE-WHY &lt;b&gt;" in answer.text
    assert mark(client, why="  ").status_code == 422 and mark(client, why="x" * 301).status_code == 422
    assert made() == []


def test_a_later_case_shows_the_correction_only_to_the_bank_that_made_it() -> None:
    assert mark(sign_in("B")).status_code == 303
    with connect() as db:
        insert(db, "cases", dict(run_key=RUN, case_id="K-2", victim_bank="TEST-A"))
        for bank, role in (("TEST-A", "VICTIM"), ("TEST-B", "ON_PATH")):
            insert(db, "case_banks", dict(run_key=RUN, case_id="K-2", bank=bank, role=role))
        insert(db, "steps", dict(run_key=RUN, case_id="K-2", bank="TEST-B", title="Watch: TB-777777", shared_text="Short",
                                 about=Jsonb({"account_id": "TB-777777", "first_receiver": True, "signs": ["is_new"],
                                              "correction_id": made()[0]["id"], "followed": True})))
    own, other = (sign_in(bank).get(f"/cases/{RUN}/K-2").text for bank in "BA")
    assert "correction was used here" in own and "An officer of TEST-B wrote on" in own and "PRIVATE-WHY" in own and f'href="{CASE}"' in own
    assert "PRIVATE-WHY" not in other and "correction was used" not in other
    assert page_data.get_case(viewer("TEST-D"), RUN, "K-2") is None
