"""A bank changed a rule during the run. The change counts for this run only."""
from app.fraud.rules import apply_rule_change
from app.worker.database import db, one
from app.worker.jobs import wake_case
from app.worker.run_state import RunState


async def change_rule(run: RunState, job: dict) -> None:
    event = job["payload"]
    await run.load_rules()
    run.documents = apply_rule_change(run.documents, event)  # first, so nobody uses the old rule any more
    document = next(doc for doc in run.documents if doc["id"] == event["document"]["id"])
    document["text"] = document.get("body") or ""
    if not one("SELECT 1 AS yes FROM rule_cards WHERE run_key = %s AND document_id = %s LIMIT 1", run.key, document["id"]):
        await run.read_new_document(document, [doc["id"] for doc in run.documents])
    with db() as conn:
        conn.execute("UPDATE rule_cards SET withdrawn_at = %s WHERE run_key = %s AND document_id = %s",
                     [event["at"], run.key, event["withdrawn"]])
        for freeze in conn.execute("UPDATE freezes SET status = 'UNDER_REVIEW' WHERE run_key = %s AND freeze_id = ANY(%s)"
                                   " RETURNING case_id", [run.key, event["freezes_under_review"]]).fetchall():
            wake_case(conn, run.key, freeze["case_id"])  # confirm_temporary() confirms it under the new rule
