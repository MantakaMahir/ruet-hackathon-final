"""The real call_model(), with a provider made in this file. Nothing is sent."""
import asyncio
import time

import httpx2
import openai
from pydantic import BaseModel

from app.ai import client


class Word(BaseModel):
    word: str


def test_a_busy_model_is_not_waited_for(monkeypatch):
    """The provider once said "come back in 60 seconds", and two cases were still open when their run ended."""
    asked = []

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
