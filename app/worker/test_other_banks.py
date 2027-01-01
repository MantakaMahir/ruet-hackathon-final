"""What the victim's bank and the AI get to read about other banks. They need the local database."""
import asyncio
from types import SimpleNamespace
from typing import cast

import pytest

from app.db.connection import load_env
from app.worker import results
from app.worker.database import all_rows, as_json, run_sql
from app.worker.run_state import RunState

load_env()
KEY = "test-closing"


@pytest.fixture
def run():
    """One case of a BCB customer. The money went to BC-5501 and then to NB-7702."""
    run_sql("DELETE FROM runs WHERE run_key = %s", KEY)
    run_sql("INSERT INTO runs (run_key, seconds_per_minute, starts_at, ends_at, clock_city, clock_real)"
            " VALUES (%s, 9, now(), now() + interval '1 hour', now(), now())", KEY)
    run_sql("INSERT INTO cases (run_key, case_id, victim_bank, stolen_amount) VALUES (%s, 'K-1', 'BCB', 50000)", KEY)
    run_sql("INSERT INTO messages (run_key, message_id, case_id, bank, text, read_result) VALUES (%s, 'M-1', 'K-1', 'BCB', 'gone', %s)",
            KEY, as_json({"read": {"language": "ENGLISH"}, "accounts": ["BC-1101"]}))
    for n, (source, bank, target, to_bank) in enumerate([("BC-1101", "BCB", "BC-5501", "BCB"), ("BC-5501", "BCB", "NB-7702", "NEON")]):
        run_sql("INSERT INTO hops (run_key, case_id, transfer_ref, from_account, from_bank, to_account, to_bank, amount, stolen_amount, at, hop)"
                " VALUES (%s, 'K-1', %s, %s, %s, %s, %s, 50000, 50000, now(), %s)", KEY, f"TX-{n}", source, bank, target, to_bank, n + 1)

    async def get(path):
        return {"/freezes/FZ-OLD": {"account_id": "SK-9904"}, "/accounts/SK-9904": {"bank": "SKY"}}[path]

    yield cast(RunState, SimpleNamespace(key=KEY, get=get, cards=lambda: [],
                                         row=lambda: all_rows("SELECT * FROM runs WHERE run_key = %s", KEY)[0]))
    run_sql("DELETE FROM runs WHERE run_key = %s", KEY)


@pytest.mark.parametrize("type, body, result, bank", [
    ("ASK_CALLER", {"info": "RECIPIENT"}, {"status": "NONE"}, "BCB"),
    ("WATCH_ACCOUNT", {"account_id": "NB-7702"}, {}, "NEON"),
    ("ESCALATE", {"account_id": "NB-7702", "amount": 9}, {"status": "REFUSED"}, "NEON"),
    ("SEND_CODE", {"account_id": "SK-9904"}, {}, "SKY"),
    ("RELEASE_FREEZE", {"freeze_id": "FZ-OLD", "reason": "", "evidence": []}, {"status": "REJECTED"}, "SKY"),
    ("REQUEST_FREEZE", {"account_id": "NB-7702", "amount": 9, "basis": "D", "evidence": []}, {"status": "REJECTED"}, "NEON"),
])
def test_every_step_names_the_bank_whose_records_it_used(run, type, body, result, bank):
    """Without a bank, the portal shows the full step to the victim's bank."""
    run_sql("INSERT INTO actions (key, run_key, case_id, type, body, account_id, amount, status, result)"
            " VALUES ('test-closing:1', %s, 'K-1', %s, %s, %s, %s, 'DONE', %s)",
            KEY, type, as_json(body), body.get("account_id"), body.get("amount"), as_json(result))
    asyncio.run(results.save_results(run, "K-1"))
    assert [step["bank"] for step in all_rows("SELECT bank FROM steps WHERE run_key = %s", KEY)] == [bank]

