"""What each city event changes. Only database work here, so an event is handled in milliseconds.

Marking the event as processed and adding its jobs is one transaction.
"""
import logging
from itertools import groupby

from psycopg import OperationalError

from app.db.connection import Connection
from app.private_logs import mask
from app.types import Row
from app.worker.database import all_rows, as_json, db
from app.worker.jobs import add_job, wake_case

log = logging.getLogger("worker")


def handle_new_events() -> None:
    """Process saved events in order, run by run."""
    waiting = all_rows(
        "SELECT events.*, runs.last_n, now() - received_at_real > interval '5 seconds' AS is_late"
        " FROM events JOIN runs USING (run_key) WHERE processed_at_real IS NULL ORDER BY run_key, n"
    )
    for run_key, events in groupby(waiting, key=lambda event: event["run_key"]):
        last_n = None
        for event in events:
            last_n = event["last_n"] if last_n is None else last_n
            if event["n"] > last_n + 1 and not event["is_late"]:
                # An event is missing. Ask the city for it, and leave the rest for the next round.
                # After 5 seconds it is not coming, so we go on without it.
                with db() as conn:
                    add_job(conn, run_key, "CATCH_UP", name="catch-up")
                break
            process(event)
            last_n = max(last_n, event["n"])


def process(event: Row) -> None:
    error = None
    try:
        with db() as conn:
            HANDLERS.get(event["kind"], unknown_kind)(conn, event["run_key"], event["payload"], event)
            mark_processed(conn, event, None)
        return
    except OperationalError:  # the database is away, so this event waits for the next round
        raise
    except Exception as problem:  # one bad event must not stop the others
        error = type(problem).__name__
        log.exception("event n=%s kind=%s failed", event["n"], event["kind"])
    with db() as conn:
        mark_processed(conn, event, error)


def mark_processed(conn: Connection, event: Row, error: str | None) -> None:
    conn.execute("UPDATE events SET processed_at_real = now(), error = %s WHERE run_key = %s AND n = %s",
                 [error, event["run_key"], event["n"]])
    conn.execute("UPDATE runs SET last_n = GREATEST(last_n, %s) WHERE run_key = %s", [event["n"], event["run_key"]])


# --- One function for each kind of event ---

def bank_joined(conn: Connection, run_key: str, data: Row, _event: Row) -> None:
    conn.execute(
        "INSERT INTO run_banks (run_key, bank, token) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
        [run_key, data["bank"], data["token"]])
    add_job(conn, run_key, "CONNECT_BANK", name=f"connect:{data['bank']}", payload={"bank": data["bank"]})


def run_started(conn: Connection, run_key: str, data: Row, event: Row) -> None:
    conn.execute(
        "UPDATE runs SET status = 'RUNNING', starts_at = %s, ends_at = %s, seconds_per_minute = %s,"
        " clock_city = %s, clock_real = %s WHERE run_key = %s",
        [data["starts_at"], data["ends_at"], data["seconds_per_minute"], data["at"], event["received_at_real"],
         run_key])
    add_job(conn, run_key, "LOAD_RULES", name="rules")


def message(conn: Connection, run_key: str, data: Row, _event: Row) -> None:
    conn.execute(
        "INSERT INTO messages (run_key, message_id, at, bank, customer_id, text, transfer_ref)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
        [run_key, data["id"], data["at"], data["bank"], data["customer"]["id"], mask(data["text"]), data["transfer_ref"]])
    add_job(conn, run_key, "READ_MESSAGE", name=f"message:{data['id']}", message_id=data["id"],
            payload={"accounts": data["customer"]["accounts"], "attachments": data["attachments"]})


def action_result(conn: Connection, run_key: str, data: Row, _event: Row) -> None:
    action = conn.execute(
        "UPDATE actions SET status = 'DONE', result = %s WHERE run_key = %s AND action_id = %s RETURNING case_id",
        [as_json(data["result"]), run_key, data["action_id"]]).fetchone()
    if action:
        wake_case(conn, run_key, action["case_id"])
    else:  # we never saw the answer to this request, so find out which one it was
        add_job(conn, run_key, "ADOPT_ACTION", name=f"adopt:{data['action_id']}",
                payload={"action_id": data["action_id"]}, in_seconds=0.5)


def caller_update(conn: Connection, run_key: str, data: Row, _event: Row) -> None:
    row = conn.execute("SELECT case_id FROM messages WHERE run_key = %s AND message_id = %s",
                       [run_key, data["message_id"]]).fetchone()
    if data["info"] == "ONE_TIME_CODE":
        data = {**data, "text": None}  # the code stays in the raw event only
    save_statement(conn, run_key, row["case_id"] if row else None, data)
    if row and row["case_id"]:
        wake_case(conn, run_key, row["case_id"])


def save_statement(conn: Connection, run_key: str, case_id: str | None, data: Row) -> None:
    """A caller's answer and its files. A file counts as evidence only after we compare it with the records.

    Phone numbers stay in the raw event only (docs/CONTRACT.md), so officers and the AI never get them."""
    conn.execute(
        "INSERT INTO evidence (run_key, evidence_id, kind, case_id, message_id, read_result, at)"
        " VALUES (%s, %s, 'STATEMENT', %s, %s, %s, %s) ON CONFLICT DO NOTHING",
        [run_key, data["evidence_id"], case_id, data.get("message_id"),
         as_json({"info": data.get("info"), "text": mask(data.get("text") or "") or None}), data.get("at")])
    for file in data.get("attachments") or []:
        conn.execute(
            "INSERT INTO evidence (run_key, evidence_id, kind, case_id, message_id, read_result, at)"
            " VALUES (%s, %s, 'FILE', %s, %s, %s, %s) ON CONFLICT DO NOTHING",
            [run_key, file["id"], case_id, data.get("message_id"),
             as_json({"name": file["name"], "url": file["url"], "info": data.get("info")}), data.get("at")])


def transfer_seen(conn: Connection, run_key: str, data: Row, _event: Row) -> None:
    """Money moved on a watched account. Every open case of the run with money there looks again."""
    cases = conn.execute(
        "SELECT case_id FROM actions WHERE run_key = %s AND action_id = %s UNION"
        " SELECT case_id FROM stolen_parts WHERE run_key = %s AND account_id = %s",
        [run_key, data["action_id"], run_key, data["account_id"]]).fetchall()
    for row in cases:
        wake_case(conn, run_key, row["case_id"])


def freeze_lapsed(conn: Connection, run_key: str, data: Row, event: Row) -> None:
    change_freeze(conn, run_key, data["freeze_id"], "LAPSED", event["n"])


def change_freeze(conn: Connection, run_key: str, freeze_id: str, status: str, n: int) -> None:
    """LAPSED or UNDER_REVIEW, told by event n. The freeze's own "accepted" can be in the same batch and still wait
    for its case job. Then this waits too, or the older news would come last and the freeze would look active."""
    if conn.execute(
            "SELECT 1 AS yes FROM events LEFT JOIN actions ON actions.run_key = events.run_key"
            " AND action_id = payload ->> 'action_id' WHERE events.run_key = %s AND kind = 'ACTION_RESULT' AND n < %s"
            " AND payload -> 'result' ->> 'freeze_id' = %s AND NOT coalesce(actions.result ? 'handled', false) LIMIT 1",
            [run_key, n, freeze_id]).fetchone():
        add_job(conn, run_key, "CHANGE_FREEZE", name=f"{status} {freeze_id}", in_seconds=1,
                payload={"freeze_id": freeze_id, "status": status, "n": n})
        return
    row = conn.execute("UPDATE freezes SET status = %s WHERE run_key = %s AND freeze_id = %s"
                       " AND status NOT IN ('LAPSED', 'RELEASED') RETURNING case_id, amount",  # those two are final
                       [status, run_key, freeze_id]).fetchone()
    if row and status == "LAPSED":
        conn.execute("UPDATE cases SET frozen_amount = frozen_amount - %s, message_to_caller = NULL"
                     " WHERE run_key = %s AND case_id = %s", [row["amount"], run_key, row["case_id"]])
    if row:
        wake_case(conn, run_key, row["case_id"])


def rule_change(conn: Connection, run_key: str, data: Row, _event: Row) -> None:
    add_job(conn, run_key, "CHANGE_RULE", name=f"rule:{data['document']['id']}", payload=data)


def run_ended(conn: Connection, run_key: str, _data: Row, _event: Row) -> None:
    conn.execute("UPDATE runs SET status = 'ENDED' WHERE run_key = %s", [run_key])
    conn.execute("UPDATE jobs SET status = 'DONE', last_error = 'The run ended' WHERE run_key = %s"
                 " AND status IN ('READY', 'RUNNING')", [run_key])


def unknown_kind(_conn: Connection, _run_key: str, _data: Row, event: Row) -> None:
    log.warning("unknown event kind %s", event["kind"])


HANDLERS = {
    "BANK_JOINED": bank_joined, "RUN_STARTED": run_started, "MESSAGE": message, "ACTION_RESULT": action_result,
    "CALLER_UPDATE": caller_update, "TRANSFER_SEEN": transfer_seen, "FREEZE_LAPSED": freeze_lapsed,
    "RULE_CHANGE": rule_change, "RUN_ENDED": run_ended,
}
