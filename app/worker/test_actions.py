"""The last gate before a freeze. Needs the local database."""
import asyncio
from collections.abc import Iterator
from types import SimpleNamespace
from typing import cast

import pytest

from app.db.connection import load_env
from app.types import Row
from app.worker.actions import ask_city
from app.worker.database import run_sql
from app.worker.run_state import RunState

load_env()
KEY = "test-gate"


@pytest.fixture
def run() -> Iterator[SimpleNamespace]:
    """The bank's records say that 50,000 Tk of stolen money reached NB-1."""
    run_sql("DELETE FROM runs WHERE run_key = %s", KEY)
    run_sql("INSERT INTO runs (run_key) VALUES (%s)", KEY)
    run_sql("INSERT INTO hops (run_key, case_id, transfer_ref, to_account, amount, stolen_amount)"
            " VALUES (%s, 'K-1', 'TX-1', 'NB-1', 60000, 50000)", KEY)
    sent: list[Row] = []

    async def post(_path: str, body: Row, _key: str) -> dict[str, str]:
        sent.append(body)
        return {"action_id": "A-1", "ready_at": "2027-01-01T23:00:00+06:00"}

    yield SimpleNamespace(key=KEY, post=post, row=lambda: {"clock_city": None}, cards=lambda: [{"source_id": "NB-C14"}], sent=sent)
    run_sql("DELETE FROM runs WHERE run_key = %s", KEY)


@pytest.mark.parametrize("account, amount, basis, goes_out", [
    ("NB-1", 50000, "NB-C14", True),
    ("NB-9", 50000, "NB-C14", False),     # an account that only a message named
    ("NB-1", 50001, "NB-C14", False),     # more than the records show as stolen
    ("NB-1", 50000, "MADE-UP", False),    # a rule that is not in the library
])
def test_a_freeze_needs_an_account_an_amount_and_a_rule_from_the_records(
        run: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, account: str, amount: int, basis: str, goes_out: bool) -> None:
    monkeypatch.setattr("app.worker.actions.city_now", lambda _: None)
    body = {"type": "REQUEST_FREEZE", "account_id": account, "amount": amount, "basis": basis, "evidence": []}
    action = asyncio.run(ask_city(cast(RunState, run), "K-1", "freeze", body))
    assert (run.sent == [body]) is goes_out
    assert action["error"] == (None if goes_out else "NOT_FROM_RECORDS")
