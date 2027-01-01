"""The worker's one database connection.

Everything in the worker runs in one thread. A `with db() as conn:` block never contains
an `await`, so no transaction can stay open while we wait for the city or the AI.
"""
from contextlib import contextmanager

from psycopg.types.json import Jsonb

from app.db.connection import connect

_conn = None


@contextmanager
def db():
    """One short transaction. Commits at the end, rolls back after an error."""
    global _conn
    if _conn is None or _conn.closed:
        _conn = connect()
        _conn.autocommit = True
        _conn.execute("SET TIME ZONE 'Asia/Dhaka'")           # city time
        _conn.execute("SET application_name = 'golden-worker'")  # /health looks for this name
    with _conn.transaction():
        yield _conn


def one(sql: str, *values) -> dict | None:
    with db() as conn:
        return conn.execute(sql, values).fetchone()


def all_rows(sql: str, *values) -> list[dict]:
    with db() as conn:
        return conn.execute(sql, values).fetchall()


def run_sql(sql: str, *values) -> int:
    """Returns how many rows changed."""
    with db() as conn:
        return conn.execute(sql, values).rowcount


def as_json(value) -> Jsonb:
    return Jsonb(value)
