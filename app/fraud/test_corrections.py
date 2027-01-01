"""An officer's correction: which later account it fits, and how far it may move a decision."""
import pytest

from app.fraud.corrections import correction_sentence, find_correction
from app.fraud.decide import decide
from app.fraud.score import CORRECTION_CAP, FREEZE_BAR, OFFICER_SIGN, Score, score_account
from app.types import Row

CERTAIN_THEFT = Score(90)
NEW = {"first_receiver": True, "is_new": True, "far_above_usual": True, "innocent": {"unsupported": True}}
QUIET = {"first_receiver": True, "innocent": {"unsupported": True}}          # no warning sign in the records
MIDDLE = {"first_receiver": True, "far_above_usual": True}                   # a sign, but only 50 points


def row(verdict: str, signs: list[str], account_id: str = "A-1", run_key: str = "old", first_receiver: bool = True,
        id: int = 1) -> Row:
    return {"id": id, "run_key": run_key, "account_id": account_id, "verdict": verdict, "signs": signs,
            "first_receiver": first_receiver}


def decision(facts: Row, *corrections: Row, account_id: str = "A-2") -> tuple[Row, str]:
    facts = {**facts, "correction": find_correction(list(corrections), "new", account_id, facts)}
    return decide(CERTAIN_THEFT, score_account(facts)), correction_sentence(facts)


HONEST = row("HONEST", ["is_new", "far_above_usual"])


def test_honest_stops_a_permanent_freeze_of_that_account_and_says_so() -> None:
    assert decision(NEW)[0]["action"] == "FREEZE"
    choice, words = decision(NEW, {**HONEST, "run_key": "new", "account_id": "A-2"})
    assert choice["action"] == "TEMPORARY_OR_WATCH" and choice["confidence"] <= CORRECTION_CAP
    assert "no permanent freeze" in words


def test_honest_is_only_15_points_for_an_account_like_it() -> None:
    """One click must not stop every later freeze at that bank. It decides only where the case was close."""
    before, (after, words) = decision(NEW)[0], decision(NEW, HONEST)
    assert (after["action"], after["confidence"]) == ("FREEZE", before["confidence"] - OFFICER_SIGN)
    assert "in the account's favour" in words
    close = {**NEW, "innocent": {}}
    assert decision(close)[0]["action"] == "FREEZE" and decision(close, HONEST)[0]["action"] != "FREEZE"


@pytest.mark.parametrize("strong", ["sent_on_fast", "sent_on_in_an_hour", "emptied", "many_accounts", "other_victims",
                                    "other_confirmed_case"])
def test_only_a_stronger_sign_that_the_officer_had_not_seen_outweighs_honest(strong: str) -> None:
    facts = {**NEW, strong: True}
    for same in ({}, {"run_key": "new", "account_id": "A-2"}):  # an account like it, and the account itself
        choice, words = decision(facts, {**HONEST, **same})
        assert choice["action"] == "FREEZE" and "do not follow it" in words
        seen = {**row("HONEST", ["is_new", "far_above_usual", strong]), **same}
        scored = score_account({**facts, "correction": find_correction([seen], "new", "A-2", facts)})
        assert scored.points[-1]["points"] == -OFFICER_SIGN and scored.capped_by is None  # it counts, without the cap
        assert "in the account's favour" in decision(facts, seen)[1]


def test_a_clear_thief_is_frozen_although_an_officer_said_honest() -> None:
    thief = {**NEW, "sent_on_fast": True, "emptied": True}
    seen = row("HONEST", ["is_new", "far_above_usual", "sent_on_fast", "emptied"], account_id="A-2", run_key="new")
    assert decision(thief, seen)[0]["action"] == "FREEZE"


def test_should_have_been_frozen_freezes_nothing_alone() -> None:
    before, (after, words) = decision(QUIET)[0], decision(QUIET, row("FREEZE", []))
    assert after == before and after["action"] != "FREEZE" and "does not count" in words
    innocent = {**NEW, "innocent": {"proven": True, "explanation": "An honest shop"}}
    assert decision(innocent, row("FREEZE", ["is_new"]))[0]["action"] == "REFUSE"
    facts = {**MIDDLE, "correction": row("FREEZE", ["far_above_usual"])}
    assert decide(Score(40), score_account(facts))["action"] == "ASK_AND_WATCH"  # the theft itself is not proven


def test_should_have_been_frozen_is_one_more_sign() -> None:
    assert decision(MIDDLE)[0]["confidence"] < FREEZE_BAR
    assert decision(MIDDLE, row("FREEZE", ["far_above_usual"]))[0]["action"] == "FREEZE"


@pytest.mark.parametrize("correction, fits", [
    (row("HONEST", ["is_new", "far_above_usual", "emptied"]), True),     # the later account looks no worse
    (row("HONEST", ["is_new"]), False),                                  # it shows a sign the officer never saw
    (row("HONEST", ["is_new", "far_above_usual"], first_receiver=False), False),
    (row("FREEZE", ["is_new"]), True), (row("FREEZE", ["is_new", "emptied"]), False), (row("FREEZE", []), False),
    (row("HONEST", [], account_id="A-2", run_key="new"), True),          # the same account in this run
    (row("HONEST", [], account_id="A-2", run_key="old"), False)])        # in another run the id proves nothing
def test_which_accounts_are_alike(correction: Row, fits: bool) -> None:
    assert (find_correction([correction], "new", "A-2", NEW) is not None) is fits


def test_the_same_account_comes_before_an_account_like_it() -> None:
    mine = row("FREEZE", ["is_new"], account_id="A-2", run_key="new", id=1)
    found = find_correction([row("HONEST", ["is_new", "far_above_usual"], id=2), mine], "new", "A-2", NEW)
    assert found and (found["id"], found["same_account"]) == (1, True)
