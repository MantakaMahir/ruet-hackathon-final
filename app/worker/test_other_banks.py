"""What the victim's bank and the AI get to read about other banks. They need the local database."""
import asyncio
import json
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any, cast

import pytest

from app.ai import checks
from app.ai.steps import StepResult
from app.db.connection import load_env
from app.fraud.score import MAY_BE_HONEST, NOT_CONNECTED, STRONG_BAR
from app.types import Row
from app.worker import closing, results, review
from app.worker.database import all_rows, as_json, run_sql
from app.worker.records import record_step
from app.worker.run_state import RunState

load_env()
KEY = "test-closing"


@pytest.fixture
def run() -> Iterator[RunState]:
    """One case of a BCB customer. The money went to BC-5501 and then to NB-7702."""
    run_sql("DELETE FROM runs WHERE run_key = %s", KEY)
    run_sql("INSERT INTO runs (run_key, seconds_per_minute, starts_at, ends_at, clock_city, clock_real)"
            " VALUES (%s, 9, now(), now() + interval '1 hour', now(), now())", KEY)
    run_sql("INSERT INTO cases (run_key, case_id, victim_bank, stolen_amount) VALUES (%s, 'K-1', 'BCB', 50000)", KEY)
    run_sql("INSERT INTO messages (run_key, message_id, case_id, bank, text, read_result) VALUES (%s, 'M-1', 'K-1', 'BCB', 'gone', %s)",
            KEY, as_json({"read": {"language": "ENGLISH"}, "accounts": ["BC-1101"]}))
    for n, (source, bank, target, to_bank) in enumerate([("BC-1101", "BCB", "BC-5501", "BCB"), ("BC-5501", "BCB", "NB-7702", "NEON")]):
        run_sql("INSERT INTO hops (run_key, case_id, transfer_ref, from_account, from_bank, to_account, to_bank, amount, stolen_amount, at, hop)"
                " VALUES (%s, 'K-1', %s, %s, %s, %s, %s, 50000, 50000, now(), %s)", KEY, f"TX-{n}", source, bank, target, to_bank, n + 1)

    async def get(path: str) -> dict[str, str]:
        return {"/freezes/FZ-OLD": {"account_id": "SK-9904"}, "/accounts/SK-9904": {"bank": "SKY"}}[path]

    yield cast(RunState, SimpleNamespace(key=KEY, get=get, cards=lambda: [],
                                         row=lambda: all_rows("SELECT * FROM runs WHERE run_key = %s", KEY)[0]))
    run_sql("DELETE FROM runs WHERE run_key = %s", KEY)


@pytest.mark.parametrize("type, body, result, bank", [
    ("ASK_CALLER", {"info": "RECIPIENT"}, {"status": "NONE"}, "BCB"),
    ("WATCH_ACCOUNT", {"account_id": "NB-7702"}, {}, "NEON"),
    ("ESCALATE", {"account_id": "NB-7702", "amount": 9}, {"status": "REFUSED"}, "NEON"),
    ("SEND_CODE", {"account_id": "SK-9904"}, {}, "SKY"),
    ("RELEASE_FREEZE", {"freeze_id": "FZ-OLD", "reason": "", "evidence": []}, {"status": "REJECTED"}, "SKY"),
    ("REQUEST_FREEZE", {"account_id": "NB-7702", "amount": 9, "basis": "D", "evidence": []}, {"status": "REJECTED"}, "NEON"),
])
def test_every_step_names_the_bank_whose_records_it_used(run: RunState, type: str, body: Row, result: dict[str, str],
                                                         bank: str) -> None:
    """Without a bank, the portal shows the full step to the victim's bank."""
    run_sql("INSERT INTO actions (key, run_key, case_id, type, body, account_id, amount, status, result)"
            " VALUES ('test-closing:1', %s, 'K-1', %s, %s, %s, %s, 'DONE', %s)",
            KEY, type, as_json(body), body.get("account_id"), body.get("amount"), as_json(result))
    asyncio.run(results.save_results(run, "K-1"))
    assert [step["bank"] for step in all_rows("SELECT bank FROM steps WHERE run_key = %s", KEY)] == [bank]


@pytest.mark.parametrize("bank, shown", [("BCB", "THE-DOUBT"), ("NEON", "A check at NEON left a doubt. The details stay with that bank")])
def test_the_doubt_on_a_case_has_no_details_of_another_bank(run: RunState, bank: str, shown: str) -> None:
    record_step(KEY, "K-1", "ACCOUNT_SCORE", "t", bank=bank, unsure_about=["THE-DOUBT"])
    assert all_rows("SELECT unsure, unsure_reason FROM cases WHERE run_key = %s", KEY) == [{"unsure": True, "unsure_reason": shown}]


def test_a_bank_that_is_not_connected_does_not_make_the_case_unsure(run: RunState) -> None:
    """Or nearly every case is marked, and an officer no longer sees which one needs a look."""
    hidden = f"SKY {NOT_CONNECTED}"
    record_step(KEY, "K-1", "ACCOUNT_SCORE", "t", bank="SKY", unsure_about=[hidden])
    assert all_rows("SELECT unsure, unsure_reason FROM cases WHERE run_key = %s", KEY) == [{"unsure": False, "unsure_reason": None}]
    assert all_rows("SELECT unsure_about FROM steps WHERE run_key = %s", KEY) == [{"unsure_about": hidden}]  # the step still says it


@pytest.mark.parametrize("confidence, other, unsure", [
    (STRONG_BAR - 1, [], True), (STRONG_BAR, [], False), (STRONG_BAR, ["The SIM on this account changed"], True)])
def test_a_weak_sign_marks_the_case_only_below_the_strong_bar(run: RunState, confidence: int, other: list[str], unsure: bool) -> None:
    record_step(KEY, "K-1", "ACCOUNT_SCORE", "t", bank="BCB", confidence=confidence, unsure_about=[*other, MAY_BE_HONEST])
    assert all_rows("SELECT unsure, unsure_reason FROM cases WHERE run_key = %s", KEY) == [
        {"unsure": unsure, "unsure_reason": (other or [MAY_BE_HONEST])[0] if unsure else None}]
    assert MAY_BE_HONEST in all_rows("SELECT unsure_about FROM steps WHERE run_key = %s", KEY)[0]["unsure_about"]  # still readable


@pytest.mark.parametrize("stolen, unsure", [(0, True), (5000, False)])
def test_an_unclear_message_makes_no_case_unsure_whose_theft_is_in_the_records(
        run: RunState, stolen: int, unsure: bool) -> None:
    run_sql("UPDATE cases SET stolen_amount = %s WHERE run_key = %s", stolen, KEY)
    record_step(KEY, "K-1", "MESSAGE", "Joined this case", bank="BCB", unsure_about=["The text is unclear"])
    assert all_rows("SELECT unsure FROM cases WHERE run_key = %s", KEY) == [{"unsure": unsure}]


@pytest.mark.parametrize("decided_at, bank", [(None, "BCB"), ("NEON", "NEON")])
def test_the_reason_for_a_release_belongs_to_the_bank_of_the_account(run: RunState, monkeypatch: pytest.MonkeyPatch,
                                                                     decided_at: str | None, bank: str) -> None:
    if decided_at:
        record_step(KEY, "K-1", "RELEASE_DECISION", "Release", bank=decided_at)

    async def nothing(*_: Row | SimpleNamespace | bool | list[str] | str | None) -> str:
        return ""

    monkeypatch.setattr(closing, "prepare_texts", nothing)
    monkeypatch.setattr(closing, "text_for_everybody", nothing)
    monkeypatch.setattr(run, "post", nothing, raising=False)
    asyncio.run(closing.close_case(run, "K-1", "RELEASED", {"why": "w"}, ["M-1"]))
    assert [step["bank"] for step in all_rows("SELECT bank FROM steps WHERE run_key = %s AND type = 'CLOSED'", KEY)] == [bank]


def test_the_report_keeps_other_banks_records_out(run: RunState, monkeypatch: pytest.MonkeyPatch) -> None:
    record_step(KEY, "K-1", "THEFT_SCORE", "Checked the report", bank="BCB", reason="OWN-REASON", evidence=["TX-0"],
                shared_text="S", unsure_about=["OWN-DOUBT"])
    record_step(KEY, "K-1", "ACCOUNT_SCORE", "Freeze: NB-7702", bank="NEON", reason="PRIVATE-REASON of Ashraful",
                evidence=["TX-1", "PRIVATE-EVIDENCE"], shared_text="50,000 Tk is in an account at NEON.", unsure_about=["PRIVATE-DOUBT"])
    record_step(KEY, "K-1", "FREEZE_RESULT", "Freeze rejected by NEON", bank="NEON", reason="PRIVATE-REASON", ok=False,
                result="PRIVATE-RESULT", shared_text="Freeze rejected.")
    record_step(KEY, "K-1", "RELEASE_DECISION", "Release", bank="NEON", reason="PRIVATE-REASON", shared_text="The source is proven.")
    run_sql("INSERT INTO freezes (run_key, freeze_id, case_id, bank, account_id, amount, kind, status, document_id)"
            " VALUES (%s, 'FZ-1', 'K-1', 'NEON', 'NB-7702', 50000, 'PERMANENT', 'ACTIVE', 'NB-M03')", KEY)
    seen: Row = {}

    async def write_texts(language: str, for_caller: dict[str, str], for_bank: Row, **_: bool | str) -> StepResult[Any]:
        seen.update(for_bank)
        return closing.ai.StepResult(checks.fixed_texts(language, for_caller, for_bank, True), [])

    monkeypatch.setattr(closing.ai, "write_texts", write_texts)
    asyncio.run(closing.prepare_texts(run, "K-1", "RELEASED", {"why": "PRIVATE-WHY"}))
    report = all_rows("SELECT report_to_bank FROM cases WHERE run_key = %s", KEY)[0]["report_to_bank"]
    for text in (json.dumps(seen), report):
        assert "PRIVATE" not in text and "NB-7702" not in text
        for useful in ("OWN-REASON", "OWN-DOUBT", "TX-1", "BC-5501", "NB-***", "NB-M03", "50,000 Tk is in an account at NEON.",
                       "Freeze rejected.", "The source is proven."):
            assert useful in text


def test_the_second_opinion_gets_no_names_and_no_phone_numbers(run: RunState, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[Row] = []

    async def review_case(facts: Row) -> SimpleNamespace:
        seen.append(facts)
        return SimpleNamespace(data=None, usage=[], problems=["down"])

    monkeypatch.setattr(review.ai, "review_case", review_case)
    rows = [{"ref": "TX-1", "to_owner": "Ashraful Alam", "to_type": "PERSONAL", "memo": "rent, call 01711-111111"}]
    account = {"account_id": "NB-7702", "bank": "NEON", "owner": "Ashraful Alam", "phone": "01711111111", "balance": 5}
    asyncio.run(review.second_opinion(run, "K-1", account, {"account_transfers": rows, "payments": rows, "caller_words": ["01711111111"]}))
    sent = json.dumps(seen)
    assert "Ashraful" not in sent and "01711" not in sent
    assert "rent" in sent and "PERSONAL" in sent and "TX-1" in sent
