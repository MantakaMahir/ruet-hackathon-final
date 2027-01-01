"""Close a case: an outcome, a message to the caller and a report to the bank."""
import json
import logging

from app.ai import checks
from app.ai import steps as ai
from app.city.client import CityError
from app.fraud.trace import CASH
from app.types import Row
from app.web.page_data import mask
from app.worker.caller import caller_words, deciding_message
from app.worker.clock import city_now, minutes_left
from app.worker.database import all_rows, db, one, run_sql, the_row
from app.worker.records import doubt_at, record_step, save_usage
from app.worker.run_state import RunState

log = logging.getLogger("worker")

# For a case with more than one caller. True for all of them, and it gives nothing away.
OWNER_HAS_THE_RESULT = {
    "ENGLISH": "We have finished our work on this report. Only the owner of the account gets the result, in a separate reply."
               " We may not give details of an account to anyone else.",
    "BANGLISH": "Ei report niye amader kaj shesh. Fol shudhu account er malik ke alada reply te janano hoy."
                " Onno kauke account er tothyo deya jay na.",
    "BANGLA": "এই অভিযোগ নিয়ে আমাদের কাজ শেষ। ফল শুধু অ্যাকাউন্টের মালিককে আলাদা উত্তরে জানানো হয়।"
              " অন্য কাউকে অ্যাকাউন্টের তথ্য দেওয়া যায় না।",
}


async def prepare_texts(run: RunState, case_id: str, outcome: str, for_caller: Row, may_know: bool = True) -> None:
    """Write both texts once. write_texts() falls back to fixed texts if the AI is down.

    for_caller   facts worked out by code: amounts, and "why"
    may_know     False for a caller who did not prove that the account is theirs: they hear no details
    """
    case = the_row("SELECT * FROM cases WHERE run_key = %s AND case_id = %s", run.key, case_id)
    if case["outcome"] == outcome and case["message_to_caller"]:
        return
    message = deciding_message(run.key, case_id)
    read = message["read_result"]["read"]
    freezes = all_rows("SELECT * FROM freezes WHERE run_key = %s AND case_id = %s AND status = 'ACTIVE'", run.key, case_id)
    steps = all_rows("SELECT * FROM steps WHERE run_key = %s AND case_id = %s ORDER BY id", run.key, case_id)
    came = {name for row in all_rows(
        "SELECT read_result->>'info' AS info, read_result->'read'->>'file_kind' AS kind FROM evidence"
        " WHERE run_key = %s AND case_id = %s AND kind = 'FILE'", run.key, case_id) for name in row.values()}
    hops = all_rows("SELECT * FROM hops WHERE run_key = %s AND case_id = %s ORDER BY at", run.key, case_id)
    for_caller = {"outcome": outcome} | for_caller | checks.next_step(outcome, message["text"])
    for_bank = for_caller | {
        "payments": case_refs(run.key, case_id),
        "path": [f"{hop['transfer_ref']}: {hop['amount']} Tk from {hop['from_account']} to {hop['to_account']}"
                 for hop in hops],
        "freezes": [f"{f['amount']} Tk in {f['account_id']} at {f['bank']}, {f['kind']}, under {f['document_id']}"
                    for f in freezes],
        **report_steps(steps, case, came), "confidence": case["confidence"],
    }
    others = {hop[f"{side}_account"] for hop in hops for side in ("from", "to") if hop[f"{side}_bank"] != case["victim_bank"]} \
        | {f["account_id"] for f in freezes if f["bank"] != case["victim_bank"]}
    text = json.dumps(for_bank, ensure_ascii=False)
    for account_id in sorted(others - {None, CASH}, key=len, reverse=True):  # longest first: NB-12 is also inside NB-123
        text = text.replace(account_id, mask(account_id))
    for_bank = json.loads(text)
    texts = await ai.write_texts(read["language"], for_caller, for_bank, caller_is_owner=may_know, caller_text=message["text"])
    save_usage(run.key, texts.usage, case_id)
    if may_know and (warning := checks.secret_warning(outcome, read["language"], caller_words(run.key, case_id))):
        for text in (texts.data.message_to_caller, checks.fixed_reply(read["language"], for_caller, True, message["text"])):
            if not checks.reply_problems(f"{text} {warning}", read["language"], for_caller, message["text"]):  # 40 words or more
                texts.data.message_to_caller = f"{text} {warning}"
                break
    run_sql("UPDATE cases SET outcome = %s, message_to_caller = %s, report_to_bank = %s, unsure = unsure OR %s,"
            " unsure_reason = coalesce(unsure_reason, %s) WHERE run_key = %s AND case_id = %s",
            outcome, texts.data.message_to_caller, texts.data.report_to_bank, bool(texts.problems),
            "; ".join(texts.problems) or None, run.key, case_id)


def report_steps(steps: list[Row], case: Row, came: set[str]) -> Row:
    """What the report may say about the steps. The report goes to the victim's bank, so a step that used another bank's
    records gives only its shared_text. The portal follows the same rule (docs/decision.md, section 5).

    `came`: what the caller has sent. "The police report comes later" is no longer true once it came."""
    own = [step for step in steps if step["bank"] == case["victim_bank"]]
    other = [step for step in steps if step["bank"] != case["victim_bank"]]
    decided = [step["shared_text"] for step in other if step["type"] == "RELEASE_DECISION"]
    doubts = [step["unsure_about"] for step in own if step["unsure_about"]
              and not (step["type"] == "MESSAGE" and case["stolen_amount"])]  # see theft.advance()
    return {
        "checks": [f"{step['title']}: {step['reason']} ({', '.join(step['evidence'])})" for step in own
                   if step["evidence"] and step["type"] not in ("MESSAGE", "WATCH")],  # a watch says "may still move"
        "other_banks": list(dict.fromkeys(f"{step['bank']}: {step['shared_text']}" for step in other
                                          if step["ok"] and step["shared_text"] and step["type"] != "WATCH")),
        "not_done": [f"{step['title']}: {step['result'] or step['reason']}" for step in own if not step["ok"]
                     and not (step["type"] == "CALLER" and step["title"].split(": ")[-1] in came)]
        + list(dict.fromkeys(f"{step['bank']}: {step['shared_text']}" for step in other if not step["ok"])),
        "unsure_about": list(dict.fromkeys(doubts + [case["unsure_reason"]] * case["unsure"]
                                           + [doubt_at(step["bank"]) for step in other if step["unsure_about"]])),
        **({"why": decided[-1]} if decided else {}),  # the caller's own reason is about that bank's account
    }


def case_refs(run_key: str, case_id: str) -> list[str]:
    return [row["key"] for row in all_rows("SELECT key FROM case_keys WHERE run_key = %s AND case_id = %s"
                                           " AND key NOT LIKE '%% %%'", run_key, case_id)]


async def close_case(run: RunState, case_id: str, outcome: str, for_caller: Row, told: list[str] | None = None) -> None:
    """told: ids of the messages whose writers may hear the result. None: the writer of the deciding message.
    Empty: nobody proved that the account is theirs."""
    if told is None:
        told = [row["message_id"] for row in all_rows(
            "SELECT message_id FROM messages WHERE run_key = %s AND case_id = %s AND customer_id = %s",
            run.key, case_id, deciding_message(run.key, case_id)["customer_id"])]
    await prepare_texts(run, case_id, outcome, for_caller, bool(told))
    case = the_row("SELECT * FROM cases WHERE run_key = %s AND case_id = %s", run.key, case_id)
    text = await text_for_everybody(run, case_id, case["message_to_caller"], told)
    evidence = list(dict.fromkeys(item["id"] for item in all_rows(
        "SELECT jsonb_array_elements_text(evidence) AS id FROM steps WHERE run_key = %s AND case_id = %s"
        " AND type <> 'MESSAGE' ORDER BY steps.id", run.key, case_id)))
    try:
        await run.post(f"/cases/{case_id}/close", {
            "outcome": outcome, "message_to_caller": text,
            "report_to_bank": case["report_to_bank"], "evidence": evidence})
    except CityError as problem:
        if problem.code != "CASE_CLOSED":  # an earlier try worked, but we did not hear the answer
            raise
    with db() as conn:
        conn.execute("UPDATE cases SET status = 'CLOSED', closed_at = %s, urgent = false, message_to_caller = %s"
                     " WHERE run_key = %s AND case_id = %s", [city_now(run.row()), text, run.key, case_id])
    # The reason of a release is about the frozen account, so it belongs to the bank of that account.
    decided = one("SELECT bank FROM steps WHERE run_key = %s AND case_id = %s AND type = 'RELEASE_DECISION'"
                  " ORDER BY id DESC LIMIT 1", run.key, case_id)
    record_step(run.key, case_id, "CLOSED", f"Closed as {outcome}", bank=(decided or {"bank": case["victim_bank"]})["bank"], evidence=evidence,
                confidence=case["confidence"], result=outcome, document_id=None,
                reason=for_caller["why"],
                shared_text=f"The case was closed as {outcome}.")
    log.info("case=%s closed outcome=%s", case_id, outcome)


async def tell_it_is_frozen(run: RunState, told: list[str], amount: int) -> None:
    """The owner should not wait until the end of the run to hear this. Once for each message, without the AI."""
    from app.worker.messages import send_reply  # here, because messages.py needs this file first

    reason = "The money is frozen for good"
    for row in all_rows("SELECT * FROM messages WHERE run_key = %s AND message_id = ANY(%s) AND reply_reason IS DISTINCT FROM %s",
                        run.key, told, reason):
        text = checks.fixed_reply(row["read_result"]["read"]["language"], {"frozen_amount": amount}, True, row["text"])
        await send_reply(run, row["message_id"], text, reason, [])


async def text_for_everybody(run: RunState, case_id: str, result: str, told: list[str]) -> str:
    """The closing text. The city does not say if every caller of a case gets it. So if somebody else wrote too,
    the result goes only to the owner's own messages, and the closing text gives no details."""
    from app.worker.messages import send_reply  # here, because messages.py needs this file first

    rows = all_rows("SELECT * FROM messages WHERE run_key = %s AND case_id = %s", run.key, case_id)
    if not told or len(told) == len(rows):
        return result
    for row in rows:
        sent = row["reply_text"] == result and row["reply_status"] in ("SENT", "UNKNOWN")  # before a restart
        if row["message_id"] in told and not sent:
            try:
                await send_reply(run, row["message_id"], result, "The result, only for the owner of the account", [])
            except CityError:  # it did not arrive
                if minutes_left(run.row()) > 1:
                    raise  # the job tries again, and the case closes after that
                log.warning("message=%s the owner did not get the result", row["message_id"])
    message = deciding_message(run.key, case_id)
    language = message["read_result"]["read"]["language"]
    language = checks.detect_language(message["text"]) if language == "MIXED" else language
    return OWNER_HAS_THE_RESULT.get(language, OWNER_HAS_THE_RESULT["ENGLISH"])
