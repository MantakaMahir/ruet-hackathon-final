"""One customer message: read it, then answer it or put it in a case.

Questions and spam get a reply and no case. Everything else goes to cases.py.
"""
import asyncio
import logging

from app.ai import checks
from app.ai import steps as ai
from app.ai.shapes import MessageRead
from app.city.client import CityError, RunOver, UnknownResult
from app.fraud.rules import CITY, document_problem
from app.types import Row
from app.worker import cases
from app.worker.clock import city_now
from app.worker.database import all_rows, as_json, db, run_sql, the_row
from app.worker.files import read_file
from app.worker.handle import save_statement
from app.worker.records import save_usage
from app.worker.run_state import RunState

log = logging.getLogger("worker")

NO_CASE_REPLY = {"THANKS": {
    "ENGLISH": "Thank you for your kind message. There is nothing you need to do.",
    "BANGLISH": "Apnar shundor message er jonno dhonnobad. Apnar kichu korar dorkar nei.",
    "BANGLA": "আপনার সুন্দর বার্তার জন্য ধন্যবাদ। আপনার কিছু করার দরকার নেই।",
}, "SPAM": {
    "ENGLISH": "We have your message. This service only helps with bank accounts and payments, so there is nothing for us to do here.",
    "BANGLISH": "Apnar message peyechi. Ei service shudhu bank account ar payment niye shahajjo kore, tai ekhane amader kichu korar nei.",
    "BANGLA": "আপনার বার্তা পেয়েছি। এই সেবা শুধু ব্যাংক অ্যাকাউন্ট আর লেনদেন নিয়ে সাহায্য করে, তাই এখানে আমাদের কিছু করার নেই।",
}}


async def read_new_message(run: RunState, job: Row) -> None:
    message_id = job["message_id"]
    message = the_row("SELECT * FROM messages WHERE run_key = %s AND message_id = %s", run.key, message_id)
    files = asyncio.create_task(read_files(run, message, job["payload"]["attachments"]))
    try:
        read = await read_text(run, message, job["payload"]["accounts"])
        if read.intent in ("QUESTION", *NO_CASE_REPLY):
            await reply_without_case(run, message, read)
            return
        await files
    finally:
        await asyncio.gather(files, return_exceptions=True)
    problems = the_row("SELECT read_result -> 'problems' AS p FROM messages WHERE run_key = %s AND message_id = %s",
                   run.key, message_id)["p"]
    await cases.place_message(run, message, read, [p for p in problems if p not in read.unsure_about],
                              job["payload"]["accounts"])
    if not message["reply_status"]:  # the case may stay open for an hour, so tell the caller we have it
        text = checks.fixed_reply(read.language, {}, not read.claims_to_be_someone_else, message["text"])
        await send_reply(run, message_id, text, "First answer. The result follows when the case closes", [])


async def read_text(run: RunState, message: Row, accounts: list[str]) -> MessageRead:
    """What the message says, in fixed fields. Read once: a restart uses the saved answer.
    An answer we made without the AI, while it was down, is replaced as soon as the AI works again."""
    saved = message["read_result"]
    if saved and not saved["without_ai"]:
        return MessageRead.model_validate(saved["read"])
    step = await ai.read_message(message["text"], message["transfer_ref"], accounts)
    if saved and step.used_fallback:
        return MessageRead.model_validate(saved["read"])
    save_usage(run.key, step.usage, message_id=message["message_id"])
    read = step.data
    saved = {"read": read.model_dump(), "problems": step.problems, "without_ai": step.used_fallback,
             "accounts": accounts}
    run_sql("UPDATE messages SET read_result = %s WHERE run_key = %s AND message_id = %s",
            as_json(saved), run.key, message["message_id"])
    log.info("message=%s intent=%s story=%s without_ai=%s", message["message_id"], read.intent,
             read.story_type, step.used_fallback)
    return read


async def read_files(run: RunState, message: Row, files: list[Row]) -> None:
    """Save and read the files that came with a message."""
    if not files:
        return
    with db() as conn:
        save_statement(conn, run.key, message["case_id"],
                       {"evidence_id": f"message {message['message_id']}", "message_id": message["message_id"],
                        "at": message["at"], "attachments": files})
    for file in files:
        await read_file(run, file["id"])


async def reply_without_case(run: RunState, message: Row, read: MessageRead) -> None:
    if read.intent in NO_CASE_REPLY:
        language = checks.detect_language(message["text"]) if read.language == "MIXED" else read.language
        replies = NO_CASE_REPLY[read.intent]
        text, sources = replies.get(language, replies["ENGLISH"]), []
        reason = "Not about the bank" if read.intent == "SPAM" else "A thank-you or a greeting, so no case is needed"
    else:
        await run.load_rules()
        step = await ai.answer_question(message["text"], read.language, documents_for_answers(run, message["bank"]))
        save_usage(run.key, step.usage, message_id=message["message_id"])
        answer = step.data
        text, sources = answer.answer, answer.document_ids
        reason = "Answered from current documents" if answer.answered else \
            "Our documents do not answer this: " + "; ".join(answer.unsure_about)
    await send_reply(run, message["message_id"], text, reason, sources)


def documents_for_answers(run: RunState, bank: str) -> list[Row]:
    """Documents of this bank and the city that are in force, and the bank's own notices. A document that starts
    later is there too, with its date: "where is the branch moving?" is asked before the move.

    Documents with freeze rules are for staff, so they stay out.
    """
    today = city_now(run.row()).date().isoformat()
    for_staff = {card["source_id"] for card in run.cards() if card["action"]}
    replaced = {doc["replaces"] for doc in run.documents if doc["replaces"] and doc["effective"] <= today}
    found = [
        {"document_id": doc["id"], "title": doc["title"], "issuer": doc["issuer"], "text": doc["text"],
         **({"starts_later": doc["effective"]} if doc["effective"] > today else {})}
        for doc in run.documents
        if doc["issuer"] in (bank, CITY) and doc["id"] not in for_staff | replaced and not document_problem(doc, max(today, doc["effective"]))
    ]
    notices = all_rows("SELECT * FROM notices WHERE bank = %s ORDER BY id", bank)
    return found + [
        {"document_id": f"notice {n['id']}", "title": n["title"], "issuer": bank, "text": n["body"]} for n in notices
    ]


async def send_reply(run: RunState, message_id: str, text: str, reason: str, sources: list[str]) -> None:
    """Send one reply. We save it before sending, so the record is there even if the line drops."""
    run_sql("UPDATE messages SET reply_text = %s, reply_status = 'SENDING', reply_reason = %s, reply_sources = %s"
            " WHERE run_key = %s AND message_id = %s", text, reason, as_json(sources), run.key, message_id)
    status = "SENT"
    try:
        await run.post(f"/messages/{message_id}/reply", {"message": text})
    except UnknownResult:
        status = "UNKNOWN"  # it may have arrived, and no lookup can tell us
    except RunOver:
        status = "FAILED"
    except CityError as problem:
        if problem.status == 503 or problem.status == 0:
            raise  # it did not happen: the job tries again
        status = "FAILED"
    run_sql("UPDATE messages SET reply_status = %s WHERE run_key = %s AND message_id = %s",
            status, run.key, message_id)
    log.info("message=%s reply=%s", message_id, status)
