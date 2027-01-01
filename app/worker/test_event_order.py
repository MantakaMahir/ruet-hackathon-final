"""A freeze that is accepted and changes again within one catch-up. Needs the local database."""
import asyncio
from collections.abc import Iterator
from typing import cast

import pytest

from app.city.client import CityClient
from app.db.connection import load_env
from app.types import Row
from app.worker import main
from app.worker.database import as_json, db, run_sql, the_row
from app.worker.handle import handle_new_events
from app.worker.inbox import save_event
from app.worker.jobs import due_jobs
from app.worker.main import Worker
from app.worker.results import save_results
from app.worker.run_state import RunState

load_env()
URL = "http://order.invalid"
AT = "2027-01-01T23:00:00+06:00"
ACCEPTED = {"run_id": "R-1", "n": 1, "kind": "ACTION_RESULT", "at": AT, "action_id": "A-1",
            "result": {"status": "ACCEPTED", "freeze_id": "FZ-1", "kind": "TEMPORARY"}}
LAPSED = {"run_id": "R-1", "n": 2, "kind": "FREEZE_LAPSED", "at": AT, "freeze_id": "FZ-1", "account_id": "NB-1", "amount": 50000}
NEW_RULE = {"run_id": "R-1", "n": 2, "kind": "RULE_CHANGE", "at": AT, "bank": "NEON", "withdrawn": "OLD",
            "document": {"id": "NEW", "body": "", "effective": "2027-01-01"}, "freezes_under_review": ["FZ-1"]}


@pytest.fixture
def worker(monkeypatch: pytest.MonkeyPatch) -> Iterator[Worker]:
    monkeypatch.setenv("CITY_URL", URL)
    run_sql("DELETE FROM runs WHERE city_url = %s", URL)
    run_sql("INSERT INTO runs (run_key, city_url, city_run_id, status, clock_city, clock_real, seconds_per_minute)"
            " VALUES ('test-order', %s, 'R-1', 'RUNNING', %s, now(), 60)", URL, AT)
    run_sql("INSERT INTO cases (run_key, case_id, frozen_amount) VALUES ('test-order', 'K-1', 0)")
    run_sql("INSERT INTO actions (key, run_key, case_id, type, body, account_id, amount, action_id, status) VALUES"
            " ('test-order freeze', 'test-order', 'K-1', 'REQUEST_FREEZE', %s, 'NB-1', 50000, 'A-1', 'WAITING')",
            as_json({"basis": "OLD", "evidence": []}))
    run_sql("INSERT INTO hops (run_key, case_id, transfer_ref, from_account, from_bank, to_account, to_bank, amount, stolen_amount, at, hop)"
            " VALUES ('test-order', 'K-1', 'TX-1', 'BC-1', 'BCB', 'NB-1', 'NEON', 50000, 50000, %s, 1)", AT)

    async def read_new_document(*_: Row | RunState | list[str]) -> int:
        return 0

    async def advance_case(run: RunState, _job: Row) -> None:  # only the part that saves results
        await save_results(run, "K-1")

    monkeypatch.setattr(RunState, "read_new_document", read_new_document)
    monkeypatch.setitem(main.JOBS, "ADVANCE_CASE", advance_case)
    worker = main.Worker(cast(CityClient, None))
    worker.run_state("test-order").documents = [{"id": "OLD"}]
    yield worker
    run_sql("DELETE FROM runs WHERE city_url = %s", URL)


def send(*events: Row) -> None:
    with db() as conn:
        for event in events:
            save_event(conn, URL, event)
    handle_new_events()


def run_jobs(worker: Worker, *kinds: str) -> None:
    """Run the waiting jobs of these kinds, in this order."""
    for kind in kinds:
        run_sql("UPDATE jobs SET due_at_real = now() WHERE run_key = 'test-order' AND status = 'READY'")
        for job in due_jobs():
            if job["kind"] == kind:
                asyncio.run(worker.do_job(job, "place"))


def freeze() -> Row:
    return the_row("SELECT freezes.status, frozen_amount FROM freezes JOIN cases USING (run_key, case_id)"
                   " WHERE run_key = 'test-order'")


@pytest.mark.parametrize("news, status, frozen", [(LAPSED, "LAPSED", 0), (NEW_RULE, "UNDER_REVIEW", 50000)])
def test_news_that_comes_together_with_the_accepted_is_not_lost(worker: Worker, news: Row, status: str,
                                                                frozen: int) -> None:
    send(ACCEPTED, news)
    run_jobs(worker, "CHANGE_RULE", "CHANGE_FREEZE", "ADVANCE_CASE", "CHANGE_FREEZE")  # the worst order
    assert freeze() == {"status": status, "frozen_amount": frozen}


def test_a_slow_rule_change_does_not_bring_a_lapsed_freeze_back(worker: Worker) -> None:
    send(ACCEPTED)
    run_jobs(worker, "ADVANCE_CASE")
    send(NEW_RULE, {**LAPSED, "n": 3})  # it lapses while the new document is still being read
    run_jobs(worker, "CHANGE_RULE")
    assert freeze() == {"status": "LAPSED", "frozen_amount": 0}
