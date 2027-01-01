"""What we write down: AI cost and case steps."""
import logging

from app.fraud.score import MAY_BE_HONEST, NOT_CONNECTED, STRONG_BAR
from app.types import Row
from app.worker.clock import city_now
from app.worker.database import as_json, db, one, run_sql, the_row

log = logging.getLogger("worker")


def save_usage(run_key: str, usage: list[Row], case_id: str | None = None, message_id: str | None = None) -> None:
    """One row in llm_calls for each call."""
    with db() as conn:
        for call in usage:
            conn.execute(
                "INSERT INTO llm_calls (run_key, case_id, message_id, purpose, model, tokens_in, tokens_out,"
                " cost_usd, ms, ok) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                [run_key, case_id, message_id, call["purpose"], call["model"], call["tokens_in"],
                 call["tokens_out"], call["cost_usd"], call["ms"], call["ok"]],
            )


def doubt_at(bank: str | None) -> str:
    return f"A check at {bank} left a doubt. The details stay with that bank"


def record_step(run_key: str, case_id: str, type: str, title: str, *, reason: str = "", shared_text: str = "",
                bank: str | None = None, document_id: str | None = None, evidence: list[str] | None = None,
                confidence: int | None = None, points: list[Row] | None = None, unsure_about: list[str] | None = None,
                result: str | None = None, ok: bool = True, about: Row | None = None) -> None:
    """Add one step to the case. The same step twice in a row of looks is written once.

    `reason` is for the bank whose records it uses. `shared_text` is for the other banks on the path,
    so it never holds names, messages, balances or files. `about` is for a decision on one account (schema.sql).
    """
    same = one(
        "SELECT id FROM steps WHERE run_key = %s AND case_id = %s AND type = %s AND title = %s"
        " AND reason = %s AND result IS NOT DISTINCT FROM %s",
        run_key, case_id, type, title, reason, result,
    )
    if same:
        if about:  # the same words, but perhaps other warning signs
            run_sql("UPDATE steps SET about = %s WHERE id = %s", as_json(about), same["id"])
        return
    run = the_row("SELECT * FROM runs WHERE run_key = %s", run_key)
    with db() as conn:
        conn.execute(
            "INSERT INTO steps (run_key, case_id, at, bank, type, title, reason, shared_text, document_id, evidence,"
            " confidence, points, unsure_about, result, ok, about)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            [run_key, case_id, city_now(run), bank, type, title, reason, shared_text, document_id,
             as_json(evidence or []), confidence, as_json(points or []), "; ".join(unsure_about or []) or None,
             result, ok, as_json(about) if about else None],
        )
        # The step keeps every doubt. The case is marked only for one that an officer must look at.
        strong = confidence is not None and confidence >= STRONG_BAR
        doubts = [doubt for doubt in unsure_about or [] if NOT_CONNECTED not in doubt and not (strong and MAY_BE_HONEST in doubt)]
        if doubts:
            # An unclear message, such as a relative's second one, changes nothing once the theft is found in the records.
            # The victim's bank reads this, so a doubt from another bank's records is named without its details.
            conn.execute("UPDATE cases SET unsure = true, unsure_reason = coalesce(unsure_reason,"
                         " CASE WHEN victim_bank <> %s THEN %s ELSE %s END) WHERE run_key = %s AND case_id = %s"
                         " AND NOT (%s AND coalesce(stolen_amount, 0) > 0)",
                         [bank, doubt_at(bank), "; ".join(doubts), run_key, case_id, type == "MESSAGE"])
    log.info("case=%s step=%s ok=%s", case_id, type, ok)
