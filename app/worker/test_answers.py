"""Which documents may answer a customer's question. The notice test needs the local database."""
from collections.abc import Iterator
from datetime import datetime
from types import SimpleNamespace
from typing import cast

import pytest

from app.types import Row
from app.worker import messages
from app.worker.database import run_sql
from app.worker.run_state import RunState

BANK, OTHER = "TEST-NOTICE", "TEST-NOTICE-2"


def doc(id: str, effective: str = "2026-01-01", issuer: str = "OHB", **more: str) -> Row:
    return {"id": id, "title": id, "issuer": issuer, "text": "text", "effective": effective, "replaces": None,
            "withdrawn_at": None, **more}


def test_a_later_notice_is_there_with_its_date_and_the_old_one_still_counts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(messages, "city_now", lambda _: datetime(2027, 1, 1, 23, 0))
    monkeypatch.setattr(messages, "all_rows", lambda *_: [])
    run = SimpleNamespace(row=lambda: None, cards=lambda: [], documents=[
        doc("NOW"), doc("LATER", "2027-01-10", replaces="NOW"), doc("GONE", withdrawn_at="2027-01-01"),
        doc("GONE-LATER", "2027-01-10", withdrawn_at="2027-01-01"), doc("OTHER-BANK", issuer="SKY")])
    found = {d["document_id"]: d.get("starts_later") for d in messages.documents_for_answers(cast(RunState, run), "OHB")}
    assert found == {"NOW": None, "LATER": "2027-01-10"}


@pytest.fixture
def banks() -> Iterator[None]:
    def clean() -> None:
        run_sql("DELETE FROM notices WHERE bank IN (%s, %s)", BANK, OTHER)
        run_sql("DELETE FROM banks WHERE bank IN (%s, %s)", BANK, OTHER)
    clean()
    run_sql("INSERT INTO banks (bank) VALUES (%s), (%s)", BANK, OTHER)
    yield
    clean()


@pytest.mark.usefixtures("banks")
def test_a_changed_or_deleted_notice_counts_from_the_next_answer(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(messages, "city_now", lambda _: datetime(2027, 1, 1, 23, 0))
    run = cast(RunState, SimpleNamespace(row=lambda: None, cards=lambda: [], documents=[]))  # one run, never loaded again

    def given_to_the_ai(bank: str = BANK) -> list[str]:
        return [d["text"] for d in messages.documents_for_answers(run, bank)]

    assert given_to_the_ai() == []
    run_sql("INSERT INTO notices (bank, title, body) VALUES (%s, 'Lakeside branch', 'Open from 10:00 AM')", BANK)
    assert given_to_the_ai() == ["Open from 10:00 AM"] and given_to_the_ai(OTHER) == []
    run_sql("UPDATE notices SET body = 'Open from 11:30 AM' WHERE bank = %s", BANK)
    assert given_to_the_ai() == ["Open from 11:30 AM"]
    run_sql("DELETE FROM notices WHERE bank = %s", BANK)
    assert given_to_the_ai() == []
