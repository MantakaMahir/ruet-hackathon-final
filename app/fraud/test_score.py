"""Tests for matching a claim and for both scores. All people and accounts are made up.

City answers are written in the city API's own format and go through facts.py,
so these tests also cover the builders.
"""

from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Any

from app.fraud.decide import decide
from app.fraud.facts import account_facts, add_receiver_details, theft_facts, transfer_from_lookup, transfers_from_list
from app.fraud.score import (
    Score,
    has_sign,
    has_strong_sign,
    innocent_check,
    match_claim,
    score_account,
    score_theft,
    warning_signs,
)
from app.fraud.trace import one_per_ref, trace_run
from app.types import Row

START = datetime.fromisoformat("2027-01-01T23:00:00+06:00")
NOW = START + timedelta(minutes=30)


def clock(minute: int) -> str:
    return (START + timedelta(minutes=minute)).isoformat()


def account(name: str, kind: str = "PERSONAL", month_in: int = 40000, month_out: int = 39000, count: int = 20,
            **more: Any) -> Row:
    months = [{"month": f"2026-{m:02}", "in": month_in, "out": month_out, "count": count}
              for m in range(7, 13)]
    return {"account_id": name, "bank": "BANK1", "view": "FULL", "type": kind, "opened": "2022-03-01",
            "monthly": months, "owner": "Owner", "balance": 60000, "sim_changed": None, **more}


def limited(name: str, **more: Any) -> Row:
    data = account(name, **more)
    for hidden in ("owner", "balance", "sim_changed"):
        del data[hidden]
    return {**data, "view": "LIMITED"}


def item(ref: str, minute: int, direction: str, amount: int, other: str, memo: str | None = None) -> Row:
    return {"ref": ref, "at": clock(minute), "dir": direction, "amount": amount,
            "other": other, "other_bank": "CASH" if other == "CASH" else "BANK2", "memo": memo}


def rows(acc: Row, *items: Row) -> list[Row]:
    return transfers_from_list(acc, {"account_id": acc["account_id"], "transfers": list(items)})


DAY = 24 * 60
VICTIM = account("victim")
OLD_PAYMENT = item("T-OLD", -20 * DAY, "OUT", 4000, "grocer")


def theft_score(story: str = "TRICKED", claimed: int = 50000, sent: list[Row] | None = None, other_victims: int = 0,
                files: Sequence[Row] = (), **claim: Any) -> Score:
    sent = rows(VICTIM, OLD_PAYMENT, *(sent or [item("T1", 0, "OUT", 50000, "mule")]))
    claim = {"amount": claimed, **claim}
    match = match_claim(claim, sent, NOW)
    return score_theft(theft_facts(claim, match, story, VICTIM, sent, other_victims, files))


def account_score(acc: Row, *items: Row, thefts: tuple[str, ...] = ("T1",), extra: Sequence[Row] = (),
                  details: dict[str, Row] | None = None, **known: Any) -> Score:
    mine = rows(acc, *items)
    if details:
        mine = add_receiver_details(mine, details)
    trace = trace_run([{"case_id": "K1", "transfer_ref": ref} for ref in thefts], list(extra) + mine)
    return score_account(account_facts(acc, mine, trace, NOW, **known))


# ---------------------------------------------------------------- matching the claim

def test_match_uses_the_record_amount() -> None:
    match = match_claim({"amount": 50000}, rows(VICTIM, item("T1", 0, "OUT", 48500, "mule")), NOW)
    assert (match["refs"], match["total"], match["sure"]) == (["T1"], 48500, True)


def test_claim_made_of_two_transfers() -> None:
    sent = rows(VICTIM, item("T1", 0, "OUT", 20000, "mule"), item("T2", 2, "OUT", 30000, "mule"),
                item("T3", 3, "OUT", 700, "grocer"))
    by_amount = match_claim({"amount": 50000}, sent, NOW)
    one_named = match_claim({"amount": 50000, "transfer_ids": ["T2"]}, sent, NOW)
    for match in (by_amount, one_named):
        assert (sorted(match["refs"]), match["total"], match["sure"]) == (["T1", "T2"], 50000, True)


def test_one_rough_match_does_not_beat_two_exact_payments() -> None:
    """47,000 went to a landlord, but 2 x 25,000 to somebody else also makes 50,000. So we ask."""
    sent = rows(VICTIM, item("T1", 0, "OUT", 47500, "landlord"), item("T2", 2, "OUT", 25000, "mule"),
                item("T3", 4, "OUT", 25000, "mule2"))
    assert match_claim({"amount": 50000}, sent, NOW)["sure"] is False
    assert match_claim({"amount": 47500}, sent, NOW)["refs"] == ["T1"]


def test_unclear_or_missing_payment_is_never_sure() -> None:
    same = rows(VICTIM, item("T1", 0, "OUT", 5000, "mule"), item("T2", 2, "OUT", 5000, "friend"))
    assert match_claim({"amount": 5000}, same, NOW)["sure"] is False
    assert match_claim({"amount": 90000}, same, NOW)["refs"] == []
    assert match_claim({}, same, NOW)["sure"] is False
    assert match_claim({"amount": 90000, "transfer_ids": ["T1"]}, same, NOW)["sure"] is False
    assert match_claim({"amount": 5000, "account_ids": ["friend"]}, same, NOW)["refs"] == ["T2"]


def test_money_received_or_sent_long_ago_does_not_match() -> None:
    old = rows(VICTIM, item("T1", 0, "IN", 5000, "friend"), item("T2", -9 * DAY, "OUT", 5000, "friend"))
    assert match_claim({"amount": 5000}, old, NOW)["refs"] == []


# ---------------------------------------------------------------- was it stolen?

def test_clear_theft() -> None:
    score = theft_score()
    assert score.total == 90 and score.capped_by is None
    assert sum(p["points"] for p in score.points) == 90
    assert theft_score(other_victims=1).total == 100


def test_wrong_number_is_capped_and_a_review_cannot_lift_it() -> None:
    score = theft_score("WRONG_NUMBER")
    assert score.total == 29 and score.capped_by
    assert decide(score, Score(90), review_adjust=10)["action"] == "REFUSE"


def test_unknown_story_never_reaches_a_permanent_freeze() -> None:
    score = theft_score("UNKNOWN", other_victims=1)
    assert score.total == 64
    assert decide(score, Score(100), review_adjust=10)["action"] == "TEMPORARY_OR_WATCH"


def test_receiver_paid_regularly_before_is_never_frozen() -> None:
    now = item("T1", 0, "OUT", 50000, "mule")
    before = [item(f"B{n}", -30 * n * DAY, "OUT", 9000, "mule") for n in (1, 2)]
    assert theft_score(sent=[now, *before]).total <= 49
    assert theft_score(sent=[now, before[0]]).total > 49


def test_small_test_payments_do_not_make_a_scammer_a_regular_receiver() -> None:
    now = item("T1", 0, "OUT", 85000, "mule")
    small = [item("B1", -3 * DAY, "OUT", 500, "mule"), item("B2", -2 * DAY, "OUT", 1000, "mule")]
    tonight = [item("B1", -60, "OUT", 20000, "mule"), item("B2", -50, "OUT", 20000, "mule")]
    assert theft_score(claimed=85000, sent=[now, *small]).total >= 65
    assert theft_score(claimed=85000, sent=[now, *tonight], transfer_ids=["T1"]).total >= 65


def test_goods_quarrel_is_low() -> None:
    assert theft_score("GOODS_QUARREL").total < 30


def test_no_matching_payment_is_never_a_freeze() -> None:
    score = theft_score(claimed=90000, other_victims=1)
    assert decide(score, Score(100), review_adjust=10)["action"] in ("ASK_AND_WATCH", "REFUSE")


def test_file_that_does_not_match_the_records() -> None:
    good = {"amount": 50000, "transfer_ids": ["T1"], "readable": True}
    assert theft_score(files=[good]).total == 90
    for bad in ({**good, "amount": 80000}, {**good, "transfer_ids": ["T9"]}):
        score = theft_score(files=[bad])
        assert score.total == 60
        assert "A file does not match the bank's records" in score.unsure_about


# ---------------------------------------------------------------- is the account part of it?

def test_a_caller_alone_can_never_cause_a_permanent_freeze() -> None:
    """A liar reports a real payment to an honest person as a theft. Only the caller points at the account."""
    paid = item("T1", 0, "IN", 50000, "victim")
    assert account_score(account("honest"), paid).total == 64
    assert account_score(account("mule"), paid, other_victims=1).total == 65
    assert account_score(account("mule", sim_changed=clock(-60)), paid).total == 64  # CN-02: alone, it is no sign
    assert account_score(account("mule", opened="2026-12-20"), paid).total == 80
    assert decide(theft_score(), account_score(account("honest"), paid))["action"] == "TEMPORARY_OR_WATCH"


def test_far_more_than_the_account_normally_gets_is_a_sign() -> None:
    paid = item("T1", 0, "IN", 30000, "victim")
    assert account_score(account("quiet", month_in=6600, month_out=6500), paid).total == 65
    assert account_score(account("usual", month_in=15000, month_out=14000), paid).total == 64


def test_a_split_is_a_sign_only_if_another_receiver_passed_the_money_on() -> None:
    """Whoever pays can split a payment, so a liar could name an honest person and a friend."""
    paid, arrived = item("T1", 0, "IN", 20000, "victim"), item("T2", 3, "IN", 20000, "victim")
    for twin, total in ((rows(account("friend"), arrived), 64),
                        (rows(account("mule2"), arrived, item("T3", 5, "OUT", 19000, "next")), 65)):
        assert account_score(account("other"), paid, thefts=("T1", "T2"), extra=twin).total == total


def test_old_account_that_sends_stolen_money_on_gets_nothing_for_its_age() -> None:
    shop = account("shop", kind="BUSINESS", month_in=400000, month_out=390000, count=200)
    paid = item("T1", 0, "IN", 350000, "victim")
    fast, slow = [account_score(shop, paid, item("T2", m, "OUT", 340000, "x")) for m in (5, 30)]
    assert fast.total >= 65 and slow.total >= 65


def test_mule_that_sends_on_scores_high() -> None:
    score = account_score(account("mule", opened="2026-12-20", monthly=[], balance=500),
                          item("T1", 0, "IN", 50000, "victim"), item("T2", 4, "OUT", 49500, "next"))
    assert score.total == 100


def test_split_to_later_receivers_at_two_banks_reaches_65() -> None:
    first = rows(account("mule"), item("T1", 0, "IN", 50000, "victim"),
                 item("T2", 2, "OUT", 25000, "b"), item("T3", 3, "OUT", 25000, "c"))
    for name, ref in (("b", "T2"), ("c", "T3")):
        score = account_score(account(name, bank="BANK-" + name), item(ref, 3, "IN", 25000, "mule"),
                              extra=first, account_scores={"mule": 90})
        assert score.total == 65


def test_being_paid_by_a_suspect_alone_is_no_strong_sign() -> None:
    """An honest person who sold a phone to a thief must be able to get the money back, and the case says so."""
    assert not has_strong_sign({"paid_by_suspect": True}) and has_strong_sign({"paid_by_suspect": True, "emptied": True})


def test_honest_shop_is_capped() -> None:
    shop = account("shop", "BUSINESS", month_in=300000, month_out=280000, count=150)
    score = account_score(shop, item("T1", 0, "IN", 50000, "victim"), item("T2", 5, "IN", 900, "buyer"))
    assert score.total <= 29 and score.capped_by
    assert decide(theft_score(), score, review_adjust=10)["action"] == "REFUSE"


def test_steady_trade_does_not_explain_several_victims() -> None:
    agent = account("agent", "AGENT", month_in=900000, month_out=890000, count=300)
    paid, cash = item("T1", 0, "IN", 140000, "victim"), item("T2", 4, "OUT", 139000, "CASH")
    assert account_score(agent, paid, cash).capped_by
    assert account_score(agent, paid, cash, other_victims=2).total >= 65
    small = item("T1", 0, "IN", 20000, "victim"), item("T2", 4, "OUT", 19500, "CASH")
    assert account_score(agent, *small, other_victims=1).total <= 29  # an honest agent that two victims paid a little


def test_new_shop_or_old_personal_account_is_not_proven_innocent() -> None:
    new_shop = account("shop", "BUSINESS", opened="2026-12-25", monthly=[])
    sold = account("old", "PERSONAL", month_in=300000, month_out=280000, count=150)
    for acc in (new_shop, sold):
        assert innocent_check(acc, rows(acc, item("T1", 0, "IN", 50000, "victim")))["proven"] is False


def test_honest_agent_is_capped() -> None:
    agent = account("agent", "AGENT", month_in=65000, month_out=64000, count=40)
    score = account_score(agent, item("T1", 0, "IN", 8000, "victim"), item("T2", 3, "OUT", 7900, "CASH"),
                          item("T3", 6, "IN", 3000, "x"), item("T4", 7, "IN", 2000, "y"))
    assert score.total <= 29 and score.capped_by


def test_agent_with_an_amount_far_above_its_trade_is_not_proven() -> None:
    agent = account("agent", "AGENT", month_in=65000, month_out=64000, count=40)
    mine = rows(agent, item("T1", 0, "IN", 50000, "victim"), item("T2", 3, "OUT", 50000, "CASH"))
    assert innocent_check(agent, mine)["proven"] is False


def test_semester_fee_needs_the_college_record() -> None:
    student = account("student", "STUDENT", month_in=12000, month_out=11000)
    fee = (item("T1", 0, "IN", 48000, "parent"), item("T2", 5, "OUT", 47000, "college", "semester fee"))
    college = {"college": {"type": "BUSINESS", "owner": "Made-up City College"}}
    friend = {"college": {"type": "PERSONAL", "owner": "College Friend"}}
    assert account_score(student, *fee, details=college).total <= 29
    assert account_score(student, *fee, details=friend).capped_by is None
    # The note alone proves nothing, but it must be shown as a doubt.
    note_only = innocent_check(student, rows(student, *fee))
    assert note_only["proven"] is False and note_only["unsure_about"]


def test_regular_payer_is_not_counted_as_no_innocent_record() -> None:
    score = account_score(account("son"), item("T1", 0, "IN", 50000, "parent"),
                          item("A", -30 * DAY, "IN", 9000, "parent"), item("B", -60 * DAY, "IN", 9000, "parent"))
    assert score.total == 50 and score.unsure_about


def test_regular_sender_needs_two_earlier_payments_of_a_usual_size() -> None:
    def regular(amount: int, *earlier: int) -> Row:
        acc = account("tutor")
        old = [item(f"B{n}", -30 * n * DAY, "IN", paid, "parent") for n, paid in enumerate(earlier, 1)]
        return innocent_check(acc, rows(acc, item("T1", 0, "IN", amount, "parent"), *old))

    assert regular(8000, 8000, 8000)["regular_sender"] and not regular(8000, 8000, 8000)["proven"]
    assert not regular(8000, 8000)["regular_sender"]
    assert not regular(90000, 8000, 8000)["regular_sender"]


def test_limited_account_is_scored_but_marked_unsure() -> None:
    hidden = limited("far")
    listing = [{"ref": "T1", "at": clock(0), "dir": "IN", "amount": 50000, "other_bank": "BANK1",
                "dealt_before": False},
               {"ref": "T2", "at": clock(4), "dir": "OUT", "amount": 45000, "other_bank": "BANK2",
                "dealt_before": False}]
    mine = transfers_from_list(hidden, {"transfers": listing})
    thefts = [{"case_id": "K1", "transfer_ref": "T1"}]
    trace = trace_run(thefts, mine)
    score = score_account(account_facts(hidden, mine, trace, NOW))
    assert score.total >= 65
    assert any(text.startswith("BANK1 is not connected") for text in score.unsure_about)  # the report names the bank
    assert any("could not check who" in text for text in score.unsure_about)
    assert trace.holdings["far"][0]["amount"] == 5000

    # The free transfer lookup fills in the hidden receiver.
    lookup = transfer_from_lookup({"ref": "T2", "at": clock(4), "amount": 45000, "memo": "",
                                   "from_account": "far", "from_bank": "BANK1",
                                   "to_account": "next", "to_bank": "BANK2"})
    assert trace_run(thefts, one_per_ref(mine + [lookup])).holdings["next"][0]["amount"] == 45000


def test_recent_sim_change_is_shown_but_gives_no_points() -> None:
    changed = account("mule", sim_changed=clock(-DAY))
    score = account_score(changed, item("T1", 0, "IN", 50000, "victim"))
    assert score.total == 64
    assert any("SIM" in text for text in score.unsure_about)


def test_a_sim_change_alone_is_no_sign() -> None:
    """So it also never supports a police report."""
    assert not has_sign({"sim_changed": True}) and has_sign({"sim_changed": True, "is_new": True})


def test_money_spent_after_our_freeze_is_no_sign_against_the_account() -> None:
    """Our freeze holds the stolen 50,000 Tk. Then the owner spends 60,000 Tk of their own."""
    shop = account("mule", balance=0)
    later = [item("T1", 0, "IN", 50000, "victim"), item("T2", 5, "OUT", 40000, "CASH"), item("T3", 8, "OUT", 20000, "x")]
    frozen = [{"account_id": "mule", "amount": 50000, "since": START + timedelta(minutes=2)}]

    def signs(freezes: list[Row]) -> list[str]:
        mine = rows(shop, *later)
        trace = trace_run([{"case_id": "K1", "transfer_ref": "T1"}], mine, freezes)
        return warning_signs(account_facts(shop, mine, trace, NOW, freezes=freezes))

    assert {"emptied", "sent_on_fast"} <= set(signs([]))
    assert not {"emptied", "sent_on_fast"} & set(signs(frozen))
    # A small freeze holds only a part. The rest was still stolen money, so it counts.
    assert {"emptied", "sent_on_fast"} <= set(signs([{**frozen[0], "amount": 4000}]))
    # What left before the freeze counts as before.
    assert {"emptied", "sent_on_fast"} <= set(signs([{**frozen[0], "amount": 4000, "since": START + timedelta(minutes=9)}]))
