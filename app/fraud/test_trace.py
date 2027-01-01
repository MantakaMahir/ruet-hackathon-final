"""Tests for the money trail. All accounts and transfers here are made up."""

from datetime import datetime, timedelta

from app.fraud.facts import stop_at_innocent
from app.fraud.trace import CASH, TraceResult, trace_run
from app.types import Row

START = datetime.fromisoformat("2027-01-01T23:00:00+06:00")


def move(ref: str, minute: int, source: str, target: str | None, amount: int,
         banks: tuple[str, str] = ("BANK1", "BANK2")) -> Row:
    return {"ref": ref, "at": START + timedelta(minutes=minute), "amount": amount, "memo": None,
            "from_account": source, "from_bank": banks[0], "to_account": target, "to_bank": banks[1]}


def theft(case: str, ref: str) -> dict[str, str]:
    return {"case_id": case, "transfer_ref": ref}


def held(result: TraceResult, account: str) -> int:
    return sum(lot["amount"] for lot in result.holdings.get(account, []))


def total_held(result: TraceResult) -> int:
    return sum(held(result, account) for account in result.holdings)


def test_stolen_part_leaves_first() -> None:
    # 10,000 honest + 50,000 stolen - 30,000 out leaves 20,000 stolen.
    result = trace_run([theft("K1", "T2")], [
        move("T1", 0, "friend", "mule", 10000), move("T2", 1, "victim", "mule", 50000),
        move("T3", 2, "mule", "next", 30000)])
    assert held(result, "mule") == 20000
    assert held(result, "next") == 30000


def test_frozen_money_does_not_leave() -> None:
    rows = [move("T1", 0, "victim", "mule", 20000), move("T2", 2, "mule", "early", 5000),
            move("T3", 10, "mule", "shop", 3000)]
    freeze = {"account_id": "mule", "amount": 15000, "since": rows[1]["at"] + timedelta(minutes=1)}
    result = trace_run([theft("K1", "T1")], rows, [freeze])
    assert {a: held(result, a) for a in result.holdings} == {"mule": 15000, "early": 5000}


def test_three_victims_of_one_account_are_counted_once() -> None:
    result = trace_run([theft("K1", "T1"), theft("K2", "T2"), theft("K3", "T3")], [
        move("T1", 0, "v1", "mule", 20000), move("T2", 1, "v2", "mule", 20000),
        move("T3", 2, "v3", "mule", 20000), move("T4", 3, "mule", "next", 30000)])
    assert held(result, "mule") == 30000
    # Oldest first: all of case 1 and half of case 2 moved on.
    assert [(lot["case_id"], lot["amount"]) for lot in result.holdings["mule"]] == [("K2", 10000), ("K3", 20000)]
    assert [(h["case_id"], h["stolen_amount"]) for h in result.hops if h["transfer_ref"] == "T4"] == [
        ("K1", 20000), ("K2", 10000)]


def test_split_across_hops_and_banks() -> None:
    result = trace_run([theft("K1", "T1")], [
        move("T1", 0, "victim", "a", 50000), move("T2", 2, "a", "b", 30000, ("BANK2", "BANK3")),
        move("T3", 3, "a", "c", 20000, ("BANK2", "BANK4")), move("T4", 5, "b", "d", 25000, ("BANK3", "BANK1"))])
    assert {a: held(result, a) for a in result.holdings} == {"b": 5000, "c": 20000, "d": 25000}
    assert {h["transfer_ref"]: h["hop"] for h in result.hops} == {"T1": 1, "T2": 2, "T3": 2, "T4": 3}


def test_money_moved_before_the_theft_is_not_stolen() -> None:
    result = trace_run([theft("K1", "T2")], [
        move("T2", 5, "victim", "mule", 5000), move("T1", 1, "mule", "landlord", 9000)])
    assert "landlord" not in result.holdings
    assert held(result, "mule") == 5000


def test_order_and_repeats_do_not_matter() -> None:
    rows = [move("T1", 0, "victim", "a", 8000), move("T2", 1, "a", "b", 8000)]
    hidden = {**rows[1], "to_account": None}        # the same transfer, seen from a limited bank
    assert trace_run([theft("K1", "T1")], [hidden] + rows[::-1] + rows + [hidden]) == trace_run(
        [theft("K1", "T1")], rows)


def test_cash_is_gone_and_does_not_mark_other_people() -> None:
    result = trace_run([theft("K1", "T1")], [
        move("T1", 0, "victim", "mule", 8000), move("T2", 1, "mule", CASH, 8000),
        move("T3", 2, CASH, "stranger", 8000)])
    assert result.holdings == {}
    assert [h["to_account"] for h in result.hops] == ["mule", CASH]


def test_hidden_receiver_ends_the_trail() -> None:
    result = trace_run([theft("K1", "T1")], [
        move("T1", 0, "victim", "a", 8000), move("T2", 1, "a", None, 6000)])
    assert {a: held(result, a) for a in result.holdings} == {"a": 2000}
    assert result.hops[-1]["to_account"] is None


def test_money_returned_to_the_victim_is_not_stolen_any_more() -> None:
    result = trace_run([theft("K1", "T1")], [
        move("T1", 0, "victim", "mule", 8000), move("T2", 1, "mule", "victim", 3000)])
    assert {a: held(result, a) for a in result.holdings} == {"mule": 5000}


def test_total_never_exceeds_what_was_stolen() -> None:
    # The second "theft" passes on money that was already stolen, and money also goes in a circle.
    result = trace_run([theft("K1", "T1"), theft("K2", "T2"), theft("K2", "T1")], [
        move("T1", 0, "victim", "a", 20000), move("T2", 1, "a", "b", 30000),
        move("T3", 2, "b", "c", 30000), move("T4", 3, "c", "b", 30000)])
    assert total_held(result) == 30000              # 20,000 of K1 and 10,000 new money of K2
    assert sum(lot["amount"] for lots in result.holdings.values() for lot in lots
               if lot["case_id"] == "K1") == 20000
    assert all(h["stolen_amount"] <= h["amount"] for h in result.hops)


def test_trail_stops_after_five_hops() -> None:
    names = ["victim", "a", "b", "c", "d", "e", "f"]
    rows = [move(f"T{i}", i, names[i], names[i + 1], 1000) for i in range(6)]
    result = trace_run([theft("K1", "T0")], rows)
    assert max(h["hop"] for h in result.hops) == 5
    assert "f" not in result.holdings


def test_trail_stops_at_an_honest_shop() -> None:
    rows = [move("T1", 0, "victim", "shop", 5000), move("T2", 1, "shop", "supplier", 5000)]
    result = trace_run([theft("K1", "T1")], stop_at_innocent(rows, {"shop"}))
    assert list(result.holdings) == ["shop"]
