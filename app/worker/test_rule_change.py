"""A rule change in the middle of a run. It needs the local database."""
import json
from collections.abc import Iterator
from types import SimpleNamespace
from typing import cast

import pytest

from app.ai.checks import NOT_USED
from app.db.connection import load_env
from app.worker.database import db, run_sql
from app.worker.rule_change import keep_old_rules
from app.worker.run_state import LIBRARY_CARDS, RunState, save_card

load_env()
KEY = "test-rule-change"
OLD = next(card for card in json.loads(LIBRARY_CARDS.read_text(encoding="utf8"))
           if card["action"] == "TEMPORARY_FREEZE" and card["renewable"])


@pytest.fixture
def run() -> Iterator[RunState]:
    run_sql("DELETE FROM runs WHERE run_key = %s", KEY)
    run_sql("INSERT INTO runs (run_key) VALUES (%s)", KEY)
    yield cast(RunState, SimpleNamespace(key=KEY, cards=lambda: RunState.cards(cast(RunState, SimpleNamespace(key=KEY)))))
    run_sql("DELETE FROM runs WHERE run_key = %s", KEY)


@pytest.mark.parametrize("conditions, goes_on", [
    ([], True),                                                                  # the new document says nothing about this action
    ([f"{NOT_USED} The amount 90000 is not in the document"], False)])           # it does, but we could not check what
def test_an_old_rule_does_not_replace_a_new_one_that_failed_our_checks(run: RunState, conditions: list[str],
                                                                       goes_on: bool) -> None:
    with db() as conn:
        save_card(conn, KEY, OLD)
        save_card(conn, KEY, {**OLD, "source_id": "NEW", "effect": "INFORMS", "bands": [], "section": "9", "conditions": conditions})
    keep_old_rules(run, {"id": "NEW", "effective": "2027-01-01"}, OLD["source_id"])
    assert any(card["source_id"] == "NEW" and card["effect"] == "ALLOWS" for card in run.cards()) is goes_on
