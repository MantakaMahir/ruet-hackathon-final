"""The worker goes on after the city or the database was away. Needs the local database."""
import asyncio
from typing import cast

import pytest
from psycopg import OperationalError

from app.city.client import BankDown, CityClient
from app.db.connection import connect, load_env
from app.worker import database, handle, jobs, main, runs
from app.worker.database import db, run_sql, the_row
from app.worker.inbox import save_event

load_env()
URL = "http://outage.invalid"


@pytest.fixture
def job(monkeypatch):
    """A run with one job that is due now."""
    monkeypatch.setenv("CITY_URL", URL)
    run_sql("DELETE FROM runs WHERE city_url = %s", URL)
    run_sql("INSERT INTO runs (run_key, city_url, city_run_id, status) VALUES ('test-outage', %s, 'R-1', 'RUNNING')", URL)
    with db() as conn:
        jobs.add_job(conn, "test-outage", "LOAD_RULES", name="rules")
    yield jobs.due_jobs()[0]
    run_sql("DELETE FROM runs WHERE city_url = %s", URL)


def saved(job):
    return the_row("SELECT *, extract(epoch FROM due_at_real - now()) AS wait FROM jobs WHERE id = %s", job["id"])


def run_job(monkeypatch, job, work):
    monkeypatch.setitem(main.JOBS, "LOAD_RULES", work)
    asyncio.run(main.Worker(cast(CityClient, None)).do_job(job, "place"))


def test_a_long_city_outage_never_stops_a_job(job, monkeypatch):
    async def no_city(run, job):
        raise BankDown(0, "NOT_REACHED")

    for _ in range(3 * jobs.MAX_ATTEMPTS):
        run_job(monkeypatch, job, no_city)
        assert saved(job)["status"] == "READY" and 0 < saved(job)["wait"] <= 20
    assert saved(job)["attempts"] == 0  # a real mistake later still has all its tries


@pytest.mark.parametrize("run, status", [("RUNNING", "READY"), ("ENDED", "FAILED")])
def test_a_restart_gives_failed_jobs_of_a_live_run_a_new_chance(job, run, status):
    run_sql("UPDATE jobs SET status = 'FAILED', attempts = 6 WHERE id = %s", job["id"])
    run_sql("UPDATE runs SET status = %s WHERE run_key = 'test-outage'", run)
    runs.add_catch_up_jobs()  # every 20 seconds, so the case does not wait for the next event
    assert saved(job)["status"] == status


def test_a_message_with_characters_that_we_cannot_store_is_saved_without_them(job):
    event = {"run_id": "R-1", "n": 7, "kind": "MESSAGE", "at": "2027-01-01T23:00:00+06:00", "text": "help\0 \ud800me", "ids": ["A\0"]}
    with db() as conn:
        assert save_event(conn, URL, event)
    saved_event = the_row("SELECT payload FROM events WHERE run_key = 'test-outage' AND n = 7")["payload"]
    assert (saved_event["text"], saved_event["ids"]) == ("help me", ["A"])


def test_jobs_of_another_city_wait(job, monkeypatch):
    monkeypatch.setenv("CITY_URL", "http://another.invalid")
    assert jobs.due_jobs() == []


def cut_the_line():
    """What a restart of PostgreSQL does to our open connection."""
    with connect() as other:
        other.execute("SELECT pg_terminate_backend(%s)", [database._conn.info.backend_pid])


@pytest.fixture
def no_waiting(monkeypatch):
    monkeypatch.setattr(main, "DATABASE_AGAIN_S", 0)


def test_a_job_that_ends_while_the_database_is_away_is_saved_later(job, monkeypatch, no_waiting):
    async def work(run, job):
        cut_the_line()

    run_job(monkeypatch, job, work)
    assert saved(job)["status"] == "DONE"


def test_the_catch_up_loop_survives_a_database_restart(job, monkeypatch, no_waiting):
    monkeypatch.setattr(main, "CATCH_UP_EVERY_S", 0.01)

    async def loop():
        task = asyncio.create_task(main.Worker(cast(CityClient, None)).catch_up_forever())
        await asyncio.sleep(0.05)
        cut_the_line()
        await asyncio.sleep(0.2)
        assert not task.done()
        task.cancel()

    asyncio.run(loop())


def test_an_event_is_not_lost_when_the_database_goes_away(job, monkeypatch):
    with db() as conn:
        save_event(conn, URL, {"run_id": "R-1", "n": 1, "kind": "RUN_ENDED", "at": "2027-01-01T23:00:00+06:00"})
    monkeypatch.setitem(handle.HANDLERS, "RUN_ENDED", lambda *_: cut_the_line())
    with pytest.raises(OperationalError):
        handle.handle_new_events()
    monkeypatch.undo()
    monkeypatch.setenv("CITY_URL", URL)
    handle.handle_new_events()
    assert the_row("SELECT status FROM runs WHERE run_key = 'test-outage'")["status"] == "ENDED"
