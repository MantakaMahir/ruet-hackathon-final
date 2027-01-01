"""Which documents may answer a customer's question."""
from datetime import datetime
from types import SimpleNamespace
from typing import cast

import pytest

from app.types import Row
from app.worker import messages
from app.worker.run_state import RunState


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
