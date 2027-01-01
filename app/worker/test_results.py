"""What we write down when a bank answers a freeze request. Needs the local database."""
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import cast

import pytest

from app.city.client import CityClient
from app.db.connection import load_env
from app.worker.actions import get_action, take_over
from app.worker.database import run_sql, the_row
from app.worker.results import save_freeze_result, temporary_end
from app.worker.run_state import RunState

load_env()
KEY = "test-freeze-result"


@pytest.mark.parametrize("action_id, result, words", [
    ("A-7", {"status": "ACCEPTED", "freeze_id": "FZ-1", "kind": "PERMANENT"}, "Freeze request A-7"),
    (None, {"status": "ACCEPTED", "freeze_id": "FZ-1", "kind": "PERMANENT"}, "Freeze request FZ-1"),
    (None, {"status": "REJECTED", "reason": "OVER_LIMIT"}, "Freeze request, found in the bank's own list")])
def test_a_freeze_found_in_the_banks_list_names_what_it_is(action_id: str | None, result: dict[str, str],
                                                           words: str) -> None:
    """The first answer got lost, so there is no action id. The step said "Freeze request None"."""
    run_sql("DELETE FROM runs WHERE run_key = %s", KEY)
    run_sql("INSERT INTO runs (run_key) VALUES (%s)", KEY)
    try:
        run_sql("INSERT INTO cases (run_key, case_id) VALUES (%s, 'K-1')", KEY)
        now = datetime.now(UTC)
        action = {"type": "REQUEST_FREEZE", "action_id": action_id, "account_id": "NB-1", "amount": 100, "sent_at": now,
                  "ready_at": now, "body": {"basis": "NB-M1", "evidence": []}}
        save_freeze_result(RunState(KEY, cast(CityClient, None)), "K-1", action, result, "NEON")
        assert the_row("SELECT reason FROM steps WHERE run_key = %s", KEY)["reason"] == words
    finally:
        run_sql("DELETE FROM runs WHERE run_key = %s", KEY)


def test_a_temporary_freeze_found_in_the_banks_list_gets_an_end() -> None:
    """It has no ready_at. That stopped every later look at the case, and the case stayed open."""
    cards = [{"source_id": "NB-1", "action": "TEMPORARY_FREEZE", "duration_minutes": 30}]
    run = cast(RunState, SimpleNamespace(cards=lambda: cards))
    asked = datetime.now(UTC)
    found = {"ready_at": None, "sent_at": asked, "body": {"basis": "NB-1"}}
    assert temporary_end(run, found, {"kind": "TEMPORARY"}) == asked + timedelta(minutes=30)


def test_a_solved_failure_keeps_its_error_for_the_admin() -> None:
    run_sql("DELETE FROM runs WHERE run_key = %s", KEY)
    run_sql("INSERT INTO runs (run_key) VALUES (%s)", KEY)
    try:
        run_sql("INSERT INTO actions (key, run_key, case_id, type, status, error)"
                " VALUES ('test-solved', %s, 'K-1', 'REQUEST_FREEZE', 'UNKNOWN', 'NO_ANSWER')", KEY)
        take_over({"key": "test-solved"}, {"action_id": "A-1", "ready_at": datetime.now(UTC).isoformat(), "result": {"status": "ACCEPTED"}})
        saved = get_action("test-solved")
        assert (saved["status"], saved["error"]) == ("DONE", "NO_ANSWER")
    finally:
        run_sql("DELETE FROM runs WHERE run_key = %s", KEY)
