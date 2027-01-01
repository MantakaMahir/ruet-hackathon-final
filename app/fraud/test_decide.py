"""Tests for the final action, the amount to freeze and release requests."""

from typing import Any

import pytest

from app.fraud.decide import cap_to_case_total, decide, decide_release, freeze_amount, review_can_change
from app.fraud.score import Score


@pytest.mark.parametrize("theft, account, action", [
    (90, 65, "FREEZE"), (65, 100, "FREEZE"), (64, 100, "TEMPORARY_OR_WATCH"),
    (90, 50, "TEMPORARY_OR_WATCH"), (49, 90, "ASK_AND_WATCH"), (30, 90, "ASK_AND_WATCH"),
    (29, 100, "REFUSE"), (100, 0, "REFUSE")])
def test_lower_score_decides(theft: int, account: int, action: str) -> None:
    result = decide(Score(theft), Score(account))
    assert result["action"] == action
    assert result["confidence"] == min(theft, account)


def test_review_can_lower_but_never_lift_to_a_permanent_freeze() -> None:
    assert decide(Score(90), Score(60), 10)["confidence"] == 64
    assert decide(Score(90), Score(45), 50)["confidence"] == 55      # 10 at most
    assert decide(Score(90), Score(70), -10)["action"] == "TEMPORARY_OR_WATCH"
    assert decide(Score(90), Score(29, capped_by="honest shop"), 10)["action"] == "REFUSE"


def test_freeze_amount_is_the_smallest_limit() -> None:
    assert freeze_amount(20000, 60000, 0) == 20000       # never the honest money
    assert freeze_amount(20000, 15000, 0) == 15000       # never more than is there
    assert freeze_amount(20000, None, 0) == 20000        # balance hidden
    assert freeze_amount(20000, 60000, 12000) == 8000    # the rest only
    assert freeze_amount(20000, 60000, 25000) == 0


def test_all_freezes_of_a_case_stay_within_the_stolen_amount() -> None:
    stolen, frozen = 50000, 0
    for here in (30000, 20000, 10000):      # the last account would go over the total
        frozen += cap_to_case_total(freeze_amount(here, None, 0), stolen, frozen)
    assert frozen == stolen


def test_release_needs_all_three_proofs() -> None:
    assert decide_release(True, True, True)["action"] == "RELEASE"
    refused = decide_release(True, False, True)
    assert refused["action"] == "REFUSE"
    assert "where the money came from" in refused["reason"]
    assert decide_release(False, True, True)["action"] == "REFUSE"
    assert decide_release(True, True, False)["action"] == "REFUSE"


def test_the_strong_model_is_asked_only_if_it_can_change_the_action() -> None:
    def account(points: int, **cap: Any) -> Score:
        return Score(points, **cap)
    assert not review_can_change(Score(90), account(49, capped_by="Known receiver"))  # stays "ask and watch"
    assert review_can_change(Score(90), account(49))                                  # could become a temporary freeze
    assert review_can_change(Score(90), account(52)) and review_can_change(Score(90), account(35))
    assert not review_can_change(Score(90), account(80))
