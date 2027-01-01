"""The worker goes on after the city or the database was away. Needs the local database."""
import asyncio
from typing import cast

import pytest

from app.city.client import BankDown, CityClient
from app.db.connection import load_env
from app.worker import jobs, main
from app.worker.database import db, run_sql, the_row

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
        jobs.start_job(job)
        run_job(monkeypatch, job, no_city)
        assert saved(job)["status"] == "READY" and 0 < saved(job)["wait"] <= 20
    assert saved(job)["attempts"] == 0  # a real mistake later still has all its tries


@pytest.mark.parametrize("run, status", [("RUNNING", "READY"), ("ENDED", "FAILED")])
def test_a_restart_gives_failed_jobs_of_a_live_run_a_new_chance(job, run, status):
    run_sql("UPDATE jobs SET status = 'FAILED', attempts = 6 WHERE id = %s", job["id"])
    run_sql("UPDATE runs SET status = %s WHERE run_key = 'test-outage'", run)
    jobs.restart_jobs()
    assert saved(job)["status"] == status


def test_jobs_of_another_city_wait(job, monkeypatch):
    monkeypatch.setenv("CITY_URL", "http://another.invalid")
    assert jobs.due_jobs() == []
