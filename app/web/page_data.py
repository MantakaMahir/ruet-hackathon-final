"""Reads the real tables and returns what each screen may show.

Every bank filter is here, never in a template. `viewer` is the signed-in user:
{"id", "email", "role", "bank", "approved", "bank_status"}.
"""

import json
import re
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from typing import Any, LiteralString
from zoneinfo import ZoneInfo

from app.db.connection import Connection, connect
from app.fraud.rules import TRUSTED_ISSUERS
from app.private_logs import mask as hide_phones
from app.types import Row

CITY_TIME = ZoneInfo("Asia/Dhaka")
LIBRARY = Path(__file__).resolve().parents[1] / "fraud" / "data" / "library.json"
HIDDEN_REASON = "This step used another bank's records, so the details stay with that bank."

# What we can ask a customer, as a question.
QUESTIONS = {
    "TRANSACTION_ID": "What is the id of the transfer?",
    "AMOUNT_AND_TIME": "How much money was it, and when?",
    "RECIPIENT": "Who did the money go to?",
    "PAYMENT_PROOF": "Can you send a receipt, or a photo of the SMS?",
    "ONE_TIME_CODE": "What is the one-time code we sent to the phone of the account?",
    "RECENT_ACTIVITY": "What happened on the account recently?",
    "POLICE_REPORT": "Can you send the police report?",
    "HOW_IT_HAPPENED": "How did it happen?",
    "SOURCE_OF_MONEY": "Where did the money in the account come from?",
}

# A result that is only a code, as a sentence. plain() handles all other codes.
RESULTS = {
    "AVAILABLE": "The customer answered", "LATER": "The customer will look for it and answer later",
    "NONE": "The customer could not answer", "WAITING": "Waiting for the bank", "UNKNOWN": "No answer yet",
    "ONE_REQUEST": "One request is enough", "SPLIT": "It takes several smaller requests",
    "APPROVAL_FIRST": "The bank must approve it first", "NOT_ALLOWED": "The rule does not allow it",
    "BASIS_INVALID": "That rule does not allow this, or is not in force",
    "EVIDENCE_MISSING": "The bank needs other evidence", "POLICE_REPORT_REQUIRED": "The bank needs a police report",
    "OVER_LIMIT": "More than the bank allows in one request", "WRONG_CHANNEL": "Sent through the wrong channel",
    "DUPLICATE_REQUEST": "The bank already has a request for this account",
    "INSUFFICIENT_BALANCE": "The account does not have that much unfrozen money",
    "FREEZE_ENDED": "The freeze had already ended",
}
OTHER_VICTIM = "Another separate victim paid the same receiver"  # the words of app/fraud/score.py
CODE = re.compile(r"\b(?:[A-Z]+(?:_[A-Z]+)+|RECOVERED|PARTIAL|LOST|REJECTED|DUPLICATE|RELEASED|UNCLEAR|DISPUTE|TRICKED"
                  r"|UNAUTHORISED|UNKNOWN|STATEMENT|APPROVAL)\b")


# --- Who may see what ----------------------------------------------------------------------

def is_admin(viewer: Row) -> bool:
    return viewer["role"] == "ADMIN" and bool(viewer["approved"])


def may_see(viewer: Row) -> bool:
    """A waiting or suspended officer sees nothing at all."""
    if is_admin(viewer):
        return True
    return (viewer["role"] == "OFFICER" and bool(viewer["bank"]) and bool(viewer["approved"])
            and viewer["bank_status"] == "APPROVED")


def mask(account: str) -> str:
    """DW-104434 becomes DW-***34. Short ids lose everything but the prefix."""
    if not account or account == "CASH":
        return account
    prefix, dash, rest = account.partition("-")
    if not dash:
        prefix, rest = "", account
    return prefix + dash + "***" + (rest[-2:] if len(rest) >= 5 else "")


# An account, transfer or other id, also with a Bangla ending right behind it.
ID = re.compile(r"(?<![A-Z0-9])([A-Z]{1,3})-\d{3,}", re.I)


def hide_ids(text: str | None) -> str | None:
    """Hide account ids, transfer ids and phone numbers inside another bank's step."""
    if not text:
        return text
    return hide_phones(ID.sub(lambda found: mask(found.group()), text))


def show_account(viewer: Row, account: str, bank: str) -> str:
    return account if is_admin(viewer) or bank == viewer["bank"] else mask(account)


def known_ids(db: Connection, viewer: Row) -> tuple[set[str], set[str], set[str]]:
    """What the records say about ids, in capitals: (accounts to show in full, accounts to hide, prefixes of ids
    that are no account, such as transfers). Two banks may use the same prefix, so a prefix alone shows no account."""
    bank = {"bank": viewer["bank"]}
    accounts: Row = {}
    for row in db.execute(
            """SELECT upper(id) AS id, bank FROM (
                   SELECT from_account AS id, from_bank AS bank FROM hops UNION SELECT to_account, to_bank FROM hops
                   UNION SELECT account_id, bank FROM freezes
                   UNION SELECT about->>'account_id', bank FROM steps WHERE about IS NOT NULL) AS known
                WHERE id NOT IN ('', 'CASH')""").fetchall():
        accounts.setdefault(row["id"], set()).add(row["bank"])
    own = {account for account, banks in accounts.items() if banks - {None} == {viewer["bank"]}}
    hidden = accounts.keys() - own
    hidden_prefixes = {account.partition("-")[0] for account in hidden}
    own_prefixes = {account.partition("-")[0] for account in own} - hidden_prefixes
    # The login of the bank's own customers names their accounts, perhaps one at another bank too.
    own |= {row["id"] for row in db.execute(
        "SELECT DISTINCT upper(jsonb_path_query(read_result, '$.accounts[*]') #>> '{}') AS id FROM messages"
        " WHERE bank = %(bank)s", bank).fetchall() if row["id"] and row["id"].partition("-")[0] in own_prefixes}
    others = {row["prefix"] for row in db.execute(
        """SELECT DISTINCT upper(split_part(id, '-', 1)) AS prefix FROM (
               SELECT transfer_ref AS id FROM hops UNION ALL SELECT freeze_id FROM freezes
               UNION ALL SELECT case_id FROM cases UNION ALL SELECT city_run_id FROM runs
               UNION ALL SELECT message_id FROM messages UNION ALL SELECT evidence_id FROM evidence
               UNION ALL SELECT action_id FROM actions) AS known""").fetchall()}
    return own, hidden, others - hidden_prefixes - own_prefixes


def hide_foreign_accounts(db: Connection, viewer: Row, shown: Any) -> Any:
    """The last step for everything an officer gets: no text may name another bank's account in full.
    An id that we know nothing about stays hidden too."""
    if is_admin(viewer):
        return shown
    own, hidden, others = known_ids(db, viewer)
    # Accounts that do not look like an ID, such as a short one. The longest comes first, so none is cut.
    unusual = sorted((re.escape(account) for account in hidden if not ID.fullmatch(account)), key=len, reverse=True)
    unusual_id = re.compile(rf"(?<![A-Z0-9])(?:{'|'.join(unusual)})(?![A-Z0-9])", re.I)

    def hide(value: Any) -> Any:
        if isinstance(value, dict):
            return {key: hide(part) for key, part in value.items()}
        if isinstance(value, list):
            return [hide(part) for part in value]
        if isinstance(value, str):
            if unusual:
                value = unusual_id.sub(lambda found: mask(found.group()), value)
            return ID.sub(lambda found: found.group() if found.group().upper() in own or found[1].upper() in others
                          else mask(found.group()), value)
        return value
    return hide(shown)


def plain(text: str | None) -> str | None:
    """Our own texts without codes: "Closed as RELEASE_REFUSED" becomes "Closed as release refused"."""
    if not text:
        return text
    if re.fullmatch(r"[A-Z_]+", text):
        return RESULTS.get(text) or words(text)
    return CODE.sub(lambda found: words(found.group()).lower(), text)


def clock(moment: datetime | None) -> str | None:
    return moment.astimezone(CITY_TIME).strftime("%H:%M") if moment else None


# --- Cases ---------------------------------------------------------------------------------

# One row per call, so a call that matches both ways is counted once.
CASE_COST = """
    (SELECT COALESCE(SUM(l.cost_usd), 0) FROM llm_calls l
      WHERE l.run_key = c.run_key
        AND (l.case_id = c.case_id OR l.message_id IN
             (SELECT m.message_id FROM messages m
               WHERE m.run_key = c.run_key AND m.case_id = c.case_id)))
"""

# Every run starts again at K-1, so a case is only clear together with its run.
RUN_ID = "(SELECT city_run_id FROM runs r WHERE r.run_key = c.run_key)"
RUN_OVER = "(SELECT status = 'ENDED' FROM runs r WHERE r.run_key = c.run_key)"

CASES_ADMIN = f"SELECT c.*, 'ADMIN' AS role, {CASE_COST} AS cost, {RUN_ID} AS run_id, {RUN_OVER} AS run_over FROM cases c WHERE true"
CASES_BANK = f"""
    SELECT c.*, cb.role, {CASE_COST} AS cost, {RUN_ID} AS run_id, {RUN_OVER} AS run_over FROM cases c
      JOIN case_banks cb ON cb.run_key = c.run_key AND cb.case_id = c.case_id
     WHERE cb.bank = %(bank)s
"""


def cases_for(viewer: Row) -> LiteralString:
    return CASES_ADMIN if is_admin(viewer) else CASES_BANK


def closed(row: Row, field: str) -> str | None:
    """The worker saves the result and the texts a minute before it closes the case. Until then, they are not final."""
    return row[field] if row["status"] == "CLOSED" else None


def case_summary(row: Row) -> Row:
    on_path = row["role"] == "ON_PATH"
    outcome = closed(row, "outcome")
    return {
        "run_key": row["run_key"],
        "run_id": row["run_id"],
        "case_id": row["case_id"],
        "opened_at": clock(row["opened_at"]),
        "status": row["status"],
        "outcome": outcome,
        # Not a theft, or a theft that another case already counts: the amount is what was reported, not a loss.
        "only_reported": outcome in ("REJECTED", "DUPLICATE"),
        "victim_bank": row["victim_bank"],
        "stolen_amount": row["stolen_amount"],
        "frozen_amount": row["frozen_amount"],
        "urgent": row["urgent"] and not row["run_over"],
        "run_over": row["run_over"],
        "unsure": row["unsure"],
        "unsure_reason": None if on_path else row["unsure_reason"],
        "llm_cost_usd": float(row["cost"]),
    }


def list_cases(viewer: Row) -> list[Row]:
    """The run that plays now first. In it, open cases, then urgent, then unsure, then newest."""
    if not may_see(viewer):
        return []
    with connect() as db:
        rows = db.execute(
            cases_for(viewer) + """
             ORDER BY run_over, c.status = 'CLOSED', c.urgent DESC, c.unsure DESC, c.opened_at DESC NULLS LAST""",
            {"bank": viewer["bank"]},
        ).fetchall()
        linked = {(row["run_key"], row["case_id"]) for row in db.execute(
            f"WITH seen AS ({seen_arrivals(viewer)}), own AS ({own_accounts(viewer)}) SELECT DISTINCT own.run_key, own.case_id FROM own"
            " JOIN seen other USING (run_key, to_account) WHERE own.case_id <> other.case_id", {"bank": viewer["bank"]})}
        return hide_foreign_accounts(db, viewer, [
            {**case_summary(row), "linked": (row["run_key"], row["case_id"]) in linked} for row in rows])


def get_case(viewer: Row, run_key: str, case_id: str) -> Row | None:
    """One case, or None. None also means "not your bank's case", so the page says 404."""
    if not may_see(viewer):
        return None
    ids = {"bank": viewer["bank"], "run": run_key, "case": case_id}
    with connect() as db:
        row = db.execute(
            cases_for(viewer) + " AND c.run_key = %(run)s AND c.case_id = %(case)s", ids
        ).fetchone()
        if row is None:
            return None
        role = row["role"]
        hops = case_hops(db, viewer, role, ids)
        freezes = case_freezes(db, viewer, role, ids, hops)
        case = case_summary(row)
        case.update(
            your_role=role,
            hidden_note=hidden_note(row["victim_bank"], role, {hop["to_bank"] for hop in hops} - {viewer["bank"], "CASH", None}),
            confidence=row["confidence"],
            messages=[] if role == "ON_PATH" else case_messages(db, viewer, ids),
            message_to_caller=None if role == "ON_PATH" else closed(row, "message_to_caller"),
            report_to_bank=None if role == "ON_PATH" else plain(closed(row, "report_to_bank")),
            steps=case_steps(db, viewer, role, ids),
            hops=[show_hop(viewer, hop) for hop in hops],
            freezes=[show_freeze(viewer, freeze) for freeze in freezes],
            money_map=None if case["only_reported"] else money_map(viewer, role, hops, freezes),
            linked_cases=linked_cases(db, viewer, ids),
        )
        # Another victim whose case this bank may not open. We say so only if a step above already told the bank.
        case["hidden_link"] = not case["linked_cases"] and any(
            point["why"] == OTHER_VICTIM for step in case["steps"] for point in step["points"])
        return hide_foreign_accounts(db, viewer, case)


def hidden_note(victim_bank: str, role: str, other_banks: set[str]) -> str | None:
    """What an officer does not see here, and why. None for the admin, and if the money reached no other bank."""
    if role == "VICTIM" and other_banks:
        return (f"The money reached {', '.join(sorted(other_banks))}. The owners, balances, full account numbers and points "
                "of those accounts are hidden, because they are not your customers. You see each transfer of the stolen money, "
                "each freeze, and the rule behind it.")
    if role != "ON_PATH":
        return None
    return (f"The customer belongs to {victim_bank or 'another bank'}. Their name, phone, message, files "
            "and balance are hidden, and so are the full report and the account numbers at other banks. "
            "You see what you need to trust the freeze and follow the money through your own bank.")


def case_messages(db: Connection, viewer: Row, ids: Row) -> list[Row]:
    """Messages on this case, only from the viewer's own customers."""
    messages = db.execute(
        "SELECT * FROM messages WHERE run_key = %(run)s AND case_id = %(case)s"
        + ("" if is_admin(viewer) else " AND bank = %(bank)s") + " ORDER BY at, message_id", ids
    ).fetchall()
    files = db.execute(
        "SELECT * FROM evidence WHERE run_key = %(run)s AND kind = 'FILE' AND message_id = ANY(%(messages)s)"
        " ORDER BY at, evidence_id", {**ids, "messages": [m["message_id"] for m in messages]}
    ).fetchall()
    # Without a message id, the city asked the first caller of the case.
    asked = db.execute(
        """WITH first AS (SELECT message_id FROM messages WHERE run_key = %(run)s AND case_id = %(case)s
                           ORDER BY at, message_id LIMIT 1)
           SELECT coalesce(a.body->>'message_id', first.message_id) AS message_id, a.body->>'info' AS info,
                  a.result->>'status' AS status, said.evidence_id, said.read_result->>'text' AS text
             FROM actions a CROSS JOIN first
             LEFT JOIN evidence said ON said.run_key = a.run_key AND said.case_id = a.case_id
                  AND said.kind = 'STATEMENT' AND said.read_result->>'info' = a.body->>'info'
                  AND coalesce(said.message_id, first.message_id) = coalesce(a.body->>'message_id', first.message_id)
            WHERE a.run_key = %(run)s AND a.case_id = %(case)s AND a.type = 'ASK_CALLER'
            ORDER BY a.sent_at, a.key""", ids
    ).fetchall()
    return [{
        "at": clock(message["at"]),
        "text": message["text"],
        "files": [show_file(f) for f in files if f["message_id"] == message["message_id"]],
        "questions": [show_question(q) for q in asked if q["message_id"] == message["message_id"]],
        "reply": message["reply_text"],
    } for message in messages]


def show_question(row: dict[str, str]) -> Row:
    """What we asked and what the customer said. A one-time code is never shown."""
    secret = row["info"] == "ONE_TIME_CODE"
    if row["evidence_id"]:
        note = "The customer gave a code. We never show it." if secret else "The customer sent a file."
    else:
        note = f"{RESULTS.get(row['status'], 'No answer yet')}."
    return {"question": QUESTIONS.get(row["info"]) or words(row["info"]),
            "answer": None if secret else row["text"] or None, "note": note}


def show_file(row: Row) -> Row:
    """read_result is {"name", "read": what the AI read, "matches_records"}. The last two come later."""
    saved = row["read_result"] or {}
    read = saved.get("read") or {}
    amount = f"{read['amount']:,} Tk" if read.get("amount") else None
    says = [words(read.get("file_kind")), amount, read.get("date_text"), *read.get("transfer_ids", [])]
    return {"name": saved.get("name") or row["evidence_id"],
            "what_it_says": ", ".join(part for part in says if part) or "Not read yet",
            "matches_records": saved.get("matches_records")}


def case_steps(db: Connection, viewer: Row, role: str, ids: Row) -> list[Row]:
    rows = db.execute(
        "SELECT * FROM steps WHERE run_key = %(run)s AND case_id = %(case)s ORDER BY at, id", ids
    ).fetchall()
    return [show_step(viewer, role, row) for row in rows]


def show_step(viewer: Row, role: str, row: Row) -> Row:
    """The full step for the bank whose records it used. The short shared text for the others."""
    own = (is_admin(viewer) or row["bank"] == viewer["bank"]
           or (row["bank"] is None and role == "VICTIM"))
    return {
        "id": row["id"],
        "at": clock(row["at"]),
        "title": plain(row["title"] if own else hide_ids(row["title"])),
        "reason": plain(row["reason"] if own else hide_ids(row["shared_text"]) or HIDDEN_REASON),
        "document_id": row["document_id"],
        "evidence": row["evidence"] if own else [],
        "confidence": row["confidence"],
        "points": row["points"] if own else [],
        "unsure_about": row["unsure_about"] if own else None,
        "result": f"{int(row['result']):+d} points" if row["type"] == "REVIEW" and row["result"]
                  else plain(row["result"] if own else hide_ids(row["result"])),
        "ok": row["ok"],
    }


def case_hops(db: Connection, viewer: Row, role: str, ids: Row) -> list[Row]:
    """The money path. A bank on the path sees only the transfers that touch it."""
    only_own = " AND (from_bank = %(bank)s OR to_bank = %(bank)s)" if role == "ON_PATH" else ""
    return db.execute(
        "SELECT * FROM hops WHERE run_key = %(run)s AND case_id = %(case)s" + only_own
        + " ORDER BY hop, at, transfer_ref", ids
    ).fetchall()


def show_hop(viewer: Row, hop: Row) -> Row:
    return {
        "from": show_account(viewer, hop["from_account"], hop["from_bank"]), "from_bank": hop["from_bank"],
        "to": show_account(viewer, hop["to_account"], hop["to_bank"]), "to_bank": hop["to_bank"],
        "amount": hop["amount"], "stolen_amount": hop["stolen_amount"], "at": clock(hop["at"]),
    }


def case_freezes(db: Connection, viewer: Row, role: str, ids: Row, hops: list[Row]) -> list[Row]:
    """A bank on the path sees its own freezes, and those on accounts in the hops it can see."""
    rows = db.execute(
        "SELECT * FROM freezes WHERE run_key = %(run)s AND case_id = %(case)s ORDER BY bank, freeze_id", ids
    ).fetchall()
    if role == "ON_PATH":
        visible = {hop["from_account"] for hop in hops} | {hop["to_account"] for hop in hops}
        rows = [f for f in rows if f["bank"] == viewer["bank"] or f["account_id"] in visible]
    return rows


def show_freeze(viewer: Row, f: Row) -> Row:
    return {
        "bank": f["bank"], "account": show_account(viewer, f["account_id"], f["bank"]),
        "amount": f["amount"], "kind": f["kind"], "status": f["status"], "expires_at": clock(f["expires_at"]),
    }


BOX, GAP, ROW, HEAD = 168, 136, 82, 30  # sizes of the money map: box width, space for an arrow, box height, heading


def money_map(viewer: Row, role: str, hops: list[Row], freezes: list[Row]) -> Row | None:
    """Where each box and arrow of the money map goes, or None without hops. One column per step of the trail.

    It draws only the hops and freezes the viewer already gets in the lists. A bank on the path does not
    learn how many steps came before, because the columns are counted from its own first transfer."""
    if not hops:
        return None
    steps = {step: n for n, step in enumerate(sorted({h["hop"] - 1 for h in hops} | {h["hop"] for h in hops}))}
    columns, arrows = [{} for _ in steps], {}
    for hop in hops:
        ends: list[tuple[int, str]] = []
        for end, step in ("from", steps[hop["hop"] - 1]), ("to", steps[hop["hop"]]):
            account, bank = hop[f"{end}_account"], hop[f"{end}_bank"]
            columns[step].setdefault(account, {"bank": bank, "account": show_account(viewer, account, bank),
                                               "cash": account == "CASH", "in": [], "out": 0})
            ends.append((step, account))
        arrow = arrows.setdefault(tuple(ends), {"amount": 0, "payments": 0})
        arrow["amount"] += hop["stolen_amount"]
        arrow["payments"] += 1
    for (start, end), arrow in arrows.items():
        columns[start[0]][start[1]]["out"] += arrow["amount"]
        columns[end[0]][end[1]]["in"].append((start, arrow))

    # A box stands near the boxes its money came from, so few arrows cross.
    for step, column in enumerate(columns):
        rows = {account: n for n, account in enumerate(columns[step - 1])} if step else {}
        near = {account: sum(rows[start[1]] for start, _ in box["in"]) / len(box["in"]) if box["in"] else 0
                for account, box in column.items()}
        columns[step] = dict(sorted(column.items(), key=lambda item: near[item[0]]))
        for box in column.values():
            box["height"] = max(ROW, 26 * (len(box["in"]) + 1))
    height = max(sum(box["height"] + 18 for box in column.values()) for column in columns) - 18
    for step, column in enumerate(columns):
        y = HEAD + (height + 18 - sum(box["height"] + 18 for box in column.values())) // 2
        for account, box in column.items():
            box["x"], box["y"] = step * (BOX + GAP) + 2, y
            y += box["height"] + 18
            box["frozen"] = sum(f["amount"] for f in freezes
                                if f["account_id"] == account and f["status"] in ("ACTIVE", "UNDER_REVIEW"))
            # Money can reach one account at two steps. The last box shows its freeze.
            box["again"] = next((n for n in range(len(columns) - 1, step, -1) if account in columns[n]), None)
    for (start, end), arrow in arrows.items():
        source, target = columns[start[0]][start[1]], columns[end[0]][end[1]]
        place = sorted(target["in"], key=lambda item: columns[item[0][0]][item[0][1]]["y"]).index((start, arrow))
        arrow.update(
            x1=source["x"] + BOX, y1=source["y"] + source["height"] // 2, x2=target["x"],
            y2=target["y"] + target["height"] * (place + 1) // (len(target["in"]) + 1), cash=target["cash"],
            text=f"{source['bank'] or 'an unknown bank'} {source['account'] or ''} to "
                 + ("cash" if target["cash"] else f"{target['bank'] or 'an unknown bank'} {target['account'] or ''}"))
    for box in (box for column in columns for box in column.values()):
        box["got"] = sum(arrow["amount"] for _, arrow in box.pop("in"))
    return {
        "width": len(columns) * (BOX + GAP) - GAP + 4, "height": HEAD + height + 2, "box": BOX,
        "headings": ["Came from" if role == "ON_PATH" else "Stolen from",
                     *(f"Step {n}" for n in range(1, len(columns)))],
        "columns": [list(column.values()) for column in columns], "arrows": list(arrows.values()),
    }


def seen_arrivals(viewer: Row) -> LiteralString:
    """SQL: stolen money arriving at an account, in every case where the viewer may see that transfer.
    The same rule as in case_hops()."""
    if is_admin(viewer):
        return "SELECT h.* FROM hops h WHERE h.to_account <> 'CASH'"
    return """SELECT h.* FROM hops h
                JOIN case_banks cb ON cb.run_key = h.run_key AND cb.case_id = h.case_id AND cb.bank = %(bank)s
               WHERE h.to_account <> 'CASH' AND (cb.role = 'VICTIM' OR cb.bank IN (h.from_bank, h.to_bank))"""


def own_accounts(viewer: Row) -> LiteralString:
    """SQL, after `seen`: the accounts of each case. A request to lift a freeze has no hops, so its message names them."""
    return ("SELECT run_key, case_id, to_account FROM seen"
            " UNION SELECT run_key, case_id, jsonb_array_elements_text(read_result->'accounts') FROM messages WHERE case_id IS NOT NULL"
            + ("" if is_admin(viewer) else " AND bank = %(bank)s"))


def linked_cases(db: Connection, viewer: Row, ids: Row) -> list[Row]:
    """Other cases in this run whose stolen money reached the same account. The viewer must be allowed to open
    the other case, and to see the money arrive in both. Otherwise a link would tell a bank something new."""
    rows = db.execute(
        f"WITH seen AS ({seen_arrivals(viewer)}), own AS ({own_accounts(viewer)})"
        " SELECT other.case_id, c.victim_bank, other.to_account, other.to_bank, SUM(other.stolen_amount)::bigint AS amount"
        "   FROM seen other JOIN cases c USING (run_key, case_id)"
        "  WHERE other.run_key = %(run)s AND other.case_id <> %(case)s AND other.to_account IN ("
        "        SELECT to_account FROM own WHERE run_key = %(run)s AND case_id = %(case)s)"
        "  GROUP BY 1, 2, 3, 4 ORDER BY 1, 3", ids
    ).fetchall()
    return [{"case_id": row["case_id"], "victim_bank": row["victim_bank"], "amount": row["amount"],
             "account": show_account(viewer, row["to_account"], row["to_bank"]), "bank": row["to_bank"]}
            for row in rows]


# --- Messages ------------------------------------------------------------------------------

def list_messages(viewer: Row) -> list[Row]:
    """Every message and what its writer got from us, also those without a case. Own customers only.

    A case has one closing text, and the city does not say if each of its writers gets it. An owner who got the
    result alone has it as the reply.
    As on the case page, only the bank of the customer who lost the money may read the closing text."""
    if not may_see(viewer):
        return []
    with connect() as db:
        rows = db.execute(
            """SELECT m.*, (SELECT COALESCE(SUM(l.cost_usd), 0) FROM llm_calls l
                             WHERE l.run_key = m.run_key AND l.message_id = m.message_id) AS cost,
                      c.message_to_caller AS final
                 FROM messages m LEFT JOIN cases c ON c.run_key = m.run_key AND c.case_id = m.case_id
                      AND c.status = 'CLOSED'"""
            + ("" if is_admin(viewer) else """
                      AND EXISTS (SELECT 1 FROM case_banks cb WHERE cb.run_key = c.run_key AND cb.case_id = c.case_id
                                     AND cb.bank = %(bank)s AND cb.role = 'VICTIM')
                WHERE m.bank = %(bank)s""")
            + " ORDER BY m.at DESC NULLS LAST, m.message_id DESC LIMIT 300", {"bank": viewer["bank"]}
        ).fetchall()
        return hide_foreign_accounts(db, viewer, [{
            "at": clock(m["at"]), "bank": m["bank"], "text": m["text"], "reply": m["reply_text"], "final": m["final"],
            "reply_status": m["reply_status"], "reason": m["reply_reason"], "sources": m["reply_sources"] or [],
            "run_key": m["run_key"], "case_id": m["case_id"], "llm_cost_usd": float(m["cost"]),
        } for m in rows])


# --- Admin ---------------------------------------------------------------------------------

NEXT_STEP = {
    "UNKNOWN": "Checking before retry",
    "FAILED": "Stopped. The rest of the case continues",
    "WAITING": "Solved: the bank has our request now",
    "DONE": "Solved on a later try",
}


NO_CASE_COST = {
    "read_document": "Reading bank documents",
    "read_message": "Reading messages without a case",
    "answer_question": "Answering questions",
}
RUN_AND_CASE = "(SELECT concat_ws(', ', r.city_run_id, c.case_id) FROM runs r WHERE r.run_key = c.run_key)"


def short_error(text: str) -> str:
    """The first line, without phone numbers. A database error quotes the whole row in its other lines."""
    line = hide_phones(text).partition("\n")[0]
    return line if len(line) <= 120 else line[:119] + "…"


def admin_overview() -> Row:
    """Activity across all banks. The route lets only the admin call this."""
    with connect() as db:
        banks = db.execute(
            """SELECT b.bank, b.status,
                      (SELECT count(*) FROM case_banks cb JOIN cases c USING (run_key, case_id)
                        WHERE cb.bank = b.bank AND c.status <> 'CLOSED') AS open_cases
                 FROM banks b ORDER BY b.bank"""
        ).fetchall()
        users = db.execute(
            "SELECT id, email, bank, approved FROM users WHERE role = 'OFFICER' ORDER BY approved, id"
        ).fetchall()
        activity = db.execute(
            f"SELECT at, bank, {RUN_AND_CASE} AS case_id, title, ok FROM steps c ORDER BY id DESC LIMIT 40"
        ).fetchall()
        actions = db.execute(
            f"""SELECT a.sent_at AS at, {RUN_AND_CASE} AS case_id, a.type, a.status, a.error,
                      COALESCE((SELECT h.to_bank FROM hops h WHERE h.run_key = a.run_key
                                   AND h.to_account = a.account_id LIMIT 1), c.victim_bank) AS bank
                 FROM actions a LEFT JOIN cases c ON c.run_key = a.run_key AND c.case_id = a.case_id
                WHERE a.status IN ('FAILED', 'UNKNOWN') OR a.error IS NOT NULL
                ORDER BY a.sent_at DESC NULLS LAST LIMIT 40"""
        ).fetchall()
        jobs = db.execute(
            f"""SELECT j.due_at_real, {RUN_AND_CASE} AS case_id, j.kind, j.status, j.last_error, c.victim_bank AS bank
                 FROM jobs j LEFT JOIN cases c ON c.run_key = j.run_key AND c.case_id = j.case_id
                WHERE j.last_error IS NOT NULL ORDER BY j.due_at_real DESC LIMIT 40"""
        ).fetchall()
        events = db.execute(
            "SELECT at, kind, error, processed_at_real FROM events WHERE error IS NOT NULL"
            " ORDER BY received_at_real DESC LIMIT 40"
        ).fetchall()
        calls = db.execute(
            f"SELECT at_real, {RUN_AND_CASE} AS case_id, purpose FROM llm_calls c WHERE NOT ok ORDER BY id DESC LIMIT 40"
        ).fetchall()
        total = db.execute("SELECT COALESCE(SUM(cost_usd), 0) AS total, count(*) FILTER (WHERE cost_usd IS NULL) AS no_price"
                           " FROM llm_calls").fetchone()
        no_case = db.execute(
            """SELECT purpose, COALESCE(SUM(cost_usd), 0) AS cost FROM llm_calls l
                WHERE case_id IS NULL AND NOT EXISTS (SELECT 1 FROM messages m WHERE m.run_key = l.run_key
                                                         AND m.message_id = l.message_id AND m.case_id IS NOT NULL)
                GROUP BY purpose ORDER BY cost DESC, purpose"""
        ).fetchall()

    failures = [{
        "at": clock(a["at"]), "bank": a["bank"], "case_id": a["case_id"],
        "what": f"{words(a['type'])}: {short_error(a['error'] or 'no answer from the bank')}",
        "next": NEXT_STEP.get(a["status"], "Trying again"),
    } for a in actions]
    failures += [{
        "at": f"{clock(j['due_at_real'])} real time", "bank": j["bank"], "case_id": j["case_id"],
        "what": f"{words(j['kind'])}: {short_error(j['last_error'])}",
        "next": NEXT_STEP.get(j["status"], "Trying again"),
    } for j in jobs]
    failures += [{
        "at": clock(e["at"]), "bank": None, "case_id": None, "what": f"{words(e['kind'])} event: {short_error(e['error'])}",
        "next": NEXT_STEP["FAILED"] if e["processed_at_real"] else "Trying again",
    } for e in events]
    failures += [{
        "at": f"{clock(call['at_real'])} real time", "bank": None, "case_id": call["case_id"],
        "what": f"AI, {words(call['purpose']).lower()}: no usable answer", "next": "Went on without the AI: our own rules and texts",
    } for call in calls]

    return {
        "banks": banks,
        "users": users,
        "activity": [{**step, "title": plain(step["title"]), "at": clock(step["at"])} for step in activity],
        "failures": failures,
        "llm_cost_usd_total": float(total["total"] if total else 0),
        "llm_calls_without_price": total["no_price"] if total else 0,
        "llm_cost_without_case": [{"what": NO_CASE_COST.get(row["purpose"]) or words(row["purpose"]), "usd": float(row["cost"])}
                                  for row in no_case],
    }


def words(code: str | None) -> str:
    """REQUEST_FREEZE becomes "Request freeze"."""
    return (code or "").replace("_", " ").capitalize()


# --- Notices and documents -----------------------------------------------------------------

def list_notices(viewer: Row) -> list[Row]:
    """The bank's own notices. The admin has no bank, so no notices."""
    if not may_see(viewer) or is_admin(viewer):
        return []
    with connect() as db:
        rows = db.execute(
            "SELECT id, title, body, updated_at_real FROM notices WHERE bank = %s ORDER BY updated_at_real DESC",
            [viewer["bank"]],
        ).fetchall()
    return [{"id": n["id"], "title": n["title"], "body": n["body"],
             "updated_at": n["updated_at_real"].astimezone(CITY_TIME).strftime("%d %b, %H:%M")} for n in rows]


@lru_cache(maxsize=1)
def library() -> list[Row]:
    return json.loads(LIBRARY.read_text(encoding="utf-8"))


def all_documents() -> list[Row]:
    """The library plus the rule changes of the newest run, each marked in force or not."""
    documents = {d["id"]: {**d, "withdrawn": False} for d in library()}
    with connect() as db:
        run = db.execute("SELECT run_key, clock_city FROM runs ORDER BY created_at_real DESC LIMIT 1").fetchone()
        changes = db.execute(
            "SELECT payload FROM events WHERE run_key = %s AND kind = 'RULE_CHANGE' ORDER BY n", [run["run_key"]]
        ).fetchall() if run else []
    for change in (row["payload"] for row in changes):
        if change.get("withdrawn") in documents:
            documents[change["withdrawn"]]["withdrawn"] = True
        new = change.get("document")
        if new:
            documents[new["id"]] = {**new, "text": new.get("body"), "withdrawn": False}

    now = (run["clock_city"] if run else None) or datetime.now(timezone.utc)
    today = now.astimezone(CITY_TIME).date().isoformat()
    started = [d for d in documents.values() if d["effective"] <= today and d["issuer"] in TRUSTED_ISSUERS]
    replaced = {d["replaces"] for d in started if d.get("replaces")}
    for document in documents.values():
        document["in_force"] = (document in started and not document["withdrawn"]
                                and document["id"] not in replaced)
    return sorted(documents.values(), key=lambda d: (d["issuer"], d["id"]))


def list_documents(viewer: Row) -> list[Row]:
    if not may_see(viewer):
        return []
    return [{"document_id": d["id"], "issuer": d["issuer"], "title": d["title"],
             "effective": d["effective"], "in_force": d["in_force"]} for d in all_documents()]


def get_document(viewer: Row, document_id: str) -> Row | None:
    """One document with its text, for reading. None if there is no such document."""
    if not may_see(viewer):
        return None
    for d in all_documents():
        if d["id"] == document_id:
            return {"document_id": d["id"], "issuer": d["issuer"], "title": d["title"],
                    "effective": d["effective"], "in_force": d["in_force"],
                    "text": re.sub(r"\*\*|^#+ ", "", d.get("text") or "", flags=re.M)}
    return None
