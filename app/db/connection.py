"""Opens the PostgreSQL connection. Every part of the app uses connect()."""

import os
from pathlib import Path

import psycopg
from psycopg.rows import DictRow, dict_row

PROJECT = Path(__file__).resolve().parents[2]

Connection = psycopg.Connection[DictRow]  # every row is a dict


def load_env(path: Path = PROJECT / ".env") -> None:
    """Put the settings from .env into os.environ. Real environment variables win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        os.environ.setdefault(name.strip(), value.strip().strip("\"'"))


def connect() -> Connection:
    """A new connection whose rows are dicts. `with connect() as db:` commits at the
    end, or rolls back if there was an error."""
    load_env()
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is missing. Copy .env.example to .env and fill it in.")
    return Connection.connect(url, row_factory=dict_row, connect_timeout=5)
