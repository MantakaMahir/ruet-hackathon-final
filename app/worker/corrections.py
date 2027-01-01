"""Officers' corrections, as facts for the score. The officer's own words are not read here, so they never reach the AI."""
from app.fraud.corrections import find_correction, objection
from app.fraud.score import correction_counts, warning_signs
from app.types import Row
from app.worker.database import all_rows, one, run_sql


def correction_for(run_key: str, case_id: str, account: Row, facts: Row) -> Row | None:
    """The officer's correction that fits this account, or None.

    One officer must not protect thieves for good. So if "honest" counted for an account, and that account then shows
    stronger signs than the officer saw, the correction is out of use from the next look on."""
    mine = account["account_id"]
    found = find_correction(all_rows(
        "SELECT id, run_key, account_id, verdict, first_receiver, signs FROM corrections"
        " WHERE bank = %s AND taken_back_at_real IS NULL ORDER BY id DESC", account["bank"]), run_key, mine, facts)
    if found and found["verdict"] == "HONEST" and not correction_counts({**facts, "correction": found}) and one(
            "SELECT 1 AS yes FROM steps WHERE run_key = %s AND case_id = %s AND about->>'account_id' = %s"
            " AND about->>'correction_id' = %s AND about->>'followed' = 'true' LIMIT 1",
            run_key, case_id, mine, str(found["id"])):
        run_sql("UPDATE corrections SET taken_back_at_real = now() WHERE id = %s", found["id"])
    return found


def objections(account_id: str, facts: Row) -> list[str]:
    """An officer who objects to this very account makes its case unsure, whatever the score does with it."""
    correction = facts["correction"]
    return [objection(account_id, correction["verdict"])] if correction and correction["same_account"] else []


def about_decision(account_id: str, facts: Row) -> Row:
    """Saved with the decision, so that an officer can correct it later."""
    return {"account_id": account_id, "first_receiver": bool(facts["first_receiver"]), "signs": warning_signs(facts),
            "correction_id": (facts["correction"] or {}).get("id"), "followed": correction_counts(facts)}
