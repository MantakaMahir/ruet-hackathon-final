"""A request to lift a freeze, from the saved message to the closed case. The city and the AI are pretend.

They need the local database: python -m pytest app/worker
"""
import asyncio
import json
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any, cast

import pytest

from app.ai import checks
from app.ai import steps as ai
from app.ai.steps import StepResult
from app.city.client import CityClient, CityError
from app.db.connection import load_env
from app.types import Row
from app.worker.cases import advance_case
from app.worker.database import as_json, run_sql, the_row
from app.worker.run_state import RunState

load_env()
ROOT = Path(__file__).parents[2]
KEY = "test-release"


class PretendCity:
    """Answers lookups from one case file, and accepts everything we send."""

    def __init__(self, case: Row) -> None:
        self.case, self.sent = case, []

    async def documents(self, run_id: str) -> list[Row]:
        return json.loads((ROOT / "app/fraud/data/library.json").read_text(encoding="utf8"))

    async def get(self, run_id: str, path: str, params: None = None) -> Row:
        if path.startswith("/freezes/"):  # every release is accepted, so a freeze we asked to lift is gone
            asked = {body.get("freeze_id") for body in self.sent}
            freeze = next(f for a in self.case["accounts"] for f in a.get("freezes", []) if path.endswith(f["freeze_id"]))
            return {**freeze, "status": "RELEASED" if freeze["freeze_id"] in asked else freeze["status"]}
        account_id = path.split("/")[2]
        account = next((a for a in self.case["accounts"] if a["account_id"] == account_id), None)
        if not account:
            raise CityError(404, "ACCOUNT_NOT_FOUND")
        if not path.endswith("/transfers"):
            return account
        return {"transfers": [
            {"ref": t["ref"], "at": t["at"], "amount": t["amount"], "memo": t["memo"], "dir": "OUT" if out else "IN",
             "other": t["to_account" if out else "from_account"], "other_bank": t["to_bank" if out else "from_bank"]}
            for t in self.case["transfers"] if account_id in (t["from_account"], t["to_account"])
            for out in [t["from_account"] == account_id]]}

    async def post(self, run_id: str, path: str, body: Row, key: str | None = None) -> Row:
        self.sent.append(body)
        if path.endswith(("/close", "/reply")):
            return {}
        result = ({"status": "NONE"} if body["type"] == "ASK_CALLER" else
                  {"status": "ACCEPTED", "freeze_id": body["freeze_id"]})
        return {"action_id": f"A-{len(self.sent)}", "type": body["type"], "ready_at": self.case["event"]["at"],
                "result": result}


@pytest.fixture
def ask(monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[..., Any]]:
    async def fixed_texts(language: str, for_caller: Row, for_bank: Row, caller_is_owner: bool,
                          caller_text: str = "") -> StepResult[Any]:
        return StepResult(checks.fixed_texts(language, for_caller, for_bank, caller_is_owner, caller_text), [])
    monkeypatch.setattr(ai, "write_texts", fixed_texts)

    def run_case(number: str, change: Callable[..., Any] = lambda case: None, **read: Row) -> tuple[str, list[Row]]:
        case = json.loads((ROOT / f"tests/cases/case-{number}.json").read_text(encoding="utf8"))
        change(case)
        event, city = case["event"], PretendCity(case)
        run_sql("DELETE FROM runs WHERE run_key = %s", KEY)
        run_sql("INSERT INTO runs (run_key, city_run_id, seconds_per_minute, starts_at, ends_at, clock_city, clock_real)"
                " VALUES (%s, 'R-1', 9, %s, %s::timestamptz + interval '1 hour', %s, now())", KEY, *[event["at"]] * 3)
        run_sql("INSERT INTO cases (run_key, case_id, victim_bank) VALUES (%s, 'K-1', %s)", KEY, event["bank"])
        words = {"language": "ENGLISH", "intent": "ASK_RELEASE", "story_type": "NOT_A_LOSS",
                 "claims_to_be_someone_else": False,
                 "claims": {"amount": None, "transfer_ids": [event["transfer_ref"]], "account_ids": []}} | read
        run_sql("INSERT INTO messages (run_key, message_id, case_id, at, bank, text, read_result)"
                " VALUES (%s, 'M-1', 'K-1', %s, %s, %s, %s)", KEY, event["at"], event["bank"], event["text"],
                as_json({"read": words, "accounts": event["customer"]["accounts"]}))

        async def work() -> None:
            run = RunState(KEY, cast(CityClient, city))
            for _ in range(2):  # the second time shows that nothing is sent twice
                await advance_case(run, {"case_id": "K-1"})
        asyncio.run(work())
        outcome = the_row("SELECT outcome FROM cases WHERE run_key = %s", KEY)["outcome"]
        return outcome, [body for body in city.sent if body.get("type") == "RELEASE_FREEZE"]

    yield run_case
    run_sql("DELETE FROM runs WHERE run_key = %s", KEY)


def test_a_regular_salary_is_released_once_with_the_evidence_the_bank_wants(ask: Callable[..., Any]) -> None:
    outcome, releases = ask("03")
    assert outcome == "RELEASED"
    assert [(r["freeze_id"], r["evidence"]) for r in releases] == [("FZ-T0301", ["OH-9301", "TX-T0301"])]
    reason = the_row("SELECT reason FROM steps WHERE run_key = %s AND type = 'SOURCE'", KEY)["reason"]
    assert "Freeze FZ-T0301 holds" in reason and "came with TX-T0301 from" in reason
    assert not the_row("SELECT unsure FROM cases WHERE run_key = %s", KEY)["unsure"]  # the known sender is the proof


def test_a_story_without_bank_records_is_refused(ask: Callable[..., Any]) -> None:
    assert ask("10") == ("RELEASE_REFUSED", [])
    reason = the_row("SELECT reason FROM steps WHERE run_key = %s AND type = 'RELEASE_DECISION'", KEY)["reason"]
    assert "stays" in reason and "allows this" not in reason  # a refusal must not read like a permission


def test_words_that_do_not_match_the_records_are_refused(ask: Callable[..., Any]) -> None:
    claims = {"amount": 5000, "transfer_ids": [], "account_ids": []}
    assert ask("03", claims=claims) == ("RELEASE_REFUSED", [])


def test_an_invented_account_does_not_stop_the_case(ask: Callable[..., Any]) -> None:
    claims = {"amount": None, "transfer_ids": [], "account_ids": ["ZZ-0000"]}
    assert ask("03", claims=claims)[0] == "RELEASED"  # we look at the caller's own account instead


def test_an_account_without_a_freeze_is_rejected(ask: Callable[..., Any]) -> None:
    def no_freeze(case: Row) -> None:
        case["accounts"][0]["freezes"] = []
    assert ask("03", no_freeze) == ("REJECTED", [])


def test_a_payment_much_larger_than_usual_is_refused(ask: Callable[..., Any]) -> None:
    def larger(case: Row) -> None:
        case["transfers"][2]["amount"] = case["accounts"][0]["freezes"][0]["amount"] = 90000
    assert ask("03", larger) == ("RELEASE_REFUSED", [])
