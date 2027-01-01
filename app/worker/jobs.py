"""The job list. Every piece of work, wait and retry is a row in the jobs table,
so a restart continues where we stopped.

A job with a unique_key exists once. Adding it again wakes it up instead of making a copy.
"""
import os
from datetime import datetime, timedelta, timezone

from app.db.connection import Connection
from app.worker.database import all_rows, as_json, run_sql, the_row

MAX_ATTEMPTS = 6
CITY_AGAIN_S = 5


def real_now() -> datetime:
    return datetime.now(timezone.utc)


def add_job(db: Connection, run_key: str, kind: str, *, name: str, case_id: str | None = None,
            message_id: str | None = None, payload: dict | None = None, in_seconds: float = 0) -> None:
    """`name` makes the job unique inside its run."""
    db.execute(
        "INSERT INTO jobs (run_key, case_id, message_id, kind, payload, unique_key, due_at_real)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s)"
        " ON CONFLICT (unique_key) DO UPDATE SET payload = excluded.payload, attempts = 0, status = 'READY',"
        " due_at_real = CASE WHEN jobs.status = 'READY' THEN LEAST(jobs.due_at_real, excluded.due_at_real)"
        "               ELSE excluded.due_at_real END",
        [run_key, case_id, message_id, kind, as_json(payload or {}), f"{run_key}:{name}",
         real_now() + timedelta(seconds=in_seconds)],
    )


def wake_case(db: Connection, run_key: str, case_id: str, in_seconds: float = 0) -> None:
    """Ask the worker to look at this case again. This is how every event reaches a case."""
    add_job(db, run_key, "ADVANCE_CASE", name=f"case:{case_id}", case_id=case_id, in_seconds=in_seconds)


def due_jobs() -> list[dict]:
    """Only for runs of the city we talk to now: another city may use the same run ids."""
    return all_rows(
        "SELECT jobs.* FROM jobs JOIN runs USING (run_key) WHERE jobs.status = 'READY' AND due_at_real <= now()"
        " AND runs.status <> 'ENDED' AND city_url = %s ORDER BY due_at_real, id LIMIT 50",
        os.environ["CITY_URL"].rstrip("/"))


def start_job(job: dict) -> None:
    run_sql("UPDATE jobs SET status = 'RUNNING', attempts = attempts + 1 WHERE id = %s", job["id"])


def finish_job(job: dict, again_in: float | None) -> None:
    """Done, or look again in some seconds. If an event woke the job meanwhile, it stays awake."""
    if again_in is None:
        run_sql("UPDATE jobs SET status = 'DONE', last_error = NULL WHERE id = %s AND status = 'RUNNING'", job["id"])
        return
    run_sql(
        "UPDATE jobs SET last_error = NULL, attempts = 0, due_at_real = CASE WHEN status = 'READY'"
        " THEN LEAST(due_at_real, %s) ELSE %s END, status = 'READY' WHERE id = %s",
        *[real_now() + timedelta(seconds=again_in)] * 2, job["id"],
    )


def fail_job(job: dict, error: str) -> None:
    """Try again, a little later each time. After MAX_ATTEMPTS the job is marked FAILED for the admin page."""
    attempts = the_row("SELECT attempts FROM jobs WHERE id = %s", job["id"])["attempts"]
    status = "FAILED" if attempts >= MAX_ATTEMPTS else "READY"
    run_sql(
        "UPDATE jobs SET status = %s, last_error = %s, due_at_real = %s WHERE id = %s",
        status, error[:300], real_now() + timedelta(seconds=min(2 ** attempts, 20)), job["id"],
    )


def wait_for_city(job: dict, error: str) -> None:
    """The city was not reached. That says nothing about the job, so it does not use up a try."""
    run_sql("UPDATE jobs SET status = 'READY', attempts = GREATEST(attempts - 1, 0), last_error = %s, due_at_real = %s"
            " WHERE id = %s", error[:300], real_now() + timedelta(seconds=CITY_AGAIN_S), job["id"])


def restart_jobs() -> None:
    """At the start of the worker: nobody else runs jobs, so a RUNNING one was cut off. Do it again.
    A FAILED one gets a new chance while its run goes on."""
    run_sql("UPDATE jobs SET status = 'READY', attempts = 0, due_at_real = now() FROM runs WHERE runs.run_key = jobs.run_key"
            " AND runs.status <> 'ENDED' AND jobs.status IN ('RUNNING', 'FAILED')")
