"""Who may see what. Uses two made-up banks in the real database and removes them afterwards.

    python -m pytest app/web
"""

import re
from collections.abc import Iterator, Sequence

import pytest
from fastapi.testclient import TestClient
from psycopg.types.json import Jsonb

from app.db.connection import Connection, connect
from app.db.passwords import hash_password
from app.db.sample import insert
from app.fraud.score import score_theft
from app.types import Row
from app.web import page_data
from app.web.main import app
from app.worker.records import save_usage

RUN, PASSWORD = "TEST-PRIVACY", "only-for-this-test"
PASSWORD_HASH = hash_password(PASSWORD)  # once, because it is slow on purpose
PRIVATE = ["PRIVATE-MESSAGE", "PRIVATE-REPLY", "PRIVATE-REPORT", "PRIVATE-UNSURE", "PRIVATE-REASON",
           "PRIVATE-EVIDENCE", "PRIVATE-POINT", "PRIVATE-DOUBT", "TA-111111", "TC-333333", "01711111111"]


def clean(db: Connection) -> None:
    db.execute("DELETE FROM runs WHERE run_key = %s", [RUN])
    db.execute("DELETE FROM door_tries WHERE ip LIKE 'test%%'")
    for table in ("notices", "users", "banks"):
        db.execute(f"DELETE FROM {table} WHERE bank LIKE 'TEST-%%'")


@pytest.fixture(autouse=True)
def records() -> Iterator[None]:
    """TEST-A's customer lost money. It went to TEST-B, then on to TEST-C. TEST-D has nothing to do with it."""
    rows = [
        ("runs", dict(run_key=RUN, status="ENDED", created_at_real="2000-01-01")),
        ("cases", dict(case_id="K-1", victim_bank="TEST-A", stolen_amount=50000, unsure=True, status="CLOSED",
                       unsure_reason="PRIVATE-UNSURE", message_to_caller="PRIVATE-REPLY",
                       report_to_bank="PRIVATE-REPORT")),
        ("case_banks", dict(case_id="K-1", bank="TEST-A", role="VICTIM")),
        ("case_banks", dict(case_id="K-1", bank="TEST-B", role="ON_PATH")),
        ("messages", dict(message_id="M-1", bank="TEST-A", case_id="K-1", text="PRIVATE-MESSAGE <script>x</script>")),
        ("steps", dict(case_id="K-1", bank="TEST-A", title="Called 01711111111 about TA-111111",
                       reason="PRIVATE-REASON", shared_text="Shared reason", evidence='["PRIVATE-EVIDENCE"]',
                       points='[{"why": "PRIVATE-POINT", "points": 5}]', unsure_about="PRIVATE-DOUBT")),
        ("steps", dict(case_id="K-1", bank="TEST-B", title="Looked up", reason="TEST-B full reason",
                       shared_text="Short reason", evidence='["TX-1"]')),
        ("hops", dict(case_id="K-1", transfer_ref="T1", from_account="TA-111111", from_bank="TEST-A", amount=50000,
                      to_account="TB-222222", to_bank="TEST-B", stolen_amount=50000)),
        ("hops", dict(case_id="K-1", transfer_ref="T2", from_account="TC-333333", from_bank="TEST-C", amount=900,
                      to_account="TC-444444", to_bank="TEST-C", stolen_amount=900, hop=3)),
        ("freezes", dict(freeze_id="F-1", case_id="K-1", bank="TEST-C", account_id="TC-444444", amount=900)),
    ]
    with connect() as db:
        clean(db)
        for bank in "ABD":
            insert(db, "banks", dict(bank=f"TEST-{bank}", status="APPROVED"))
            insert(db, "users", dict(email=f"{bank.lower()}@test.invalid", password_hash=PASSWORD_HASH,
                                     role="OFFICER", bank=f"TEST-{bank}", approved=True))
        for table, row in rows:
            insert(db, table, row if table == "runs" else {"run_key": RUN, **row})
    yield
    with connect() as db:
        clean(db)


def viewer(bank: str, **changes: bool | str) -> Row:
    return {"role": "OFFICER", "bank": bank, "approved": True, "bank_status": "APPROVED", **changes}


def form_token(client: TestClient) -> str:
    found = re.search(r'name="csrf" value="([^"]+)"', client.get("/login").text)
    assert found
    return found[1]


def sign_in(bank: str) -> TestClient:
    client = TestClient(app)
    answer = client.post("/login", data={"email": f"{bank.lower()}@test.invalid", "password": PASSWORD,
                                         "csrf": form_token(client)}, follow_redirects=False)
    assert answer.status_code == 303
    return client


def open_case(who: Row) -> Row:
    """A case that this viewer may open."""
    case = page_data.get_case(who, RUN, "K-1")
    assert case
    return case


def test_each_bank_is_told_what_is_hidden_and_what_is_frozen_elsewhere() -> None:
    with connect() as db:
        db.execute("UPDATE cases SET frozen_amount = 900 WHERE run_key = %s", [RUN])
    page = sign_in("B").get(f"/cases/{RUN}/K-1").text
    assert "No money is frozen at TEST-B in this case. 900 Tk is frozen at another bank." in page
    notes = [open_case(who)["hidden_note"] for who in (viewer("TEST-A"), viewer("TEST-B"), ADMIN)]
    assert notes[0].startswith("The money reached TEST-B, TEST-C.") and "not your customers" in notes[0]
    assert notes[1].startswith("The customer belongs to TEST-A") and notes[2] is None


def test_other_bank_sees_no_private_field() -> None:
    case = page_data.get_case(viewer("TEST-B"), RUN, "K-1")
    assert case
    assert not [word for word in PRIVATE if word in str(case)]
    assert case["messages"] == [] and case["message_to_caller"] is None and case["unsure_reason"] is None
    assert case["hidden_note"] and case["steps"][0]["reason"] == "Shared reason"
    assert [hop["to"] for hop in case["hops"]] == ["TB-222222"] and case["freezes"] == []
    assert case["steps"][1]["reason"] == "TEST-B full reason" and case["steps"][1]["evidence"] == ["TX-1"]

    client = sign_in("B")
    pages = client.get(f"/cases/{RUN}/K-1").text + client.get("/cases").text + client.get("/messages").text
    assert "Shared reason" in pages and not [word for word in PRIVATE if word in pages]


def test_victim_bank_sees_its_customer_but_not_the_other_banks_details() -> None:
    case = page_data.get_case(viewer("TEST-A"), RUN, "K-1")
    assert case
    assert case["report_to_bank"] == "PRIVATE-REPORT" and case["steps"][0]["reason"] == "PRIVATE-REASON"
    assert case["steps"][1]["reason"] == "Short reason" and case["steps"][1]["evidence"] == []
    assert case["hops"][0]["from"] == "TA-111111" and case["hops"][0]["to"] == "TB-***22"


FOREIGN = "TB-222222 tb-222222 TC-444444 TX-700000 ZZ-9876"  # ZZ: an account we know nothing about


def test_no_text_names_another_banks_account_in_full() -> None:
    """Every text field of a case names accounts of other banks. An officer must see none of them in full."""
    with connect() as db:
        for column in ("unsure_reason", "message_to_caller", "report_to_bank"):
            db.execute(f"UPDATE cases SET {column} = %s WHERE run_key = %s", ["TA-111111 " + FOREIGN, RUN])
        db.execute("UPDATE messages SET text = %s, reply_text = %s, reply_reason = %s, reply_status = 'SENT'"
                   " WHERE run_key = %s", [FOREIGN, FOREIGN, FOREIGN, RUN])
        db.execute("UPDATE hops SET transfer_ref = 'TX-700000' WHERE run_key = %s AND transfer_ref = 'T1'", [RUN])
        insert(db, "steps", dict(run_key=RUN, case_id="K-1", title=f"Watching {FOREIGN}", reason=FOREIGN, result=FOREIGN,
                                 shared_text=FOREIGN, unsure_about=FOREIGN, evidence='["TB-222222", "TX-700000"]',
                                 points='[{"why": "Paid TC-444444", "points": 5}]'))
    for bank, own, foreign in [("A", "TA-111111", ["TB-222222", "TC-333333", "TC-444444", "ZZ-9876"]),
                               ("B", "TB-222222", ["TA-111111", "TC-333333", "TC-444444", "ZZ-9876"])]:
        client = sign_in(bank)
        pages = "".join(client.get(path).text for path in (f"/cases/{RUN}/K-1", "/cases", "/messages")).upper()
        assert own in pages and "TC-***44" in pages
        assert not [account for account in foreign if account in pages]
    assert "TX-700000" in str(page_data.get_case(viewer("TEST-A"), RUN, "K-1"))  # evidence stays readable
    admin = page_data.get_case(ADMIN, RUN, "K-1")
    assert admin and "TC-444444" in admin["report_to_bank"]


def test_another_banks_account_is_hidden_when_it_is_short_unknown_or_has_our_prefix() -> None:
    """TB-777777 and TB-55 belong to TEST-C, which uses the same prefix as TEST-B. TB-999999 is in no record."""
    with connect() as db:
        db.execute("UPDATE messages SET bank = 'TEST-B', read_result = %s WHERE run_key = %s",
                   [Jsonb({"accounts": ["TB-888888"]}), RUN])

    def read(text: str) -> str:
        with connect() as db:
            db.execute("UPDATE messages SET text = %s WHERE run_key = %s", [text, RUN])
        return next(m["text"] for m in page_data.list_messages(viewer("TEST-B")) if m["run_key"] == RUN)

    assert read("TB-222222 TB-888888 TB-999999") == "TB-222222 TB-888888 TB-***99"
    with connect() as db:
        for number, account in enumerate(("TB-777777", "TB-55", "SHOP9912")):
            insert(db, "freezes", dict(run_key=RUN, freeze_id=f"F-9{number}", bank="TEST-C", account_id=account))
    assert read("TB-222222 TB-777777 tb-55 SHOP9912 5 TB-5512") == "TB-222222 TB-***77 tb-*** ***12 5 TB-***"
    assert read("TB-777777-এ, TB-777777এ, টাকাTB-777777") == "TB-***77-এ, TB-***77এ, টাকাTB-***77"


@pytest.mark.parametrize("phone", ["+880 1711-111111", "01711 111111", "০১৭১১১১১১১১", "01711111111"])
def test_another_bank_never_reads_a_phone_number(phone: str) -> None:
    with connect() as db:
        db.execute("UPDATE steps SET title = %s, shared_text = %s, result = %s WHERE run_key = %s AND bank = 'TEST-A'",
                   [f"Called {phone}", f"{phone} answered", f"ফোন{phone}", RUN])
    step = open_case(viewer("TEST-B"))["steps"][0]
    assert (step["title"], step["reason"], step["result"]) == (
        "Called [phone hidden]", "[phone hidden] answered", "ফোন[phone hidden]")


def test_only_the_customers_bank_reads_the_answers_and_nobody_a_code() -> None:
    def ask(info: str, text: str) -> None:
        insert(db, "actions", dict(key=f"{RUN}-{info}", run_key=RUN, case_id="K-1", type="ASK_CALLER", status="DONE",
                                   body=Jsonb({"info": info}), result=Jsonb({"status": "AVAILABLE", "text": text})))
        insert(db, "evidence", dict(run_key=RUN, evidence_id=f"ST-{info}", kind="STATEMENT", case_id="K-1",
                                    read_result=Jsonb({"info": info, "text": text})))

    with connect() as db:
        ask("HOW_IT_HAPPENED", "PRIVATE-ANSWER")
        ask("ONE_TIME_CODE", "481516")
        db.execute("UPDATE cases SET report_to_bank = 'Rule: ONE_REQUEST' WHERE run_key = %s", [RUN])
        insert(db, "steps", dict(run_key=RUN, case_id="K-1", bank="TEST-A", title="Caller's answer: HOW_IT_HAPPENED",
                                 result="ONE_REQUEST"))
    own, other = (sign_in(bank).get(f"/cases/{RUN}/K-1").text for bank in "AB")
    assert "How did it happen?" in own and "PRIVATE-ANSWER" in own and "We never show it" in own
    assert "answer: how it happened" in own and "One request is enough" in own
    assert "PRIVATE-ANSWER" not in other and "How did it happen?" not in other
    for page in (own, other):
        assert "481516" not in page and "HOW_IT_HAPPENED" not in page and "ONE_REQUEST" not in page


ADMIN = {"role": "ADMIN", "bank": None, "approved": True}


def draw(*hops: tuple[str, str, int, int], freezes: Sequence[tuple[str, int, str]] = ()) -> Row | None:
    """Each hop is (from, to, amount, step). The bank is the first letter of the account."""
    return page_data.money_map(ADMIN, "ADMIN", [
        {"from_account": start, "from_bank": start[0], "to_account": end, "to_bank": end if end == "CASH" else end[0],
         "stolen_amount": amount, "hop": step} for start, end, amount, step in hops],
        [{"account_id": account, "amount": amount, "status": status} for account, amount, status in freezes])


def test_map_of_a_split_shows_each_bank_and_what_was_frozen() -> None:
    drawn = draw(("A-1", "B-1", 10, 1), ("A-1", "C-1", 20, 1), ("A-1", "D-1", 30, 1),
                 freezes=[("B-1", 7, "ACTIVE"), ("B-1", 1, "UNDER_REVIEW"), ("C-1", 20, "LAPSED")])
    assert drawn
    assert [[box["bank"] for box in column] for column in drawn["columns"]] == [["A"], ["B", "C", "D"]]
    assert [box["frozen"] for box in drawn["columns"][1]] == [8, 0, 0]  # an ended freeze holds nothing
    assert [arrow["amount"] for arrow in drawn["arrows"]] == [10, 20, 30]
    tops = [box["y"] for box in drawn["columns"][1]]
    assert all(below - above >= 82 for above, below in zip(tops, tops[1:]))  # no box covers another


def test_map_of_several_steps_joins_payments_and_marks_cash() -> None:
    drawn = draw(("A-1", "B-1", 10, 1), ("A-1", "B-1", 15, 1), ("B-1", "C-1", 20, 2), ("B-1", "CASH", 5, 2),
                 ("C-1", "B-1", 4, 3), freezes=[("B-1", 4, "ACTIVE")])
    assert drawn
    first, *_, cash, _ = drawn["arrows"]
    assert (first["amount"], first["payments"], cash["amount"], cash["cash"]) == (25, 2, 5, True)
    assert [len(column) for column in drawn["columns"]] == [1, 1, 2, 1]
    assert drawn["columns"][1][0]["again"] == 3 and drawn["columns"][3][0]["again"] is None  # back at B-1
    assert draw() is None


def test_map_shows_another_bank_only_its_own_transfers() -> None:
    drawn = open_case(viewer("TEST-B"))["money_map"]
    assert [[(box["bank"], box["account"]) for box in column] for column in drawn["columns"]] == [
        [("TEST-A", "TA-***11")], [("TEST-B", "TB-222222")]]
    assert "TEST-C" not in str(drawn) and drawn["headings"][0] == "Came from"
    with connect() as db:  # the same transfer later in the trail must look the same
        db.execute("UPDATE hops SET hop = 4 WHERE run_key = %s AND transfer_ref = 'T1'", [RUN])
    assert open_case(viewer("TEST-B"))["money_map"] == drawn
    full = open_case(ADMIN)["money_map"]
    assert "TC-444444" in str(full) and "TA-111111" in str(full)


def add_case(case_id: str, bank: str, *hops: tuple[str, str, str, str]) -> None:
    """A second theft. Each hop is (from, from_bank, to, to_bank)."""
    with connect() as db:
        insert(db, "cases", dict(run_key=RUN, case_id=case_id, victim_bank=bank, stolen_amount=700))
        insert(db, "case_banks", dict(run_key=RUN, case_id=case_id, bank=bank, role="VICTIM"))
        for other in {end for hop in hops for end in (hop[1], hop[3])} - {bank}:
            insert(db, "case_banks", dict(run_key=RUN, case_id=case_id, bank=other, role="ON_PATH"))
        for n, (start, start_bank, end, end_bank) in enumerate(hops, 1):
            insert(db, "hops", dict(run_key=RUN, case_id=case_id, transfer_ref=f"{case_id}-{n}", hop=n, amount=700,
                                    from_account=start, from_bank=start_bank, to_account=end, to_bank=end_bank,
                                    stolen_amount=700))


def test_the_admin_sees_a_solved_failure_and_words_instead_of_codes() -> None:
    with connect() as db:
        insert(db, "actions", dict(key="TEST-solved", run_key=RUN, case_id="K-1", type="REQUEST_FREEZE", status="DONE",
                                   error="BANK_TIMEOUT"))
        insert(db, "steps", dict(run_key=RUN, case_id="K-1", bank="TEST-A", title="Caller's answer: HOW_IT_HAPPENED"))
    shown = page_data.admin_overview()
    assert [f["next"] for f in shown["failures"] if "BANK_TIMEOUT" in f["what"]] == ["Solved on a later try"]
    assert shown["activity"][0]["title"] == "Caller's answer: how it happened"


def test_ai_cost_outside_cases_and_unknown_prices_are_shown() -> None:
    def outside() -> tuple[Row, int]:
        shown = page_data.admin_overview()
        return {row["what"]: row["usd"] for row in shown["llm_cost_without_case"]}, shown["llm_calls_without_price"]

    (before, unknown), usage = outside(), {"model": "m", "tokens_in": 1, "tokens_out": 1, "ms": 1, "ok": True}
    save_usage(RUN, [{**usage, "purpose": "read_document", "cost_usd": 0.5}, {**usage, "purpose": "read_document", "cost_usd": None}])
    save_usage(RUN, [{**usage, "purpose": "read_message", "cost_usd": 0.25}], message_id="M-1")  # this message has a case
    after, now_unknown = outside()
    assert after["Reading bank documents"] - before.get("Reading bank documents", 0) == pytest.approx(0.5)
    assert after.get("Reading messages without a case", 0) == before.get("Reading messages without a case", 0)
    assert now_unknown == unknown + 1


def links(who: Row, case_id: str = "K-1") -> list[tuple[str, str]]:
    case = page_data.get_case(who, RUN, case_id)
    assert case
    marked = {row["case_id"] for row in page_data.list_cases(who) if row["run_key"] == RUN and row["linked"]}
    assert (case_id in marked) == bool(case["linked_cases"])  # the list and the case page agree
    return [(link["case_id"], link["account"]) for link in case["linked_cases"]]


def test_a_request_to_lift_a_freeze_is_linked_to_the_theft() -> None:
    add_case("K-3", "TEST-B")
    with connect() as db:
        insert(db, "messages", dict(run_key=RUN, message_id="M-3", case_id="K-3", bank="TEST-B", text="Please lift it",
                                    read_result=Jsonb({"accounts": ["TB-222222"]})))
    assert links(ADMIN, "K-3") == links(viewer("TEST-B"), "K-3") == [("K-1", "TB-222222")]
    assert links(ADMIN) == []  # one victim and one suspect, not two victims


def test_linked_cases_only_for_a_bank_that_may_open_both() -> None:
    add_case("K-2", "TEST-D", ("TD-555555", "TEST-D", "TB-222222", "TEST-B"))
    assert links(ADMIN) == [("K-2", "TB-222222")]
    assert links(viewer("TEST-B")) == [("K-2", "TB-222222")]  # its own account, so it is in both cases
    assert links(viewer("TEST-A")) == []
    page = sign_in("A").get(f"/cases/{RUN}/K-1").text
    assert "K-2" not in page and "TEST-D" not in page and "Another report" not in page
    assert f'href="/cases/{RUN}/K-2"' in sign_in("B").get(f"/cases/{RUN}/K-1").text


def test_a_hidden_link_is_named_only_if_a_step_already_said_it() -> None:
    add_case("K-2", "TEST-D", ("TD-555555", "TEST-D", "TB-222222", "TEST-B"))
    with connect() as db:
        insert(db, "steps", dict(run_key=RUN, case_id="K-1", bank="TEST-A", title="Checked", points=Jsonb(
            score_theft({"other_victims": 1}).points)))
    page = sign_in("A").get(f"/cases/{RUN}/K-1").text
    assert "Another report names the same account" in page
    assert "K-2" not in page and "TEST-D" not in page and "TD-" not in page
    assert page_data.get_case(viewer("TEST-C"), RUN, "K-1") is None


def test_a_bank_on_the_path_is_not_told_about_an_account_it_cannot_see() -> None:
    """TEST-B may open both cases, but both reach TC-444444 by transfers that do not touch TEST-B."""
    add_case("K-2", "TEST-D", ("TD-555555", "TEST-D", "TB-999999", "TEST-B"), ("TC-666666", "TEST-C", "TC-444444", "TEST-C"))
    assert links(ADMIN) == [("K-2", "TC-444444")]
    assert links(viewer("TEST-B")) == []
    assert page_data.get_case(viewer("TEST-B"), RUN, "K-2")


def test_a_failure_is_short_and_has_no_phone_number() -> None:
    error = f"DataError: bad value 01711-111111 {'x' * 200}\nDETAIL: Failing row contains (PRIVATE-MESSAGE)"
    with connect() as db:
        insert(db, "jobs", dict(run_key=RUN, case_id="K-1", kind="READ_MESSAGE", last_error=error, due_at_real="2100-01-01"))
        insert(db, "actions", dict(key=f"{RUN}-1", run_key=RUN, type="ASK_CALLER", status="FAILED", error=error, sent_at="2100-01-01"))
        insert(db, "events", dict(run_key=RUN, n=1, kind="MESSAGE", error=error, received_at_real="2100-01-01"))
    found = [failure["what"] for failure in page_data.admin_overview()["failures"] if "bad value" in failure["what"]]
    assert len(found) == 3
    for what in found:
        assert "[phone hidden]" in what and "01711" not in what and "PRIVATE" not in what and len(what) < 150


def test_a_prepared_result_is_not_shown_before_the_case_closes() -> None:
    def open_cases() -> int:
        return next(bank["open_cases"] for bank in page_data.admin_overview()["banks"] if bank["bank"] == "TEST-A")

    with connect() as db:
        db.execute("UPDATE cases SET outcome = 'LOST', status = 'OPEN', urgent = true WHERE run_key = %s", [RUN])
    page = sign_in("A").get(f"/cases/{RUN}/K-1").text
    assert "Not closed before the run ended" in page and ">Urgent<" not in page  # nobody can act on it any more
    with connect() as db:
        db.execute("UPDATE runs SET status = 'RUNNING' WHERE run_key = %s", [RUN])
    page = sign_in("A").get(f"/cases/{RUN}/K-1").text
    assert "we are still working on it" in page and ">Urgent<" in page and "could not be saved" not in page
    assert "PRIVATE-REPLY" not in page and "PRIVATE-REPORT" not in page
    assert page_data.list_cases(viewer("TEST-A"))[0]["outcome"] is None and open_cases() == 1
    with connect() as db:
        db.execute("UPDATE cases SET status = 'CLOSED' WHERE run_key = %s", [RUN])
    page = sign_in("A").get(f"/cases/{RUN}/K-1").text
    assert "could not be saved" in page and "PRIVATE-REPLY" in page and open_cases() == 0


@pytest.mark.parametrize("outcome", ["REJECTED", "DUPLICATE"])
def test_a_case_that_is_no_loss_of_its_own_says_reported(outcome: str) -> None:
    with connect() as db:
        db.execute("UPDATE cases SET outcome = %s, stolen_amount = 18500 WHERE run_key = %s", [outcome, RUN])
    client = sign_in("A")
    for page in (client.get(f"/cases/{RUN}/K-1").text, client.get("/cases").text):
        assert "Reported" in page and "18,500 Tk" in page
        assert "<dt>Stolen" not in page and '"label">Stolen' not in page and "Not frozen" not in page and "% frozen" not in page
        assert "at-risk" not in page and "Money map" not in page


def test_messages_show_what_each_writer_got_when_the_case_closed() -> None:
    """The owner at TEST-A got the result alone. A helper at TEST-B wrote about the same case."""
    with connect() as db:
        db.execute("UPDATE messages SET reply_text = 'RESULT-FOR-OWNER', reply_status = 'SENT' WHERE run_key = %s", [RUN])
        insert(db, "messages", dict(run_key=RUN, message_id="M-2", bank="TEST-B", case_id="K-1", text="From a helper",
                                    reply_text="FIRST-ANSWER", reply_status="SENT"))

    def got(who: Row) -> set[tuple[str, str, str | None]]:
        return {(m["text"][:6], m["reply"], m["final"]) for m in page_data.list_messages(who) if m["run_key"] == RUN}

    owner, helper = ("PRIVAT", "RESULT-FOR-OWNER", "PRIVATE-REPLY"), ("From a", "FIRST-ANSWER", "PRIVATE-REPLY")
    assert got(ADMIN) == {owner, helper}
    assert got(viewer("TEST-A")) == {owner}
    assert got(viewer("TEST-B")) == {("From a", "FIRST-ANSWER", None)}  # on the path: the closing text stays hidden
    assert "PRIVATE-REPLY" in sign_in("A").get("/messages").text
    with connect() as db:
        db.execute("UPDATE cases SET status = 'OPEN' WHERE run_key = %s", [RUN])
    assert "PRIVATE-REPLY" not in str(got(ADMIN))


def test_unrelated_bank_gets_404() -> None:
    client = sign_in("D")
    assert client.get(f"/cases/{RUN}/K-1").status_code == 404
    assert client.get("/admin").status_code == 404
    assert page_data.list_cases(viewer("TEST-D")) == [] and page_data.list_messages(viewer("TEST-D")) == []


@pytest.mark.parametrize("change", [{"approved": False}, {"bank_status": "PENDING"}, {"bank_status": "SUSPENDED"}])
def test_waiting_or_suspended_sees_nothing(change: Row) -> None:
    someone = viewer("TEST-A", **change)
    assert page_data.get_case(someone, RUN, "K-1") is None
    for read in (page_data.list_cases, page_data.list_messages, page_data.list_notices, page_data.list_documents):
        assert read(someone) == []


def test_suspending_works_on_the_next_click() -> None:
    client = sign_in("A")
    assert client.get(f"/cases/{RUN}/K-1").status_code == 200
    with connect() as db:
        db.execute("UPDATE banks SET status = 'SUSPENDED' WHERE bank = 'TEST-A'")
    for path in ("/cases", f"/cases/{RUN}/K-1", "/messages", "/notices", "/documents"):
        answer = client.get(path)
        assert answer.status_code == 403 and "PRIVATE" not in answer.text


def test_signed_out_goes_to_login_and_forms_need_a_token() -> None:
    client = TestClient(app)
    assert client.get("/cases", follow_redirects=False).headers["location"] == "/login"
    assert sign_in("A").post("/notices", data={"title": "x", "body": "y"}).status_code == 403


def test_customer_text_is_escaped() -> None:
    text = sign_in("A").get(f"/cases/{RUN}/K-1").text
    assert "<script>x" not in text and "&lt;script&gt;x" in text


def test_only_the_own_bank_changes_a_notice() -> None:
    def post(client: TestClient, path: str, title: str = "") -> int:
        data = {"title": title, "body": "text", "csrf": form_token(client)}
        return client.post(path, data=data, follow_redirects=False).status_code

    own, other = sign_in("A"), sign_in("D")
    assert post(own, "/notices", "First") == 303
    notice = page_data.list_notices(viewer("TEST-A"))[0]
    path = f"/notices/{notice['id']}"
    assert post(other, path, "Changed") == 404 and post(other, path + "/delete") == 404
    assert post(own, path, "") == 422
    assert page_data.list_notices(viewer("TEST-A"))[0]["title"] == "First"
    assert post(own, path, "Second") == 303
    assert page_data.list_notices(viewer("TEST-A"))[0]["title"] == "Second"
    assert post(own, path + "/delete") == 303 and page_data.list_notices(viewer("TEST-A")) == []


def try_password(client: TestClient, password: str, email: str = "a@test.invalid") -> int:
    return client.post("/login", data={"email": email, "password": password, "csrf": form_token(client)},
                       follow_redirects=False).status_code


def test_guessing_a_password_is_stopped_and_another_account_still_works() -> None:
    client = TestClient(app)
    assert [try_password(client, f"wrong {n}") for n in range(5)] == [422] * 5
    assert try_password(client, PASSWORD) == 429  # even the right one, until the 15 minutes are over
    assert try_password(client, PASSWORD, "b@test.invalid") == 303


def test_a_copied_cookie_is_worth_nothing_after_sign_out() -> None:
    client, thief = sign_in("A"), TestClient(app)
    thief.cookies.update(client.cookies)
    assert thief.get("/cases").status_code == 200
    found = re.search(r'name="csrf" value="([^"]+)"', client.get("/cases").text)
    assert found and client.post("/logout", data={"csrf": found[1]}, follow_redirects=False).status_code == 303
    assert thief.get("/cases", follow_redirects=False).headers["location"] == "/login"


def test_text_the_database_cannot_store_is_refused_politely() -> None:
    client = TestClient(app, raise_server_exceptions=False)
    assert try_password(client, "x", "a\x00@test.invalid") == 422
