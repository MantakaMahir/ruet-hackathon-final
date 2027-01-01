"""An officer corrects a decision, and the same theft comes again in a new run. The city and the AI are pretend.

They need the local database: python -m pytest app/worker
"""
import asyncio
import json
from collections.abc import Callable, Iterator
from typing import Any, cast

import pytest

from app.ai import checks
from app.ai import steps as ai
from app.ai.shapes import Texts
from app.ai.steps import StepResult
from app.city.client import CityClient
from app.fraud import score
from app.types import Row
from app.web import corrections, page_data
from app.worker import theft
from app.worker.cases import advance_case
from app.worker.database import all_rows, as_json, one, run_sql, the_row
from app.worker.run_state import RunState
from app.worker.test_release_case import ROOT, PretendCity

OLD, NEW = "test-correct-old", "test-correct-new"
CLAIM = {"amount": 60000, "transfer_ids": [], "account_ids": []}


class City(PretendCity):
    """Also freezes what we ask for."""

    async def get(self, run_id: str, path: str, params: None = None) -> Row:
        if path.startswith("/transfers/"):
            return next(t for t in self.case["transfers"] if path.endswith(t["ref"]))
        return await super().get(run_id, path, params)

    async def post(self, run_id: str, path: str, body: Row, key: str | None = None) -> Row:
        if body.get("type") not in ("REQUEST_FREEZE", "WATCH_ACCOUNT"):
            return await super().post(run_id, path, body, key)
        self.sent.append(body)
        number = f"{run_id}-{len(self.sent)}"
        return {"action_id": f"A-{number}", "type": body["type"], "ready_at": self.case["event"]["at"],
                "result": {"status": "ACCEPTED", "kind": "PERMANENT", "freeze_id": f"FZ-{number}", "ends_at": "2027-01-02T12:00:00+06:00"}}


def viewer(bank: str, role: str = "OFFICER") -> Row:
    return {"id": None, "role": role, "bank": bank, "approved": True, "bank_status": "APPROVED"}


@pytest.fixture
def look(monkeypatch: pytest.MonkeyPatch) -> Iterator[Callable[..., Any]]:
    """Play case 8, a theft to a new account, in a run of its own. Returns the freezes we asked for."""
    async def fixed_texts(language: str, for_caller: Row, for_bank: Row, caller_is_owner: bool,
                          caller_text: str = "") -> StepResult[Texts]:
        return StepResult(checks.fixed_texts(language, for_caller, for_bank, caller_is_owner, caller_text), [])

    async def no_opinion(*_: Row | RunState | str) -> int:
        return 0
    monkeypatch.setattr(ai, "write_texts", fixed_texts)
    monkeypatch.setattr(theft, "second_opinion", no_opinion)

    def clean() -> None:
        run_sql("DELETE FROM runs WHERE run_key IN (%s, %s)", OLD, NEW)
    clean()

    def play(key: str, change: Callable[..., Any] = lambda case: None) -> list[int]:
        case = json.loads((ROOT / "tests/cases/case-08.json").read_text(encoding="utf8"))
        change(case)
        event, city = case["event"], City(case)
        if not one("SELECT 1 AS yes FROM runs WHERE run_key = %s", key):
            run_sql("INSERT INTO runs (run_key, city_run_id, seconds_per_minute, starts_at, ends_at, clock_city, clock_real)"
                    " VALUES (%s, 'R-1', 9, %s, %s::timestamptz + interval '1 hour', %s::timestamptz + interval '6 minutes',"
                    " now())", key, *[event["at"]] * 3)
            run_sql("INSERT INTO cases (run_key, case_id, victim_bank) VALUES (%s, 'K-1', %s)", key, event["bank"])
            read = {"language": "ENGLISH", "intent": "REPORT_THEFT", "story_type": "UNAUTHORISED", "quotes": [],
                    "claims_to_be_someone_else": False, "claims": CLAIM}
            run_sql("INSERT INTO messages (run_key, message_id, case_id, at, bank, text, read_result)"
                    " VALUES (%s, 'M-1', 'K-1', %s, %s, %s, %s)", key, event["at"], event["bank"], event["text"],
                    as_json({"read": read, "accounts": event["customer"]["accounts"]}))
        asyncio.run(advance_case(RunState(key, cast(CityClient, city)), {"case_id": "K-1"}))
        return [body["amount"] for body in city.sent if body.get("type") == "REQUEST_FREEZE"]

    yield play
    clean()


def decision(key: str) -> Row:
    return all_rows("SELECT * FROM steps WHERE run_key = %s AND type = 'ACCOUNT_SCORE' ORDER BY id DESC", key)[0]


def correct(verdict: str) -> str:
    found = decision(OLD)
    corrections.save(viewer(found["bank"]), OLD, "K-1", found["about"]["account_id"], verdict, "PRIVATE-WHY he sells phones")
    return found["bank"]


def sends_it_on(case: Row) -> None:
    """The receiver takes 50,000 of the 60,000 Tk as cash, four minutes later."""
    stolen = case["transfers"][-1]
    minute = int(stolen["at"][14:16]) + 4
    case["transfers"].append({**stolen, "ref": "TX-OUT", "amount": 50000, "at": f"{stolen['at'][:14]}{minute:02}{stolen['at'][16:]}",
                              "from_account": stolen["to_account"], "from_bank": stolen["to_bank"],
                              "to_account": "CASH", "to_bank": "CASH"})


def test_a_new_run_uses_the_correction_and_shows_it(look: Callable[..., Any]) -> None:
    assert look(OLD) == [60000] and "correction" not in decision(OLD)["reason"]
    bank = correct("HONEST")
    assert look(NEW) == [60000]  # still clear enough, but less sure than before
    step = decision(NEW)
    assert step["confidence"] == decision(OLD)["confidence"] - score.OFFICER_SIGN
    assert "A bank officer's correction" in step["reason"]

    used = corrections.for_case(viewer(bank), NEW, "K-1")["used"][step["id"]]
    assert used["why"] == "PRIVATE-WHY he sells phones" and used["may_open"] and (used["run_key"], used["case_id"]) == (OLD, "K-1")
    other = viewer(the_row("SELECT victim_bank FROM cases WHERE run_key = %s", NEW)["victim_bank"])
    assert corrections.for_case(other, NEW, "K-1") == {"doubts": [], "open": {}, "used": {}}
    assert "PRIVATE-WHY" not in str(page_data.get_case(other, NEW, "K-1"))
    assert "PRIVATE-WHY" not in str(all_rows("SELECT * FROM steps WHERE run_key = %s", NEW))  # so no report and no AI gets it


def test_stronger_signs_win_and_end_the_correction(look: Callable[..., Any], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(score, "OFFICER_SIGN", 30)  # so that the correction decides this case
    look(OLD)
    correct("HONEST")
    assert look(NEW) == []
    assert look(NEW, sends_it_on) == [10000]  # all that is left
    step = decision(NEW)
    assert "do not follow it" in step["reason"]
    assert corrections.for_case(viewer(step["bank"]), NEW, "K-1")["used"][step["id"]]["followed"] is False
    assert one("SELECT 1 AS yes FROM corrections WHERE run_key = %s AND taken_back_at_real IS NULL", OLD) is None


def test_an_account_that_sends_money_on_is_frozen_at_once(look: Callable[..., Any]) -> None:
    look(OLD)
    correct("HONEST")
    assert look(NEW, sends_it_on) == [10000]
    assert one("SELECT 1 AS yes FROM corrections WHERE run_key = %s AND taken_back_at_real IS NULL", OLD)  # it held nothing back


@pytest.mark.parametrize("verdict, says", [("HONEST", "is honest"), ("FREEZE", "should have been frozen")])
def test_an_objection_makes_its_own_case_unsure(look: Callable[..., Any], verdict: str, says: str) -> None:
    look(OLD)
    correct(verdict)
    look(OLD)
    account_id = decision(OLD)["about"]["account_id"]
    assert f"A bank officer says that {account_id} {says}" in decision(OLD)["unsure_about"]
    assert one("SELECT unsure FROM cases WHERE run_key = %s", OLD) == {"unsure": True}
    look(NEW)  # an account like it in another case: a correction, but no objection to that decision
    assert "A bank officer says" not in (decision(NEW)["unsure_about"] or "")


def test_honest_counts_when_the_officer_saw_the_stronger_signs(look: Callable[..., Any]) -> None:
    """One officer, one thief: the mark takes 15 points and shows on the page, but the freeze stays."""
    look(OLD, sends_it_on)
    bank = correct("HONEST")
    assert look(NEW, sends_it_on) == [10000]
    step = decision(NEW)
    assert {"why": "A bank officer said that such an account is honest", "points": -score.OFFICER_SIGN} in step["points"]
    assert corrections.for_case(viewer(bank), NEW, "K-1")["used"][step["id"]]["followed"] is True
    assert one("SELECT 1 AS yes FROM corrections WHERE run_key = %s AND taken_back_at_real IS NULL", OLD)


def test_a_correction_that_was_taken_back_is_not_used(look: Callable[..., Any]) -> None:
    look(OLD)
    bank = correct("HONEST")
    made = the_row("SELECT id FROM corrections WHERE run_key = %s", OLD)["id"]
    assert not corrections.take_back(viewer("SOME-OTHER-BANK"), OLD, "K-1", made)
    assert corrections.take_back(viewer(bank), OLD, "K-1", made)
    assert look(NEW) == [60000] and "correction" not in decision(NEW)["reason"]


def test_a_wrong_freeze_is_no_sign_against_the_account(look: Callable[..., Any]) -> None:
    look(OLD)
    account_id = decision(OLD)["about"]["account_id"]
    run_sql("INSERT INTO freezes (run_key, freeze_id, case_id, bank, account_id, status) VALUES (%s, 'F-X', 'K-1', 'X', %s, 'ACTIVE')",
            OLD, account_id)
    assert theft.frozen_by_another_case(OLD, "K-2", account_id)
    correct("HONEST")
    assert not theft.frozen_by_another_case(OLD, "K-2", account_id)
