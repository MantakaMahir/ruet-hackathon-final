"""Tests for the identity check of a release request. No network, no database rows."""
import asyncio
from datetime import datetime, timedelta
from unittest.mock import Mock

import pytest

from app.types import Row
from app.worker import release

NOW = datetime.fromisoformat("2027-01-01T23:20:00+06:00")
ROWS = [{"at": NOW - timedelta(days=2), "amount": 4300}, {"at": NOW - timedelta(days=90), "amount": 9999}]
CODE = {"result": {"code": "482913", "phone": "hidden"}}


def check(monkeypatch: pytest.MonkeyPatch, code_text: str | None, activity_text: str | None,
          sim_changed: str | None = None) -> bool:
    monkeypatch.setattr(release, "city_now", lambda run: NOW)
    monkeypatch.setattr(release, "answer", lambda run_key, asked: {"text": asked["text"]})
    run = Mock(key="k")
    asked = [{"body": {"info": "ONE_TIME_CODE"}, "text": code_text},
             {"body": {"info": "RECENT_ACTIVITY"}, "text": activity_text}]
    return release.check_identity(run, {"sim_changed": sim_changed}, ROWS, CODE, asked)[0]


@pytest.mark.parametrize("code_text, activity_text, ok", [
    ("code holo 482913", "I paid 4,300 taka two days ago", True),
    ("482911 482912 482913", "I paid 4,300 taka", False),   # guessing many codes
    ("call 01711111111, code 482913", "I paid 4,300 taka", True),
    ("৪৮২৯১৩", "৪৩০০ টাকা দিয়েছি", True),           # Bangla digits count
    ("482914", "I paid 4,300 taka two days ago", False),
    (None, "I paid 4,300 taka two days ago", False),
    ("482913", None, False),
    ("482913", "I paid 5,000 taka", False),          # not in the records
    ("482913", "I paid 9,999 taka", False),          # too long ago to be recent
])
def test_code_and_activity_are_both_needed(monkeypatch: pytest.MonkeyPatch, code_text: str | None,
                                           activity_text: str | None, ok: bool) -> None:
    assert check(monkeypatch, code_text, activity_text) is ok


def test_a_code_proves_nothing_after_a_sim_change(monkeypatch: pytest.MonkeyPatch) -> None:
    new_sim = (NOW - timedelta(hours=10)).isoformat()
    assert not check(monkeypatch, "482913", "4,300 taka", sim_changed=new_sim)
    old_sim = (NOW - timedelta(hours=100)).isoformat()
    assert check(monkeypatch, "482913", "4,300 taka", sim_changed=old_sim)


@pytest.mark.parametrize("city_status, outcome", [("RELEASED", "RELEASED"), ("ACTIVE", "RELEASE_REFUSED")])
def test_the_outcome_follows_the_real_freeze(monkeypatch: pytest.MonkeyPatch, city_status: str, outcome: str) -> None:
    closed: list[tuple[str, Row]] = []

    async def close_case(run: Mock, case_id: str, outcome: str, facts: Row) -> None:
        closed.append((outcome, facts))

    async def get(path: str) -> Row:
        return {"status": city_status, "amount": 8000}

    monkeypatch.setattr(release, "close_case", close_case)
    sent = {"status": "DONE", "body": {"freeze_id": "FZ-1", "reason": "why"}}
    asyncio.run(release.finish(Mock(get=get), "K-1", sent))
    assert closed[0][0] == outcome
    assert ("released_amount" in closed[0][1]) == (outcome == "RELEASED")


def payment(ref: str, days_ago: int, amount: int, sender: str | None) -> Row:
    return {"ref": ref, "at": NOW - timedelta(days=days_ago), "amount": amount, "from_account": sender, "from_bank": "B",
            "to_account": "MINE", "to_bank": "B", "memo": None, "dir": "IN", "dealt_before": None}


RENT = [payment("R1", 62, 20000, "TENANT"), payment("R2", 31, 20000, "TENANT")]


@pytest.mark.parametrize("rows, stolen, signs, proven", [
    (RENT + [payment("T1", 0, 20000, "TENANT")], ["T1"], {"split_at_start": True}, True),     # the usual rent
    (RENT + [payment("T1", 0, 20000, "TENANT")], ["T1"], {"many_accounts": True}, False),     # a strong sign
    (RENT + [payment("T1", 0, 20000, "TENANT")], ["T1"], {"paid_by_suspect": True}, False),   # a helper of the thief
    (RENT + [payment("T1", 0, 20000, "TENANT")], ["T1"], {"sent_on_fast": True}, False),      # money was sent on
    (RENT + [payment("T1", 0, 90000, "TENANT")], ["T1"], {"split_at_start": True}, False),    # far more than the rent
    ([payment("T1", 0, 20000, "STRANGER")], ["T1"], {"split_at_start": True}, False),         # never paid before
    (RENT + [payment("T1", 0, 20000, "TENANT"), payment("T2", 0, 9000, "STRANGER")], ["T2"],  # the rent does not
     {"split_at_start": True}, False)])                                                       # prove other money
def test_only_the_records_can_free_reported_money(monkeypatch: pytest.MonkeyPatch, rows: list[Row], stolen: list[str],
                                                  signs: Row, proven: bool) -> None:
    account = {"account_id": "MINE", "type": "PERSONAL", "opened": "2022-01-01", "view": "FULL", "balance": 20000,
               "monthly": [{"month": f"2026-{m}", "in": 30000, "out": 29000, "count": 6} for m in (10, 11, 12)]}

    async def follow_money(_: Mock) -> tuple[Mock, Row]:
        return Mock(hops=[{"transfer_ref": ref, "to_account": "MINE"} for ref in stolen]), {"MINE": (account, rows)}

    monkeypatch.setattr(release, "one", lambda *_: {"case_id": "K-1"})
    monkeypatch.setattr(release, "follow_money", follow_money)
    monkeypatch.setattr(release, "facts_on_the_trail", lambda *_: {"MINE": (signs, None)})
    amount = next(row["amount"] for row in rows if row["ref"] == stolen[0])
    source = asyncio.run(release.check_source(Mock(key="k"), account, rows, {"amount": amount}, {"amount": amount}))
    assert source["proven"] is proven
    assert source["payment"]["ref"] == stolen[0]


@pytest.mark.parametrize("rows, words", [
    (RENT + [payment("T1", 0, 20000, "STRANGER")], "came with T1 from STRANGER. Regular payments before came from TENANT."),
    (RENT + [payment("T1", 0, 20000, "TENANT")], "came with T1 from TENANT. Regular payments before came from TENANT."),
    ([payment("T1", 0, 20000, None)], "from an account that its bank hides. Nobody paid this account regularly before.")])
def test_the_source_step_names_the_freeze_the_sender_and_the_regular_payer(rows: list[Row], words: str) -> None:
    freeze = {"freeze_id": "FZ-1", "amount": 20000}
    said = release.where_from("MINE", rows, freeze, rows[-1])
    assert said.startswith("Freeze FZ-1 holds 20,000 Tk.") and said.endswith(words)
    assert release.where_from("MINE", rows, freeze, None) == "Freeze FZ-1 holds 20,000 Tk."


def test_a_report_that_was_rejected_does_not_stop_a_release(monkeypatch: pytest.MonkeyPatch) -> None:
    rows = RENT + [payment("T1", 0, 20000, "TENANT")]
    account = {"account_id": "MINE", "type": "PERSONAL", "opened": "2022-01-01", "view": "FULL", "balance": 20000,
               "monthly": [{"month": f"2026-{m}", "in": 30000, "out": 29000, "count": 6} for m in (10, 11, 12)]}

    async def follow_money(_: Mock) -> tuple[Mock, Row]:
        return Mock(hops=[]), {}  # the trace leaves out rejected cases

    monkeypatch.setattr(release, "one", lambda *_: {"case_id": "K-1"})
    monkeypatch.setattr(release, "follow_money", follow_money)
    source = asyncio.run(release.check_source(Mock(key="k"), account, rows, {"amount": 20000}, {"amount": None}))
    assert source["proven"] and source["payment"]["ref"] == "T1"
