"""A second opinion from the strong model on an account with an unclear score (40 to 64)."""
from app.ai import steps as ai
from app.worker.database import one
from app.worker.records import record_step, save_usage
from app.worker.run_state import RunState

ACCOUNT_FIELDS = ("account_id", "bank", "type", "opened", "balance", "view", "sim_changed", "monthly")


async def second_opinion(run: RunState, case_id: str, account: dict, known: dict) -> int:
    """How many points the model moves the score: -10 to 10, or 0 if it gave no usable answer.

    Asked once for each account, and then read back from the step. The owner's name is left out."""
    title = f"Second opinion on {account['account_id']}"
    before = one("SELECT result FROM steps WHERE run_key = %s AND case_id = %s AND title = %s", run.key, case_id, title)
    if before:
        return int(before["result"])
    step = await ai.review_case({**known, "account": {key: account.get(key) for key in ACCOUNT_FIELDS}})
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
