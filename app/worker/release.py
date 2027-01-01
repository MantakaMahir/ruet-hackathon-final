"""One release request: who asks, where the frozen money came from, and what the bank's rule needs.

A release request never starts a freeze. advance() runs again after every event of the case.
"""
import asyncio
import re
from collections import Counter
from datetime import datetime, timedelta

from app.ai import checks
from app.city.client import CityError
from app.fraud.decide import decide_release
from app.fraud.facts import add_receiver_details
from app.fraud.rules import choose_rule
from app.fraud.score import REGULAR_PAYMENTS, TONIGHT_HOURS, has_strong_sign, innocent_check
from app.fraud.trace import CASH
from app.types import Row
from app.worker.actions import ask_city, case_actions
from app.worker.caller import answer, ask_caller, claim_and_story, compare_files, read_answers, still_waiting
from app.worker.clock import city_now, seconds_per_minute
from app.worker.closing import close_case
from app.worker.database import one, the_row
from app.worker.money import follow_money, live_freezes, look_up
from app.worker.records import record_step
from app.worker.results import save_results
from app.worker.run_state import RunState
from app.worker.theft import facts_on_the_trail

RECENT_DAYS = 30  # "recent activity" that a caller should be able to describe
SIM_HOURS = 72    # city notice: after a SIM change, a correct code proves nothing for this long
OWN_ACCOUNT = "in the caller's own account"


async def advance(run: RunState, case: Row) -> float | None:
    case_id = case["case_id"]
    message = the_row("SELECT * FROM messages WHERE run_key = %s AND case_id = %s ORDER BY at, message_id LIMIT 1",
                  run.key, case_id)["read_result"]
    await save_results(run, case_id)
    for sent in case_actions(run.key, case_id, "RELEASE_FREEZE"):  # already decided: only the answer is missing
        return await finish(run, case_id, sent)
    named = message["read"]["claims"]["account_ids"]
    found: list[tuple[Row, list[Row]]] = []
    for account_id in named:
        try:
            found.append(await look_up(run, account_id))
        except CityError as problem:
            if problem.status != 404:
                raise
    # No named account exists, so it may be a typing mistake: look at the caller's own accounts.
    found = found or [await look_up(run, account_id) for account_id in message["accounts"]]
    frozen = [(account, rows, freeze) for account, rows in found for freeze in live_freezes(account)]
    if not frozen:
        owner = not {account["account_id"] for account, _ in found} - set(message["accounts"])
        record_step(run.key, case_id, "NO_FREEZE", "Found no freeze to lift", bank=case["victim_bank"], ok=False,
                    reason="The records show no active freeze on this account.", shared_text="No active freeze was found.",
                    evidence=[account["account_id"] for account, _ in found])
        return await close_case(run, case_id, "REJECTED", {"why": "We found no active freeze on the account."},
                                None if owner else [])

    account, rows, freeze = max(frozen, key=lambda item: item[2]["amount"])
    owner = account["account_id"] in message["accounts"]
    # Ask everything at once. An answer takes 5 city minutes, and the owner may be waiting for this money.
    asked = [await ask_caller(run, case_id, "SOURCE_OF_MONEY")]
    code = None
    if not owner:
        code = await ask_city(run, case_id, "send code", {"type": "SEND_CODE", "account_id": account["account_id"]})
        asked.append(await ask_caller(run, case_id, "RECENT_ACTIVITY"))
        if code["status"] == "DONE":  # only now has somebody received the code
            asked.append(await ask_caller(run, case_id, "ONE_TIME_CODE"))
    if code and code["status"] not in ("DONE", "FAILED") or any(still_waiting(run, action) for action in asked):
        return 2 * seconds_per_minute(run.row())
    if await read_answers(run, case_id):
        return 0

    identity = (True, "The caller owns this account. The login shows it.") if owner else \
        check_identity(run, account, rows, code, asked)
    record_step(run.key, case_id, "IDENTITY", "Identity proven" if identity[0] else "Identity not proven",
                bank=account["bank"], reason=identity[1], shared_text="The caller's identity was checked.",
                evidence=[account["account_id"]], ok=identity[0])
    claim, _ = claim_and_story(run.key, case_id, message["read"])
    source = await check_source(run, account, rows, freeze, claim)
    compare_files(run.key, case_id, [source["payment"]] if source["payment"] else [])
    record_step(run.key, case_id, "SOURCE", "The source of the money is proven" if source["proven"] else
                "The source of the money is not proven", bank=account["bank"],
                reason=f"{source['why']} {where_from(account['account_id'], rows, freeze, source['payment'])}",
                shared_text="The source of the frozen money was checked.", evidence=source["evidence"],
                unsure_about=source["unsure_about"], ok=source["proven"])

    evidence = {"ACCOUNT_CHECK": account["account_id"]}
    if source["payment"]:
        evidence["TRACE"] = source["payment"]["ref"]
    if statement := answer(run.key, asked[0]).get("evidence_id"):
        evidence["STATEMENT"] = statement
    rule = choose_rule(run.cards(), run.documents, city_now(run.row()), account["bank"], "RELEASE",
                       freeze["amount"], evidence)
    decision = decide_release(identity[0], source["proven"], rule.ready)
    allowed = "" if decision["action"] == "REFUSE" and rule.ready else f" {rule.reason}"  # a refusal must not read like a permission
    record_step(run.key, case_id, "RELEASE_DECISION", decision["action"].capitalize(), bank=account["bank"],
                document_id=rule.basis, reason=decision["reason"] + allowed, shared_text=decision["reason"],
                evidence=list(evidence.values()), unsure_about=rule.unsure_about, ok=decision["action"] == "RELEASE")
    if decision["action"] == "REFUSE":
        return await close_case(run, case_id, "RELEASE_REFUSED",
                                {"frozen_amount": freeze["amount"], "frozen_where": OWN_ACCOUNT, "why": decision["reason"] if source["proven"] else
                                 "The freeze stays. " + source["why"]}, None if identity[0] else [])

    sent = await ask_city(run, case_id, f"release {freeze['freeze_id']}", {
        "type": "RELEASE_FREEZE", "freeze_id": freeze["freeze_id"],
        "reason": f"{source['why']} Allowed by {rule.basis}.",
        "evidence": [evidence[name] for name in rule.needed_evidence]})
    return await finish(run, case_id, sent)


async def finish(run: RunState, case_id: str, sent: Row) -> float | None:
    """Close with what really happened to the freeze."""
    if sent["status"] not in ("DONE", "FAILED"):
        return 2 * seconds_per_minute(run.row())
    freeze = await run.get(f"/freezes/{sent['body']['freeze_id']}")
    if freeze["status"] == "RELEASED":
        return await close_case(run, case_id, "RELEASED",
                                {"released_amount": freeze["amount"], "why": sent["body"]["reason"]})
    return await close_case(run, case_id, "RELEASE_REFUSED",
                            {"frozen_amount": freeze["amount"], "frozen_where": OWN_ACCOUNT, "why": "The bank did not accept the release."})


def check_identity(run: RunState, account: Row, rows: list[Row], code: Row | None,
                   asked: list[Row]) -> tuple[bool, str]:
    """The full check for a caller who does not own the account: the right code and the recent activity."""
    now = city_now(run.row())
    changed = account.get("sim_changed")
    if changed and now - datetime.fromisoformat(changed) < timedelta(hours=SIM_HOURS):
        return False, "The SIM of this account changed in the last 72 hours, so a code proves nothing."
    sent = ((code and code["result"]) or {}).get("code")
    given = next((answer(run.key, a).get("text") or "" for a in asked if a["body"]["info"] == "ONE_TIME_CODE"), "")
    # Exactly one code: an answer with many codes is a guess.
    if not sent or {code for code in re.findall(r"\d+", checks.clean(given)) if len(code) == len(str(sent))} != {str(sent)}:
        return False, "The caller did not give the code sent to the phone of this account."
    activity = next((answer(run.key, a).get("text") or "" for a in asked if a["body"]["info"] == "RECENT_ACTIVITY"), "")
    recent = {row["amount"] for row in rows if (now - row["at"]).days < RECENT_DAYS}
    said = set(checks.all_amounts(activity))
    if not said or not said <= recent:
        return False, "The caller did not describe the recent activity of this account correctly."
    return True, "The caller gave the right code and described the recent activity correctly."


def where_from(mine: str, rows: list[Row], freeze: Row, payment: Row | None) -> str:
    """What the officer needs to check our answer: the freeze, who sent this money, and who paid regularly before.
    Only for the step. The customer's own text does not get another person's account."""
    words = f"Freeze {freeze['freeze_id']} holds {freeze['amount']:,} Tk."
    if not payment:
        return words
    before = Counter(row["from_account"] for row in rows if row["to_account"] == mine and row["from_account"]
                     and row["at"] < payment["at"] - timedelta(hours=TONIGHT_HOURS))
    regular = [sender for sender, times in before.most_common(3) if times >= REGULAR_PAYMENTS]
    return (f"{words} The money came with {payment['ref']} from {payment['from_account'] or 'an account that its bank hides'}."
            + (f" Regular payments before came from {', '.join(regular)}." if regular else " Nobody paid this account regularly before."))


async def check_source(run: RunState, account: Row, rows: list[Row], freeze: Row, claim: Row) -> Row:
    """Do the bank's records prove that the frozen money is honest? The caller's words alone never do."""
    mine = account["account_id"]
    paid_in = sorted((row for row in rows if row["to_account"] == mine), key=lambda row: row["at"], reverse=True)
    payment = next((row for row in paid_in if row["amount"] == freeze["amount"]), None) \
        or next((row for row in paid_in if row["amount"] > freeze["amount"]), None)
    result = {"proven": False, "payment": payment, "evidence": [mine], "unsure_about": []}
    reported = one("SELECT case_id FROM stolen_parts WHERE run_key = %s AND account_id = %s LIMIT 1", run.key, mine)
    questioned = [payment]  # the payments that need proof
    if reported:
        trace, seen = await follow_money(run)
        refs = {hop["transfer_ref"] for hop in trace.hops if hop["to_account"] == mine}
        if refs and mine in seen:
            questioned = [row for row in paid_in if row["ref"] in refs]
            payment = result["payment"] = max(questioned, key=lambda row: row["amount"], default=None)
        else:
            reported = None  # that report was rejected meanwhile, so it says nothing about this account
    if not payment:
        return {**result, "why": "We could not find the payment that was frozen.",
                "unsure_about": ["Which payment the freeze is about"]}
    result["evidence"] = [mine, payment["ref"]]
    signs = facts_on_the_trail(run, reported["case_id"], trace, seen)[mine][0] if reported else {}
    if has_strong_sign(signs):
        return {**result, "why": "A customer reported this money as stolen, and the records show more warning signs."}
    if claim["amount"] and claim["amount"] not in (payment["amount"], freeze["amount"]):
        return {**result, "why": "The amount in the caller's statement does not match the records."}
    # Judge the account as it was around that payment, which may have come before tonight.
    near = [row for row in rows if row["at"] <= payment["at"] + timedelta(hours=TONIGHT_HOURS)]
    paid = {row["to_account"] for row in near if row["at"] >= payment["at"]} - {mine, CASH, None}
    receivers = dict(zip(paid, await asyncio.gather(*[run.get(f"/accounts/{account_id}") for account_id in paid])))
    innocent = innocent_check(account, add_receiver_details(near, receivers))
    # Regular payments only prove the money of that same sender.
    regular = innocent["regular_sender"] and {row["from_account"] for row in rows if row["ref"] in innocent["evidence"]} == \
        {row["from_account"] for row in questioned if row} and not signs.get("paid_by_suspect")  # a thief pays his helper regularly too
    proven = innocent["proven"] or regular
    why, unsure = innocent["explanation"] + ".", innocent["unsure_about"]
    if not proven:
        why = "The bank's records do not show where this money came from. The sender has no regular payments to this" \
              " account that fit it, and it is no known shop or school fee."
        unsure = unsure + ["The owner may be honest. Only papers that we cannot check could prove this payment"]
    return {**result, "proven": proven, "why": why, "unsure_about": [] if proven else unsure,  # known sender = the proof
            "evidence": list(dict.fromkeys(result["evidence"] + innocent["evidence"]))}
