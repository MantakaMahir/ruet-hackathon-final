"""One theft case: find the payment, follow the money, score, freeze, confirm, close.

advance() runs again after every event of the case. It works everything out from the records,
so running it twice never does a thing twice.
"""
from app.ai import checks
from app.ai import steps as ai
from app.ai.shapes import FileRead
from app.fraud import score
from app.fraud.decide import cap_to_case_total, decide, freeze_amount
from app.fraud.facts import account_facts, theft_facts
from app.fraud.rules import choose_rule
from app.worker.actions import OPEN_STATUSES, ask_city, case_actions
from app.worker.clock import city_now, minutes_left, seconds_per_minute
from app.worker.closing import close_case, prepare_texts
from app.worker.database import all_rows, as_json, db, one, run_sql
from app.worker.handle import save_statement
from app.worker.money import find_payment, follow_money
from app.worker.files import read_file
from app.worker.records import record_step, save_usage
from app.worker.run_state import RunState

HOLDING = ("STARTING", "ACTIVE", "UNDER_REVIEW")  # freeze states that (may) hold money
PREPARE_TEXTS_AT, CLOSE_AT = 6, 3                 # city minutes before the run ends
LOOK_AGAIN_MINUTES = 2                            # city minutes between looks when nothing happens


async def advance(run: RunState, case: dict) -> float | None:
    case_id = case["case_id"]
    messages = all_rows("SELECT * FROM messages WHERE run_key = %s AND case_id = %s ORDER BY at, message_id",
                        run.key, case_id)
    first = messages[0]["read_result"]

    # Ask for the statement at once: some banks need it, and it takes 5 city minutes.
    await ask_caller(run, case_id, "HOW_IT_HAPPENED")
    save_results(run, case_id)
    claim, story = claim_and_story(run.key, case_id, first["read"])

    match = await find_payment(run, claim, first["accounts"])
    if not match["sure"]:
        if await read_answers(run, case_id):
            return 0
        return await ask_for_payment(run, case, match)
    with db() as conn:
        for ref in match["refs"]:
            conn.execute("INSERT INTO case_keys (run_key, key, case_id) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
                         [run.key, ref, case_id])

    trace, seen = await follow_money(run)
    theft = score.score_theft(theft_facts(claim, match, story, match["payer"], match["rows"],
                                          other_victims(run.key, case_id), files(run.key, case_id)))
    run_sql("UPDATE cases SET stolen_amount = %s, urgent = true WHERE run_key = %s AND case_id = %s",
            match["total"], run.key, case_id)
    record_step(run.key, case_id, "THEFT_SCORE", "Checked the report against the records", bank=case["victim_bank"],
                reason=f"{match['why']}. Total in the records: {match['total']:,} Tk. Score {theft.total}.",
                shared_text="The sender's bank checked the report against its records.",
                evidence=match["refs"], confidence=theft.total, points=theft.points, unsure_about=theft.unsure_about)

    best, scores = 0, {}
    for account_id in sorted(seen, key=lambda a: min(h["hop"] for h in trace.hops if h["to_account"] == a)):
        account, rows = seen[account_id]
        arrived = [hop for hop in trace.hops if hop["to_account"] == account_id and hop["case_id"] == case_id]
        facts = account_facts(account, rows, trace, city_now(run.row()), scores,
                              other_confirmed_case=frozen_by_another_case(run.key, case_id, account_id))
        account_score = score.score_account(facts)
        scores[account_id] = account_score.total
        if not arrived:
            continue
        choice = decide(theft, account_score)
        best = max(best, choice["confidence"])
        here = sum(lot["amount"] for lot in trace.holdings.get(account_id, []) if lot["case_id"] == case_id)
        record_step(run.key, case_id, "ACCOUNT_SCORE", f"{choice['action'].replace('_', ' ').capitalize()}: {account_id}",
                    bank=account["bank"], confidence=choice["confidence"], points=account_score.points,
                    reason=f"{choice['reason']} Stolen money here now: {here:,} Tk."
                           f" Innocent explanation: {facts['innocent']['explanation']}",
                    shared_text=f"{here:,} Tk of the reported money is in an account at {account['bank']}.",
                    evidence=[hop["transfer_ref"] for hop in arrived], unsure_about=account_score.unsure_about)
        if choice["action"] in ("FREEZE", "TEMPORARY_OR_WATCH") and here:
            await freeze(run, case, choice, account, here, arrived[-1]["transfer_ref"])
    await confirm_temporary(run, case_id)
    save_results(run, case_id)
    run_sql("UPDATE cases SET confidence = %s WHERE run_key = %s AND case_id = %s", best, run.key, case_id)
    return await close_when_ready(run, case_id, best)


# --- Facts from our own records ---

def files(run_key: str, case_id: str) -> list[dict]:
    rows = all_rows("SELECT * FROM evidence WHERE run_key = %s AND case_id = %s AND kind = 'FILE'", run_key, case_id)
    return [{**row["read_result"]["read"], "id": row["evidence_id"]} for row in rows if "read" in row["read_result"]]


def other_victims(run_key: str, case_id: str) -> int:
    """How many other victims paid one of this case's first receivers directly."""
    return one("SELECT count(DISTINCT other.from_account) AS n FROM hops JOIN hops other"
               " ON other.run_key = hops.run_key AND other.to_account = hops.to_account AND other.hop = 1"
               " AND other.case_id <> hops.case_id AND other.from_account <> hops.from_account"
               " WHERE hops.run_key = %s AND hops.case_id = %s AND hops.hop = 1", run_key, case_id)["n"]


def frozen_by_another_case(run_key: str, case_id: str, account_id: str) -> bool:
    return one("SELECT 1 AS yes FROM freezes WHERE run_key = %s AND case_id <> %s AND account_id = %s"
               " AND status = ANY(%s) LIMIT 1", run_key, case_id, account_id, list(HOLDING)) is not None


# --- Asking the caller ---

async def ask_caller(run: RunState, case_id: str, info: str) -> dict:
    return await ask_city(run, case_id, f"ask {info}", {"type": "ASK_CALLER", "info": info})


def claim_and_story(run_key: str, case_id: str, read: dict) -> tuple[dict, str]:
    """What the first message says, with the caller's later answers added."""
    claim, story = dict(read["claims"]), read["story_type"]
    for row in all_rows("SELECT read_result -> 'read' AS later FROM evidence WHERE run_key = %s AND case_id = %s"
                        " AND kind = 'STATEMENT' AND read_result ? 'read' ORDER BY at", run_key, case_id):
        later = row["later"]
        claim["amount"] = claim["amount"] or later["claims"]["amount"]
        claim["transfer_ids"] = list(dict.fromkeys(claim["transfer_ids"] + later["claims"]["transfer_ids"]))
        if story == "UNKNOWN":
            story = later["story_type"]
    return claim, story


async def read_answers(run: RunState, case_id: str) -> bool:
    """Let the AI read new answers and files of the caller. True if there was something new."""
    new = all_rows("SELECT * FROM evidence WHERE run_key = %s AND case_id = %s AND NOT read_result ? 'read'"
                   " AND (kind = 'FILE' OR kind = 'STATEMENT' AND read_result ->> 'text' <> '')", run.key, case_id)
    for row in new:
        if row["kind"] == "FILE":
            await read_file(run, row["evidence_id"])
            continue
        step = await ai.read_message(row["read_result"]["text"])
        save_usage(run.key, step.usage, case_id)
        run_sql("UPDATE evidence SET read_result = read_result || %s WHERE run_key = %s AND evidence_id = %s",
                as_json({"read": step.data.model_dump()}), run.key, row["evidence_id"])
    return bool(new)


async def ask_for_payment(run: RunState, case: dict, match: dict) -> float | None:
    """Gate 1 failed: ask which payment it was. Without an answer there is no freeze."""
    record_step(run.key, case["case_id"], "NO_PAYMENT", "Could not find the payment yet", bank=case["victim_bank"],
                reason=match["why"], evidence=match["refs"], ok=False,
                shared_text="The sender's bank is looking for the payment.", unsure_about=[match["why"]])
    asked = [await ask_caller(run, case["case_id"], info) for info in ("TRANSACTION_ID", "AMOUNT_AND_TIME")]
    answered = all(action["status"] in ("DONE", "FAILED") for action in asked)
    if answered or minutes_left(run.row()) < PREPARE_TEXTS_AT:
        later = any((action["result"] or {}).get("status") == "LATER" for action in asked)
        if not later or minutes_left(run.row()) < PREPARE_TEXTS_AT:
            return await close_case(run, case["case_id"], "REJECTED")
    return LOOK_AGAIN_MINUTES * seconds_per_minute(run.row())


# --- Freezing ---

def evidence_for(run_key: str, case_id: str, account_id: str, trace_ref: str, stolen: int) -> dict[str, str]:
    """What we can prove now: {evidence name in the rule cards: the city's id for it}."""
    found = {"TRACE": trace_ref, "ACCOUNT_CHECK": account_id}  # follow_money() just looked the account up
    for row in all_rows("SELECT * FROM evidence WHERE run_key = %s AND case_id = %s", run_key, case_id):
        if row["kind"] == "STATEMENT" and row["read_result"].get("text"):
            found.setdefault("STATEMENT", row["evidence_id"])
        if row["kind"] == "APPROVAL" and row["account_id"] == account_id:
            found["APPROVAL"] = row["evidence_id"]
    refs = [key["key"] for key in all_rows("SELECT key FROM case_keys WHERE run_key = %s AND case_id = %s",
                                           run_key, case_id)]
    for file in files(run_key, case_id):
        if file["file_kind"] == "POLICE_REPORT":
            read = FileRead.model_validate({key: value for key, value in file.items() if key != "id"})
            if not checks.file_problems(read, refs, stolen):
                found["POLICE_REPORT"] = file["id"]
    return found


async def freeze(run: RunState, case: dict, choice: dict, account: dict, here: int, trace_ref: str) -> None:
    """Freeze what is stolen and still free on this account, under the rule of the bank that holds it."""
    case_id, account_id = case["case_id"], account["account_id"]
    earlier = [a for a in case_actions(run.key, case_id, "REQUEST_FREEZE") if a["account_id"] == account_id]
    waiting = sum(a["amount"] for a in earlier if a["status"] in OPEN_STATUSES)
    held = frozen_total(run.key, case_id, account_id)
    free = None
    if account.get("balance") is not None:
        free = account["balance"] - sum(f["amount"] for f in account["freezes"] if f["status"] in HOLDING) - waiting
    amount = freeze_amount(here, free, held + waiting)
    stolen = one("SELECT stolen_amount FROM cases WHERE run_key = %s AND case_id = %s", run.key, case_id)["stolen_amount"]
    asked_in_case = sum(a["amount"] for a in case_actions(run.key, case_id, "REQUEST_FREEZE") if a["status"] in OPEN_STATUSES)
    amount = cap_to_case_total(amount, stolen, frozen_total(run.key, case_id) + asked_in_case)
    if not amount:
        return

    evidence = evidence_for(run.key, case_id, account_id, trace_ref, stolen)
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
                "evidence": [evidence[name] for name in rule.needed_evidence]}
        if rule.channel:
            body["channel"] = rule.channel
        if any(a["body"] == body and (a["result"] or {}).get("status") == "REJECTED" for a in earlier):
            continue  # the bank already refused exactly this
        number = len([a for a in case_actions(run.key, case_id, "REQUEST_FREEZE") if a["account_id"] == account_id])
        sent = await ask_city(run, case_id, f"freeze {account_id} {number + 1}", body)
        record_step(run.key, case_id, "FREEZE_SENT", f"Asked {account['bank']} to freeze {part:,} Tk",
                    bank=account["bank"], document_id=rule.basis, evidence=body["evidence"],
                    confidence=choice["confidence"], reason=f"{rule.reason} Account {account_id}.",
                    shared_text=f"Asked for a freeze of {part:,} Tk of stolen money.", result=sent["status"],
                    ok=sent["status"] != "FAILED")


def frozen_total(run_key: str, case_id: str, account_id: str | None = None) -> int:
    return one("SELECT coalesce(sum(amount), 0)::bigint AS total FROM freezes WHERE run_key = %s AND case_id = %s"
               " AND (%s::text IS NULL OR account_id = %s) AND status = ANY(%s)",
               run_key, case_id, account_id, account_id, list(HOLDING))["total"]


async def confirm_temporary(run: RunState, case_id: str) -> None:
    """Make temporary freezes permanent, as soon as we hold what the bank's rule asks for."""
    stolen = one("SELECT stolen_amount FROM cases WHERE run_key = %s AND case_id = %s", run.key, case_id)["stolen_amount"]
    for frozen in all_rows("SELECT * FROM freezes WHERE run_key = %s AND case_id = %s AND status = ANY(%s)"
                           " AND (kind = 'TEMPORARY' OR status = 'UNDER_REVIEW')", run.key, case_id, list(HOLDING)):
        last = one("SELECT transfer_ref FROM hops WHERE run_key = %s AND case_id = %s AND to_account = %s"
                   " ORDER BY at DESC LIMIT 1", run.key, case_id, frozen["account_id"])
        evidence = evidence_for(run.key, case_id, frozen["account_id"], last["transfer_ref"], stolen)
        rule = choose_rule(run.cards(), run.documents, city_now(run.row()), frozen["bank"], "CONFIRM",
                           frozen["amount"], evidence, freeze_kind=frozen["kind"])
        record_step(run.key, case_id, "RULE", f"Chose the rule to confirm {frozen['freeze_id']}", bank=frozen["bank"],
                    document_id=rule.basis, reason=rule.reason, shared_text=rule.reason, result=rule.shape,
                    evidence=list(evidence.values()), ok=rule.shape != "NOT_ALLOWED")
        if "POLICE_REPORT" in rule.missing_evidence:
            await ask_caller(run, case_id, "POLICE_REPORT")
        if rule.ready:
            await ask_city(run, case_id, f"confirm {frozen['freeze_id']} {rule.basis}", {
                "type": "CONFIRM_FREEZE", "freeze_id": frozen["freeze_id"], "basis": rule.basis,
                "evidence": [evidence[name] for name in rule.needed_evidence]})


# --- Results ---

def save_results(run: RunState, case_id: str) -> None:
    """Turn finished actions into evidence, freezes and steps."""
    now = city_now(run.row())
    for action in case_actions(run.key, case_id):
        result = action["result"]
        if action["status"] != "DONE" or not result:
            continue
        kind, status = action["type"], result.get("status")
        if kind == "ASK_CALLER":
            if status == "AVAILABLE":
                with db() as conn:
                    save_statement(conn, run.key, case_id, {**result, "info": action["body"]["info"], "at": now})
            record_step(run.key, case_id, "CALLER", f"Caller's answer: {action['body']['info']}", result=status,
                        reason="Asked the caller", shared_text="The sender's bank asked its customer.",
                        evidence=[result["evidence_id"]] if result.get("evidence_id") else [], ok=status == "AVAILABLE")
        elif kind in ("REQUEST_FREEZE", "CONFIRM_FREEZE"):
            save_freeze_result(run, case_id, action, result)
        elif kind == "ESCALATE" and status == "APPROVED":
            run_sql("INSERT INTO evidence (run_key, evidence_id, kind, case_id, account_id, amount, read_result, at)"
                    " VALUES (%s, %s, 'APPROVAL', %s, %s, %s, '{}', %s) ON CONFLICT DO NOTHING", run.key,
                    result["evidence_id"], case_id, result["account_id"], result["amount"], now)


def save_freeze_result(run: RunState, case_id: str, action: dict, result: dict) -> None:
    accepted = result["status"] == "ACCEPTED"
    asked = "Freeze" if action["type"] == "REQUEST_FREEZE" else "Confirm"
    bank = (one("SELECT to_bank FROM hops WHERE run_key = %s AND to_account = %s LIMIT 1", run.key, action["account_id"])
            or one("SELECT bank AS to_bank FROM freezes WHERE run_key = %s AND freeze_id = %s",
                   run.key, action["body"].get("freeze_id")) or {}).get("to_bank")
    if accepted and action["type"] == "REQUEST_FREEZE":
        run_sql("INSERT INTO freezes (run_key, freeze_id, case_id, bank, account_id, amount, kind, status, document_id)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, 'ACTIVE', %s) ON CONFLICT DO NOTHING", run.key,
                result["freeze_id"], case_id, bank, action["account_id"], action["amount"], result["kind"],
                action["body"]["basis"])
    elif accepted:
        run_sql("UPDATE freezes SET kind = %s, status = 'ACTIVE', document_id = %s, expires_at = NULL"
                " WHERE run_key = %s AND freeze_id = %s AND status <> 'LAPSED'", result["kind"],
                action["body"]["basis"], run.key, action["body"]["freeze_id"])
    record_step(run.key, case_id, "FREEZE_RESULT", f"{asked} {result['status'].lower()} by {bank}", bank=bank,
                document_id=action["body"]["basis"], evidence=action["body"]["evidence"], ok=accepted,
                reason=f"{asked} request {action['action_id']}", shared_text=f"{asked} {result['status'].lower()}.",
                result=result.get("reason") or result.get("kind"))
    run_sql("UPDATE cases SET frozen_amount = %s WHERE run_key = %s AND case_id = %s",
            frozen_total(run.key, case_id), run.key, case_id)


# --- Closing ---

async def close_when_ready(run: RunState, case_id: str, best: int) -> float | None:
    """A case that holds a freeze stays open until the end, because a rule change may need a new confirm."""
    row, left = run.row(), minutes_left(run.row())
    frozen = frozen_total(run.key, case_id)
    stolen_left = one("SELECT coalesce(sum(amount), 0)::bigint AS total FROM stolen_parts WHERE run_key = %s"
                      " AND case_id = %s", run.key, case_id)["total"]
    busy = any(action["status"] in OPEN_STATUSES for action in case_actions(run.key, case_id))
    stolen = one("SELECT stolen_amount FROM cases WHERE run_key = %s AND case_id = %s", run.key, case_id)["stolen_amount"]

    if best < score.ASK_BAR and not busy and not frozen:
        return await close_case(run, case_id, "REJECTED")
    if not stolen_left and not busy and not frozen:
        return await close_case(run, case_id, "LOST")
    outcome = "RECOVERED" if frozen >= stolen else "PARTIAL" if frozen else \
        "LOST" if best >= score.FREEZE_BAR else "REJECTED"
    if left <= CLOSE_AT:
        return await close_case(run, case_id, outcome)
    if left <= PREPARE_TEXTS_AT:
        await prepare_texts(run, case_id, outcome)
        wait_until = CLOSE_AT
    else:
        wait_until = max(PREPARE_TEXTS_AT, left - LOOK_AGAIN_MINUTES)
    return max(0.5, (left - wait_until) * seconds_per_minute(row))
