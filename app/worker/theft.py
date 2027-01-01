"""One theft case: find the payment, follow the money, score, freeze, confirm, close.

advance() runs again after every event of the case. It works everything out from the records,
so running it twice never does a thing twice.
"""
import asyncio
from dataclasses import asdict
from datetime import datetime, timedelta

from app.fraud import score
from app.fraud.corrections import correction_sentence
from app.fraud.decide import cap_to_case_total, decide, freeze_amount, review_can_change
from app.fraud.facts import account_facts, theft_facts
from app.fraud.rules import RuleChoice, choose_rule
from app.fraud.trace import CASH, TraceResult
from app.types import Row
from app.worker.actions import OPEN_STATUSES, ask_city, case_actions
from app.worker.caller import (
    ask_caller,
    caller_words,
    claim_and_story,
    compare_files,
    deciding_message,
    files,
    read_answers,
    still_waiting,
)
from app.worker.clock import city_now, minutes_left, seconds_per_minute
from app.worker.closing import close_case, prepare_texts, tell_it_is_frozen
from app.worker.corrections import about_decision, correction_for, objections
from app.worker.database import all_rows, db, one, run_sql, the_row
from app.worker.money import HOLDING, find_payment, follow_money, holding_since, live_freezes, same_theft_keys
from app.worker.records import record_step
from app.worker.results import frozen_total, save_results
from app.worker.review import second_opinion
from app.worker.run_state import RunState

PREPARE_TEXTS_AT, CLOSE_AT = 7.5, 3               # city minutes before the run ends
WHY_NOT = {
    "GOODS_QUARREL": "This is a disagreement about a purchase, not a theft.",
    "WRONG_NUMBER": "The money was sent to the wrong person by mistake, which is not a theft.",
    "NOT_A_LOSS": "No loss of the caller's own money was reported.",
}
FREEZE_STAYS = "A temporary freeze ends by itself. A permanent one stays until a bank officer or its owner's records lift it."
LAST_MOMENT = 0.5                                 # only for a case whose confirm is still on its way
RENEW_BEFORE_END = 20                             # see renew()
SMALL_PART = 0.02                                 # of the stolen total. Less than this is not worth a freeze
REVIEW_TRANSFERS = 40                             # the newest ones are enough for a second opinion
WATCH_MINUTES = 30                                # the longest the city allows
LOOK_AGAIN_MINUTES = 2                            # city minutes between looks when nothing happens


async def advance(run: RunState, case: Row) -> float | None:
    case_id = case["case_id"]
    # Many cases close in the same few seconds. One with its texts written closes without looking anything up again.
    if case_id in run.ready and case["message_to_caller"] and minutes_left(run.row()) <= close_time(run) and not any(
            action["status"] in OPEN_STATUSES for action in case_actions(run.key, case_id, "CONFIRM_FREEZE")):
        return await close_case(run, case_id, *run.ready[case_id])
    messages = all_rows("SELECT * FROM messages WHERE run_key = %s AND case_id = %s ORDER BY at, message_id",
                        run.key, case_id)
    message = deciding_message(run.key, case_id)
    first = message["read_result"]

    how = None
    if first["read"]["intent"] in ("REPORT_THEFT", "UNCLEAR"):
        # Ask for the statement at once: some banks need it, and it takes 5 city minutes.
        how = await ask_caller(run, case_id, "HOW_IT_HAPPENED")
    await save_results(run, case_id)
    claim, story = claim_and_story(run.key, case_id, first["read"])

    words = caller_words(run.key, case_id)
    told_first = first["read"]["claims"] | {"for_somebody_else": claim["for_somebody_else"]}
    match = await find_payment(run, told_first, first["accounts"], words)
    if match["sure"]:
        claim = told_first  # later answers only fill gaps, so they can't lose a payment we found
    elif claim != told_first:
        match = await find_payment(run, claim, first["accounts"], words)
    payments = [row for row in match["rows"] if row["ref"] in match["refs"]]
    compare_files(run.key, case_id, payments)
    if not match["sure"]:
        if await read_answers(run, case_id):
            return 0
        if await same_theft_keys(run, claim["amount"], message["text"]):  # the victim wrote after this caller
            return await close_case(run, case_id, "DUPLICATE", {"why": "We are already working on this theft."}, [])
        return await ask_for_payment(run, case, match, first["read"])
    with db() as conn:
        for ref in match["refs"]:
            conn.execute("INSERT INTO case_keys (run_key, key, case_id) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
                         [run.key, ref, case_id])

    trace, seen = await follow_money(run)
    theft = score.score_theft(theft_facts(claim, match, story, match["payer"], match["rows"],
                                          other_victims(run.key, case_id), [file for file in files(run.key, case_id)  # not a file of somebody else
                                                    if (file["message_id"] or message["first_id"]) == message["message_id"]]))
    # The records have the payment now, so what the message left out ("no time given") is no doubt any more.
    run_sql("UPDATE cases SET stolen_amount = %s, urgent = true, unsure = unsure AND stolen_amount > 0, unsure_reason ="
            " CASE WHEN stolen_amount > 0 THEN unsure_reason END WHERE run_key = %s AND case_id = %s",
            match["total"], run.key, case_id)
    record_step(run.key, case_id, "THEFT_SCORE", "Checked the report against the records", bank=match["payer"]["bank"],
                reason=f"{match['why']}. Total in the records: {match['total']:,} Tk. Score {theft.total}.",
                shared_text="The sender's bank checked the report against its records.",
                evidence=match["refs"], confidence=theft.total, points=theft.points, unsure_about=theft.unsure_about +
                ["The caller named a payment from an account that they do not own"] * match["stranger"])

    best, unclear = 0, []
    held: list[int] = []  # how sure we are about the accounts where the money lies now
    certain: set[str] = set()
    backed: set[str] = set()  # accounts where a police report may complete what the records already show
    for account_id, (facts, account_score) in facts_on_the_trail(run, case_id, trace, seen).items():
        account, rows = seen[account_id]
        arrived = [hop for hop in trace.hops if hop["to_account"] == account_id and hop["case_id"] == case_id]
        if not arrived:
            continue
        choice = not_twice(run.key, case_id, account_id, decide(theft, account_score))
        here = sum(lot["amount"] for lot in trace.holdings.get(account_id, []) if lot["case_id"] == case_id)
        small = here < SMALL_PART * match["total"]  # a freeze would hurt the receiver more than it saves
        record_account(run, case_id, account, facts, account_score, choice, here, small, [hop["transfer_ref"] for hop in arrived])
        if choice["action"] == "FREEZE":
            certain.add(account_id)
        if score.has_sign(facts) and not account_score.capped_by:
            backed.add(account_id)
        if not small and score.ASK_BAR <= choice["confidence"] < score.FREEZE_BAR and review_can_change(theft, account_score):
            unclear.append((account, rows, account_score, facts, here, arrived))
        else:
            best = max(best, choice["confidence"])
            held += [choice["confidence"]] if here else []
            if choice["action"] in ("FREEZE", "TEMPORARY_OR_WATCH") and not small:
                await freeze(run, case, choice, account, here, arrived[-1]["transfer_ref"])
        if choice["action"] != "REFUSE" and not small and here > frozen_total(run.key, case_id, account_id):
            await watch(run, case_id, account)

    # The certain freezes are on their way. Only unclear accounts wait for the strong model.
    opinions = await asyncio.gather(*[second_opinion(run, case_id, account, {
        "claim": claim, "story": story, "caller_words": first["read"]["quotes"], "innocent_check": facts["innocent"],
        "payments": payments, "arrived_here": arrived,
        "account_transfers": rows[-REVIEW_TRANSFERS:], "theft_score": asdict(theft), "account_score": asdict(account_score),
    }) for account, rows, account_score, facts, _, arrived in unclear])
    for (account, _, account_score, _, here, arrived), adjust in zip(unclear, opinions):
        choice = decide(theft, account_score, adjust)
        best = max(best, choice["confidence"])
        held += [choice["confidence"]] if here else []
        if choice["action"] == "TEMPORARY_OR_WATCH":
            await freeze(run, case, choice, account, here, arrived[-1]["transfer_ref"])
    # The freezes are on their way, so there is time to read how it happened, and files such as a police report.
    if await read_answers(run, case_id):
        return 0  # look again, now with what they say
    if story not in WHY_NOT:
        if not how or not still_waiting(run, how):  # the answer may show that this is no theft
            await confirm_temporary(run, case_id, certain, backed)
    elif frozen_total(run.key, case_id):
        record_step(run.key, case_id, "STORY", "The caller's own words are not about a theft", bank=case["victim_bank"],
                    reason=f"{WHY_NOT[story]} We freeze nothing more and confirm nothing. {FREEZE_STAYS}", ok=False,
                    shared_text="The report was checked again.", unsure_about=["The freeze we placed may hurt an honest person"])
    await save_results(run, case_id)
    run_sql("UPDATE cases SET confidence = %s WHERE run_key = %s AND case_id = %s", max(held, default=best), run.key, case_id)
    told = [row["message_id"] for row in messages if match["payer"]["account_id"] in row["read_result"]["accounts"]]
    return await close_when_ready(run, case_id, best, story, told, theft.capped_by)


# --- Facts from our own records ---

def facts_on_the_trail(run: RunState, case_id: str, trace: TraceResult,
                       seen: Row) -> dict[str, tuple[Row, score.Score]]:
    """Facts and score of every account the money reached. First receivers first, because a suspect makes the next
    account suspect too. A release request uses the same facts as the theft case."""
    victims = other_victims(run.key, case_id)
    freezes = holding_since(run.key)
    found: dict[str, tuple[Row, score.Score]] = {}
    for account_id in sorted(seen, key=lambda a: min((h["hop"] for h in trace.hops if h["to_account"] == a), default=99)):
        account, rows = seen[account_id]
        facts = account_facts(account, rows, trace, city_now(run.row()), {a: s.total for a, (_, s) in found.items()},
                              other_confirmed_case=frozen_by_another_case(run.key, case_id, account_id),
                              other_victims=victims, freezes=freezes)
        facts["correction"] = correction_for(run.key, case_id, account, facts)
        found[account_id] = facts, score.score_account(facts)
    return found


def not_twice(run_key: str, case_id: str, account_id: str, choice: Row) -> Row:
    """After the owner proved this money and we lifted our freeze, the same report must not freeze it again."""
    if one("SELECT 1 AS yes FROM freezes WHERE run_key = %s AND case_id = %s AND account_id = %s AND status = 'RELEASED'"
           " LIMIT 1", run_key, case_id, account_id):
        return {"action": "REFUSE", "confidence": 0,
                "reason": "The owner proved where this money came from, and we lifted the freeze."}
    return choice


def record_account(run: RunState, case_id: str, account: Row, facts: Row, account_score: score.Score, choice: Row,
                   here: int, small: bool, arrived: list[str]) -> None:
    """Write down what we decided about one account on the trail, and why."""
    if not here:
        title = "Money passed through"
    elif small:
        title = "Too little left to freeze:"
    else:
        title = {"TEMPORARY_OR_WATCH": "Freeze for now, or watch:", "REFUSE": "Do not freeze:"}.get(
            choice["action"], f"{choice['action'].replace('_', ' ').capitalize()}:")
    record_step(run.key, case_id, "ACCOUNT_SCORE", f"{title} {account['account_id']}",
                bank=account["bank"], confidence=choice["confidence"], points=account_score.points,
                reason=f"{choice['reason']} {score.signs_in_words(facts)} Stolen money here now: {here:,} Tk."
                       f" Innocent explanation: {facts['innocent']['explanation']}{correction_sentence(facts)}",
                shared_text=f"{here:,} Tk of the reported money is in an account at {account['bank']}.",
                evidence=arrived, about=about_decision(account["account_id"], facts),
                unsure_about=([] if small else account_score.unsure_about + weak_sign(choice, facts)) + objections(account["account_id"], facts))


def weak_sign(choice: Row, facts: Row) -> list[str]:
    """Liars can point at an honest new account, or lie together. We still freeze, because most thieves look the
    same (docs/decision.md, liar check), but an officer must see that little else supports it."""
    if choice["action"] == "FREEZE" and not score.has_strong_sign(facts):
        return [f"The receiver may be honest: an honest account can show these signs too. {score.signs_in_words(facts)}"]
    return []


def other_victims(run_key: str, case_id: str) -> int:
    """How many other victims paid one of this case's first receivers directly."""
    return the_row("SELECT count(DISTINCT other.from_account) AS n FROM hops JOIN hops other"
               " ON other.run_key = hops.run_key AND other.to_account = hops.to_account AND other.hop = 1"
               " AND other.case_id <> hops.case_id AND other.from_account <> hops.from_account"
               " WHERE hops.run_key = %s AND hops.case_id = %s AND hops.hop = 1", run_key, case_id)["n"]


def frozen_by_another_case(run_key: str, case_id: str, account_id: str) -> bool:
    """A freeze that a bank officer called wrong is no sign against the account."""
    return one("SELECT 1 AS yes FROM freezes f WHERE run_key = %s AND case_id <> %s AND account_id = %s"
               " AND status = ANY(%s) AND NOT EXISTS (SELECT 1 FROM corrections c WHERE c.run_key = f.run_key"
               " AND c.case_id = f.case_id AND c.account_id = f.account_id AND c.verdict = 'HONEST'"
               " AND c.taken_back_at_real IS NULL) LIMIT 1", run_key, case_id, account_id, list(HOLDING)) is not None


async def ask_for_payment(run: RunState, case: Row, match: Row, first: Row) -> float | None:
    """Gate 1 failed: ask which payment it was. Without an answer there is no freeze."""
    record_step(run.key, case["case_id"], "NO_PAYMENT", "Could not find the payment yet", bank=case["victim_bank"],
                reason=match["why"], evidence=match["refs"], ok=False,
                shared_text="The sender's bank is looking for the payment.", unsure_about=[match["why"]])
    # Who asks about somebody else's payment hears nothing about it, not even that it exists.
    told = [] if first["claims_to_be_someone_else"] or match["stranger"] else None
    if first["intent"] not in ("REPORT_THEFT", "UNCLEAR"):
        return await close_case(run, case["case_id"], "REJECTED", {"why": WHY_NOT.get(first["story_type"], match["why"])}, told)
    asked = [await ask_caller(run, case["case_id"], info) for info in ("TRANSACTION_ID", "AMOUNT_AND_TIME")]
    if any([still_waiting(run, action) for action in asked]):
        return LOOK_AGAIN_MINUTES * seconds_per_minute(run.row())
    return await close_case(run, case["case_id"], "REJECTED", {"why": match["why"]}, told)


# --- Watching ---

async def watch(run: RunState, case_id: str, account: Row) -> None:
    """Hear at once when the money moves. A bank that is not connected refuses this, and then our own
    look every LOOK_AGAIN_MINUTES is the only way to see it."""
    if account["view"] == "LIMITED":
        return
    ended = [a for a in case_actions(run.key, case_id, "WATCH_ACCOUNT") if a["account_id"] == account["account_id"]
             and a["result"] and datetime.fromisoformat(a["result"]["ends_at"]) < city_now(run.row())]
    await ask_city(run, case_id, f"watch {account['account_id']} {len(ended) + 1}",
                   {"type": "WATCH_ACCOUNT", "account_id": account["account_id"], "minutes": WATCH_MINUTES})


# --- Freezing ---

def evidence_for(run_key: str, case_id: str, account_id: str, trace_ref: str) -> dict[str, str]:
    """What we can prove now: {evidence name in the rule cards: the city's id for it}."""
    found = {"TRACE": trace_ref, "ACCOUNT_CHECK": account_id}  # follow_money() just looked the account up
    for row in all_rows("SELECT * FROM evidence WHERE run_key = %s AND case_id = %s", run_key, case_id):
        if row["kind"] == "STATEMENT" and row["read_result"].get("text"):
            found.setdefault("STATEMENT", row["evidence_id"])
        if row["kind"] == "APPROVAL" and row["account_id"] == account_id:
            found["APPROVAL"] = row["evidence_id"]
    for file in files(run_key, case_id):
        if file["file_kind"] == "POLICE_REPORT" and file["matches_records"]:
            found["POLICE_REPORT"] = file["id"]
    return found


def evidence_to_send(rule: RuleChoice, evidence: dict[str, str], tried: list[Row]) -> list[str]:
    """What the rule asks for. If the document is silent, or the bank said that it is not enough,
    send all we have: the bank's answer counts more than our reading of its document."""
    if not rule.needed_evidence or any((a["result"] or {}).get("reason") == "EVIDENCE_MISSING" for a in tried):
        return list(evidence.values())
    return [evidence[name] for name in rule.needed_evidence]


async def freeze(run: RunState, case: Row, choice: Row, account: Row, here: int, trace_ref: str) -> None:
    """Freeze what is stolen and still free on this account, under the rule of the bank that holds it."""
    case_id, account_id = case["case_id"], account["account_id"]
    await save_results(run, case_id)  # a result may have come in while we were tracing
    requests = [a for a in case_actions(run.key, case_id, "REQUEST_FREEZE") if ":renew " not in a["key"]]
    earlier = [a for a in requests if a["account_id"] == account_id]
    waiting = sum(a["amount"] for a in earlier if a["status"] in OPEN_STATUSES)
    held = frozen_total(run.key, case_id, account_id)
    free = None
    if account.get("balance") is not None:
        free = account["balance"] - sum(f["amount"] for f in live_freezes(account)) - waiting
    amount = freeze_amount(here, free, held + waiting)
    stolen = the_row("SELECT stolen_amount FROM cases WHERE run_key = %s AND case_id = %s", run.key, case_id)["stolen_amount"]
    asked_in_case = sum(a["amount"] for a in requests if a["status"] in OPEN_STATUSES)
    amount = cap_to_case_total(amount, stolen, frozen_total(run.key, case_id) + asked_in_case)
    if not amount:
        return

    evidence = evidence_for(run.key, case_id, account_id, trace_ref)
    good = [a["amount"] for a in earlier if a["status"] in OPEN_STATUSES or (a["result"] or {}).get("status") == "ACCEPTED"]
    action = "FREEZE" if choice["action"] == "FREEZE" else "TEMPORARY_FREEZE"
    rule = choose_rule(run.cards(), run.documents, city_now(run.row()), account["bank"], action, amount, evidence, good)
    record_step(run.key, case_id, "RULE", f"Chose the rule for {account_id}", bank=account["bank"],
                document_id=rule.basis, reason=rule.reason, shared_text=rule.reason, evidence=list(evidence.values()),
                confidence=choice["confidence"], unsure_about=rule.unsure_about, result=rule.shape,
                ok=rule.shape != "NOT_ALLOWED")
    if "STATEMENT" in rule.missing_evidence:
        return  # already asked for, and its answer wakes this case
    if "POLICE_REPORT" in rule.missing_evidence:
        await ask_caller(run, case_id, "POLICE_REPORT")
        return
    if rule.shape == "APPROVAL_FIRST":
        await ask_city(run, case_id, f"approve {account_id} {amount}", {
            "type": "ESCALATE", "account_id": account_id, "amount": amount,
            "evidence": [evidence[name] for name in rule.needed_evidence if name in evidence]})
        return
    if not rule.ready:
        return
    for part in rule.requests:
        body = {"type": "REQUEST_FREEZE", "account_id": account_id, "amount": part, "basis": rule.basis,
                "evidence": evidence_to_send(rule, evidence, earlier)}
        if rule.channel:
            body["channel"] = rule.channel
        if any(a["body"] == body and (a["result"] or {}).get("status") == "REJECTED" for a in earlier):
            continue  # the bank already refused exactly this
        number = len([a for a in case_actions(run.key, case_id) if f":freeze {account_id} " in a["key"]]) + 1
        sent = await ask_city(run, case_id, f"freeze {account_id} {number}", body)
        record_step(run.key, case_id, "FREEZE_SENT", f"Asked {account['bank']} to freeze {part:,} Tk",
                    bank=account["bank"], document_id=rule.basis, evidence=body["evidence"],
                    confidence=choice["confidence"], reason=f"{rule.reason} Account {account_id}.",
                    shared_text=f"Asked for a freeze of {part:,} Tk of stolen money.", result=sent["status"],
                    ok=sent["status"] != "FAILED")
    if rule.kind == "TEMPORARY":  # making it permanent may need a police report, so ask now and not in 6 minutes
        confirm = choose_rule(run.cards(), run.documents, city_now(run.row()), account["bank"], "CONFIRM", amount, evidence)
        if choice["action"] != "FREEZE" or "POLICE_REPORT" in confirm.missing_evidence:
            await ask_caller(run, case_id, "POLICE_REPORT")


async def confirm_temporary(run: RunState, case_id: str, certain: set[str], backed: set[str]) -> None:
    """Make temporary freezes permanent, as soon as we hold what the bank's rule asks for.

    Only if our own decision on the account is FREEZE now, or a police report fits the records and the account is
    in `backed`: the bank's records show a warning sign on it. Anybody can make a PDF, and it only repeats what the
    customer knows, so it can clear up the story but never stand alone. Else the freeze ends by itself: a bank may
    accept less, but a liar must not lock an honest account for good."""
    for frozen in all_rows("SELECT * FROM freezes WHERE run_key = %s AND case_id = %s AND status = ANY(%s)"
                           " AND (kind = 'TEMPORARY' OR status = 'UNDER_REVIEW')", run.key, case_id, list(HOLDING)):
        last = one("SELECT transfer_ref FROM hops WHERE run_key = %s AND case_id = %s AND to_account = %s"
                   " ORDER BY at DESC LIMIT 1", run.key, case_id, frozen["account_id"])
        if not last:
            continue  # the trail does not reach this account right now: the next look decides
        evidence = evidence_for(run.key, case_id, frozen["account_id"], last["transfer_ref"])
        rule = choose_rule(run.cards(), run.documents, city_now(run.row()), frozen["bank"], "CONFIRM",
                           frozen["amount"], evidence, freeze_kind=frozen["kind"])
        report, sure = "POLICE_REPORT" in evidence, frozen["account_id"] in certain
        proven = sure or report and frozen["account_id"] in backed
        record_step(run.key, case_id, "RULE", f"Chose the rule to confirm {frozen['freeze_id']}", bank=frozen["bank"],
                    document_id=rule.basis, reason=rule.reason, shared_text=rule.reason, result=rule.shape,
                    evidence=list(evidence.values()), ok=rule.shape != "NOT_ALLOWED",
                    unsure_about=["We cannot check that the caller's police report is genuine" + (
                        "" if proven else ", and the bank's records do not support it, so we do not confirm this freeze")]
                    if report and not sure else [])
        if not proven or "POLICE_REPORT" in rule.missing_evidence:
            await ask_caller(run, case_id, "POLICE_REPORT")
        if not proven:
            continue
        if rule.ready:
            tried = [a for a in case_actions(run.key, case_id, "CONFIRM_FREEZE")
                     if a["body"]["freeze_id"] == frozen["freeze_id"] and a["body"]["basis"] == rule.basis]
            ids = evidence_to_send(rule, evidence, tried)
            await ask_city(run, case_id, f"confirm {frozen['freeze_id']} {rule.basis} {ids}", {
                "type": "CONFIRM_FREEZE", "freeze_id": frozen["freeze_id"], "basis": rule.basis, "evidence": ids})
        elif frozen["kind"] == "TEMPORARY" and frozen["expires_at"]:
            await renew(run, case_id, frozen, evidence)


async def renew(run: RunState, case_id: str, frozen: Row, evidence: dict[str, str]) -> None:
    """Ask again before a temporary freeze ends. On the runner a renewed freeze of "30 minutes" ended
    after 20, and a request takes 6, so we start long before the time in the document."""
    now = city_now(run.row())
    if frozen["expires_at"] - now > timedelta(minutes=RENEW_BEFORE_END):
        return
    rule = choose_rule(run.cards(), run.documents, now, frozen["bank"], "TEMPORARY_FREEZE", frozen["amount"], evidence)
    if rule.ready and rule.rule and rule.rule["renewable"]:
        body = {"type": "REQUEST_FREEZE", "account_id": frozen["account_id"], "amount": frozen["amount"],
                "basis": rule.basis, "evidence": [evidence[name] for name in rule.needed_evidence]}
        if rule.channel:
            body["channel"] = rule.channel
        await ask_city(run, case_id, f"renew {frozen['freeze_id']} {frozen['expires_at']:%H:%M}", body)


# --- Closing ---

def still_frozen(kept: int) -> str:
    """A freeze from before we knew that it was no theft must be told too, or the text says that nothing is frozen."""
    return f" {kept:,} Tk was frozen before we knew this. It stays frozen until a bank officer checks it." if kept else ""


def close_time(run: RunState) -> float:
    """City minutes before the end of the run. The AI and the city need real seconds, and on a fast clock those are
    many city minutes."""
    return max(CLOSE_AT, 8 / seconds_per_minute(run.row()))


async def close_when_ready(run: RunState, case_id: str, best: int, story: str, told: list[str],
                           doubt: str | None = None) -> float | None:
    """A case that holds a freeze stays open until the end, because a rule change may need a new confirm.

    doubt: what keeps the theft score low, such as earlier payments to the same receiver. The caller hears it too."""
    left = minutes_left(run.row())
    close_at = close_time(run)
    prepare_at = max(PREPARE_TEXTS_AT, 2.5 * close_at)
    frozen = frozen_total(run.key, case_id)
    kept = the_row("SELECT coalesce(sum(amount), 0)::bigint AS total FROM freezes WHERE run_key = %s AND case_id = %s"
                   " AND kind = 'PERMANENT' AND status = 'ACTIVE'", run.key, case_id)["total"]
    stolen = the_row("SELECT stolen_amount FROM cases WHERE run_key = %s AND case_id = %s", run.key, case_id)["stolen_amount"]
    still_there = the_row("SELECT coalesce(sum(amount), 0)::bigint AS total FROM stolen_parts WHERE run_key = %s"
                      " AND case_id = %s", run.key, case_id)["total"]
    # Urgent: stolen money lies in an account and is not frozen yet, so it can still leave.
    run_sql("UPDATE cases SET urgent = %s WHERE run_key = %s AND case_id = %s",
            best >= score.ASK_BAR and still_there - frozen > SMALL_PART * stolen, run.key, case_id)
    busy = any(action["status"] in OPEN_STATUSES for action in case_actions(run.key, case_id))
    confirming = any(action["status"] in OPEN_STATUSES for action in case_actions(run.key, case_id, "CONFIRM_FREEZE"))

    cash = the_row("SELECT coalesce(sum(stolen_amount), 0)::bigint AS total FROM hops WHERE run_key = %s AND case_id = %s"
                   " AND to_account = %s", run.key, case_id, CASH)["total"]
    gone = f" {cash:,} Tk was taken out as cash before we could hold it." if cash else ""

    # Only a permanent freeze counts when the run ends.
    facts = {"stolen_amount": stolen, "frozen_amount": kept, "not_frozen_amount": stolen - kept} | (
        {"frozen_where": "in the account that received the money. It is not back with the caller yet"} if kept else {})
    if story in WHY_NOT:
        outcome, facts["why"] = "REJECTED", WHY_NOT[story] + still_frozen(kept)
    elif kept >= stolen:
        outcome, facts["why"] = "RECOVERED", "All of the reported money is frozen."
    elif kept:
        outcome, facts["why"] = "PARTIAL", "We could not hold the rest for good." + gone
    elif best >= score.FREEZE_BAR:
        outcome, facts["why"] = "LOST", "The money had left the account, or we could not hold it for good." + gone
    else:
        outcome, facts["why"] = "REJECTED", "The records do not show clearly enough that this was a theft." + (f" {doubt}." if doubt else "")

    done = not busy and not frozen and (best < score.ASK_BAR or not still_there)
    if confirming:
        close_at = LAST_MOMENT
    if done or left <= close_at:
        return await close_case(run, case_id, outcome, facts, told)
    if kept and not busy and outcome != "REJECTED":
        await tell_it_is_frozen(run, told, kept)
    if left <= prepare_at:
        await prepare_texts(run, case_id, outcome, facts, bool(told))
        run.ready[case_id] = outcome, facts, told
        wait_until = close_at
    elif kept >= stolen and not busy:  # nothing can move any more. A rule change or a new message wakes the case
        wait_until = prepare_at
    else:
        wait_until = max(prepare_at, left - LOOK_AGAIN_MINUTES)
    return max(0.5, (minutes_left(run.row()) - wait_until) * seconds_per_minute(run.row()))  # writing took time
