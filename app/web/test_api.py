"""The JSON routes: what each role gets, and that nobody gets more than their page shows. Uses the made-up banks of test_privacy.py."""
import re

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from httpx2 import Response
from psycopg.types.json import Jsonb

from app.db.connection import connect
from app.db.sample import insert
from app.types import Row
from app.web import page_data
from app.web.main import api, app
from app.web.test_privacy import PASSWORD, PRIVATE, RUN, add_case, records, viewer  # noqa: F401
from app.web.test_sign_in import ADMIN_EMAIL, admin  # noqa: F401

CASE = f"/api/cases/{RUN}/K-1"
READS = ("/api/cases", CASE, "/api/messages", "/api/notices", "/api/documents", "/api/documents/X", "/api/method", "/api/admin")
ROUTES = [route for route in api.router.routes if isinstance(route, APIRoute)]
POSTS = [re.sub(r"\{\w+\}", "1", route.path) for route in ROUTES if "POST" in (route.methods or ())]


def post(client: TestClient, path: str, **fields: str) -> Response:
    return client.post(path, data={**fields, "csrf": client.get("/api/session").json()["csrf"]})


def enter(bank: str) -> TestClient:
    client = TestClient(app)
    assert post(client, "/api/login", email=f"{bank.lower()}@test.invalid", password=PASSWORD).json() == {"ok": True}
    return client


def change(sql: str) -> None:
    with connect() as db:
        db.execute(sql.encode())


def test_every_route_is_read_or_checked() -> None:
    """A new GET route must be added to READS, so that the tests below cover it."""
    reads = {route.path for route in ROUTES if "GET" in (route.methods or ())} - {"/api/session", "/api/banks"}
    assert reads == {re.sub(r"/X$", "/{document_id}", path).replace(f"{RUN}/K-1", "{run_key}/{case_id}") for path in READS}
    assert len(POSTS) == 11


def test_signed_out_gets_nothing() -> None:
    client = TestClient(app)
    found = client.get("/api/session").json()
    assert found["state"] == "signed_out" and found["viewer"] is None and found["csrf"]
    for path in READS:
        answer = client.get(path, follow_redirects=False)
        assert answer.status_code == 401 and set(answer.json()) == {"error", "title", "text"}
    for path in (path for path in POSTS if path not in ("/api/login", "/api/logout", "/api/signup")):
        assert post(client, path).status_code == 401


@pytest.mark.parametrize(("state", "sql"), [
    ("waiting", "UPDATE users SET approved = false WHERE email = 'a@test.invalid'"),
    ("waiting", "UPDATE banks SET status = 'PENDING' WHERE bank = 'TEST-A'"),
    ("suspended", "UPDATE banks SET status = 'SUSPENDED' WHERE bank = 'TEST-A'")])
def test_a_waiting_or_suspended_officer_gets_nothing_from_the_next_request_on(state: str, sql: str) -> None:
    client = enter("A")
    assert client.get(CASE).status_code == 200
    change(sql)
    for path in READS:
        answer = client.get(path)
        assert answer.status_code == 403 and answer.json()["error"] == state
        assert set(answer.json()) == {"error", "title", "text"} and "PRIVATE" not in answer.text
    for path in (path for path in POSTS if path not in ("/api/login", "/api/logout", "/api/signup")):
        assert post(client, path).status_code == 403
    found = client.get("/api/session").json()
    assert found["state"] == state and found["viewer"] == {
        "email": "a@test.invalid", "bank": "TEST-A", "admin": False, "sample_loaded": False}


def test_a_post_without_the_token_changes_nothing(admin: TestClient) -> None:  # noqa: F811
    with connect() as db:
        notice = insert(db, "notices", dict(bank="TEST-A", title="Keep", body="Keep"))  # noqa: F841
    for client in (TestClient(app), enter("A"), admin):
        for path in POSTS:
            for fields in ({}, {"csrf": "wrong"}, {"csrf": ""}):
                answer = client.post(path, data=fields)
                assert answer.status_code in (401, 403, 404), path  # 404: a route that this role does not have
                assert "ok" not in answer.json()
    assert enter("A").post("/api/notices", data={"title": "x", "body": "y"}).status_code == 403
    assert [(row["title"], row["body"]) for row in page_data.list_notices(viewer("TEST-A"))] == [("Keep", "Keep")]


def test_a_bank_that_is_not_in_the_case_gets_404_like_for_a_case_that_does_not_exist() -> None:
    client = enter("D")
    foreign, missing = client.get(CASE), client.get(f"/api/cases/{RUN}/K-99")
    assert foreign.status_code == missing.status_code == 404 and foreign.json() == missing.json()
    assert client.get("/api/cases").json() == client.get("/api/messages").json() == []
    assert client.get("/api/admin").status_code == 404
    for path in (f"{CASE}/corrections", f"{CASE}/corrections/1/take-back"):
        answer = post(client, path, account_id="TB-222222", verdict="HONEST", why="x")
        assert answer.status_code == 404 and "TEST-" not in answer.text and "TB-" not in answer.text


def test_a_bank_on_the_path_gets_no_private_word_and_only_its_own_transfers() -> None:
    client = enter("B")
    answer = client.get(CASE)
    case = answer.json()
    everything = answer.text + client.get("/api/cases").text + client.get("/api/messages").text
    assert not [word for word in PRIVATE if word in everything]
    assert case["on_path"] is True and case["hidden_note"] and case["messages"] == [] and case["freezes"] == []
    assert case["message_to_caller"] is case["report_to_bank"] is case["unsure_reason"] is None
    assert [step["reason"] for step in case["steps"]] == ["Shared reason", "TEST-B full reason"]
    assert case["steps"][0]["evidence"] == case["steps"][0]["points"] == [] and case["steps"][0]["unsure_about"] is None
    assert [(hop["from"], hop["to"]) for hop in case["hops"]] == [("TA-***11", "TB-222222")]
    assert "TEST-C" not in answer.text
    assert case["money_map"]["columns"] == [
        [{"bank": "TEST-A", "account": "TA-***11", "state": "SENT", "amount": 50000, "again": None}],
        [{"bank": "TEST-B", "account": "TB-222222", "state": "NOT_FROZEN", "amount": None, "again": None}]]
    assert case["money_map"]["arrows"] == [{"amount": 50000, "payments": 1, "cash": False, "from": [0, 0], "to": [1, 0],
                                            "text": "TEST-A TA-***11 to TEST-B TB-222222"}]


def test_the_customers_bank_gets_its_customer_and_the_admin_gets_all(admin: TestClient) -> None:  # noqa: F811
    own, all_of_it = enter("A").get(CASE).json(), admin.get(CASE).json()
    assert own["report_to_bank"] == "PRIVATE-REPORT" and own["messages"][0]["text"].startswith("PRIVATE-MESSAGE")
    assert own["steps"][1]["reason"] == "Short reason" and own["hops"][0]["to"] == "TB-***22"
    assert all_of_it["steps"][1]["reason"] == "TEST-B full reason" and all_of_it["hops"][0]["to"] == "TB-222222"
    assert RUN in [row["run_key"] for row in admin.get("/api/cases").json()]
    assert {bank["bank"] for bank in admin.get("/api/admin").json()["banks"]} >= {"TEST-A", "TEST-B", "TEST-D"}
    assert admin.get("/api/notices").status_code == 404  # the admin has no bank


def test_an_answer_names_only_fields_that_the_page_shows() -> None:
    """A new field in page_data.py must not reach a browser by itself."""
    client = enter("A")
    row = next(row for row in client.get("/api/cases").json() if row["run_key"] == RUN)
    summary = {"run_key", "run_id", "case_id", "opened_at", "run_over", "outcome", "outcome_word", "outcome_text", "victim_bank",
               "only_reported", "stolen_amount", "frozen_amount", "urgent", "unsure", "unsure_reason", "llm_cost_usd"}
    assert set(row) == summary | {"linked"}
    case = client.get(CASE).json()
    assert set(case) == summary | {"on_path", "sureness", "doubts", "hidden_note", "confidence", "message_to_caller", "report_to_bank",
                                   "hidden_link", "messages", "steps", "hops", "freezes", "money_map", "linked_cases"}
    assert set(case["steps"][0]) == {"id", "at", "title", "reason", "document_id", "evidence", "confidence", "unsure_about",
                                     "result", "ok", "points", "used", "decision"}


def test_the_map_says_what_each_box_says() -> None:
    """Two payments in, one part frozen, one part cash, and money that comes back to an account."""
    add_case("K-5", "TEST-A", ("TA-1000", "TEST-A", "TB-5555", "TEST-B"), ("TB-5555", "TEST-B", "TC-5555", "TEST-C"),
             ("TC-5555", "TEST-C", "TB-5555", "TEST-B"), ("TB-5555", "TEST-B", "CASH", "CASH"))
    with connect() as db:
        insert(db, "freezes", dict(run_key=RUN, freeze_id="F-5", case_id="K-5", bank="TEST-C", account_id="TC-5555",
                                   amount=300, status="ACTIVE"))
    drawn = enter("A").get(f"/api/cases/{RUN}/K-5").json()["money_map"]
    assert [[(box["state"], box["amount"], box["again"]) for box in column] for column in drawn["columns"]] == [
        [("SENT", 700, None)], [("AGAIN", None, 3)], [("FROZEN", 300, None)], [("PASSED_ON", None, None)], [("CASH", 700, None)]]
    assert [(arrow["from"], arrow["to"], arrow["cash"]) for arrow in drawn["arrows"]] == [
        ([0, 0], [1, 0], False), ([1, 0], [2, 0], False), ([2, 0], [3, 0], False), ([3, 0], [4, 0], True)]


@pytest.fixture
def decided(records: None) -> None:  # noqa: F811
    with connect() as db:
        insert(db, "steps", dict(run_key=RUN, case_id="K-1", bank="TEST-B", type="ACCOUNT_SCORE", title="Freeze: TB-222222",
                                 shared_text="Short", about=Jsonb({
                                     "account_id": "TB-222222", "first_receiver": True, "signs": ["is_new"], "correction_id": None})))


def decision(client: TestClient, case: str = CASE) -> list[Row]:
    return [step["decision"] for step in client.get(case).json()["steps"] if step["decision"]]


def test_a_correction_is_made_read_and_taken_back_only_by_the_own_bank(decided: None) -> None:
    client, other = enter("B"), enter("A")
    assert decision(client) == [{"account_id": "TB-222222", "correction": None}] and decision(other) == []
    wrong = post(client, f"{CASE}/corrections", account_id="TB-222222", verdict="", why=" ")
    assert wrong.status_code == 422 and set(wrong.json()["errors"]) == {"verdict", "why"}
    assert post(other, f"{CASE}/corrections", account_id="TB-222222", verdict="HONEST", why="x").status_code == 404
    assert post(client, f"{CASE}/corrections", account_id="TB-222222", verdict="HONEST", why="PRIVATE-WHY").json() == {"ok": True}
    made = decision(client)[0]["correction"]
    assert client.get(CASE).json()["doubts"] and other.get(CASE).json()["doubts"] == []
    assert set(made) == {"id", "who", "email", "at", "says", "why"} and made["why"] == "PRIVATE-WHY"
    assert "PRIVATE-WHY" not in other.get(CASE).text
    assert post(other, f"{CASE}/corrections/{made['id']}/take-back").status_code == 404
    assert post(client, f"{CASE}/corrections/{made['id']}/take-back").json() == {"ok": True}
    assert decision(client) == [{"account_id": "TB-222222", "correction": None}]


def test_a_used_correction_names_its_case_only_to_who_may_open_it_and_never_its_writers_email(decided: None) -> None:
    client = enter("B")
    assert post(client, f"{CASE}/corrections", account_id="TB-222222", verdict="HONEST", why="PRIVATE-WHY").status_code == 200
    add_case("K-2", "TEST-A", ("TA-1", "TEST-A", "TB-777777", "TEST-B"))
    with connect() as db:
        insert(db, "steps", dict(run_key=RUN, case_id="K-2", bank="TEST-B", title="Watch: TB-777777", shared_text="Short",
                                 about=Jsonb({"account_id": "TB-777777", "first_receiver": True, "signs": ["is_new"], "followed": True,
                                              "correction_id": decision(client)[0]["correction"]["id"]})))

    def used() -> list[Row]:
        return [step["used"] for step in client.get(f"/api/cases/{RUN}/K-2").json()["steps"] if step["used"]]

    found, = used()
    assert found["case"]["case_id"] == "K-1" and found["followed"] is True and "email" not in found and "b@test" not in str(found)
    change(f"DELETE FROM case_banks WHERE run_key = '{RUN}' AND case_id = 'K-1' AND bank = 'TEST-B'")
    assert used()[0]["case"] is None
    assert "PRIVATE-WHY" not in enter("A").get(f"/api/cases/{RUN}/K-2").text


def test_signing_in_and_out(records: None) -> None:  # noqa: F811
    client = TestClient(app)
    wrong = post(client, "/api/login", email="a@test.invalid", password="wrong")
    assert wrong.status_code == 422 and wrong.json()["errors"] == {"password": "The email or the password is wrong."}
    assert post(client, "/api/login", email=" A@Test.invalid ", password=PASSWORD).json() == {"ok": True}
    assert [cookie for cookie in client.cookies if cookie.startswith("known_")]  # so a stranger cannot lock this browser out
    found = client.get("/api/session").json()
    assert found["state"] == "ok" and set(found["viewer"]) == {"email", "bank", "admin", "sample_loaded"}
    thief = TestClient(app, cookies=dict(client.cookies))
    assert thief.get(CASE).status_code == 200
    assert post(client, "/api/logout").json() == {"ok": True}
    assert thief.get(CASE).status_code == client.get(CASE).status_code == 401


def test_the_login_limit_counts_here_too(records: None) -> None:  # noqa: F811
    client = TestClient(app)
    tries = [post(client, "/api/login", email="a@test.invalid", password=f"wrong {n}") for n in range(6)]
    assert [answer.status_code for answer in tries] == [422] * 5 + [429] and "Too many" in tries[-1].json()["errors"]["password"]
    page = client.post("/login", data={"email": "a@test.invalid", "password": PASSWORD,
                                       "csrf": client.get("/api/session").json()["csrf"]})
    assert page.status_code == 429  # both doors count together


def test_signing_up_waits_for_the_admin(admin: TestClient) -> None:  # noqa: F811
    client = TestClient(app)
    wrong = post(client, "/api/signup", email="x", password="short", bank="NO-BANK")
    assert wrong.status_code == 422 and set(wrong.json()["errors"]) == {"email", "password", "bank"}
    assert "TEST-A" in client.get("/api/banks").json()
    assert post(client, "/api/signup", email="new@test.invalid", password=PASSWORD, bank="TEST-A").json() == {"ok": True}
    assert client.get("/api/session").json()["state"] == "waiting" and client.get("/api/cases").status_code == 403
    officer = next(user for user in admin.get("/api/admin").json()["users"] if user["email"] == "new@test.invalid")
    assert set(officer) == {"id", "email", "bank", "approved"}
    assert post(client, f"/api/admin/users/{officer['id']}/approve").status_code == 403
    assert post(admin, f"/api/admin/users/{officer['id']}/approve").json() == {"ok": True}
    assert client.get("/api/cases").status_code == 200
    assert post(enter("B"), "/api/admin/banks/TEST-A/suspend").status_code == 404  # an officer is no admin
    assert post(admin, "/api/admin/banks/TEST-A/suspend").json() == {"ok": True}
    assert client.get("/api/cases").json()["error"] == "suspended"
    assert post(admin, "/api/admin/banks/TEST-A/approve").json() == {"ok": True} and client.get("/api/cases").status_code == 200


def test_only_the_own_bank_reads_and_changes_a_notice(records: None) -> None:  # noqa: F811
    own, other = enter("A"), enter("D")
    assert set(post(own, "/api/notices", title="", body="").json()["errors"]) == {"title", "body"}
    assert post(own, "/api/notices", title="First", body="text").json() == {"ok": True}
    notice, = own.get("/api/notices").json()
    assert notice["title"] == "First" and other.get("/api/notices").json() == []
    path = f"/api/notices/{notice['id']}"
    assert post(other, path, title="x", body="y").status_code == post(other, f"{path}/delete").status_code == 404
    assert post(own, path, title="Second", body="text").json() == {"ok": True}
    assert own.get("/api/notices").json()[0]["title"] == "Second"
    assert post(own, f"{path}/delete").json() == {"ok": True} and own.get("/api/notices").json() == []


def test_documents_and_method_are_complete(records: None) -> None:  # noqa: F811
    client = enter("A")
    first = client.get("/api/documents").json()[0]
    assert set(first) == {"document_id", "issuer", "title", "effective", "in_force"}
    assert client.get(f"/api/documents/{first['document_id']}").json().keys() == first.keys() | {"text"}
    assert client.get("/api/documents/NO-SUCH").status_code == 404
    shown = client.get("/api/method").json()
    assert shown["bars"]["freeze"] and shown["theft"] and shown["account"] and shown["design"] and shown["tried"] and shown["sources"]


def test_errors_are_json_and_say_nothing_private(records: None) -> None:  # noqa: F811
    client = TestClient(app, raise_server_exceptions=False)
    assert post(client, "/api/login", email="a\x00@test.invalid", password="x").status_code == 422
    client = enter("A")
    assert client.get("/api/cases/%00/K-1").json()["title"] == "That did not work"
    assert post(client, "/api/notices", title="x", body="y" * 1_100_000).status_code == 413
    assert client.get("/api/cases").headers["cache-control"] == "no-store"
