"""Save one city event. Used by the web route and by the worker's catch-up, so both do the same.

The city repeats run ids such as R-1, so each run also gets our own id, the run_key.
"""
import uuid
from typing import Any

from psycopg.types.json import Jsonb

from app.db.connection import Connection
from app.types import Row


def storable(value: Any) -> Any:
    """Without the few characters that PostgreSQL cannot store, or one strange message would block all later events."""
    if isinstance(value, str):
        return value.replace("\0", "").encode(errors="ignore").decode()
    if isinstance(value, dict):
        return {storable(name): storable(part) for name, part in value.items()}
    return [storable(part) for part in value] if isinstance(value, list) else value


def save_event(db: Connection, city_url: str, event: Row) -> bool:
    """Store the raw event under (run_key, n). False if we already had it."""
    event = storable(event)
    city_run_id, n = event["run_id"], event["n"]
    # Two events of one run can arrive together. The lock lets only one of them create the run.
    db.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", [f"{city_url} {city_run_id}"])
    run_key = find_run(db, city_url, event) or create_run(db, city_url, city_run_id)
    saved = db.execute(
        "INSERT INTO events (run_key, n, kind, at, payload) VALUES (%s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
        [run_key, n, event["kind"], event["at"], Jsonb(event)],
    )
    return saved.rowcount == 1


def find_run(db: Connection, city_url: str, event: Row) -> str | None:
    """Our run for this event, or None if it starts a new run."""
    run = db.execute(
        "SELECT run_key, status FROM runs WHERE city_url = %s AND city_run_id = %s"
        " ORDER BY created_at_real DESC LIMIT 1", [city_url, event["run_id"]],
    ).fetchone()
    if run is None:
        return None
    if event["kind"] != "BANK_JOINED":
        return run["run_key"]
    known = db.execute(
        "SELECT payload FROM events WHERE run_key = %s AND n = %s", [run["run_key"], event["n"]]
    ).fetchone()
    if known:  # the same number: the same token is a repeat, another token is another run
        return run["run_key"] if known["payload"].get("token") == event["token"] else None
    return run["run_key"] if run["status"] == "JOINING" else None


def create_run(db: Connection, city_url: str, city_run_id: str) -> str:
    """Start a new run, and end older runs that had the same city id."""
    db.execute("UPDATE runs SET status = 'ENDED' WHERE city_url = %s AND city_run_id = %s", [city_url, city_run_id])
    run_key = uuid.uuid4().hex[:12]
    db.execute(
        "INSERT INTO runs (run_key, city_url, city_run_id, status) VALUES (%s, %s, %s, 'JOINING')",
        [run_key, city_url, city_run_id],
    )
    return run_key
