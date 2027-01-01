"""Play the hard cases, and then the ten older unseen ones, with the real AI reading the words.

    python -m tests.run_hard hard       (or: unseen. Needs the LLM settings in .env)

Real: the AI reading of the message and of the caller's later answers, how the app joins them, finding the
payment, tracing, both scores, the bank rules and the amounts.
Not real: the identity check, the bank's answers (every freeze is accepted), the time each step takes, the
second opinion of the strong model (it can never lift a case to a permanent freeze), and all replies.
A thank-you, spam or a question gets only a reply, so it counts as "nothing frozen" (REJECTED).
"""
import asyncio
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, cast

from dotenv import load_dotenv

load_dotenv()  # before the app is imported, because it reads the model names at once
sys.path.insert(0, str(Path(__file__).parent))

from run_cases import MINUTES_TO_ASK, ROOT, listing, look_up, release_request, theft  # noqa: E402
from run_unseen import misses  # noqa: E402

from app.ai.steps import read_message  # noqa: E402
from app.city.client import CityError  # noqa: E402
from app.types import Row  # noqa: E402
from app.worker import caller, money  # noqa: E402
from app.worker.run_state import RunState  # noqa: E402

LATER = "{}\n\nLater, the bank asked how it happened. The customer answered: {}"  # as in caller.read_answers()


class City:
    """Only the lookups that find_payment() needs."""

    def __init__(self, case: Row, now: datetime) -> None:
        self.case, self.now, self.transfers = case, now, dict[str, Row]()

    def row(self) -> datetime:
        return self.now

    async def get(self, path: str) -> Row:
        kind, item, *rest = path.strip("/").split("/")
        rows = self.case[kind]
        found = next((r for r in rows if item in (r.get("account_id"), r.get("ref"))), None)
        if not found:
            raise CityError(404, "NOT_FOUND")
        return listing(self.case, found) if rest else found


def join(first: Row, later: list[Row]) -> tuple[Row, str]:
    """The app's own claim_and_story(), with the answers from here and not from the database."""
    caller.deciding_message = lambda *_: {"message_id": "M", "first_id": "M"}
    caller.all_rows = lambda *_: [{"later": read} for read in later]
    return caller.claim_and_story("TEST", "K-1", first)


async def play(case: Row) -> tuple[Row, str, float]:
    event, costs = case["event"], []

    async def read(text: str, *more: Any) -> Row:
        step = await read_message(text, *more)
        costs.extend(usage["cost_usd"] or 0 for usage in step.usage)
        assert not step.used_fallback, "the AI did not answer"
        return step.data.model_dump()

    def answer(info: str) -> str:
        return case["caller_answers"].get(info, {}).get("text", "")

    now = datetime.fromisoformat(event["at"]) + timedelta(minutes=MINUTES_TO_ASK)
    own = event["customer"]["accounts"]
    first = await read(event["text"], event["transfer_ref"], own)
    intent, later = first["intent"], []
    said = f"{intent} {first['story_type']} {first['claims']['amount']} {first['claims']['transfer_ids']}"
    frozen = [f for account_id in own for f in look_up(case, account_id)[0].get("freezes", [])]
    if intent in ("QUESTION", "THANKS", "SPAM"):
        return {"freezes": [], "outcome": "REJECTED", "notes": ["only a reply, no case"]}, said, sum(costs)
    if intent == "ASK_RELEASE" or intent == "UNCLEAR" and frozen:
        if not frozen:
            return {"freezes": [], "outcome": "REJECTED", "notes": ["no freeze to lift"]}, said, sum(costs)
        if text := answer("SOURCE_OF_MONEY"):
            later.append(await read(text))
        got = await asyncio.to_thread(release_request, case, join(first, later)[0]["amount"], now)  # it has its own event loop
        return got, said, sum(costs)

    asks = intent in ("REPORT_THEFT", "UNCLEAR")
    if asks and (text := answer("HOW_IT_HAPPENED")):
        later.append(await read(LATER.format(event["text"], text)))
        said += f" | with the answer: {later[0]['intent']} {later[0]['story_type']} {later[0]['claims']['amount']}"
    claim, story = join(first, later)
    city, words = cast(RunState, City(case, now)), "\n".join([event["text"], answer("HOW_IT_HAPPENED")])
    told_first = first["claims"] | {"for_somebody_else": claim["for_somebody_else"]}
    match = await money.find_payment(city, told_first, own, words)
    if match["sure"]:
        claim = told_first
    else:
        match = await money.find_payment(city, claim, own, words)
    if not match["sure"] and asks:
        texts = [answer(info) for info in ("TRANSACTION_ID", "AMOUNT_AND_TIME") if answer(info)]
        later += [await read(text) for text in texts]
        claim, story = join(first, later)
        match = await money.find_payment(city, claim, own, "\n".join([words, *texts]))
    if not match["sure"]:
        return {"freezes": [], "outcome": "REJECTED", "notes": ["No sure payment: " + match["why"]]}, said, sum(costs)
    return theft(case, story, claim["amount"], now, {**claim, "transfer_ids": match["refs"]}), f"{said} | story: {story}", sum(costs)


async def main(name: str) -> None:
    money.city_now = lambda now: now
    items = json.loads((ROOT / f"tests/cases/{name}.json").read_text(encoding="utf8"))["cases"]
    right = cost = 0
    for item, result in zip(items, await asyncio.gather(*[play(i["case"]) for i in items], return_exceptions=True)):
        expected = item["expected"]
        print(f"{item['case']['case']} {expected['in_plain_words']}")
        if isinstance(result, BaseException):
            print(f"     !! not played: {type(result).__name__} {result}")
            continue
        got, said, paid = result
        wrong = misses(got, expected)
        right, cost = right + (not wrong), cost + paid
        print(f"     AI: {said}")
        print(f"     {'MISS' if wrong else 'ok'}: {got['outcome']} {got.get('releases', '')}"
              f" {[(f['account_id'], f['amount'], f['final_kind']) for f in got['freezes']]}")
        print("     " + "; ".join(got["notes"]))
        for line in wrong:
            print("     !! " + line)
    print(f"{right} of {len(items)} right, ${cost:.4f}")


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
