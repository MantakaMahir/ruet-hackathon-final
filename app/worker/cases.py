"""Put a message in a case, and look at a case again each time something happens to it."""
from app.ai.shapes import MessageRead
from app.city.client import CityError
from app.types import Row
from app.worker import actions, release, theft
from app.worker.clock import city_now, minutes_left
from app.worker.database import all_rows, db, one, run_sql, the_row
from app.worker.jobs import wake_case
from app.worker.money import find_payment, live_freezes, look_up, same_theft_keys
from app.worker.records import record_step
from app.worker.run_state import RunState

# What the AI read, in words for the case page.
READ_AS = {"REPORT_THEFT": "a report of stolen money", "ASK_RELEASE": "a request to lift a freeze",
           "REQUEST_FREEZE_OTHER": "a request to freeze somebody else's account", "QUESTION": "a question",
           "DISPUTE": "a disagreement about a payment", "THANKS": "a thank-you", "SPAM": "spam",
           "UNCLEAR": "a message that is not clear"}
STORIES = {"UNAUTHORISED": "money left without the customer's permission", "TRICKED": "the customer was tricked into paying",
           "GOODS_QUARREL": "a disagreement about a purchase", "WRONG_NUMBER": "money sent to the wrong person",
           "NOT_A_LOSS": "no money of the customer was lost", "UNKNOWN": "not clear yet"}


async def place_message(run: RunState, message: Row, read: MessageRead, problems: list[str],
                        accounts: list[str]) -> None:
    """Join the open case about the same theft, or open a new one. Then wake the case."""
    if read.intent == "UNCLEAR" and await has_freeze(run, accounts):
        # "I can't take my money out" is about the freeze, even if the caller does not know of one.
        read.intent = "ASK_RELEASE"
        run_sql("UPDATE messages SET read_result = jsonb_set(read_result, '{read,intent}', '\"ASK_RELEASE\"')"
                " WHERE run_key = %s AND message_id = %s", run.key, message["message_id"])
    keys = await case_keys(run, read, accounts, message["text"])
    if read.intent == "REPORT_THEFT":
        keys += await same_theft_keys(run, read.claims.amount, message["text"])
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
            if problem.code != "MESSAGE_IN_CASE" or not problem.case_id:
                raise
            case_id = problem.case_id  # an earlier try worked, but we did not hear the answer
        save_case(run, case_id, message, keys)
    record_step(
        run.key, case_id, "MESSAGE", "Joined this case" if known else "Opened a case",
        bank=message["bank"], evidence=read.claims.transfer_ids, unsure_about=read.unsure_about + problems,
        reason=f"The AI read it as {READ_AS[read.intent]}. The story: {STORIES[read.story_type]}. Words: "
               + " / ".join(read.quotes), shared_text="A customer of another bank sent a report.",
        result=message["message_id"])


async def case_keys(run: RunState, read: MessageRead, accounts: list[str], words: str) -> list[str]:
    """What makes two messages the same matter: the same transfer or victim account, or the same frozen account.

    A release request gets its own kind of key, so it never joins the case about the theft."""
    if read.intent == "ASK_RELEASE":
        return [f"release {account_id}" for account_id in read.claims.account_ids or accounts]
    match = await find_payment(run, read.claims.model_dump() | {"for_somebody_else": read.claims_to_be_someone_else},
                               accounts, words)
    if match["sure"]:
        return match["refs"] + [f"account {match['payer']['account_id']}"]
    return [f"account {account_id}" for account_id in accounts]


async def has_freeze(run: RunState, accounts: list[str]) -> bool:
    return any([live_freezes((await look_up(run, account_id))[0]) for account_id in accounts])


def save_case(run: RunState, case_id: str, message: Row, keys: list[str]) -> None:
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


async def advance_case(run: RunState, job: Row) -> float | None:
    """Look at the whole case and do everything that can be done now.

    Every event only wakes this job, and it decides from the records. So it does not matter
    in which order events arrive, or if the worker was restarted in between."""
    case = the_row("SELECT * FROM cases WHERE run_key = %s AND case_id = %s", run.key, job["case_id"])
    if case["status"] != "OPEN":
        return None
    await run.load_rules()
    await actions.settle_open_actions(run, case["case_id"])
    if minutes_left(run.row()) > 10:  # the AI was down when these came: try again, but never so late that it delays closing
        from app.worker.messages import read_text  # here, because messages.py needs this file first
        for message in all_rows("SELECT * FROM messages WHERE run_key = %s AND case_id = %s"
                                " AND (read_result->>'without_ai')::boolean", run.key, case["case_id"]):
            await read_text(run, message, message["read_result"]["accounts"])
    first = the_row("SELECT read_result FROM messages WHERE run_key = %s AND case_id = %s ORDER BY at, message_id LIMIT 1",
                run.key, case["case_id"])["read_result"]["read"]
    return await (release if first["intent"] == "ASK_RELEASE" else theft).advance(run, case)
