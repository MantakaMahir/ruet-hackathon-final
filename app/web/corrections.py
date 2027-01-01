"""An officer marks the decision on one account as wrong, and a later decision shows that it used this.

Only the bank that holds the account, and the admin, can write or read a correction. app/fraud/corrections.py
decides which later account it fits.
"""
from psycopg.types.json import Jsonb

from app.db.connection import Connection, connect
from app.fraud.corrections import objection
from app.types import Row
from app.web.page_data import CITY_TIME, hide_foreign_accounts, is_admin, may_see

SAYS = {"HONEST": "This account is honest", "FREEZE": "This account should have been frozen"}
LONGEST = 300

# The newest decision on an account. Its bank is the bank that holds the account.
DECISIONS = """
    SELECT DISTINCT ON (s.about->>'account_id') s.id, s.bank, s.about FROM steps s
      JOIN case_banks cb ON cb.run_key = s.run_key AND cb.case_id = s.case_id AND cb.bank = s.bank
     WHERE s.run_key = %(run)s AND s.case_id = %(case)s AND s.about IS NOT NULL AND (%(admin)s OR s.bank = %(bank)s)
     ORDER BY s.about->>'account_id', s.id DESC"""


def ids_for(viewer: Row, run_key: str, case_id: str, **more: int | str) -> Row:
    return {"admin": is_admin(viewer), "bank": viewer["bank"], "run": run_key, "case": case_id, **more}


def find_decision(db: Connection, viewer: Row, run_key: str, case_id: str, account_id: str) -> Row | None:
    found = db.execute(DECISIONS, ids_for(viewer, run_key, case_id)).fetchall() if may_see(viewer) else []
    return next((row for row in found if row["about"]["account_id"] == account_id), None)


def may_correct(viewer: Row, run_key: str, case_id: str, account_id: str) -> bool:
    with connect() as db:
        return find_decision(db, viewer, run_key, case_id, account_id) is not None


def errors(verdict: str, why: str) -> dict[str, str]:
    found: dict[str, str] = {}
    if verdict not in SAYS:
        found["verdict"] = "Choose what is wrong."
    if not 1 <= len(why) <= LONGEST:
        found["why"] = f"Write the reason in 1 to {LONGEST} characters."
    return found


def save(viewer: Row, run_key: str, case_id: str, account_id: str, verdict: str, why: str) -> None:
    """One correction in use for each account of a case. A new one replaces the old one."""
    ids = ids_for(viewer, run_key, case_id, account=account_id)
    with connect() as db:
        db.execute("SELECT 1 FROM cases WHERE run_key = %(run)s AND case_id = %(case)s FOR UPDATE", ids)  # two at once
        decision = find_decision(db, viewer, run_key, case_id, account_id)
        if not decision:
            return
        db.execute("UPDATE corrections SET taken_back_at_real = now() WHERE run_key = %(run)s AND case_id = %(case)s"
                   " AND account_id = %(account)s AND taken_back_at_real IS NULL", ids)
        db.execute("INSERT INTO corrections (run_key, case_id, account_id, bank, verdict, why, first_receiver, signs, user_id)"
                   " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                   [run_key, case_id, account_id, decision["bank"], verdict, why, decision["about"]["first_receiver"],
                    Jsonb(decision["about"]["signs"]), viewer["id"]])


def take_back(viewer: Row, run_key: str, case_id: str, correction_id: int) -> bool:
    with connect() as db:
        return db.execute("UPDATE corrections SET taken_back_at_real = now() WHERE id = %(id)s AND run_key = %(run)s"
                          " AND case_id = %(case)s AND taken_back_at_real IS NULL AND (%(admin)s OR bank = %(bank)s)",
                          ids_for(viewer, run_key, case_id, id=correction_id)).rowcount == 1


def for_case(viewer: Row, run_key: str, case_id: str) -> Row:
    """{"open": {step id: the account that can be corrected there}, "used": {step id: the correction it used}}"""
    ids = ids_for(viewer, run_key, case_id)
    with connect() as db:
        made = hide_foreign_accounts(db, viewer, {row["account_id"]: show(row) for row in db.execute(
            "SELECT c.*, u.email, u.role FROM corrections c LEFT JOIN users u ON u.id = c.user_id"
            " WHERE c.run_key = %(run)s AND c.case_id = %(case)s AND c.taken_back_at_real IS NULL"
            "   AND (%(admin)s OR c.bank = %(bank)s)", ids).fetchall()})
        # The worker writes the same doubt at its next look. A closed case gets no next look, so the page adds it.
        decisions = {row["id"]: {"account_id": row["about"]["account_id"], "correction": made.get(row["about"]["account_id"])}
                     for row in db.execute(DECISIONS, ids).fetchall()}
        used = {row["step_id"]: show(row) for row in db.execute(
            """SELECT s.id AS step_id, s.about->'followed' AS followed, c.*, u.email, u.role, r.city_run_id,
                      (c.run_key, c.case_id) <> (s.run_key, s.case_id) AND (%(admin)s OR EXISTS (
                          SELECT 1 FROM case_banks cb
                           WHERE cb.run_key = c.run_key AND cb.case_id = c.case_id AND cb.bank = %(bank)s)) AS may_open
                 FROM steps s JOIN corrections c ON c.id = (s.about->>'correction_id')::bigint
                 JOIN runs r ON r.run_key = c.run_key LEFT JOIN users u ON u.id = c.user_id
                WHERE s.run_key = %(run)s AND s.case_id = %(case)s AND (%(admin)s OR s.bank = %(bank)s)
                  AND (%(admin)s OR c.bank = %(bank)s)""", ids).fetchall()}
        doubts = [objection(account, correction["verdict"]) for account, correction in made.items()]
        return {"doubts": doubts, "open": decisions, "used": hide_foreign_accounts(db, viewer, used)}


def show(row: Row) -> Row:
    admin = row["role"] == "ADMIN"
    return {"id": row["id"], "who": f"The admin, for {row['bank']}," if admin else f"An officer of {row['bank']}",
            "email": None if admin else row["email"], "verdict": row["verdict"], "says": SAYS[row["verdict"]], "why": row["why"],
            "at": row["made_at_real"].astimezone(CITY_TIME).strftime("%d %b, %H:%M"),
            "taken_back": row["taken_back_at_real"] is not None,
            "run_key": row["run_key"], "case_id": row["case_id"], "run_id": row.get("city_run_id"),
            "may_open": row.get("may_open"), "followed": row.get("followed")}
