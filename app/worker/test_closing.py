"""Tests for the last seconds of a run, when many cases close together, and for reading again after an AI outage."""
import asyncio
from collections.abc import Callable
from datetime import timedelta
from types import SimpleNamespace
from typing import Any, cast

import pytest

from app.ai import checks
from app.types import Row
from app.worker import messages, money, theft
from app.worker.database import all_rows
from app.worker.run_state import RunState
from app.worker.test_corrections import OLD, look  # noqa: F401  (look is a fixture)


def test_cases_that_wait_for_the_same_trace_share_it(monkeypatch: pytest.MonkeyPatch) -> None:
    traces: list[int] = []

    async def slow_trace(_run: SimpleNamespace, _thefts: list[Row]) -> str:
        traces.append(1)
        await asyncio.sleep(0.1)  # longer than a trace stays fresh
        return "answer"

    for name, fake in {"all_rows": lambda *_: [], "the_row": lambda *_: {"at": None}, "trace_thefts": slow_trace,
                       "TRACE_AGE": timedelta(seconds=0.05)}.items():
        monkeypatch.setattr(money, name, fake)

    async def work() -> None:
        run = cast(RunState, SimpleNamespace(key="r", tracing=asyncio.Lock(), last_trace=None))
        await asyncio.gather(*[money.follow_money(run) for _ in range(5)])
        assert len(traces) == 1
        await asyncio.sleep(0.1)
        await money.follow_money(run)
        assert len(traces) == 2  # a later look sees new data
    asyncio.run(work())


def test_a_case_with_its_texts_ready_closes_without_looking_anything_up(monkeypatch: pytest.MonkeyPatch) -> None:
    closed: list[tuple[Any, ...]] = []

    async def close_case(_run: SimpleNamespace, case_id: str, *ready: dict[str, int] | list[str] | str) -> None:
        closed.append((case_id, *ready))

    def no_lookup(*_: Any) -> None:
        raise AssertionError("looked something up")

    for name, fake in {"close_case": close_case, "all_rows": no_lookup, "follow_money": no_lookup, "case_actions": lambda *_: [],
                       "minutes_left": lambda _: 2, "close_time": lambda _: 3}.items():
        monkeypatch.setattr(theft, name, fake)
    run = cast(RunState, SimpleNamespace(key="r", row=lambda: {}, ready={"K-1": ("FROZEN", {"a": 1}, ["VICTIM"])}))
    asyncio.run(theft.advance(run, {"case_id": "K-1", "message_to_caller": "text"}))
    assert closed == [("K-1", "FROZEN", {"a": 1}, ["VICTIM"])]


def test_the_owner_hears_once_that_the_money_is_frozen(look: Callable[..., Any], monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    sent, send_reply = [], messages.send_reply

    async def count(run: RunState, message_id: str, text: str, reason: str, sources: list[str]) -> None:
        sent.append(text)
        await send_reply(run, message_id, text, reason, sources)

    monkeypatch.setattr(messages, "send_reply", count)
    look(OLD)
    look(OLD)
    assert len(sent) == 1 and "60,000" in sent[0]
    assert all_rows("SELECT reply_reason FROM messages WHERE run_key = %s", OLD)[0]["reply_reason"] == "The money is frozen for good"


def test_a_message_read_without_the_ai_is_read_again(monkeypatch: pytest.MonkeyPatch) -> None:
    saved: list[Row] = []
    basic = checks.read_by_pattern("amar taka nai")
    better = basic.model_copy(update={"story_type": "UNAUTHORISED"})
    answers = [SimpleNamespace(data=basic, usage=[], problems=[], used_fallback=True),
               SimpleNamespace(data=better, usage=[], problems=[], used_fallback=False)]

    async def read_message(*_: Any) -> SimpleNamespace:
        return answers.pop(0)

    monkeypatch.setattr(messages.ai, "read_message", read_message)
    monkeypatch.setattr(messages, "save_usage", lambda *_, **__: None)
    monkeypatch.setattr(messages, "as_json", lambda value: value)
    monkeypatch.setattr(messages, "run_sql", lambda _sql, value, *_: saved.append(value))
    message = {"message_id": "M-1", "text": "amar taka nai", "transfer_ref": None,
               "read_result": {"read": basic.model_dump(), "without_ai": True}}
    run = cast(RunState, SimpleNamespace(key="r"))
    assert asyncio.run(messages.read_text(run, message, [])).story_type == "UNKNOWN" and not saved  # the AI is still down
    assert asyncio.run(messages.read_text(run, message, [])).story_type == "UNAUTHORISED"
    assert saved[0]["without_ai"] is False
