"""Creates the tables and the first admin. Safe to run twice.

    python -m app.db.setup
"""

import os
from pathlib import Path

from app.db.connection import connect
from app.db.passwords import hash_password

BANKS = ["BCB", "DOEL", "NEON", "OHB", "SKY"]


def setup():
    with connect() as db:
        db.execute(Path(__file__).with_name("schema.sql").read_text(encoding="utf-8"))
        for bank in BANKS:
            db.execute("INSERT INTO banks (bank) VALUES (%s) ON CONFLICT DO NOTHING", [bank])

        email = os.environ.get("ADMIN_EMAIL", "").strip().lower()
        password = os.environ.get("ADMIN_PASSWORD", "")
        if not email or not password:
            print("Tables are ready. No admin made: set ADMIN_EMAIL and ADMIN_PASSWORD in .env.")
            return
        made = db.execute(
            "INSERT INTO users (email, password_hash, role, approved) VALUES (%s, %s, 'ADMIN', true)"
            " ON CONFLICT (email) DO NOTHING RETURNING id",
            [email, hash_password(password)],
        ).fetchone()
    print("Tables are ready. Admin", "created." if made else "was already there.")


if __name__ == "__main__":
    setup()
