"""A second opinion from the strong model on an account with an unclear score (30 to 64)."""
import json

from app.ai import steps as ai
from app.private_logs import mask
from app.types import Row
from app.worker.database import one
from app.worker.records import record_step, save_usage
from app.worker.run_state import RunState

ACCOUNT_FIELDS = ("account_id", "bank", "type", "opened", "balance", "view", "sim_changed", "monthly")


async def second_opinion(run: RunState, case_id: str, account: Row, known: Row) -> int:
    """How many points the model moves the score: -10 to 10, or 0 if it gave no usable answer.

    Asked once for each account, and then read back from the step. Owners' names and phone numbers are left out."""
    title = f"Second opinion on {account['account_id']}"
    before = one("SELECT result FROM steps WHERE run_key = %s AND case_id = %s AND title = %s", run.key, case_id, title)
    if before:
        return int(before["result"])
    facts = {**known, "account": {key: account.get(key) for key in ACCOUNT_FIELDS}}
    step = await ai.review_case(json.loads(mask(json.dumps(facts, ensure_ascii=False, default=str)), object_hook=without_owner))
    save_usage(run.key, step.usage, case_id)
    review = step.data
    record_step(run.key, case_id, "REVIEW", title, bank=account["bank"], ok=review is not None,
                result=str(review.adjust if review else 0), shared_text="An unclear account was checked a second time.",
                reason=f"Theft: {review.theft_explanation.text} Innocent: {review.innocent_explanation.text}"
                       f" {review.rejected_because}" if review else step.problems[0],
                evidence=review.theft_explanation.evidence + review.innocent_explanation.evidence if review else [],
                unsure_about=["An officer should look at this case later"] * review.needs_person + review.unsure_about
                if review else step.problems)
    return review.adjust if review else 0


def without_owner(row: Row) -> Row:
    """A transfer without "to_owner". add_receiver_details() put it there to recognise a school, and "innocent_check" has that."""
    return {key: value for key, value in row.items() if key != "to_owner"}
