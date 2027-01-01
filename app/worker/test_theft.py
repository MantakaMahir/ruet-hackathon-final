"""Tests for the confirm gate and for comparing a caller's file with our records."""
import asyncio
from types import SimpleNamespace
from typing import cast

import pytest

from app.city.client import BankDown
from app.worker import caller, files, theft
from app.worker.run_state import RunState

FREEZE = {"freeze_id": "FZ-1", "account_id": "NB-1", "bank": "NEON", "amount": 20000, "kind": "TEMPORARY", "expires_at": None}
RULE = SimpleNamespace(ready=True, missing_evidence=[], needed_evidence=["TRACE"], basis="NB-C14", reason="", shape="ONE_REQUEST")


LAST = {"transfer_ref": "TX-1"}


@pytest.mark.parametrize("last, certain, evidence, confirmed", [
    (LAST, set(), {"TRACE": "TX-1"}, False),                            # only the caller's word: let it end
    (LAST, {"NB-1"}, {"TRACE": "TX-1"}, True),                          # our own decision is FREEZE
    (LAST, set(), {"TRACE": "TX-1", "POLICE_REPORT": "F-1"}, True),     # a police report fits the records
])
def test_a_temporary_freeze_is_only_confirmed_with_proof(monkeypatch, last, certain, evidence, confirmed):
    sent, asked = [], []

    async def ask_city(run, case_id, intent, body):
        sent.append(body["type"])

    async def ask_caller(run, case_id, info):
        asked.append(info)

    for name, fake in {"all_rows": lambda *_: [FREEZE], "one": lambda *_: last,
                       "evidence_for": lambda *_: evidence, "choose_rule": lambda *_, **__: RULE, "city_now": lambda _: None,
                       "record_step": lambda *_, **__: None, "case_actions": lambda *_: [],
                       "ask_city": ask_city, "ask_caller": ask_caller}.items():
        monkeypatch.setattr(theft, name, fake)
    run = SimpleNamespace(key="r", cards=lambda: [], documents=[], row=lambda: {})
    asyncio.run(theft.confirm_temporary(cast(RunState, run), "K-1", certain))
    assert (sent == ["CONFIRM_FREEZE"]) == confirmed
    assert (asked == ["POLICE_REPORT"]) != confirmed


@pytest.mark.parametrize("amount, transfers, fits", [(25000, ["TX-1111"], True), (50000, ["TX-1111", "TX-2222"], True),
                                                     (50000, ["TX-1111"], False), (25000, ["TX-9999"], False), (25000, [], False)])
def test_a_file_must_say_the_same_as_our_records(monkeypatch, amount, transfers, fits):
    saved = []
    read = {"file_kind": "POLICE_REPORT", "amount": amount, "date_text": None, "transfer_ids": transfers, "account_ids": [],
            "names": [], "readable": True, "unsure_about": [], "id": "F-1", "matches_records": None}
    monkeypatch.setattr(caller, "files", lambda *_: [read])
    monkeypatch.setattr(caller, "as_json", lambda value: value)
    monkeypatch.setattr(caller, "run_sql", lambda _sql, value, *_: saved.append(value))
    caller.compare_files("r", "K-1", [{"ref": "TX-1111", "amount": 25000}, {"ref": "TX-2222", "amount": 25000}])
    assert saved == [{"matches_records": fits}]


def test_a_file_that_cannot_be_downloaded_does_not_stop_the_case(monkeypatch):
    async def download(run_id, url):
        raise BankDown(503, "BANK_UNAVAILABLE")

    monkeypatch.setattr(files, "the_row", lambda *_: {"read_result": {"url": "/v1/x"}})
    run = SimpleNamespace(key="r", city_id="R-1", city=SimpleNamespace(file=download))
    assert asyncio.run(files.read_file(cast(RunState, run), "F-1")) is False  # so the case goes on, and does not look again at once


def test_a_frozen_account_outside_the_trail_does_not_stop_the_case(monkeypatch):
    monkeypatch.setattr(theft, "all_rows", lambda *_: [FREEZE])
    monkeypatch.setattr(theft, "one", lambda *_: None)
    asyncio.run(theft.confirm_temporary(cast(RunState, SimpleNamespace(key="r")), "K-1", {"NB-1"}))
