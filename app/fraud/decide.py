"""Turn the two scores into one action, and work out how much to freeze.

Pure functions, no network, no database. The bars are in the constants block of score.py.
"""

from app.fraud.score import ASK_BAR, FREEZE_BAR, REVIEW_LIMIT, TEMPORARY_BAR, Score
from app.types import Row


def decide(theft_score: Score, account_score: Score, review_adjust: int = 0) -> Row:
    """Confidence is the lower of the two scores. Returns {"confidence", "action", "reason"}.

    theft_score, account_score: Score objects, not plain numbers, because their caps count too
    review_adjust: the AI review's "adjust". It moves the score by 10 at most, never lifts a
                   case to the freeze bar, and never lifts a score that a cap lowered.

    FREEZE              permanent, or temporary first if its evidence is not ready
    TEMPORARY_OR_WATCH  temporary freeze where the bank's rule allows one, otherwise ask and watch
    ASK_AND_WATCH       no freeze
    REFUSE              no freeze, answer politely
    """
    theft, account = theft_score.total, account_score.total
    base = min(theft, account)
    adjust = max(-REVIEW_LIMIT, min(REVIEW_LIMIT, review_adjust))
    capped_by = theft_score.capped_by or account_score.capped_by

    confidence = max(0, min(100, base + adjust))
    if adjust > 0:
        if capped_by:
            confidence = base
        elif base < FREEZE_BAR:
            confidence = min(confidence, FREEZE_BAR - 1)

    if confidence >= FREEZE_BAR:
        action, meaning = "FREEZE", "strong enough to freeze"
    elif confidence >= TEMPORARY_BAR:
        action, meaning = "TEMPORARY_OR_WATCH", "enough for a temporary freeze only"
    elif confidence >= ASK_BAR:
        action, meaning = "ASK_AND_WATCH", "not enough to freeze, so ask and watch"
    else:
        action, meaning = "REFUSE", "too weak to act on"

    reason = f"Theft score {theft}, account score {account}. Confidence {confidence}: {meaning}."
    if capped_by:
        reason += f" Limited because: {capped_by}."
    return {"confidence": confidence, "action": action, "reason": reason}


def review_can_change(theft_score: Score, account_score: Score) -> bool:
    """False if no advice of the AI review could change the action. Then asking would only cost money."""
    return len({decide(theft_score, account_score, adjust)["action"] for adjust in (-REVIEW_LIMIT, 0, REVIEW_LIMIT)}) > 1


def freeze_amount(stolen_here: int, free_balance: int | None, already_frozen_for_case: int) -> int:
    """How much to freeze on ONE account for ONE case, before the bank rule's own limit.

    stolen_here:             this case's stolen money on this account now (trace holdings)
    free_balance:            the account's unfrozen money, or None when the bank hides it
    already_frozen_for_case: what this case already froze, or asked to freeze, ON THIS ACCOUNT.
                             Not the total of the case, because stolen_here is one account only.
    """
    amount = stolen_here - already_frozen_for_case
    if free_balance is not None:
        amount = min(amount, free_balance)
    return max(0, amount)


def cap_to_case_total(amount: int, case_stolen: int, case_frozen: int) -> int:
    """Last check before sending: all freezes of a case together never exceed what was stolen.
    case_stolen and case_frozen are totals over every account of the case."""
    return max(0, min(amount, case_stolen - case_frozen))


def decide_release(identity_ok: bool, source_proven: bool, evidence_complete: bool) -> dict[str, str]:
    """Answer a request to lift a freeze. The theft score plays no part here.

    identity_ok:       the full check passed: owns the account, or right code and recent activity
    source_proven:     bank records prove where the frozen money came from
    evidence_complete: we hold every evidence id the bank's release rule asks for
    """
    missing = [text for ok, text in (
        (identity_ok, "a full identity check"),
        (source_proven, "bank records that prove where the money came from"),
        (evidence_complete, "the evidence the bank's rule asks for")) if not ok]
    if missing:
        return {"action": "REFUSE", "reason": "The freeze stays. Missing: " + ", ".join(missing) + "."}
    return {"action": "RELEASE",
            "reason": "Identity checked, the money's source is proven and the evidence is complete."}
