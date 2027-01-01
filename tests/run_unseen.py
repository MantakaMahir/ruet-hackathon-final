"""Play the ten unseen cases once through the same code as run_cases.py.

    python tests/run_unseen.py

The expected results were written by a tester who had not seen the points. Only the decision is
compared: the outcome, who is frozen for good and for how much, and what is released.
"""
import json
from datetime import datetime, timedelta

from run_cases import MINUTES_TO_ASK, ROOT, release_request, theft

from app.types import Row


def misses(got: Row, expected: Row) -> list[str]:
    found: list[str] = []
    if got["outcome"] not in expected["outcome_any_of"]:
        found.append(f"outcome {got['outcome']}, expected {expected['outcome_any_of']}")
    frozen = {f["account_id"]: f["amount"] for f in got["freezes"] if f["final_kind"] == "PERMANENT"}
    wanted = {f["account_id"]: f for f in expected["freezes"]}
    for account_id, amount in frozen.items():
        if account_id not in wanted:
            found.append(f"froze {account_id} for good, which should stay free")
        elif amount != wanted[account_id]["amount"]:
            found.append(f"froze {amount} in {account_id}, expected {wanted[account_id]['amount']}")
    found += [f"did not freeze {a}" for a, f in wanted.items() if f["required"] and a not in frozen]
    if got.get("releases", []) != expected["releases"]:
        found.append(f"released {got.get('releases', [])}, expected {expected['releases']}")
    return found


if __name__ == "__main__":
    cases = json.loads((ROOT / "tests/cases/unseen.json").read_text(encoding="utf8"))["cases"]
    right = 0
    for item in cases:
        case, read = item["case"], item["read"]
        now = datetime.fromisoformat(case["event"]["at"]) + timedelta(minutes=MINUTES_TO_ASK)
        got = (release_request(case, read["amount"], now) if read["intent"] == "ASK_RELEASE"
               else theft(case, read["story"], read["amount"], now))
        wrong = misses(got, item["expected"])
        right += not wrong
        print(f"{case['case']} {'MISS' if wrong else 'ok  '} {item['expected']['in_plain_words']}")
        print(f"     {got['outcome']} {[(f['account_id'], f['amount'], f['final_kind']) for f in got['freezes']]}")
        print("     " + "; ".join(got["notes"]))
        for line in wrong:
            print("     !! " + line)
    print(f"{right} of {len(cases)} right")
