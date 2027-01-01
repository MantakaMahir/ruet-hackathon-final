"""Close a case: an outcome, a message to the caller and a report to the bank."""
import logging

from app.ai import checks
from app.ai import steps as ai
from app.city.client import CityError
from app.worker.clock import city_now, minutes_left
from app.worker.database import all_rows, db, run_sql, the_row
from app.worker.records import record_step, save_usage
from app.worker.run_state import RunState

log = logging.getLogger("worker")


async def prepare_texts(run: RunState, case_id: str, outcome: str, for_caller: dict, may_know: bool = True) -> None:
    """Write both texts once. write_texts() falls back to fixed texts if the AI is down.

    for_caller   facts worked out by code: amounts, and "why"
    may_know     False for a caller who did not prove that the account is theirs: they hear no details
    """
    case = the_row("SELECT * FROM cases WHERE run_key = %s AND case_id = %s", run.key, case_id)
    if case["outcome"] == outcome and case["message_to_caller"]:
        return
    message = the_row("SELECT * FROM messages WHERE run_key = %s AND case_id = %s ORDER BY at LIMIT 1", run.key, case_id)
    read = message["read_result"]["read"]
    freezes = all_rows("SELECT * FROM freezes WHERE run_key = %s AND case_id = %s AND status = 'ACTIVE'", run.key, case_id)
    steps = all_rows("SELECT * FROM steps WHERE run_key = %s AND case_id = %s ORDER BY id", run.key, case_id)
    unsure = list(dict.fromkeys(step["unsure_about"] for step in steps if step["unsure_about"]))
    for_caller = {"outcome": outcome} | for_caller
    for_bank = for_caller | {
        "payments": case_refs(run.key, case_id),
        "path": [f"{hop['transfer_ref']}: {hop['amount']} Tk from {hop['from_account']} to {hop['to_account']}"
                 for hop in all_rows("SELECT * FROM hops WHERE run_key = %s AND case_id = %s ORDER BY at", run.key, case_id)],
        "freezes": [f"{f['amount']} Tk in {f['account_id']} at {f['bank']}, {f['kind']}, under {f['document_id']}"
                    for f in freezes],
        "checks": [f"{step['title']}: {step['reason']} ({', '.join(step['evidence'])})" for step in steps
                   if step["evidence"] and step["type"] != "MESSAGE"],
        "not_done": [f"{step['title']}: {step['result'] or step['reason']}" for step in steps if not step["ok"]],
        "confidence": case["confidence"], "unsure_about": unsure,
    }
    if minutes_left(run.row()) < 1:  # no time left for the AI
        texts = ai.StepResult(checks.fixed_texts(read["language"], for_caller, for_bank, may_know, message["text"]), [])
    else:
        texts = await ai.write_texts(read["language"], for_caller, for_bank,
                                     caller_is_owner=may_know, caller_text=message["text"])
    save_usage(run.key, texts.usage, case_id)
    run_sql("UPDATE cases SET outcome = %s, message_to_caller = %s, report_to_bank = %s, unsure = unsure OR %s,"
            " unsure_reason = coalesce(unsure_reason, %s) WHERE run_key = %s AND case_id = %s",
            outcome, texts.data.message_to_caller, texts.data.report_to_bank, bool(texts.problems),
            "; ".join(texts.problems) or None, run.key, case_id)


def case_refs(run_key: str, case_id: str) -> list[str]:
    return [row["key"] for row in all_rows("SELECT key FROM case_keys WHERE run_key = %s AND case_id = %s"
                                           " AND key NOT LIKE '%% %%'", run_key, case_id)]


async def close_case(run: RunState, case_id: str, outcome: str, for_caller: dict, may_know: bool = True) -> None:
    await prepare_texts(run, case_id, outcome, for_caller, may_know)
    case = the_row("SELECT * FROM cases WHERE run_key = %s AND case_id = %s", run.key, case_id)
    evidence = list(dict.fromkeys(item["id"] for item in all_rows(
        "SELECT jsonb_array_elements_text(evidence) AS id FROM steps WHERE run_key = %s AND case_id = %s"
        " AND type <> 'MESSAGE' ORDER BY steps.id", run.key, case_id)))
    try:
        await run.post(f"/cases/{case_id}/close", {
            "outcome": outcome, "message_to_caller": case["message_to_caller"],
            "report_to_bank": case["report_to_bank"], "evidence": evidence})
    except CityError as problem:
        if problem.code != "CASE_CLOSED":  # an earlier try worked, but we did not hear the answer
            raise
    with db() as conn:
        conn.execute("UPDATE cases SET status = 'CLOSED', closed_at = %s, urgent = false WHERE run_key = %s"
                     " AND case_id = %s", [city_now(run.row()), run.key, case_id])
    record_step(run.key, case_id, "CLOSED", f"Closed as {outcome}", bank=case["victim_bank"], evidence=evidence,
                confidence=case["confidence"], result=outcome, document_id=None,
                reason=for_caller["why"],
                shared_text=f"The case was closed as {outcome}.")
    log.info("case=%s closed outcome=%s", case_id, outcome)
