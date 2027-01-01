"""Put a message in a case, and look at a case again each time something happens to it."""
from app.ai.shapes import MessageRead
from app.city.client import CityError
from app.worker import actions, theft
from app.worker.clock import city_now
from app.worker.database import db, one
from app.worker.jobs import wake_case
from app.worker.money import find_payment
from app.worker.records import record_step
from app.worker.run_state import RunState


async def place_message(run: RunState, message: dict, read: MessageRead, problems: list[str],
                        accounts: list[str]) -> None:
    """Join the open case about the same theft, or open a new one. Then wake the case."""
    keys = await case_keys(run, read, accounts)
    async with run.opening:  # two messages about one theft can arrive together
        known = one("SELECT case_id FROM case_keys JOIN cases USING (run_key, case_id) WHERE run_key = %s"
                    " AND key = ANY(%s) AND status = 'OPEN' LIMIT 1", run.key, keys)
        try:
            if known:
                case_id = known["case_id"]
                await run.post(f"/cases/{case_id}/messages", {"message_id": message["message_id"]})
            else:
                case_id = (await run.post("/cases", {"message_ids": [message["message_id"]]}))["case_id"]
        except CityError as problem:
            if problem.code != "MESSAGE_IN_CASE":
                raise
            case_id = problem.case_id  # an earlier try worked, but we did not hear the answer
        save_case(run, case_id, message, keys)
    record_step(
        run.key, case_id, "MESSAGE", "Joined this case" if known else "Opened a case",
        bank=message["bank"], evidence=read.claims.transfer_ids, unsure_about=read.unsure_about + problems,
        reason=f"The message reads as {read.intent} with the story {read.story_type}. Words: "
               + " / ".join(read.quotes), shared_text="A customer of another bank sent a report.",
        result=message["message_id"])


async def case_keys(run: RunState, read: MessageRead, accounts: list[str]) -> list[str]:
    """What makes two messages the same theft: the same transfer, or the same victim account."""
    match = await find_payment(run, read.claims.model_dump(), accounts)
    if match["sure"]:
        return match["refs"] + [f"account {match['payer']['account_id']}"]
    return [f"account {account_id}" for account_id in accounts]


def save_case(run: RunState, case_id: str, message: dict, keys: list[str]) -> None:
    with db() as conn:
        conn.execute("INSERT INTO cases (run_key, case_id, victim_bank, opened_at) VALUES (%s, %s, %s, %s)"
                     " ON CONFLICT DO NOTHING", [run.key, case_id, message["bank"], city_now(run.row())])
        conn.execute("INSERT INTO case_banks (run_key, case_id, bank, role) VALUES (%s, %s, %s, 'VICTIM')"
                     " ON CONFLICT (run_key, case_id, bank) DO UPDATE SET role = 'VICTIM'",
                     [run.key, case_id, message["bank"]])
        for key in keys:
            conn.execute("INSERT INTO case_keys (run_key, key, case_id) VALUES (%s, %s, %s)"
                         " ON CONFLICT (run_key, key) DO UPDATE SET case_id = excluded.case_id",
                         [run.key, key, case_id])
        for table in ("messages", "evidence"):
            conn.execute(f"UPDATE {table} SET case_id = %s WHERE run_key = %s AND message_id = %s",
                         [case_id, run.key, message["message_id"]])
        wake_case(conn, run.key, case_id)


async def advance_case(run: RunState, job: dict) -> float | None:
    """Look at the whole case and do everything that can be done now.

    Every event only wakes this job, and it decides from the records. So it does not matter
    in which order events arrive, or if the worker was restarted in between."""
    case = one("SELECT * FROM cases WHERE run_key = %s AND case_id = %s", run.key, job["case_id"])
    if case["status"] != "OPEN":
        return None
    await run.load_rules()
    await actions.settle_open_actions(run, case["case_id"])
    return await theft.advance(run, case)
