import json
from contextlib import nullcontext
from types import SimpleNamespace

import pytest

from app.web import events


@pytest.mark.parametrize("seconds, ok", [(0.2, True), (59, True), (60, False), (3600, False), (None, False)])
def test_health_is_not_ok_without_a_worker(monkeypatch: pytest.MonkeyPatch, seconds: float | None, ok: bool) -> None:
    database = SimpleNamespace(execute=lambda _: SimpleNamespace(fetchone=lambda: {"seconds": seconds}))
    monkeypatch.setattr(events, "connect", lambda: nullcontext(database))
    answer = events.health()
    assert answer.status_code == 200  # deploy.sh reads the seconds, so the answer must still come through
    assert json.loads(bytes(answer.body)) == {"ok": ok, "database": True,
                                              "worker_seen_seconds_ago": None if seconds is None else int(seconds)}
