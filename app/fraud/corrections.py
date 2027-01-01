"""Which bank officer's correction fits an account, and how to say so. Pure functions, no database.

An officer marks one decision as wrong: HONEST, or FREEZE for "should have been frozen". It fits

    1. the same account, in the same run only: in another run an id can belong to somebody else
    2. an account like it, in any run: same bank, same place on the money's path (first receiver or later), and
       HONEST: no unlucky sign that the officer had not seen. FREEZE: at least the same warning signs

score.correction_counts() then says if the bank's records allow us to follow it.
"""

from app.fraud.score import UNLUCKY_SIGNS, correction_caps, correction_counts, warning_signs
from app.types import Row


def find_correction(corrections: list[Row], run_key: str, account_id: str, facts: Row) -> Row | None:
    """corrections: the rows in use of the account's own bank, newest first. Returns one of them, or None."""
    now = set(warning_signs(facts))
    unlucky = now & set(UNLUCKY_SIGNS)

    def alike(row: Row) -> bool:
        seen = set(row["signs"])
        if row["first_receiver"] != bool(facts.get("first_receiver")):
            return False
        if row["verdict"] == "HONEST":
            return now == seen or bool(unlucky) and unlucky <= seen
        return now == seen or bool(seen) and seen <= now

    same = [row for row in corrections if (row["run_key"], row["account_id"]) == (run_key, account_id)]
    found = next(iter(same + [row for row in corrections if alike(row)]), None)
    return {**found, "same_account": found in same} if found else None


def objection(account_id: str, verdict: str) -> str:
    """An unsure point for the case itself. Without the officer's own words, because the report gets it too."""
    return f"A bank officer says that {account_id} {'is honest' if verdict == 'HONEST' else 'should have been frozen'}"


def correction_sentence(facts: Row) -> str:
    """For the decision step. Without the officer's own words, because other banks get this text in the report."""
    correction = facts.get("correction")
    if not correction:
        return ""
    honest, counts = correction["verdict"] == "HONEST", correction_counts(facts)
    effect = {(True, True): "So we make no permanent freeze on these signs alone." if correction_caps(facts)
              else "We count it in the account's favour.",
              (True, False): "We do not follow it here, because the records now show stronger signs than the officer saw.",
              (False, True): "We count it as one more warning sign.",
              (False, False): "It does not count here, because the records show no warning sign on this account."}
    return (f". A bank officer's correction (number {correction['id']}) says that"
            f" {'this' if correction['same_account'] else 'such an'} account"
            f" {'is honest' if honest else 'should have been frozen'}. {effect[honest, counts]}")
