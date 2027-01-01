"""The door for the city. A connection check is never saved, so these tests leave nothing behind."""
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.web.main import MOST_BYTES, app

CHECK = {"run_id": "R-0", "n": 0, "kind": "CONNECTION_CHECK", "at": "2027-01-01T10:00:00+06:00"}


@pytest.fixture
def city(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("CITY_KEY", "only-for-this-test")
    return TestClient(app, headers={"Authorization": "Bearer only-for-this-test"})


def test_a_big_document_is_accepted_and_a_huge_event_is_not(city: TestClient) -> None:
    assert city.post("/events", json={**CHECK, "document": {"body": "ক" * 100_000}}).status_code == 200
    answer = city.post("/events", json={**CHECK, "text": "x" * MOST_BYTES})
    assert answer.status_code == 413 and answer.json() == {"detail": "Too big"}


def test_a_huge_body_without_a_stated_length_is_refused_too(city: TestClient) -> None:
    def pieces() -> Iterator[bytes]:
        for _ in range(100):
            yield b"x" * 100_000

    for path, kind in (("/events", "application/json"), ("/login", "application/x-www-form-urlencoded")):
        answer = city.post(path, content=pieces(), headers={"Content-Type": kind})
        assert answer.status_code == 413
    assert "too much text" in answer.text
