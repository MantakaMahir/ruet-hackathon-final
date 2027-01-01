"""Tests for the confirm gate and for comparing a caller's file with our records."""
import asyncio
from collections.abc import Iterator, Sequence
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import Any, cast

import pytest

from app.ai.steps import StepResult
from app.city.client import BankDown, CityError
from app.db.connection import load_env
from app.fraud.score import ASK_BAR, FREEZE_BAR, RECORD_SIGNS, score_theft
from app.types import Row
from app.worker import caller, closing, files, money, theft
from app.worker.database import as_json, run_sql, the_row
from app.worker.run_state import RunState

load_env()
FREEZE = {"freeze_id": "FZ-1", "account_id": "NB-1", "bank": "NEON", "amount": 20000, "kind": "TEMPORARY", "expires_at": None}
RULE = SimpleNamespace(ready=True, missing_evidence=[], needed_evidence=["TRACE"], basis="NB-C14", reason="", shape="ONE_REQUEST")


LAST = {"transfer_ref": "TX-1"}


@pytest.mark.parametrize("last, certain, backed, evidence, confirmed", [
    (LAST, set(), {"NB-1"}, {"TRACE": "TX-1"}, False),                           # only the caller's word: let it end
    (LAST, {"NB-1"}, set(), {"TRACE": "TX-1"}, True),                            # our own decision is FREEZE
    (LAST, set(), {"NB-1"}, {"TRACE": "TX-1", "POLICE_REPORT": "F-1"}, True),    # a police report, and a warning sign
    (LAST, set(), set(), {"TRACE": "TX-1", "POLICE_REPORT": "F-1"}, False),      # anybody can make such a file
])
def test_a_temporary_freeze_is_only_confirmed_with_proof(monkeypatch: pytest.MonkeyPatch, last: dict[str, str],
                                                         certain: set[str], backed: set[str], evidence: dict[str, str],
                                                         confirmed: bool) -> None:
    sent, asked = [], []

    async def ask_city(run: SimpleNamespace, case_id: str, intent: str, body: Row) -> None:
        sent.append(body["type"])

    async def ask_caller(run: SimpleNamespace, case_id: str, info: str) -> None:
        asked.append(info)

    for name, fake in {"all_rows": lambda *_: [FREEZE], "one": lambda *_: last,
                       "evidence_for": lambda *_: evidence, "choose_rule": lambda *_, **__: RULE, "city_now": lambda _: None,
                       "record_step": lambda *_, **__: None, "case_actions": lambda *_: [],
                       "ask_city": ask_city, "ask_caller": ask_caller}.items():
        monkeypatch.setattr(theft, name, fake)
    run = SimpleNamespace(key="r", cards=lambda: [], documents=[], row=lambda: {})
    asyncio.run(theft.confirm_temporary(cast(RunState, run), "K-1", certain, backed))
    assert (sent == ["CONFIRM_FREEZE"]) == confirmed
    assert (asked == ["POLICE_REPORT"]) != confirmed


@pytest.mark.parametrize("amount, transfers, fits", [(25000, ["TX-1111"], True), (50000, ["TX-1111", "TX-2222"], True),
                                                     (50000, ["TX-1111"], False), (25000, ["TX-9999"], False), (25000, [], False)])
def test_a_file_must_say_the_same_as_our_records(monkeypatch: pytest.MonkeyPatch, amount: int, transfers: list[str],
                                                 fits: bool) -> None:
    saved: list[Row] = []
    read = {"file_kind": "POLICE_REPORT", "amount": amount, "date_text": None, "transfer_ids": transfers, "account_ids": [],
            "names": [], "readable": True, "unsure_about": [], "id": "F-1", "matches_records": None}
    monkeypatch.setattr(caller, "files", lambda *_: [read])
    monkeypatch.setattr(caller, "as_json", lambda value: value)
    monkeypatch.setattr(caller, "run_sql", lambda _sql, value, *_: saved.append(value))
    caller.compare_files("r", "K-1", [{"ref": "TX-1111", "amount": 25000}, {"ref": "TX-2222", "amount": 25000}])
    assert saved == [{"matches_records": fits}]


def test_a_file_that_cannot_be_downloaded_does_not_stop_the_case(monkeypatch: pytest.MonkeyPatch) -> None:
    async def download(run_id: str, url: str) -> None:
        raise BankDown(503, "BANK_UNAVAILABLE")

    monkeypatch.setattr(files, "the_row", lambda *_: {"read_result": {"url": "/v1/x"}})
    run = SimpleNamespace(key="r", city_id="R-1", city=SimpleNamespace(file=download))
    assert asyncio.run(files.read_file(cast(RunState, run), "F-1")) is False  # so the case goes on, and does not look again at once


@pytest.mark.parametrize("code", ["TOO_BIG", "BAD_FILE_URL"])
def test_a_file_that_is_too_big_counts_as_unreadable(monkeypatch: pytest.MonkeyPatch, code: str) -> None:
    """So the case goes on, and does not download it again at every look."""
    async def download(run_id: str, url: str) -> None:
        raise CityError(413, code)

    saved: list[Row] = []
    monkeypatch.setattr(files, "the_row", lambda *_: {"read_result": {"url": "/v1/x"}, "case_id": "K-1", "message_id": "M-1"})
    monkeypatch.setattr(files, "save_usage", lambda *_: None)
    monkeypatch.setattr(files, "as_json", lambda value: value)
    monkeypatch.setattr(files, "run_sql", lambda _sql, value, *_: saved.append(value))
    run = SimpleNamespace(key="r", city_id="R-1", city=SimpleNamespace(file=download))
    assert asyncio.run(files.read_file(cast(RunState, run), "F-1")) is True
    assert saved[0]["read"]["readable"] is False and saved[0]["without_ai"] is False


def test_a_frozen_account_outside_the_trail_does_not_stop_the_case(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(theft, "all_rows", lambda *_: [FREEZE])
    monkeypatch.setattr(theft, "one", lambda *_: None)
    asyncio.run(theft.confirm_temporary(cast(RunState, SimpleNamespace(key="r")), "K-1", {"NB-1"}, set()))


@pytest.fixture
def two_writers() -> Iterator[str]:
    """A helper of the thief calls the victim's payment a quarrel, before the victim writes. Both are in one case."""
    key = "test-two-writers"
    run_sql("DELETE FROM runs WHERE run_key = %s", key)
    run_sql("INSERT INTO runs (run_key) VALUES (%s)", key)
    for n, writer, intent, story in ((1, "HELPER", "DISPUTE", "GOODS_QUARREL"), (2, "VICTIM", "REPORT_THEFT", "UNKNOWN")):
        read = {"intent": intent, "story_type": story, "claims": {"amount": 9000, "transfer_ids": ["TX-1"]}}
        run_sql("INSERT INTO messages (run_key, message_id, case_id, at, read_result) VALUES (%s, %s, 'K-1',"
                " now() + %s * interval '1 minute', %s)", key, writer, n, as_json({"read": read, "accounts": [f"{writer}-1"]}))
        answer = {"read": {**read, "story_type": "GOODS_QUARREL" if n == 1 else "UNAUTHORISED"}}
        run_sql("INSERT INTO evidence (run_key, evidence_id, kind, case_id, message_id, read_result, at) VALUES"
                " (%s, %s, 'STATEMENT', 'K-1', %s, %s, now() + %s * interval '1 minute')",
                key, f"ST-{n}", None if n == 1 else writer, as_json(answer), n)  # no id: the city asked the first caller
    run_sql("INSERT INTO case_keys (run_key, key, case_id) VALUES (%s, 'TX-1', 'K-1'), (%s, 'account VICTIM-1', 'K-1')", key, key)
    yield key
    run_sql("DELETE FROM runs WHERE run_key = %s", key)


def test_the_owner_of_the_account_decides_the_story(two_writers: str, monkeypatch: pytest.MonkeyPatch) -> None:
    message, asked = caller.deciding_message(two_writers, "K-1"), []
    assert (message["message_id"], message["first_id"]) == ("VICTIM", "HELPER")
    assert caller.claim_and_story(two_writers, "K-1", message["read_result"]["read"])[1] == "UNAUTHORISED"

    async def ask_city(run: SimpleNamespace, case_id: str, intent: str, body: dict[str, str]) -> None:
        asked.append(body)

    monkeypatch.setattr(caller, "ask_city", ask_city)
    asyncio.run(caller.ask_caller(cast(RunState, SimpleNamespace(key=two_writers)), "K-1", "HOW_IT_HAPPENED"))
    assert asked == [{"type": "ASK_CALLER", "info": "HOW_IT_HAPPENED", "message_id": "VICTIM"}]


def test_the_ai_reads_how_it_happened_together_with_the_first_message(two_writers: str,
                                                                      monkeypatch: pytest.MonkeyPatch) -> None:
    """"They asked for my PIN and I gave it" says nothing alone. With the first message it is clearly a trick."""
    run_sql("UPDATE messages SET text = 'taka chole gese' WHERE run_key = %s AND message_id = 'VICTIM'", two_writers)
    run_sql("UPDATE evidence SET read_result = %s WHERE run_key = %s AND evidence_id = 'ST-2'",
            as_json({"info": "HOW_IT_HAPPENED", "text": "PIN chaise, disi"}), two_writers)
    seen: list[str] = []

    async def read_message(text: str) -> SimpleNamespace:
        seen.append(text)
        return SimpleNamespace(data=SimpleNamespace(model_dump=lambda: {}), usage=[], used_fallback=False)

    monkeypatch.setattr(caller.ai, "read_message", read_message)
    monkeypatch.setattr(caller, "save_usage", lambda *_: None)
    assert asyncio.run(caller.read_answers(cast(RunState, SimpleNamespace(key=two_writers)), "K-1"))
    assert len(seen) == 1 and seen[0].startswith("taka chole gese") and seen[0].endswith("PIN chaise, disi")


def test_the_first_message_decides_when_no_owner_wrote(two_writers: str) -> None:
    run_sql("DELETE FROM case_keys WHERE run_key = %s AND key LIKE 'account %%'", two_writers)
    assert caller.deciding_message(two_writers, "K-1")["message_id"] == "HELPER"


@pytest.mark.parametrize("action, facts, flagged", [
    ("FREEZE", {"is_new": True}, True), ("FREEZE", {"other_victims": 1}, True), ("FREEZE", {"split_at_start": True}, True),
    ("FREEZE", {"far_above_usual": True}, True), ("FREEZE", {"sim_changed": True}, True),
    ("FREEZE", {"split_at_start": True, "emptied": True}, False), ("FREEZE", {"is_new": True, "sent_on_fast": True}, False),
    ("ASK_AND_WATCH", {"is_new": True}, False)])
def test_a_freeze_with_only_a_weak_sign_is_flagged_and_names_it(action: str, facts: Row, flagged: bool) -> None:
    found = theft.weak_sign({"action": action}, facts)
    assert bool(found) is flagged
    assert not flagged or RECORD_SIGNS[next(iter(facts))] in found[0]


@pytest.mark.parametrize("told, owner_hears, everybody_hears", [
    (["VICTIM"], "85,000 Tk frozen", "separate reply"),           # a helper wrote too: the details are for the owner only
    (["VICTIM", "HELPER"], None, "85,000 Tk frozen"),             # all own the account: one text is enough
    ([], None, "85,000 Tk frozen")])                              # nobody does: prepare_texts() already left the details out
def test_only_the_owner_hears_the_result(two_writers: str, monkeypatch: pytest.MonkeyPatch, told: list[str] | None,
                                         owner_hears: str | None, everybody_hears: str) -> None:
    run_sql("INSERT INTO cases (run_key, case_id, status, message_to_caller) VALUES (%s, 'K-1', 'OPEN', '85,000 Tk frozen')",
            two_writers)
    run_sql("UPDATE messages SET read_result = jsonb_set(read_result, '{read,language}', '\"ENGLISH\"') WHERE run_key = %s", two_writers)
    sent: dict[str, str] = {}

    async def post(path: str, body: Row) -> None:
        sent[path] = body.get("message") or body["message_to_caller"]

    async def prepare_texts(*_: SimpleNamespace | bool | dict[str, str] | str) -> None:
        pass

    monkeypatch.setattr(closing, "prepare_texts", prepare_texts)
    monkeypatch.setattr(closing, "record_step", lambda *_, **__: None)
    monkeypatch.setattr(closing, "city_now", lambda _: None)
    run = SimpleNamespace(key=two_writers, post=post, row=lambda: {})
    asyncio.run(closing.close_case(cast(RunState, run), "K-1", "RECOVERED", {"why": ""}, told))
    assert sent.get("/messages/VICTIM/reply") == owner_hears
    assert "/messages/HELPER/reply" not in sent
    assert everybody_hears in sent["/cases/K-1/close"]


@pytest.mark.parametrize("answer, story, freezes", [
    ({"intent": "REPORT_THEFT", "story_type": "GOODS_QUARREL"}, "GOODS_QUARREL", False),   # the phone never came
    ({"intent": "DISPUTE", "story_type": "UNKNOWN"}, "GOODS_QUARREL", False),
    ({"intent": "UNCLEAR", "story_type": "WRONG_NUMBER"}, "WRONG_NUMBER", False),
    ({"intent": "UNCLEAR", "story_type": "UNKNOWN"}, "TRICKED", True)])                    # an unclear answer changes nothing
def test_the_callers_own_answer_can_end_the_theft_story(two_writers: str, answer: dict[str, str], story: str,
                                                        freezes: bool) -> None:
    claims = {"amount": None, "transfer_ids": []}
    run_sql("UPDATE evidence SET read_result = %s WHERE run_key = %s AND message_id = 'VICTIM'",
            as_json({"read": {**answer, "claims": claims}}), two_writers)
    _, now = caller.claim_and_story(two_writers, "K-1", {"intent": "REPORT_THEFT", "story_type": "TRICKED", "claims": claims})
    assert now == story
    theft_score = score_theft({"claim_matches": True, "story_type": now, "first_payment": True, "unusual_amount": True})
    assert (theft_score.total >= FREEZE_BAR) is freezes and (freezes or theft_score.total < ASK_BAR)


@pytest.mark.parametrize("status, action", [("RELEASED", "REFUSE"), ("LAPSED", "FREEZE")])
def test_a_released_account_is_not_frozen_again_for_the_same_report(two_writers: str, status: str, action: str) -> None:
    run_sql("INSERT INTO freezes (run_key, freeze_id, case_id, account_id, amount, kind, status)"
            " VALUES (%s, 'FZ-1', 'K-1', 'NB-1', 20000, 'PERMANENT', %s)", two_writers, status)
    choice = {"action": "FREEZE", "confidence": 65, "reason": ""}
    assert theft.not_twice(two_writers, "K-1", "NB-1", choice)["action"] == action
    assert theft.not_twice(two_writers, "K-2", "NB-1", choice)["action"] == "FREEZE"  # another report still counts


@pytest.mark.parametrize("left, closes", [(10, False), (0.5, True)])
def test_a_case_in_any_language_closes_even_if_the_reply_fails(two_writers: str, monkeypatch: pytest.MonkeyPatch,
                                                               left: float, closes: bool) -> None:
    run_sql("UPDATE messages SET text = 'amar টাকা gese', read_result = jsonb_set(read_result, '{read,language}', '\"MIXED\"')"
            " WHERE run_key = %s", two_writers)
    monkeypatch.setattr(closing.checks, "detect_language", lambda _: "MIXED")
    monkeypatch.setattr(closing, "minutes_left", lambda _: left)

    async def post(path: str, body: dict[str, str]) -> None:
        raise BankDown(503, "BANK_UNAVAILABLE")

    run = cast(RunState, SimpleNamespace(key=two_writers, post=post, row=lambda: {}))
    work = closing.text_for_everybody(run, "K-1", "the result", ["VICTIM"])
    if closes:  # no time for another try
        assert asyncio.run(work) == closing.OWNER_HAS_THE_RESULT["ENGLISH"]
    else:
        with pytest.raises(BankDown):
            asyncio.run(work)  # the job tries again


def test_a_quarrel_with_a_freeze_tells_that_the_money_is_still_frozen(two_writers: str,
                                                                      monkeypatch: pytest.MonkeyPatch) -> None:
    run_sql("INSERT INTO freezes (run_key, freeze_id, case_id, account_id, amount, kind, status)"
            " VALUES (%s, 'FZ-1', 'K-1', 'NB-1', 35000, 'PERMANENT', 'ACTIVE')", two_writers)
    monkeypatch.setattr(theft, "the_row", lambda sql, *args: {"stolen_amount": 85000} if sql.startswith("SELECT stolen_amount") else the_row(sql, *args))
    closed: list[tuple[Any, ...]] = []

    async def close_case(run: SimpleNamespace, case_id: str, outcome: str, facts: Row, told: list[str] | None) -> None:
        closed.append((outcome, facts["why"]))

    monkeypatch.setattr(theft, "close_case", close_case)
    monkeypatch.setattr(theft, "minutes_left", lambda _: 0)
    monkeypatch.setattr(theft, "seconds_per_minute", lambda _: 60)
    run = cast(RunState, SimpleNamespace(key=two_writers, row=lambda: {}))
    asyncio.run(theft.close_when_ready(run, "K-1", 25, "GOODS_QUARREL", ["VICTIM"]))
    assert closed[0][0] == "REJECTED" and "35,000 Tk" in closed[0][1] and "stays frozen" in closed[0][1]


@pytest.mark.parametrize("best, doubt, outcome, told", [
    (90, None, "LOST", "20,000 Tk was taken out as cash before we could hold it."),
    (25, "The customer paid this receiver regularly before", "REJECTED", "The customer paid this receiver regularly before."),
])
def test_the_caller_hears_what_happened_to_the_money_and_why_we_refuse(two_writers: str, monkeypatch: pytest.MonkeyPatch, best: int,
                                                                       doubt: str | None, outcome: str, told: str) -> None:
    monkeypatch.setattr(theft, "the_row", lambda sql, *args: {"stolen_amount": 85000} if sql.startswith("SELECT stolen_amount")
                        else {"total": 20000} if "FROM hops" in sql else the_row(sql, *args))
    closed: list[tuple[Any, ...]] = []

    async def close_case(run: SimpleNamespace, case_id: str, outcome: str, facts: Row, told: list[str] | None) -> None:
        closed.append((outcome, facts["why"]))

    monkeypatch.setattr(theft, "close_case", close_case)
    monkeypatch.setattr(theft, "minutes_left", lambda _: 0)
    monkeypatch.setattr(theft, "seconds_per_minute", lambda _: 60)
    run = cast(RunState, SimpleNamespace(key=two_writers, row=lambda: {}))
    asyncio.run(theft.close_when_ready(run, "K-1", best, "TRICKED", ["VICTIM"], doubt))
    assert closed[0][0] == outcome and closed[0][1].endswith(told)


def named(ref: list[str] | str, amount: int | None = None, accounts: Sequence[str] = (), other: bool = False) -> Row:
    return {"transfer_ids": [ref] if isinstance(ref, str) else ref, "amount": amount, "account_ids": list(accounts),
            "for_somebody_else": other}


@pytest.mark.parametrize("claim, words, refs", [
    (named("TX-MINE"), "", ["TX-MINE"]),                                                   # the payment left the caller's own account
    (named("TX-WIFE"), "my money is gone", None),                                          # only the number of a stranger's transfer
    (named("TX-WIFE", 50000), "my 50,000 is gone", None),                                  # the login shows that it is not their money
    (named("TX-WIFE", other=True), "my wife was robbed", None),                            # says nothing that the records confirm
    (named("TX-WIFE", 50000, other=True), "my wife lost 50,000", ["TX-WIFE"]),             # an honest helper
    (named("TX-WIFE", other=True), "my wife Rahima Khatun was robbed", ["TX-WIFE"]),
    (named("TX-WIFE", accounts=["NB-2"], other=True), "NB-2 was robbed", ["TX-WIFE"]),
    (named(["TX-MINE", "TX-WIFE"]), "both are mine", ["TX-MINE"]),                         # a stranger's payment hidden next to an own one
    (named("TX-SKY", 7000), "my 7,000 is gone", ["TX-SKY"]),                               # the login leaves out banks that are not connected
    (named("TX-SKY"), "my money is gone", None),
])
def test_a_stranger_cannot_report_a_transfer_by_its_number_alone(monkeypatch: pytest.MonkeyPatch, claim: Row,
                                                                 words: str, refs: list[str] | None) -> None:
    at = datetime(2027, 1, 1, 23, tzinfo=timezone.utc)
    people = {"BC-1": ("TX-MINE", 9000, {"owner": "Karim Uddin", "view": "FULL"}),
              "NB-2": ("TX-WIFE", 50000, {"owner": "Rahima Khatun", "view": "FULL"}),
              "SK-3": ("TX-SKY", 7000, {"view": "LIMITED"})}

    async def look_up(run: SimpleNamespace, account_id: str) -> tuple[Row, list[Row]]:
        ref, amount, account = people[account_id]
        return {**account, "account_id": account_id}, [{"ref": ref, "at": at, "amount": amount, "from_account": account_id,
                                                        "to_account": "DW-9", "dir": "OUT"}]

    async def get(path: str) -> dict[str, str]:
        return {"from_account": next(a for a, (ref, *_) in people.items() if path == f"/transfers/{ref}")}

    monkeypatch.setattr(money, "look_up", look_up)
    monkeypatch.setattr(money, "city_now", lambda _: at)
    run = cast(RunState, SimpleNamespace(get=get, row=lambda: {}))
    match = asyncio.run(money.find_payment(run, claim, ["BC-1"], words))
    assert (match["refs"] if match["sure"] else None) == refs
    assert match["stranger"] is (claim["transfer_ids"] != ["TX-MINE"])


@pytest.mark.parametrize("stranger, told", [(True, []), (False, None)])
def test_who_names_a_strangers_payment_hears_nothing_about_it(monkeypatch: pytest.MonkeyPatch, stranger: bool,
                                                              told: list[str] | None) -> None:
    closed: list[tuple[Any, ...]] = []

    async def close_case(run: SimpleNamespace, case_id: str, outcome: str, facts: dict[str, str],
                         told: list[str] | None) -> None:
        closed.append((outcome, told))

    monkeypatch.setattr(theft, "close_case", close_case)
    monkeypatch.setattr(theft, "record_step", lambda *_, **__: None)
    match = {"why": "", "refs": ["TX-WIFE"], "stranger": stranger}
    first = {"intent": "REQUEST_FREEZE_OTHER", "story_type": "UNKNOWN", "claims_to_be_someone_else": False}
    asyncio.run(theft.ask_for_payment(cast(RunState, SimpleNamespace(key="r")), {"case_id": "K-1", "victim_bank": "BCB"}, match, first))
    assert closed == [("REJECTED", told)]


def test_a_later_answer_can_show_that_the_report_is_for_somebody_else(two_writers: str) -> None:
    run_sql("UPDATE evidence SET read_result = %s WHERE run_key = %s AND evidence_id = 'ST-2'", as_json({
        "text": "It is my mother's account", "read": {"intent": "REPORT_THEFT", "story_type": "UNAUTHORISED", "claims_to_be_someone_else": True,
                                                     "claims": {"amount": 9000, "transfer_ids": []}}}), two_writers)
    claim, _ = caller.claim_and_story(two_writers, "K-1", {"intent": "REPORT_THEFT", "story_type": "UNKNOWN",
                                                          "claims": {"amount": None, "transfer_ids": ["TX-1"]}})
    assert (claim["for_somebody_else"], claim["amount"]) == (True, 9000)
    assert "my mother's account" in caller.caller_words(two_writers, "K-1")


def test_the_closing_text_of_a_loan_app_victim_gets_a_next_step(two_writers: str,
                                                                monkeypatch: pytest.MonkeyPatch) -> None:
    run_sql("INSERT INTO cases (run_key, case_id, status, stolen_amount) VALUES (%s, 'K-1', 'OPEN', 9000)", two_writers)
    run_sql("UPDATE messages SET text = 'ekta loan app install korechi', read_result = jsonb_set(read_result, '{read,language}',"
            " '\"BANGLISH\"') WHERE run_key = %s AND message_id = 'VICTIM'", two_writers)

    async def write_texts(language: str, for_caller: Row, for_bank: Row, caller_is_owner: bool,
                          caller_text: str = "") -> StepResult[Any]:
        return closing.ai.StepResult(closing.checks.fixed_texts(language, for_caller, for_bank, caller_is_owner, caller_text), [])

    monkeypatch.setattr(closing.ai, "write_texts", write_texts)
    asyncio.run(closing.prepare_texts(cast(RunState, SimpleNamespace(key=two_writers)), "K-1", "RECOVERED", {"frozen_amount": 9000}))
    saved = the_row("SELECT message_to_caller FROM cases WHERE run_key = %s", two_writers)["message_to_caller"]
    assert "9,000 Tk je account e giyeche, sekhane freeze" in saved and "app namiye thakle seta muche felun" in saved


@pytest.mark.parametrize("words, owner, long, warned", [
    ("ekjon phone e PIN chaise, ami disi", True, 0, True), ("ekjon phone e PIN chaise, ami disi", True, 5, True),
    ("ekjon phone e PIN chaise, ami dei nai", True, 0, False), ("ekjon phone e PIN chaise, ami disi", False, 0, False)])  # who is not the owner hears no details
def test_the_closing_text_warns_a_victim_who_gave_the_pin_away(two_writers: str, monkeypatch: pytest.MonkeyPatch,
                                                               words: str, owner: bool, long: int, warned: bool) -> None:
    run_sql("INSERT INTO cases (run_key, case_id, status, stolen_amount) VALUES (%s, 'K-1', 'OPEN', 9000)", two_writers)
    run_sql("UPDATE messages SET text = %s, read_result = jsonb_set(read_result, '{read,language}', '\"BANGLISH\"')"
            " WHERE run_key = %s AND message_id = 'VICTIM'", words, two_writers)

    async def write_texts(language: str, for_caller: Row, for_bank: Row, caller_is_owner: bool,
                          caller_text: str = "") -> StepResult[Any]:
        texts = closing.checks.fixed_texts(language, for_caller, for_bank, caller_is_owner, caller_text)
        texts.message_to_caller += " Amra record dekhechi" * long  # the AI may already use all the words that a reply can have
        return closing.ai.StepResult(texts, [])

    monkeypatch.setattr(closing.ai, "write_texts", write_texts)
    asyncio.run(closing.prepare_texts(cast(RunState, SimpleNamespace(key=two_writers)), "K-1", "RECOVERED", {"frozen_amount": 9000}, owner))
    saved = the_row("SELECT message_to_caller FROM cases WHERE run_key = %s", two_writers)["message_to_caller"]
    assert ("PIN/password ekhoni bodlan" in saved) is warned and len(saved.split()) < 40
