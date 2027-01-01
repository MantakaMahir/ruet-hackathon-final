"""The worker's one database connection.

Everything in the worker runs in one thread. A `with db() as conn:` block never contains
an `await`, so no transaction can stay open while we wait for the city or the AI.
"""
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, LiteralString

from psycopg.types.json import Jsonb

from app.db.connection import Connection, connect
from app.types import Row

_conn: Connection | None = None


@contextmanager
def db() -> Iterator[Connection]:
    """One short transaction. Commits at the end, rolls back after an error."""
    global _conn
    if _conn is None or _conn.closed:
        _conn = connect()
        _conn.autocommit = True
        _conn.execute("SET TIME ZONE 'Asia/Dhaka'")           # city time
        _conn.execute("SET application_name = 'golden-worker'")  # /health looks for this name
    with _conn.transaction():
        yield _conn


def one(sql: LiteralString, *values: Any) -> Row | None:
    with db() as conn:
        return conn.execute(sql, values).fetchone()


def the_row(sql: LiteralString, *values: Any) -> Row:
    """Like one(), for a row that must be there."""
    row = one(sql, *values)
    if row is None:
        raise LookupError("A row that must be in the database is missing")
    return row


def all_rows(sql: LiteralString, *values: Any) -> list[Row]:
    with db() as conn:
        return conn.execute(sql, values).fetchall()


def run_sql(sql: LiteralString, *values: Any) -> int:
    """Returns how many rows changed."""
    with db() as conn:
        return conn.execute(sql, values).rowcount


def as_json(value: Any) -> Jsonb:
    return Jsonb(value)
