"""Turn finished actions into evidence, freezes and steps. Each result is handled once."""
from datetime import datetime, timedelta

from app.types import Row
from app.worker.actions import case_actions
from app.worker.clock import city_now
from app.worker.database import db, one, run_sql, the_row
from app.worker.handle import save_statement
from app.worker.money import HOLDING
from app.worker.records import record_step
from app.worker.run_state import RunState


async def save_results(run: RunState, case_id: str) -> None:
    now = city_now(run.row())
    for action in case_actions(run.key, case_id):
        result = action["result"]
        if action["status"] != "DONE" or result.get("handled"):
            continue
        kind, status = action["type"], result.get("status")
        bank = await bank_of(run, case_id, action)
        if kind == "ASK_CALLER":
            if status == "AVAILABLE":
                if action["body"]["info"] == "ONE_TIME_CODE":
                    result = {**result, "text": None}  # the code stays in the action result only
                with db() as conn:
                    save_statement(conn, run.key, case_id, {
                        **result, "info": action["body"]["info"], "message_id": action["body"].get("message_id"), "at": now})
            record_step(run.key, case_id, "CALLER", f"Caller's answer: {action['body']['info']}", result=status, bank=bank,
                        reason="Asked the caller", shared_text="The sender's bank asked its customer.",
                        evidence=[result["evidence_id"]] if result.get("evidence_id") else [], ok=status == "AVAILABLE")
        elif kind in ("REQUEST_FREEZE", "CONFIRM_FREEZE"):
            save_freeze_result(run, case_id, action, result, bank)
        elif kind == "SEND_CODE":
            record_step(run.key, case_id, "CODE", "Sent a one-time code to the phone of the account", bank=bank,
                        reason="A caller who does not own the account must prove who they are.",
                        shared_text="A one-time code was sent.", evidence=[action["account_id"]])
        elif kind == "RELEASE_FREEZE":
            lifted = status == "ACCEPTED"
            if lifted:
                run_sql("UPDATE freezes SET status = 'RELEASED' WHERE run_key = %s AND freeze_id = %s",
                        run.key, action["body"]["freeze_id"])
                # The theft case that placed this freeze may have texts ready with the old amount.
                run_sql("UPDATE cases SET frozen_amount = cases.frozen_amount - f.amount, message_to_caller = NULL"
                        " FROM freezes f WHERE f.run_key = %s AND f.freeze_id = %s AND cases.status = 'OPEN'"
                        " AND cases.run_key = f.run_key AND cases.case_id = f.case_id", run.key, action["body"]["freeze_id"])
            record_step(run.key, case_id, "RELEASE_RESULT", f"Release {status.lower()}", ok=lifted, bank=bank,
                        reason=action["body"]["reason"], shared_text=f"Release {status.lower()}.",
                        evidence=action["body"]["evidence"], result=result.get("reason") or "RELEASED")
        elif kind == "WATCH_ACCOUNT":
            record_step(run.key, case_id, "WATCH", f"Watching {action['account_id']}", evidence=[action["account_id"]], bank=bank,
                        reason="The reported money is here, and it may move on before the freeze holds.",
                        shared_text="An account on the path is being watched.")
        elif kind == "ESCALATE":
            record_step(run.key, case_id, "APPROVAL", f"Approval {status.lower()}", ok=status == "APPROVED", bank=bank,
                        reason=f"{action['amount']:,} Tk in {action['account_id']} is above what the bank's desk may freeze alone.",
                        shared_text=f"Approval {status.lower()}.", evidence=[result.get("evidence_id") or action["account_id"]],
                        result=result.get("reason"))
            if status == "APPROVED":
                run_sql("INSERT INTO evidence (run_key, evidence_id, kind, case_id, account_id, amount, read_result, at)"
                        " VALUES (%s, %s, 'APPROVAL', %s, %s, %s, '{}', %s) ON CONFLICT DO NOTHING", run.key,
                        result["evidence_id"], case_id, result["account_id"], result["amount"], now)
        run_sql("UPDATE actions SET result = result || '{\"handled\": true}' WHERE key = %s", action["key"])


async def bank_of(run: RunState, case_id: str, action: Row) -> str | None:
    """The bank whose records this action used. A step without it would be shown to the victim's bank in full."""
    account_id, freeze_id = action["account_id"], action["body"].get("freeze_id")
    if not account_id and not freeze_id:  # a question, so the bank of the caller we asked
        return the_row("SELECT coalesce((SELECT bank FROM messages WHERE run_key = %s AND message_id = %s), victim_bank) AS bank"
                       " FROM cases WHERE run_key = %s AND case_id = %s",
                       run.key, action["body"].get("message_id"), run.key, case_id)["bank"]
    known = one("SELECT bank FROM (SELECT to_bank AS bank FROM hops WHERE run_key = %s AND to_account = %s UNION ALL"
                " SELECT bank FROM freezes WHERE run_key = %s AND (freeze_id = %s OR account_id = %s)) found"
                " WHERE bank IS NOT NULL LIMIT 1", run.key, account_id, run.key, freeze_id, account_id)
    if known:
        return known["bank"]
    account_id = account_id or (await run.get(f"/freezes/{freeze_id}"))["account_id"]  # a freeze from an earlier shift
    return (await run.get(f"/accounts/{account_id}"))["bank"]


def save_freeze_result(run: RunState, case_id: str, action: Row, result: Row, bank: str | None) -> None:
    accepted = result["status"] == "ACCEPTED"
    asked = "Freeze" if action["type"] == "REQUEST_FREEZE" else "Confirm"
    if accepted and action["type"] == "REQUEST_FREEZE":
        # Held since we asked: the bank froze the whole amount, so what the account spent meanwhile was its own money.
        run_sql("INSERT INTO freezes (run_key, freeze_id, case_id, bank, account_id, amount, kind, status, document_id,"
                " expires_at, since) VALUES (%s, %s, %s, %s, %s, %s, %s, 'ACTIVE', %s, %s, %s) ON CONFLICT (run_key, freeze_id)"
                " DO UPDATE SET expires_at = excluded.expires_at, status = 'ACTIVE'", run.key,  # a renewal
                result["freeze_id"], case_id, bank, action["account_id"], action["amount"], result["kind"],
                action["body"]["basis"], temporary_end(run, action, result), action["sent_at"])
    elif accepted:
        run_sql("UPDATE freezes SET kind = %s, status = 'ACTIVE', document_id = %s, expires_at = NULL"
                " WHERE run_key = %s AND freeze_id = %s AND status <> 'LAPSED'", result["kind"],
                action["body"]["basis"], run.key, action["body"]["freeze_id"])
    # A request that got no answer and was found again in the bank's own list has no action id.
    number = action["action_id"] or result.get("freeze_id") or action["body"].get("freeze_id")
    record_step(run.key, case_id, "FREEZE_RESULT", f"{asked} {result['status'].lower()} by {bank}", bank=bank,
                document_id=action["body"]["basis"], evidence=action["body"]["evidence"], ok=accepted,
                reason=f"{asked} request {number}" if number else f"{asked} request, found in the bank's own list", shared_text=f"{asked} {result['status'].lower()}.",
                result=result.get("reason") or result.get("kind"))
    # Texts written before this result may name the wrong amount, so they are written again.
    run_sql("UPDATE cases SET frozen_amount = %s, message_to_caller = NULL WHERE run_key = %s AND case_id = %s",
            frozen_total(run.key, case_id), run.key, case_id)


def temporary_end(run: RunState, action: Row, result: Row) -> datetime | None:
    """When the bank's document says a temporary freeze ends. None for a permanent one."""
    if result["kind"] != "TEMPORARY":
        return None
    minutes = next((card["duration_minutes"] for card in run.cards() if card["source_id"] == action["body"]["basis"]
                    and card["action"] == "TEMPORARY_FREEZE"), None)
    # A freeze that we found in the bank's own list has no ready_at, so count from when we asked.
    return (action["ready_at"] or action["sent_at"]) + timedelta(minutes=minutes) if minutes else None


def frozen_total(run_key: str, case_id: str, account_id: str | None = None) -> int:
    return the_row("SELECT coalesce(sum(amount), 0)::bigint AS total FROM freezes WHERE run_key = %s AND case_id = %s"
               " AND (%s::text IS NULL OR account_id = %s) AND status = ANY(%s)",
               run_key, case_id, account_id, account_id, list(HOLDING))["total"]
