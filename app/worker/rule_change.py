"""A bank changed a rule during the run. The change counts for this run only."""
from app.fraud.rules import apply_rule_change
from app.worker.database import db, one
from app.worker.jobs import wake_case
from app.worker.run_state import RunState, save_card


async def change_rule(run: RunState, job: dict) -> None:
    event = job["payload"]
    await run.load_rules()
    run.documents = apply_rule_change(run.documents, event)  # first, so nobody uses the old rule any more
    document = next(doc for doc in run.documents if doc["id"] == event["document"]["id"])
    document["text"] = document.get("body") or ""
    if not one("SELECT 1 AS yes FROM rule_cards WHERE run_key = %s AND document_id = %s LIMIT 1", run.key, document["id"]):
        await run.read_new_document(document, [doc["id"] for doc in run.documents])
    keep_old_rules(run, document, event["withdrawn"])
    with db() as conn:
        conn.execute("UPDATE rule_cards SET withdrawn_at = %s WHERE run_key = %s AND document_id = %s",
                     [event["at"], run.key, event["withdrawn"]])
        for freeze in conn.execute("UPDATE freezes SET status = 'UNDER_REVIEW' WHERE run_key = %s AND freeze_id = ANY(%s)"
                                   " RETURNING case_id", [run.key, event["freezes_under_review"]]).fetchall():
            wake_case(conn, run.key, freeze["case_id"])  # confirm_temporary() confirms it under the new rule


def keep_old_rules(run: RunState, document: dict, withdrawn: str) -> None:
    """A new document may only say what is different. For an action it gives no full rule for, the old
    rule goes on under the new document's id. If that is not enough, the bank's answer will say so."""
    cards = run.cards()
    complete = {card["action"] for card in cards if card["source_id"] == document["id"] and card["effect"] == "ALLOWS"}
    with db() as conn:
        for card in cards:
            if card["source_id"] == withdrawn and card["effect"] == "ALLOWS" and card["action"] not in complete:
                save_card(conn, run.key, {**card, "source_id": document["id"], "basis_to_cite": document["id"],
                                          "effective": document["effective"], "replaces": [], "carried_from": withdrawn})
