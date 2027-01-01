"""Which banks may open a case, after every new look at the money. Needs the local database."""
from datetime import UTC, datetime

from app.db.connection import load_env
from app.fraud.trace import TraceResult
from app.worker.database import all_rows, run_sql
from app.worker.money import save_trace
from app.worker.records import record_step

load_env()
KEY = "test-bank-access"


def look(*banks: str) -> dict[str, str]:
    """One look at the money: it went from the victim's bank A to each of these banks."""
    save_trace(KEY, TraceResult(hops=[{
        "case_id": "K-1", "transfer_ref": f"TX-{bank}", "from_account": "A-1", "from_bank": "A", "to_account": f"{bank}-1",
        "to_bank": bank, "amount": 100, "stolen_amount": 100, "at": datetime.now(UTC), "hop": 1} for bank in banks]))
    return {row["bank"]: row["role"] for row in all_rows("SELECT bank, role FROM case_banks WHERE run_key = %s", KEY)}


def test_a_bank_that_is_no_longer_on_the_path_loses_access() -> None:
    run_sql("DELETE FROM runs WHERE run_key = %s", KEY)
    run_sql("INSERT INTO runs (run_key) VALUES (%s)", KEY)
    try:
        run_sql("INSERT INTO cases (run_key, case_id) VALUES (%s, 'K-1')", KEY)
        run_sql("INSERT INTO case_banks (run_key, case_id, bank, role) VALUES (%s, 'K-1', 'V', 'VICTIM')", KEY)
        assert look("B", "C", "HOLDS", "ASKED") == {
            "V": "VICTIM", "A": "ON_PATH", "B": "ON_PATH", "C": "ON_PATH", "HOLDS": "ON_PATH", "ASKED": "ON_PATH"}
        run_sql("INSERT INTO freezes (run_key, freeze_id, case_id, bank, status) VALUES (%s, 'F-1', 'K-1', 'HOLDS', 'ACTIVE')", KEY)
        record_step(KEY, "K-1", "FREEZE_SENT", "Asked ASKED to freeze 100 Tk", bank="ASKED")
        assert look("B") == {"V": "VICTIM", "A": "ON_PATH", "B": "ON_PATH", "HOLDS": "ON_PATH", "ASKED": "ON_PATH"}
        assert "C" not in look()  # a case that is not traced any more keeps the banks it had
        assert "B" in look()
    finally:
        run_sql("DELETE FROM runs WHERE run_key = %s", KEY)
