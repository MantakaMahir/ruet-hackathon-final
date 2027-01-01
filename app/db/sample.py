"""SAMPLE DATA, made up, to look at the screens before real cases arrive. Run by hand only.

    python -m app.db.sample           load it (again)
    python -m app.db.sample remove    remove it
"""

import sys

from psycopg import sql
from psycopg.types.json import Jsonb

from app.db.connection import Connection, connect
from app.types import Row

RUN = "SAMPLE"  # the screens show a SAMPLE DATA label for this run
NOTICE = "SAMPLE DATA: Branch hours"


def at(time: str) -> str:
    return f"2027-01-01 {time}+06:00"


def points(*pairs: tuple[int, str]) -> list[Row]:
    return [{"points": number, "why": why} for number, why in pairs]


RECEIVER_POINTS = points((50, "First receiver of the stolen money"),
                         (25, "Sends on 70% or more within 10 minutes"))

ROWS = {
    "messages": [
        dict(message_id="S-M1", at=at("23:10"), bank="BCB", customer_id="S-C1", case_id="S-1",
             text="আমার অ্যাকাউন্ট থেকে রাত ১১টার দিকে ৬০,০০০ টাকা চলে গেছে। আমি পাঠাইনি, দয়া করে বাঁচান!"),
        dict(message_id="S-M2", at=at("22:40"), bank="BCB", customer_id="S-C2", case_id="S-2",
             text="I paid 4,500 Tk for shoes and the seller is late. Freeze his account <b>now</b>."),
        dict(message_id="S-M3", at=at("23:20"), bank="NEON", customer_id="S-C3", case_id="S-3",
             text="Bhai amar 20,000 taka keu niye gese mone hoy, ami sure na kokhon."),
        dict(message_id="S-M4", at=at("23:25"), bank="NEON", customer_id="S-C4",
             text="When does the branch open on Sunday?", reply_text="Our branches open at 10:00 AM on Sunday.",
             reply_status="SENT", reply_reason="Question about opening hours", reply_sources=Jsonb(["notice 1"])),
    ],
    "evidence": [
        dict(evidence_id="S-F1", kind="FILE", case_id="S-1", message_id="S-M1", at=at("23:10"),
             read_result=Jsonb({"name": "receipt.pdf", "matches_records": False,
                                "read": {"file_kind": "RECEIPT", "amount": 90000, "date_text": "11:02 PM"}})),
    ],
    "steps": [
        dict(case_id="S-1", at=at("23:11"), bank="BCB", title="Matched the report to a transfer", ok=True,
             reason="The customer said 60,000 Tk at about 11 PM. One transfer fits: 60,000 Tk at 23:02.",
             shared_text="The report matches a transfer in the victim's bank records.",
             evidence=Jsonb(["TX-900101"]), confidence=80, result="One transfer found",
             points=Jsonb(points((40, "Transfer matches the claim"), (25, "Story is theft or a trick"),
                                 (15, "First payment ever to this receiver")))),
        dict(case_id="S-1", at=at("23:13"), bank="NEON", title="Looked up the receiver", ok=True,
             reason="NB-200734 was opened 9 days ago and withdrew 15,000 Tk seven minutes after the money came.",
             shared_text="The money reached this account, and part of it was withdrawn.",
             evidence=Jsonb(["TX-900101", "TX-900102"]), confidence=75, points=Jsonb(RECEIVER_POINTS),
             unsure_about="The receiver's income is not known", result="45,000 Tk is still there"),
        dict(case_id="S-1", at=at("23:14"), bank="NEON", title="Asked for a freeze", ok=True, document_id="NB-C14",
             reason="The trace shows 45,000 Tk of stolen money on NB-200734. We ask only for that amount.",
             shared_text="Stolen money is on this account, so we asked for a freeze of that amount only.",
             evidence=Jsonb(["TX-900101", "ST-900001"]), confidence=75, result="Accepted, temporary"),
        dict(case_id="S-1", at=at("23:20"), bank="NEON", title="Confirming the freeze",
             reason="A temporary freeze ends by itself, so we must confirm it in time.",
             shared_text="We are confirming the temporary freeze.", result="The bank has not answered yet"),
        dict(case_id="S-2", at=at("22:41"), bank="BCB", title="Read the message", ok=True, confidence=15,
             reason="This is a quarrel about a late delivery, not a theft. The customer sent the money on purpose.",
             points=Jsonb(points((40, "Transfer matches the claim"), (-40, "Quarrel over goods or late delivery"),
                                 (15, "First payment ever to this receiver"))), result="Refused, no freeze"),
        dict(case_id="S-3", at=at("23:21"), bank="NEON", title="Looked for the transfer", ok=True, confidence=45,
             reason="A 20,000 Tk transfer fits, but the customer is not sure when the money left.",
             unsure_about="Whether the customer made this transfer", result="One possible transfer"),
        dict(case_id="S-3", at=at("23:27"), bank="NEON", title="Asked the customer how it happened", ok=False,
             reason="We need the story before we can freeze anybody's money.", result="No answer yet"),
    ],
    "hops": [
        dict(case_id="S-1", transfer_ref="TX-900101", from_account="BC-100412", from_bank="BCB", hop=1,
             to_account="NB-200734", to_bank="NEON", amount=60000, stolen_amount=60000, at=at("23:02")),
        dict(case_id="S-1", transfer_ref="TX-900102", from_account="NB-200734", from_bank="NEON", hop=2,
             to_account="CASH", to_bank="CASH", amount=15000, stolen_amount=15000, at=at("23:09")),
        dict(case_id="S-3", transfer_ref="TX-900103", from_account="NB-200981", from_bank="NEON", hop=1,
             to_account="NB-200734", to_bank="NEON", amount=20000, stolen_amount=20000, at=at("21:48")),
    ],
    "freezes": [
        dict(freeze_id="S-FZ1", case_id="S-1", bank="NEON", account_id="NB-200734", amount=45000,
             kind="TEMPORARY", status="ACTIVE", document_id="NB-C14", expires_at=at("23:44")),
    ],
    "actions": [
        dict(key="SAMPLE-A1", case_id="S-1", type="CONFIRM_FREEZE", account_id="NB-200734", amount=45000,
             status="UNKNOWN", sent_at=at("23:20"), attempts=1, error="No answer in 10 seconds"),
    ],
    "llm_calls": [
        dict(case_id="S-1", message_id="S-M1", purpose="read_message", model="sample", cost_usd=0.0021, ok=True),
        dict(case_id="S-2", message_id="S-M2", purpose="read_message", model="sample", cost_usd=0.0008, ok=True),
        dict(case_id="S-3", message_id="S-M3", purpose="read_message", model="sample", cost_usd=0.0011, ok=True),
        dict(message_id="S-M4", purpose="answer_question", model="sample", cost_usd=0.0004, ok=True),
    ],
}

CASES = [
    dict(case_id="S-1", victim_bank="BCB", stolen_amount=60000, frozen_amount=45000, confidence=75, urgent=True,
         opened_at=at("23:11")),
    dict(case_id="S-2", victim_bank="BCB", status="CLOSED", outcome="REJECTED", confidence=15,
         opened_at=at("22:41"), closed_at=at("22:43"),
         message_to_caller="We are sorry your order is late. This is not a theft, so we cannot freeze the "
                           "seller's money. Please contact the seller or the marketplace.",
         report_to_bank="Late delivery of goods worth 4,500 Tk. The customer made the payment. No freeze."),
    dict(case_id="S-3", victim_bank="NEON", stolen_amount=20000, confidence=45, unsure=True,
         unsure_reason="The customer does not know when the money left", opened_at=at("23:21")),
]

CASE_BANKS = [dict(case_id="S-1", bank="BCB", role="VICTIM"), dict(case_id="S-1", bank="NEON", role="ON_PATH"),
              dict(case_id="S-2", bank="BCB", role="VICTIM"), dict(case_id="S-3", bank="NEON", role="VICTIM")]


def insert(db: Connection, table: str, row: Row) -> None:
    db.execute(sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
        sql.Identifier(table), sql.SQL(", ").join(map(sql.Identifier, row)), sql.SQL(", ").join(map(sql.Placeholder, row))), row)


def remove(db: Connection) -> None:
    db.execute("DELETE FROM runs WHERE run_key = %s", [RUN])  # every run table follows
    db.execute("DELETE FROM notices WHERE title = %s", [NOTICE])


def load(db: Connection) -> None:
    remove(db)
    insert(db, "runs", dict(run_key=RUN, status="ENDED", created_at_real=at("00:00")))
    for table, rows in {"cases": CASES, "case_banks": CASE_BANKS, **ROWS}.items():
        for row in rows:
            insert(db, table, {"run_key": RUN, **row})
    insert(db, "notices", dict(bank="NEON", title=NOTICE, body="Branches open at 10:00 AM, Sunday to Thursday."))


if __name__ == "__main__":
    removing = sys.argv[1:] == ["remove"]
    with connect() as db:
        remove(db) if removing else load(db)
    print("SAMPLE DATA", "removed." if removing else "loaded. Remove it with: python -m app.db.sample remove")
