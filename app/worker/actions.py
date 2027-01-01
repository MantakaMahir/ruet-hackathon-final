"""Everything we ask the city to do inside a case.

An action is saved with its key before it is sent, so after a crash or a lost answer
we know exactly what we asked for. Its result comes later as an event.
"""
import logging
from datetime import datetime, timedelta

from app.city.client import BankDown, CityError, RunOver, UnknownResult
from app.types import Row
from app.worker.clock import city_now, seconds_per_minute
from app.worker.database import all_rows, as_json, db, one, run_sql, the_row
from app.worker.jobs import wake_case
from app.worker.run_state import RunState

log = logging.getLogger("worker")

OPEN_STATUSES = ("READY", "SENDING", "UNKNOWN", "WAITING")
RETRY_S = 3


async def ask_city(run: RunState, case_id: str, intent: str, body: Row) -> Row:
    """Start an action once. `intent` names it inside the case, for example "freeze ACC-1 try 1".

    Calling it again with the same intent does nothing new and returns the saved action.
    """
    key = f"{run.key}:{case_id}:{intent}"
    run_sql("INSERT INTO actions (key, run_key, case_id, type, body, account_id, amount)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT (key) DO NOTHING",
            key, run.key, case_id, body["type"], as_json(body), body.get("account_id"), body.get("amount"))
    action = get_action(key)
    if action["status"] == "READY" and not from_records(run, case_id, body):
        log.error("case=%s blocked a freeze: its values are not from the bank's records", case_id)
        set_status(action, "FAILED", "NOT_FROM_RECORDS")
        return get_action(key)
    if action["status"] == "READY":
        await send(run, action)
        action = get_action(key)
    return action


def from_records(run: RunState, case_id: str, body: Row) -> bool:
    """The last gate before a freeze: where did each value come from?

    The account and the amount must be in our trace, which is made only of the bank's transfers, and the rule must be
    in the library. So nothing that only a customer or the AI wrote can freeze money, even if another check has a bug.
    The idea is from CaMeL (arxiv.org/abs/2503.18813): check the origin of each value before a tool is used."""
    if body["type"] != "REQUEST_FREEZE":
        return True
    known = the_row("SELECT coalesce(sum(stolen_amount), 0) >= %s OR EXISTS (SELECT 1 FROM freezes WHERE run_key = %s"
                    " AND account_id = %s AND amount = %s) AS ok FROM hops WHERE run_key = %s AND case_id = %s AND to_account = %s",
                    body["amount"], run.key, body["account_id"], body["amount"], run.key, case_id, body["account_id"])["ok"]
    return known and any(card["source_id"] == body["basis"] for card in run.cards())


def get_action(key: str) -> Row:
    return the_row("SELECT * FROM actions WHERE key = %s", key)


def case_actions(run_key: str, case_id: str, type: str | None = None) -> list[Row]:
    return all_rows("SELECT * FROM actions WHERE run_key = %s AND case_id = %s AND (%s::text IS NULL OR type = %s)"
                    " ORDER BY sent_at, key", run_key, case_id, type, type)


async def send(run: RunState, action: Row) -> None:
    run_sql("UPDATE actions SET status = 'SENDING', attempts = attempts + 1, sent_at = %s WHERE key = %s",
            city_now(run.row()), action["key"])
    try:
        answer = await run.post(f"/cases/{action['case_id']}/actions", action["body"], action["key"])
    except BankDown as problem:      # it did not happen: the same request again, soon
        set_status(action, "READY", problem.code)
        wake_later(run, action, RETRY_S)
    except UnknownResult as problem:  # it may have happened: check first
        set_status(action, "UNKNOWN", problem.code)
        wake_later(run, action, RETRY_S)
    except RunOver:
        set_status(action, "FAILED", "RUN_OVER")
        raise
    except CityError as problem:
        set_status(action, "FAILED", problem.code)
    else:
        take_over(action, answer)
    log.info("case=%s action=%s status=%s", action["case_id"], action["type"], get_action(action["key"])["status"])


def set_status(action: Row, status: str, error: str | None) -> None:
    run_sql("UPDATE actions SET status = %s, error = %s WHERE key = %s", status, error, action["key"])


def wake_later(run: RunState, action: Row, seconds: float) -> None:
    with db() as conn:
        wake_case(conn, run.key, action["case_id"], in_seconds=seconds)


def take_over(action: Row, city_action: Row) -> None:
    """Save the city's id for our action. If its result came too, the action is done.

    An earlier error stays, so that the admin page can show it as solved."""
    result = city_action.get("result")
    run_sql("UPDATE actions SET action_id = %s, ready_at = %s, result = %s, status = %s WHERE key = %s",
            city_action["action_id"], city_action["ready_at"], None if result is None else as_json(result),
            "WAITING" if result is None else "DONE", action["key"])


async def settle_open_actions(run: RunState, case_id: str) -> None:
    """Send what was not sent, and find out what happened to requests without an answer."""
    for action in case_actions(run.key, case_id):
        if action["status"] == "READY":
            await send(run, action)
        elif action["status"] == "UNKNOWN":
            await find_out(run, action)


async def find_out(run: RunState, action: Row) -> None:
    """A request got no answer, so it may have worked. Look for it before sending it again.

    Until we know, the action stays UNKNOWN and its money counts as frozen, so we never freeze twice."""
    for action_id in await city_action_ids(run, action["case_id"]):  # free and instant
        if one("SELECT key FROM actions WHERE run_key = %s AND action_id = %s", run.key, action_id):
            continue
        found = await run.get(f"/actions/{action_id}")
        if found["type"] == action["type"]:
            take_over(action, found)
            return
    if action["type"] == "REQUEST_FREEZE":
        known = await find_in_requests(run, action)
    elif action["type"] in ("CONFIRM_FREEZE", "RELEASE_FREEZE"):
        known = await find_in_freeze(run, action)
    else:
        known = None  # asking or watching twice does no harm
    if known is None:
        await send(run, action)  # the same key and body, so a bank that knows it gives us the first one back
    elif known == "WAIT":
        wake_later(run, action, 2 * seconds_per_minute(run.row()))
    else:
        run_sql("UPDATE actions SET status = 'DONE', result = %s WHERE key = %s",
                as_json(known), action["key"])


async def find_in_requests(run: RunState, action: Row) -> Row | str | None:
    """Ask the bank for its list of freeze requests. The result, "WAIT", or None if it never got ours."""
    asked = len([a for a in case_actions(run.key, action["case_id"], "LIST_REQUESTS")
                 if a["status"] == "DONE" and a["result"].get("used")])
    listing = await ask_city(run, action["case_id"], f"list {asked + 1}", {"type": "LIST_REQUESTS"})
    if listing["status"] != "DONE":
        return None if listing["status"] == "FAILED" else "WAIT"
    run_sql("UPDATE actions SET result = result || '{\"used\": true}' WHERE key = %s", listing["key"])
    body = action["body"]
    mine = [item for item in listing["result"]["requests"]
            if (item["account_id"], item["amount"], item["basis"]) == (body["account_id"], body["amount"], body["basis"])
            and datetime.fromisoformat(item["sent_at"]) >= action["sent_at"] - timedelta(minutes=1)]
    if not mine:
        return None
    return "WAIT" if mine[-1]["status"] == "PENDING" else mine[-1]


async def find_in_freeze(run: RunState, action: Row) -> Row | str | None:
    """A confirm or release shows in the freeze itself, 2 or 3 city minutes after it was sent."""
    freeze = await run.get(f"/freezes/{action['body']['freeze_id']}")
    confirming = action["type"] == "CONFIRM_FREEZE"
    if freeze["status"] == ("ACTIVE" if confirming else "RELEASED") and (not confirming or freeze["kind"] == "PERMANENT"):
        return {"status": "ACCEPTED", "freeze_id": freeze["freeze_id"], "kind": freeze["kind"]}
    return "WAIT" if city_now(run.row()) - action["sent_at"] < timedelta(minutes=4) else None


async def city_action_ids(run: RunState, case_id: str) -> list[str]:
    city = await run.get("")
    return next((case["action_ids"] for case in city["cases"] if case["case_id"] == case_id), [])


async def adopt_action(run: RunState, job: Row) -> None:
    """A result came for an action id we don't know. Match it to our request that had no answer."""
    action_id = job["payload"]["action_id"]
    found = await run.get(f"/actions/{action_id}")
    row = one("SELECT * FROM actions WHERE run_key = %s AND action_id = %s", run.key, action_id) or one(
        "SELECT * FROM actions WHERE run_key = %s AND case_id = %s AND type = %s AND action_id IS NULL"
        " AND status IN ('SENDING', 'UNKNOWN') ORDER BY sent_at LIMIT 1", run.key, found["case_id"], found["type"])
    if row is None:
        log.warning("case=%s has an action we did not ask for: %s", found["case_id"], found["type"])
        return
    take_over(row, found)
    wake_later(run, row, 0)


def mark_cut_off_actions() -> None:
    """At the start of the worker: a request that was being sent has an unknown result."""
    for row in all_rows("UPDATE actions SET status = 'UNKNOWN' WHERE status = 'SENDING' RETURNING run_key, case_id"):
        with db() as conn:
            wake_case(conn, row["run_key"], row["case_id"])
