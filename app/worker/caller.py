"""What the caller told us: the questions we ask, and the answers and files that come back."""
from app.ai import checks
from app.ai import steps as ai
from app.ai.shapes import FileRead
from app.types import Row
from app.worker.actions import ask_city, get_action
from app.worker.clock import city_now, minutes_left
from app.worker.database import all_rows, as_json, one, run_sql, the_row
from app.worker.files import read_file
from app.worker.records import save_usage
from app.worker.run_state import RunState

LATE_ANSWER_MINUTES = 15  # after this we decide without the answer


def deciding_message(run_key: str, case_id: str) -> Row:
    """The message we believe about what happened: from the owner of the account that lost the money, else the first.
    Without this, a thief's helper who writes first could call the theft a quarrel. Adds "first_id"."""
    rows = all_rows("SELECT * FROM messages WHERE run_key = %s AND case_id = %s ORDER BY at, message_id", run_key, case_id)
    owners = {row["key"].removeprefix("account ") for row in all_rows(
        "SELECT key FROM case_keys WHERE run_key = %s AND case_id = %s AND key LIKE 'account %%'", run_key, case_id)}
    chosen = next((row for row in rows if owners & set(row["read_result"]["accounts"])), rows[0])
    return {**chosen, "first_id": rows[0]["message_id"]}


async def ask_caller(run: RunState, case_id: str, info: str) -> Row:
    """Ask the caller whose message decides. The city asks the first caller unless we name another one."""
    message = deciding_message(run.key, case_id)
    if message["message_id"] == message["first_id"]:
        return await ask_city(run, case_id, f"ask {info}", {"type": "ASK_CALLER", "info": info})
    return await ask_city(run, case_id, f"ask {info} {message['message_id']}",
                          {"type": "ASK_CALLER", "info": info, "message_id": message["message_id"]})


def still_waiting(run: RunState, asked: Row) -> bool:
    """True while the caller's answer may still come. LATER may never come, so it has a time limit."""
    asked = get_action(asked["key"])
    if asked["status"] == "FAILED":
        return False
    if asked["status"] == "DONE" and asked["result"]["status"] != "LATER":
        return False
    if asked["status"] == "DONE" and answer(run.key, asked):
        return False
    waited = (city_now(run.row()) - asked["sent_at"]).total_seconds() / 60 if asked["sent_at"] else 0
    return waited < LATE_ANSWER_MINUTES and minutes_left(run.row()) > 6


def answer(run_key: str, asked: Row) -> Row:
    """The answer to one question: {"evidence_id", "text"}, or {} if there is none.

    Read from the raw event, because a one-time code is never copied anywhere else."""
    result = get_action(asked["key"])["result"] or {}
    if result.get("status") == "AVAILABLE":
        return result
    late = one("SELECT payload FROM events JOIN messages USING (run_key) WHERE run_key = %s AND kind = 'CALLER_UPDATE'"
               " AND payload ->> 'info' = %s AND payload ->> 'message_id' = message_id AND case_id = %s"
               " AND message_id = coalesce(%s, message_id) LIMIT 1",
               run_key, asked["body"]["info"], asked["case_id"], asked["body"].get("message_id"))
    return late["payload"] if late else {}


def story_in(read: Row) -> str:
    """A quarrel, or a wish to have someone else frozen, is never a theft by itself."""
    return {"DISPUTE": "GOODS_QUARREL", "REQUEST_FREEZE_OTHER": "NOT_A_LOSS"}.get(read["intent"]) or read["story_type"]


def claim_and_story(run_key: str, case_id: str, read: Row) -> tuple[Row, str]:
    """What the deciding message says, with the later answers of the same caller added. A later answer that calls it
    a quarrel or a wrong number beats the first story: nobody says that about a real theft of their own money."""
    claim = dict(read["claims"]) | {"for_somebody_else": read.get("claims_to_be_someone_else", False)}
    story = story_in(read)
    message = deciding_message(run_key, case_id)
    for row in all_rows("SELECT read_result -> 'read' AS later FROM evidence WHERE run_key = %s AND case_id = %s"
                        " AND kind = 'STATEMENT' AND read_result ? 'read' AND coalesce(message_id, %s) = %s ORDER BY at",
                        run_key, case_id, message["first_id"], message["message_id"]):
        later = row["later"]
        claim["amount"] = claim["amount"] or later["claims"]["amount"]
        claim["for_somebody_else"] |= later.get("claims_to_be_someone_else", False)
        claim["transfer_ids"] = list(dict.fromkeys(claim["transfer_ids"] + later["claims"]["transfer_ids"]))
        if story == "UNKNOWN" or story_in(later) in ("GOODS_QUARREL", "WRONG_NUMBER"):
            story = story_in(later)
    return claim, story


def caller_words(run_key: str, case_id: str) -> str:
    """Everything the writer of the deciding message told us: the message and the later answers."""
    message = deciding_message(run_key, case_id)
    answers = all_rows("SELECT read_result ->> 'text' AS text FROM evidence WHERE run_key = %s AND case_id = %s"
                       " AND kind = 'STATEMENT' AND coalesce(message_id, %s) = %s ORDER BY at",
                       run_key, case_id, message["first_id"], message["message_id"])
    return "\n".join(row["text"] or "" for row in [message, *answers])


async def read_answers(run: RunState, case_id: str) -> bool:
    """Let the AI read new answers and files of the caller. True if there was something new."""
    new = all_rows("SELECT * FROM evidence WHERE run_key = %s AND case_id = %s"
                   " AND (NOT read_result ? 'read' OR (read_result->>'without_ai')::boolean)"  # the AI was down: try again
                   " AND (kind = 'FILE' OR kind = 'STATEMENT' AND read_result ->> 'text' <> '')", run.key, case_id)
    something_new = False
    for row in new:
        if row["kind"] == "FILE":
            something_new |= await read_file(run, row["evidence_id"])
            continue
        text = row["read_result"]["text"]
        if row["read_result"].get("info") == "HOW_IT_HAPPENED":  # "PIN chaise, disi" means nothing without the first message
            asked = row["message_id"] or deciding_message(run.key, case_id)["first_id"]
            first = the_row("SELECT text FROM messages WHERE run_key = %s AND message_id = %s", run.key, asked)["text"]
            text = f"{first}\n\nLater, the bank asked how it happened. The customer answered: {text}"
        step = await ai.read_message(text)
        save_usage(run.key, step.usage, case_id)
        something_new |= "read" not in row["read_result"] or not step.used_fallback
        run_sql("UPDATE evidence SET read_result = read_result || %s WHERE run_key = %s AND evidence_id = %s",
                as_json({"read": step.data.model_dump(), "without_ai": step.used_fallback}), run.key, row["evidence_id"])
    return something_new


def files(run_key: str, case_id: str) -> list[Row]:
    """What each file of this case says, with its id and if that fits our records (None: not compared yet)."""
    rows = all_rows("SELECT * FROM evidence WHERE run_key = %s AND case_id = %s AND kind = 'FILE'", run_key, case_id)
    return [{**row["read_result"]["read"], "id": row["evidence_id"], "message_id": row["message_id"],
             "matches_records": row["read_result"].get("matches_records")} for row in rows if "read" in row["read_result"]]


def compare_files(run_key: str, case_id: str, payments: list[Row]) -> None:
    """Save for each file if it says the same as our records about the payments it names."""
    amounts = {row["ref"]: row["amount"] for row in payments}
    for file in files(run_key, case_id):
        read = FileRead.model_validate({key: file[key] for key in FileRead.model_fields})
        in_records = sum(amounts.get(checks.standard_id(ref), 0) for ref in set(read.transfer_ids))
        run_sql("UPDATE evidence SET read_result = read_result || %s WHERE run_key = %s AND evidence_id = %s",
                as_json({"matches_records": not checks.file_problems(read, amounts, in_records)}), run_key, file["id"])
