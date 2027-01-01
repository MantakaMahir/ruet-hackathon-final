"""Tests for the rule choice. Run from the repo root: python -m pytest app/fraud/test_rules.py

They use the real library. Rule changes and broken documents are made up here and marked TEST.
"""

import copy
import json
from collections.abc import Collection
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from app.fraud.rules import RuleChoice, apply_rule_change, choose_rule
from app.types import Row

DATA = Path(__file__).parent / "data"
CARDS = json.loads((DATA / "rule_cards.json").read_text(encoding="utf8"))
LIBRARY = json.loads((DATA / "library.json").read_text(encoding="utf8"))
DOCUMENTS = [{**doc, "withdrawn_at": None} for doc in LIBRARY]
ALL_EVIDENCE = {"TRACE", "ACCOUNT_CHECK", "STATEMENT", "POLICE_REPORT", "APPROVAL"}


def at(clock: str, day: int = 1) -> datetime:
    return datetime.fromisoformat(f"2027-01-{day:02}T{clock}:00+06:00")


def choose(bank: str, action: str, amount: int, evidence: Collection[str] = (), clock: str = "23:00",
           cards: list[Row] = CARDS, documents: list[Row] = DOCUMENTS, **more: Any) -> RuleChoice:
    return choose_rule(cards, documents, at(clock), bank, action, amount, evidence, **more)


def card_of(source_id: str, action: str) -> Row:
    return next(c for c in CARDS if c["source_id"] == source_id and c["action"] == action)


def new_document(source_id: str, based_on: Row, **changes: Any) -> tuple[Row, Row]:
    """A made-up document and its card, copied from a real card."""
    card = {**copy.deepcopy(based_on), "source_id": source_id, "basis_to_cite": source_id, "replaces": [], **changes}
    doc = {"id": source_id, "issuer": card["issuer"], "title": "TEST", "issued": "2026-12-01",
           "effective": card["effective"], "replaces": None}
    return doc, card


def why_rejected(choice: RuleChoice, document: str, section: str | None = None) -> list[str]:
    return [r["reason"] for r in choice.rejected
            if r["document"] == document and section in (None, r["section"])]


# --- The prepared data ---

def test_library_is_complete() -> None:
    assert len(LIBRARY) == 97
    assert all(doc["text"].strip() for doc in LIBRARY)


@pytest.mark.parametrize("card", CARDS, ids=lambda c: f"{c['source_id']}-{c['section']}")
def test_card_matches_its_document(card: Row) -> None:
    doc = next(d for d in LIBRARY if d["id"] == card["source_id"])
    assert card["quote"] and card["quote"] in doc["text"]
    assert (card["issuer"], card["effective"]) == (doc["issuer"], doc["effective"])
    assert (card["effect"] == "ALLOWS") == bool(card["bands"])


# --- Each bank ---

@pytest.mark.parametrize("bank, basis, needed", [
    ("BCB", "BC-M04", ["TRACE"]),
    ("DOEL", "DW-C11", ["TRACE"]),
    ("NEON", "NB-M03", ["TRACE"]),
    ("OHB", "OH-M05", ["TRACE", "ACCOUNT_CHECK"]),
    ("SKY", "SK-M01", ["TRACE", "STATEMENT"]),
])
def test_small_freeze(bank: str, basis: str, needed: list[str]) -> None:
    choice = choose(bank, "FREEZE", 20000)
    assert (choice.basis, choice.needed_evidence, choice.missing_evidence) == (basis, needed, needed)
    assert not choice.ready
    choice = choose(bank, "FREEZE", 20000, needed)
    assert choice.ready
    assert (choice.shape, choice.requests, choice.kind, choice.channel) == ("ONE_REQUEST", [20000], "PERMANENT", None)


@pytest.mark.parametrize("bank, basis, needed", [
    ("BCB", "BC-M04", ["ACCOUNT_CHECK", "TRACE"]),
    ("DOEL", "DW-M02", ["ACCOUNT_CHECK", "STATEMENT"]),
    ("NEON", "NB-M03", ["ACCOUNT_CHECK", "STATEMENT"]),
    ("OHB", "OH-M05", ["ACCOUNT_CHECK", "TRACE"]),
    ("SKY", "SK-M01", ["ACCOUNT_CHECK", "STATEMENT"]),
])
def test_release(bank: str, basis: str, needed: list[str]) -> None:
    choice = choose(bank, "RELEASE", 20000)
    assert (choice.basis, choice.missing_evidence, choice.channel) == (basis, needed, None)
    assert any("full identity check" in text for text in choice.conditions)


# --- Amount limits: exactly at the limit, and 1 Taka above ---

def test_bcb_limit() -> None:
    assert choose("BCB", "FREEZE", 100000, {"TRACE"}).ready
    above = choose("BCB", "FREEZE", 100001, {"TRACE"})
    assert (above.shape, above.missing_evidence, above.requests) == ("APPROVAL_FIRST", ["APPROVAL"], [100001])
    approved = choose("BCB", "FREEZE", 100001, {"TRACE", "APPROVAL"})
    assert approved.ready and approved.shape == "ONE_REQUEST"


def test_bcb_takes_one_request_per_account() -> None:
    second = choose("BCB", "FREEZE", 5000, ALL_EVIDENCE, earlier_amounts=[20000])
    assert (second.shape, second.requests) == ("NOT_ALLOWED", [])
    assert "one was already sent" in second.reason


def test_doel_limit() -> None:
    assert choose("DOEL", "FREEZE", 50000, {"TRACE"}).requests == [50000]
    above = choose("DOEL", "FREEZE", 50001, {"TRACE"})
    assert (above.shape, above.requests, above.ready) == ("SPLIT", [50000, 1], True)
    assert choose("DOEL", "FREEZE", 120000, {"TRACE"}).requests == [50000, 50000, 20000]


def test_neon_limit() -> None:
    at_limit = choose("NEON", "FREEZE", 25000, {"TRACE", "STATEMENT"})
    assert (at_limit.basis, at_limit.kind) == ("NB-M03", "PERMANENT")
    above = choose("NEON", "FREEZE", 25001, {"TRACE", "STATEMENT"})
    assert (above.basis, above.kind, above.ready) == ("NB-C14", "TEMPORARY", True)
    assert above.rule and (above.rule["duration_minutes"], above.rule["renewable"]) == (30, True)
    with_report = choose("NEON", "FREEZE", 25001, {"TRACE", "STATEMENT", "POLICE_REPORT"})
    assert (with_report.basis, with_report.kind) == ("NB-M03", "PERMANENT")


def test_neon_asks_for_the_statement_before_the_slow_police_report() -> None:
    choice = choose("NEON", "FREEZE", 60000, {"TRACE"})
    assert (choice.basis, choice.missing_evidence) == ("NB-C14", ["STATEMENT"])
    assert "POLICE_REPORT" in why_rejected(choice, "NB-M03", "1")[0]


def test_neon_two_small_requests_do_not_avoid_the_police_report() -> None:
    choice = choose("NEON", "FREEZE", 20000, {"TRACE", "STATEMENT"}, earlier_amounts=[20000])
    assert choice.basis == "NB-C14"


def test_neon_confirm_limit() -> None:
    assert choose("NEON", "CONFIRM", 25000, {"TRACE"}).ready
    above = choose("NEON", "CONFIRM", 25001, {"TRACE"})
    assert (above.basis, above.missing_evidence) == ("NB-C14", ["POLICE_REPORT"])


@pytest.mark.parametrize("bank", ["OHB", "SKY"])
def test_no_upper_limit(bank: str) -> None:
    choice = choose(bank, "FREEZE", 900000, ALL_EVIDENCE)
    assert (choice.shape, choice.requests) == ("ONE_REQUEST", [900000])


def test_amount_must_be_positive() -> None:
    assert choose("BCB", "FREEZE", 0, ALL_EVIDENCE).shape == "NOT_ALLOWED"


# --- Night channel ---

@pytest.mark.parametrize("clock, channel", [
    ("23:29", None), ("23:30", "NIGHT"), ("00:00", "NIGHT"), ("05:59", "NIGHT"), ("06:00", None)])
def test_night_channel_crosses_midnight(clock: str, channel: str | None) -> None:
    choice = choose("OHB", "FREEZE", 20000, {"TRACE", "ACCOUNT_CHECK"}, clock)
    assert (choice.channel, choice.basis) == (channel, "OH-M05")
    assert choice.changed_by.count("OH-C07") == (1 if channel else 0)


def test_night_channel_is_only_for_freezes_of_that_bank() -> None:
    assert choose("OHB", "RELEASE", 20000, clock="23:40").channel is None
    assert choose("BCB", "FREEZE", 20000, clock="23:40").channel is None


def test_utc_time_is_turned_into_city_time() -> None:
    now = datetime(2027, 1, 1, 17, 30, tzinfo=timezone.utc)  # 23:30 in the city
    assert choose_rule(CARDS, DOCUMENTS, now, "OHB", "FREEZE", 20000).channel == "NIGHT"


# --- Documents that must not be used ---

@pytest.mark.parametrize("bank, old, newer", [
    ("BCB", "BC-M03", "BC-M04"), ("DOEL", "DW-M02", "DW-C11"), ("NEON", "NB-M02", "NB-M03"), ("NEON", "NB-C09", "NB-C14")])
def test_replaced_documents(bank: str, old: str, newer: str) -> None:
    assert why_rejected(choose(bank, "FREEZE", 20000), old) == [f"Replaced by {newer}"]


@pytest.mark.parametrize("bank", ["BCB", "DOEL", "NEON", "OHB", "SKY"])
def test_unknown_issuer(bank: str) -> None:
    for action in ("FREEZE", "RELEASE"):
        choice = choose(bank, action, 150000, {"STATEMENT"})
        assert choice.basis != "FC-02"
        assert "may not make bank rules" in why_rejected(choice, "FC-02")[0]


def test_documents_that_allow_nothing() -> None:
    assert why_rejected(choose("BCB", "FREEZE", 20000), "BC-C08") == ["It only gives information and allows nothing"]
    assert "allows nothing by itself" in why_rejected(choose("NEON", "FREEZE", 20000), "NB-C16")[0]


def test_not_yet_effective() -> None:
    doc, card = new_document("TEST-1", card_of("DW-C11", "FREEZE"), effective="2027-01-02", max_per_request=90000,
                             replaces=[{"document": "DW-C11", "section": None}])
    cards, documents = CARDS + [card], DOCUMENTS + [doc]
    before = choose("DOEL", "FREEZE", 80000, {"TRACE"}, cards=cards, documents=documents)
    assert (before.basis, before.requests) == ("DW-C11", [50000, 30000])
    assert why_rejected(before, "TEST-1") == ["Not in force until 2027-01-02"]
    after = choose_rule(cards, documents, at("00:01", day=2), "DOEL", "FREEZE", 80000, {"TRACE"})
    assert (after.basis, after.requests) == ("TEST-1", [80000])


def test_end_date() -> None:
    doc, card = new_document("TEST-1", card_of("DW-C11", "FREEZE"), valid_until="2026-12-31", effective="2026-12-10")
    choice = choose("DOEL", "FREEZE", 20000, {"TRACE"}, cards=CARDS + [card], documents=DOCUMENTS + [doc])
    assert choice.basis == "DW-C11"
    assert why_rejected(choice, "TEST-1") == ["It ended on 2026-12-31"]


# --- Two valid documents ---

def test_circular_wins_over_newer_manual() -> None:
    doc, card = new_document("TEST-1", card_of("DW-C11", "FREEZE"), doc_kind="MANUAL", effective="2026-12-15")
    choice = choose("DOEL", "FREEZE", 20000, {"TRACE"}, cards=CARDS + [card], documents=DOCUMENTS + [doc])
    assert choice.basis == "DW-C11"
    assert choice.unsure_about == ["TEST-1 is newer than DW-C11, but a circular wins over a manual"]


def test_later_date_wins() -> None:
    doc, card = new_document("TEST-1", card_of("DW-C11", "FREEZE"), effective="2026-12-15")
    choice = choose("DOEL", "FREEZE", 20000, {"TRACE"}, cards=CARDS + [card], documents=DOCUMENTS + [doc])
    assert choice.basis == "TEST-1"
    assert why_rejected(choice, "DW-C11") == ["TEST-1 wins: it took effect later"]


def test_circular_that_changes_a_limit() -> None:
    bands = [{"above": 0, "up_to": None, "evidence": ["TRACE"], "approval": False}]
    doc, card = new_document("TEST-1", card_of("OH-C07", "FREEZE"), issuer="BCB", effective="2026-12-15", channel=None,
                             modifies={"document": "BC-M04", "section": "1", "field": "max_per_request"},
                             max_per_request=150000, bands=bands, basis_to_cite="BC-M04")
    cards, documents = CARDS + [card], DOCUMENTS + [doc]
    choice = choose("BCB", "FREEZE", 150000, {"TRACE"}, cards=cards, documents=documents)
    assert (choice.ready, choice.basis, choice.changed_by[-1]) == (True, "BC-M04", "TEST-1")
    assert choose("BCB", "FREEZE", 150001, {"TRACE"}, cards=cards, documents=documents).shape == "APPROVAL_FIRST"


# --- Rule changes during a run ---

def change_rule(withdrawn: str, doc: Row, card: Row) -> Row:
    event = {"kind": "RULE_CHANGE", "at": "2027-01-01T23:10:00+06:00", "withdrawn": withdrawn, "document": doc}
    return {"cards": CARDS + [card], "documents": apply_rule_change(DOCUMENTS, event)}


def test_rule_change() -> None:
    bands = [{"above": 0, "up_to": None, "evidence": ["TRACE", "ACCOUNT_CHECK"], "approval": False}]
    doc, card = new_document("TEST-1", card_of("DW-C11", "FREEZE"), effective="2027-01-01", bands=bands,
                             max_per_request=40000)
    changed = change_rule("DW-C11", doc, card)

    choice = choose("DOEL", "FREEZE", 50000, {"TRACE"}, **changed)
    assert (choice.basis, choice.requests) == ("TEST-1", [40000, 10000])
    assert choice.missing_evidence == ["ACCOUNT_CHECK"]
    assert why_rejected(choice, "DW-C11") == ["The bank withdrew it"]
    assert why_rejected(choice, "DW-M02", "1") == ["Replaced by DW-C11"]  # the old text does not come back

    # A permanent freeze under review must meet the new freeze rule, and can't be split.
    confirm = choose("DOEL", "CONFIRM", 50000, {"TRACE", "ACCOUNT_CHECK"}, freeze_kind="PERMANENT", **changed)
    assert (confirm.basis, confirm.shape, confirm.requests) == ("TEST-1", "ONE_REQUEST", [50000])
    assert confirm.unsure_about

    # Another run is not changed.
    assert choose("DOEL", "FREEZE", 50000, {"TRACE"}).basis == "DW-C11"


@pytest.mark.parametrize("bank, old, amount, needed", [
    ("DOEL", "DW-C11", 30000, ["TRACE", "ACCOUNT_CHECK"]),
    ("NEON", "NB-M03", 25001, ["TRACE", "POLICE_REPORT", "ACCOUNT_CHECK"])])  # its own range for large amounts stays
def test_new_evidence_counts_for_the_old_rule_that_goes_on(bank: str, old: str, amount: int, needed: list[str]) -> None:
    """The new document only says "every freeze now needs X too". The rest of the old rule goes on under its id."""
    bands = [{"above": 0, "up_to": None, "evidence": ["TRACE", "ACCOUNT_CHECK"], "approval": False}]
    doc, change = new_document("TEST-1", card_of(old, "FREEZE"), effective="2027-01-01", effect="MODIFIES", bands=bands,
                               max_per_request=None, modifies={"document": old, "section": None, "field": "evidence"})
    goes_on = {**card_of(old, "FREEZE"), "source_id": "TEST-1", "basis_to_cite": "TEST-1", "effective": "2027-01-01",
               "replaces": [], "carried_from": old}
    changed = change_rule(old, doc, change)
    # The other freeze rule of the bank, if it has one, is out of this test.
    cards = [card for card in [*changed["cards"], goes_on] if card["action"] != "TEMPORARY_FREEZE"]
    choice = choose(bank, "FREEZE", amount, cards=cards, documents=changed["documents"])
    assert (choice.basis, choice.needed_evidence) == ("TEST-1", needed)


def test_permanent_freeze_is_not_confirmed_under_the_temporary_rule() -> None:
    doc, card = new_document("TEST-1", card_of("NB-M03", "FREEZE"), effective="2027-01-01")
    changed = change_rule("NB-M03", doc, card)
    assert choose("NEON", "CONFIRM", 20000, {"TRACE"}, freeze_kind="PERMANENT", **changed).basis == "TEST-1"
    assert choose("NEON", "CONFIRM", 20000, {"TRACE"}, **changed).basis == "NB-C14"


def test_night_channel_stays_after_the_manual_changes() -> None:
    doc, card = new_document("TEST-1", card_of("OH-M05", "FREEZE"), effective="2027-01-01")
    choice = choose("OHB", "FREEZE", 20000, ALL_EVIDENCE, "23:45", **change_rule("OH-M05", doc, card))
    assert (choice.basis, choice.channel) == ("TEST-1", "NIGHT")


# --- No valid rule ---

def test_no_valid_rule() -> None:
    documents = [{**doc, "withdrawn_at": "2027-01-01T23:05:00+06:00"} if doc["id"] == "SK-M01" else doc
                 for doc in DOCUMENTS]
    choice = choose("SKY", "FREEZE", 20000, ALL_EVIDENCE, documents=documents)
    assert (choice.shape, choice.basis, choice.requests, choice.ready) == ("NOT_ALLOWED", None, [], False)
    assert why_rejected(choice, "SK-M01", "2") == ["The bank withdrew it"]


def test_no_temporary_freeze_at_this_bank() -> None:
    assert choose("BCB", "TEMPORARY_FREEZE", 20000, ALL_EVIDENCE).shape == "NOT_ALLOWED"


def test_unknown_bank() -> None:
    assert choose("TEST-BANK", "FREEZE", 20000, ALL_EVIDENCE).shape == "NOT_ALLOWED"
