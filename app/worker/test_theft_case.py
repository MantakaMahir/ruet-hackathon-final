"""A theft report, from the saved message to the freeze request. The city is pretend, and no AI is called.

They need the local database: python -m pytest app/worker
"""
import asyncio
import json
from pathlib import Path
from typing import cast

import pytest

from app.city.client import CityClient, CityError
from app.db.connection import load_env
from app.types import Row
from app.web import page_data
from app.worker.cases import advance_case
from app.worker.database import all_rows, as_json, run_sql
from app.worker.run_state import RunState
from app.worker.test_release_case import PretendCity

load_env()
CASE = json.loads((Path(__file__).parents[2] / "tests/cases/case-06.json").read_text(encoding="utf8"))
KEY = "test-theft-case"


class City(PretendCity):
    async def get(self, run_id: str, path: str, params: None = None) -> Row:
        if not path.startswith("/transfers/"):
            return await super().get(run_id, path, params)
        found = next((t for t in self.case["transfers"] if path.endswith(f"/{t['ref']}")), None)
        if not found:
            raise CityError(404, "TRANSFER_NOT_FOUND")
        return found

    async def post(self, run_id: str, path: str, body: Row, key: str | None = None) -> Row:
        self.sent.append(body)
        return {"action_id": f"A-{len(self.sent)}", "type": body["type"], "ready_at": self.case["event"]["at"], "result": None}


def report(city: City, accounts: list[str], for_other: bool = False, amount: int | None = None) -> None:
    """One message about the transfer of this case, and everything the worker does with it."""
    event = city.case["event"]
    read = {"language": "ENGLISH", "intent": "REPORT_THEFT", "story_type": "TRICKED", "claims_to_be_someone_else": for_other, "quotes": [],
            "claims": {"amount": amount, "transfer_ids": [event["transfer_ref"]], "account_ids": []}}
    run_sql("DELETE FROM runs WHERE run_key = %s", KEY)
    run_sql("INSERT INTO runs (run_key, city_run_id, seconds_per_minute, starts_at, ends_at, clock_city, clock_real)"
            " VALUES (%s, 'R-1', 9, %s, %s::timestamptz + interval '1 hour', %s, now())", KEY, *[event["at"]] * 3)
    run_sql("INSERT INTO cases (run_key, case_id, victim_bank) VALUES (%s, 'K-1', %s)", KEY, event["bank"])
    run_sql("INSERT INTO messages (run_key, message_id, case_id, at, bank, text, read_result) VALUES (%s, 'M-1', 'K-1', %s, %s, 'help', %s)",
            KEY, event["at"], event["bank"], as_json({"read": read, "accounts": accounts}))
    asyncio.run(advance_case(RunState(KEY, cast(CityClient, city)), {"case_id": "K-1"}))


@pytest.mark.parametrize("own, for_other, amount, freezes", [
    (True, False, None, True),      # the owner of the account
    (False, True, 45000, True),     # an honest helper, such as a husband for his wife
    (False, False, None, False),    # a stranger who only names the transfer
    (False, False, 45000, False),   # a stranger who calls the money their own
    (False, True, None, False),     # a helper who knows nothing about the payment: we ask first
])
def test_a_stranger_gets_nobody_frozen(own: bool, for_other: bool, amount: int | None, freezes: bool) -> None:
    event, city = CASE["event"], City(CASE)
    stranger = {**CASE["accounts"][0], "account_id": "BC-0001", "owner": "Somebody Else"}
    city.case = {**CASE, "accounts": [*CASE["accounts"], stranger]}
    try:
        report(city, event["customer"]["accounts"] if own else ["BC-0001"], for_other, amount)
        assert any(body["type"] == "REQUEST_FREEZE" for body in city.sent) is freezes
        asked = {body.get("info") for body in city.sent}
        assert freezes or {"HOW_IT_HAPPENED", "AMOUNT_AND_TIME"} <= asked  # an honest helper can still answer
        traced = all_rows("SELECT 1 FROM hops WHERE run_key = %s", KEY)
        assert bool(traced) is freezes  # so a stranger's report also adds no "other victim" to another case
    finally:
        run_sql("DELETE FROM runs WHERE run_key = %s", KEY)


def test_two_victims_of_one_account_are_linked_on_both_pages() -> None:
    event = CASE["event"]
    first = next(t for t in CASE["transfers"] if t["ref"] == event["transfer_ref"])
    victim = next(a for a in CASE["accounts"] if a["account_id"] == first["from_account"])
    case = {**CASE, "accounts": [*CASE["accounts"], {**victim, "account_id": "BC-0001", "owner": "Second Victim"}],
            "transfers": [*CASE["transfers"], {**first, "ref": "TX-SECOND", "from_account": "BC-0001"}]}
    city = City(case)
    try:
        report(city, event["customer"]["accounts"])
        run_sql("INSERT INTO cases (run_key, case_id, victim_bank) VALUES (%s, 'K-2', %s)", KEY, event["bank"])
        run_sql("INSERT INTO messages (run_key, message_id, case_id, at, bank, text, read_result)"
                " SELECT run_key, 'M-2', 'K-2', at, bank, text, jsonb_set(jsonb_set(read_result, '{accounts}', '[\"BC-0001\"]'),"
                " '{read,claims,transfer_ids}', '[\"TX-SECOND\"]') FROM messages WHERE run_key = %s", KEY)
        asyncio.run(advance_case(RunState(KEY, cast(CityClient, city)), {"case_id": "K-2"}))
        admin = {"role": "ADMIN", "bank": None, "approved": True}
        assert {row["case_id"] for row in page_data.list_cases(admin) if row["run_key"] == KEY and row["linked"]} == {"K-1", "K-2"}
        for case_id, other in (("K-1", "K-2"), ("K-2", "K-1")):
            shown = page_data.get_case(admin, KEY, case_id)
            assert shown and (other, first["to_account"]) in [(link["case_id"], link["account"]) for link in shown["linked_cases"]]
    finally:
        run_sql("DELETE FROM runs WHERE run_key = %s", KEY)


def test_the_case_shows_how_sure_we_are_about_the_money_that_is_still_there() -> None:
    case = json.loads((Path(__file__).parents[2] / "tests/cases/case-07.json").read_text(encoding="utf8"))
    case["transfers"][-1]["amount"] = 45000  # the first receiver, with the higher score, took out all that he had not sent on
    try:
        report(City(case), case["event"]["customer"]["accounts"])
        sure = [row["confidence"] for row in all_rows("SELECT confidence FROM steps WHERE run_key = %s AND type = 'ACCOUNT_SCORE' ORDER BY id", KEY)]
        assert sure[0] > sure[1] == all_rows("SELECT confidence FROM cases WHERE run_key = %s", KEY)[0]["confidence"]
    finally:
        run_sql("DELETE FROM runs WHERE run_key = %s", KEY)
