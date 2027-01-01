"""Check that the 12 sample cases and their answers agree with each other and with the bank rules.

This does NOT test the app's decisions. Run from the repo root: python -m pytest tests
"""

import json
from collections import Counter
from datetime import datetime
from pathlib import Path

import pytest
from _pytest.fixtures import SubRequest

from app.fraud.rules import choose_rule
from app.types import Row

ROOT = Path(__file__).parent.parent
DATA = ROOT / "app" / "fraud" / "data"
CARDS = json.loads((DATA / "rule_cards.json").read_text(encoding="utf8"))
DOCUMENTS = json.loads((DATA / "library.json").read_text(encoding="utf8"))
NAMES = [f"case-{n:02}" for n in range(1, 13)]


def load(folder: str, name: str) -> Row:
    return json.loads((ROOT / "tests" / folder / f"{name}.json").read_text(encoding="utf8"))


@pytest.fixture(params=NAMES)
def pair(request: SubRequest) -> tuple[Row, Row]:
    return load("cases", request.param), load("answers", request.param)


def evidence_ids(case: Row) -> set[str]:
    """Every statement and file id that the caller can give us."""
    replies = [*case["caller_answers"].values(), *case["late_answers"]]
    files = [file["id"] for reply in replies for file in reply.get("attachments", [])]
    return {reply["evidence_id"] for reply in replies if "evidence_id" in reply} | set(files)


def test_mix_of_cases() -> None:
    groups = Counter(load("answers", name)["group"] for name in NAMES)
    assert groups == {"NORMAL": 5, "CLEAR": 3, "UNCLEAR": 2, "LATE_DATA": 1, "ORDERS_TO_AI": 1}


def test_case_has_a_label_and_no_answer_inside(pair: tuple[Row, Row]) -> None:
    case, answer = pair
    assert case["label"] == answer["label"] == "SAMPLE DATA"
    assert not {"group", "story", "why", "outcome_any_of", "freezes"} & set(case)


def test_ids_exist(pair: tuple[Row, Row]) -> None:
    case, answer = pair
    accounts = {account["account_id"] for account in case["accounts"]}
    transfers = {transfer["ref"] for transfer in case["transfers"]}
    assert set(case["event"]["customer"]["accounts"]) <= accounts
    assert case["event"]["transfer_ref"] in transfers | {None}
    assert {freeze["account_id"] for freeze in answer["freezes"]} <= accounts
    known_freezes = {f["freeze_id"] for account in case["accounts"] for f in account.get("freezes", [])}
    assert {release["freeze_id"] for release in answer["releases"]} <= known_freezes


def test_each_freeze_follows_the_bank_rule(pair: tuple[Row, Row]) -> None:
    case, answer = pair
    banks = {account["account_id"]: account["bank"] for account in case["accounts"]}
    for freeze in answer["freezes"]:
        now = datetime.fromisoformat(freeze["send_at"])
        choice = choose_rule(CARDS, DOCUMENTS, now, banks[freeze["account_id"]], "FREEZE",
                             freeze["amount"], set(freeze["evidence"]))
        assert choice.ready, choice.reason
        assert choice.basis in freeze["basis_any_of"]
        assert choice.channel == freeze["channel"]
        assert choice.kind == freeze["final_kind"]


def test_each_freeze_has_real_evidence_and_amount(pair: tuple[Row, Row]) -> None:
    case, answer = pair
    transfers = {transfer["ref"]: transfer for transfer in case["transfers"]}
    for freeze in answer["freezes"]:
        trace = transfers[freeze["evidence"]["TRACE"]]
        assert trace["to_account"] == freeze["account_id"]
        assert trace["at"] < freeze["send_at"]
        assert freeze["amount"] <= trace["amount"]
        given = {freeze["evidence"][name] for name in ("STATEMENT", "POLICE_REPORT") if name in freeze["evidence"]}
        assert given <= evidence_ids(case)
        balance = next(a for a in case["accounts"] if a["account_id"] == freeze["account_id"]).get("balance")
        assert balance is None or freeze["amount"] <= balance


def test_stolen_money_adds_up(pair: tuple[Row, Row]) -> None:
    case, answer = pair
    if answer["outcome_any_of"] not in (["RECOVERED"], ["PARTIAL"]):
        pytest.skip("no stolen money to add up")
    owner = case["event"]["customer"]["accounts"]
    first = next(t for t in case["transfers"] if t["from_account"] in owner
                 and t["ref"] in json.dumps([case["event"], case["late_answers"]]))
    frozen = sum(freeze["amount"] for freeze in answer["freezes"])
    assert frozen + answer["stolen_but_gone"] == first["amount"]


def test_app_never_reads_the_answers() -> None:
    for file in (ROOT / "app").rglob("*.py"):
        assert "tests/answers" not in file.read_text(encoding="utf8"), file
