"""Why is the permanent freeze bar 65? Play the 12 sample cases with other bars and compare.

    python tests/try_bars.py
"""
import json

from run_cases import READ, ROOT, play, problems

from app.fraud import decide, score
from app.types import Row


def read(folder: str, n: int) -> Row:
    return json.loads((ROOT / f"tests/{folder}/case-{n:02}.json").read_text(encoding="utf8"))


if __name__ == "__main__":
    print("bar | cases right | stolen Tk frozen for good | honest accounts frozen for good")
    for bar in range(50, 91, 5):
        decide.FREEZE_BAR = score.FREEZE_BAR = bar
        right = saved = wrong = 0
        for n in READ:
            got, answer = play(read("cases", n), n), read("answers", n)
            thieves = {f["account_id"] for f in answer["freezes"]}
            final = [f for f in got["freezes"] if f["final_kind"] == "PERMANENT"]
            right += not problems(got, answer)
            saved += sum(f["amount"] for f in final if f["account_id"] in thieves)
            wrong += sum(f["account_id"] not in thieves for f in final)
        print(f"{bar:3} | {right:2} of {len(READ)}    | {saved:>25,} | {wrong}")
