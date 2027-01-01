"""The real call_model(), with a provider made in this file. Nothing is sent."""
import asyncio
import time
from typing import Any

import httpx2
import openai
import pytest
from httpx2 import Request
from pydantic import BaseModel

from app.ai import client
from app.ai.client import CallResult


class Word(BaseModel):
    word: str


def test_a_busy_model_is_not_waited_for(monkeypatch: pytest.MonkeyPatch) -> None:
    """The provider once said "come back in 60 seconds", and two cases were still open when their run ended."""
    asked: list[str] = []

    def provider(request: httpx2.Request) -> httpx2.Response:
        model = client.json.loads(request.content)["model"]
        asked.append(model)
        if model == client.CHEAP_MODEL:
            return httpx2.Response(429, headers={"retry-after": "60"}, json={"error": {"message": "busy"}})
        return httpx2.Response(200, json={
            "id": "1", "object": "chat.completion", "created": 1, "model": model,
            "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": '{"word": "ok"}'}}],
            "usage": {"prompt_tokens": 7, "completion_tokens": 2, "total_tokens": 9}})

    monkeypatch.setattr(client, "_client", openai.AsyncOpenAI(
        base_url="http://test", api_key="test", max_retries=0,
        http_client=openai.DefaultAsyncHttpxClient(transport=httpx2.MockTransport(provider))))
    started = time.monotonic()
    result = asyncio.run(client.call_model("write_texts", {}, Word, client.CHEAP_MODEL))
    assert time.monotonic() - started < 5
    assert asked == [client.CHEAP_MODEL, client.STRONG_MODEL]
    assert result.data == Word(word="ok") and result.error == ""
    assert (result.usage["model"], result.usage["tokens_in"]) == (client.STRONG_MODEL, 7)


def test_a_hanging_ai_stops_when_the_case_must_go_on(monkeypatch: pytest.MonkeyPatch) -> None:
    async def hang(_request: Request) -> Any:
        await asyncio.sleep(30)

    async def ask() -> CallResult[Any]:
        client.answer_by.set(asyncio.get_running_loop().time() + 0.2)
        return await client.call_model("write_texts", {}, Word, client.CHEAP_MODEL)

    monkeypatch.setattr(client, "_client", openai.AsyncOpenAI(
        base_url="http://test", api_key="test", max_retries=0,
        http_client=openai.DefaultAsyncHttpxClient(transport=httpx2.MockTransport(hang))))
    started = time.monotonic()
    result = asyncio.run(ask())
    assert time.monotonic() - started < 5
    assert result.data is None and result.error == "NoTimeLeft"


def test_an_ai_that_hangs_is_left_alone_for_a_minute(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[int] = []

    async def hang(_request: Request) -> Any:
        asked.append(1)
        await asyncio.sleep(30)

    monkeypatch.setattr(client, "_quiet_until", 0.0)
    monkeypatch.setattr(client, "_client", openai.AsyncOpenAI(
        base_url="http://test", api_key="test", max_retries=0,
        http_client=openai.DefaultAsyncHttpxClient(transport=httpx2.MockTransport(hang))))
    for _ in range(2):
        started = time.monotonic()
        assert asyncio.run(client.call_model("write_texts", {}, Word, client.CHEAP_MODEL, timeout_s=-1.8)).data is None
    assert len(asked) == 2 and time.monotonic() - started < 0.1  # both models once, then nobody
