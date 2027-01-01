"""Tests for the event log, the city client, the clock and second payments. They need the local database.

    python -m pytest app/worker
"""
import asyncio
from collections.abc import AsyncIterator, Iterator
from datetime import datetime, timedelta, timezone
from typing import NoReturn
from urllib.parse import quote

import httpx
import pytest
from fastapi.testclient import TestClient
from httpx import Request, Response

from app.city import client
from app.city.client import BankDown, CityClient, CityError, RunOver, UnknownResult
from app.db.connection import Connection, connect, load_env
from app.types import Row
from app.web.main import app
from app.worker import handle
from app.worker.clock import minutes_left
from app.worker.inbox import save_event
from app.worker.money import add_second_payments, look_up
from app.worker.run_state import RunState

load_env()
URL = "http://test.invalid"  # no real run uses this address, so these rows are easy to remove


@pytest.fixture
def conn() -> Iterator[Connection]:
    with connect() as conn:
        yield conn
        conn.rollback()  # nothing from a test stays in the database


def joined(n: int = 1, token: str = "T-1", bank: str = "NEON") -> Row:
    return {"run_id": "R-1", "n": n, "kind": "BANK_JOINED", "at": "2027-01-01T22:50:00+06:00",
            "bank": bank, "name": bank, "token": token}


def started(n: int = 2) -> Row:
    return {"run_id": "R-1", "n": n, "kind": "RUN_STARTED", "at": "2027-01-01T22:50:00+06:00"}


def runs(conn: Connection) -> list[Row]:
    return conn.execute("SELECT run_key, status FROM runs WHERE city_url = %s ORDER BY created_at_real", [URL]).fetchall()


# --- The event log ---

def test_same_event_twice_is_saved_once(conn: Connection) -> None:
    assert save_event(conn, URL, joined())
    assert not save_event(conn, URL, joined())
    assert len(runs(conn)) == 1


def test_banks_that_join_together_share_one_run(conn: Connection) -> None:
    save_event(conn, URL, joined(1, "T-1"))
    save_event(conn, URL, joined(2, "T-2", "BCB"))
    save_event(conn, URL, started(3))
    assert len(runs(conn)) == 1


def test_a_repeated_run_id_with_a_new_token_is_a_new_run(conn: Connection) -> None:
    save_event(conn, URL, joined(1, "T-1"))
    save_event(conn, URL, joined(1, "T-NEW"))
    assert sorted(run["status"] for run in runs(conn)) == ["ENDED", "JOINING"]


# --- Private data ---

def test_phone_numbers_stay_in_the_raw_event(conn: Connection) -> None:
    """The officer still reads the message, and so does the AI, but without the number."""
    text = "amar 9000 taka 01711-111111 e gese, TX-4471"
    customer = {"id": "C-1", "name": "N", "accounts": ["NB-1"]}
    save_event(conn, URL, joined())
    key = runs(conn)[0]["run_key"]
    handle.message(conn, key, {"id": "M-1", "at": "2027-01-01T22:50:00+06:00", "bank": "NEON", "customer": customer, "text": text,
                               "transfer_ref": None, "attachments": []}, {})
    handle.caller_update(conn, key, {"message_id": "M-1", "evidence_id": "ST-1", "info": "HOW_IT_HAPPENED", "text": text}, {})
    saved = conn.execute("SELECT text FROM messages WHERE run_key = %s UNION ALL SELECT read_result ->> 'text' FROM evidence"
                         " WHERE run_key = %s", [key, key]).fetchall()
    assert [row["text"] for row in saved] == ["amar 9000 taka [phone hidden] e gese, TX-4471"] * 2


# --- The route ---

def test_wrong_key_is_refused() -> None:
    web = TestClient(app)
    assert web.post("/events", json=started(), headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert web.post("/events", json=started()).status_code == 401


# --- The city client ---

def answer(status: int, body: dict[str, str]) -> CityClient:
    return CityClient(URL, "key", httpx.MockTransport(lambda request: httpx.Response(status, json=body)))


@pytest.mark.parametrize("status, code, error", [
    (503, "BANK_UNAVAILABLE", BankDown), (504, "BANK_TIMEOUT", UnknownResult),
    (409, "RUN_FINISHED", RunOver), (409, "CASE_CLOSED", CityError),
])
def test_each_failure_has_its_own_error(status: int, code: str, error: type) -> None:
    with pytest.raises(error) as caught:
        asyncio.run(answer(status, {"error": code}).post("R-1", "/cases", {}))
    assert type(caught.value) is error


def test_a_dropped_line_is_an_unknown_result() -> None:
    def drop(request: Request) -> NoReturn:
        raise httpx.ReadTimeout("slow")
    with pytest.raises(UnknownResult):
        asyncio.run(CityClient(URL, "key", httpx.MockTransport(drop)).post("R-1", "/cases", {}))


def test_rate_stays_under_10_a_second() -> None:
    times: list[float] = []

    def count(request: Request) -> Response:
        times.append(asyncio.get_running_loop().time())
        return httpx.Response(200, json={})

    async def many() -> None:
        city = CityClient(URL, "key", httpx.MockTransport(count))
        await asyncio.gather(*[city.get("R-1", "") for _ in range(20)])

    asyncio.run(many())
    assert all(later - first > 1 for first, later in zip(times, times[8:]))


def test_a_freeze_request_does_not_wait_behind_many_lookups() -> None:
    sent: list[str] = []

    def note(request: Request) -> Response:
        sent.append(request.method)
        return httpx.Response(200, json={})

    async def work() -> None:
        city = CityClient(URL, "key", httpx.MockTransport(note))
        lookups = [asyncio.create_task(city.get("R-1", f"/transfers/{n}")) for n in range(20)]
        await asyncio.sleep(0.1)
        await city.post("R-1", "/cases/K-1/actions", {})
        await asyncio.gather(*lookups)
    asyncio.run(work())
    assert sent.index("POST") <= 9  # 8 lookups went out at once, and one was next in line


@pytest.mark.parametrize("path, sent", [
    ("/accounts/DW-1/transfers", "/v1/runs/R-1/accounts/DW-1/transfers"),
    ("/transfers/TX-1?to=x#y z", "/v1/runs/R-1/transfers/TX-1%3Fto%3Dx%23y%20z"),
    (f"/transfers/{quote('TX/1', safe='')}", "/v1/runs/R-1/transfers/TX%2F1"),
    ("/accounts/../freezes/FZ-1", None), (f"/accounts/{quote('../x', safe='')}", None),
])
def test_an_id_cannot_change_the_address(path: str, sent: str | None) -> None:
    seen: list[str] = []

    def note(request: Request) -> Response:
        seen.append(request.url.raw_path.decode())
        return httpx.Response(200, json={})

    city = CityClient(URL, "key", httpx.MockTransport(note))
    for call in (lambda: city.get("R-1", path), lambda: city.post("R-1", path, {})):
        try:
            asyncio.run(call())
        except CityError as problem:
            assert problem.status == 404
    assert seen == ([sent] * 2 if sent else [])


@pytest.mark.parametrize("url", ["https://evil.invalid/v1/x", "/v1/../admin", "/v1/%2e%2e/admin", "/v1/files/F-1?next=x", "/v1/files/F-1#x"])
def test_a_strange_file_address_is_never_opened(url: str) -> None:
    with pytest.raises(CityError, match="BAD_FILE_URL"):
        asyncio.run(answer(200, {}).file("R-1", url))


def test_a_huge_file_is_not_downloaded_to_the_end(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(client, "MAX_BYTES", 1000)
    read: list[int] = []

    class Endless(httpx.AsyncByteStream):
        async def __aiter__(self) -> AsyncIterator[bytes]:
            while True:
                read.append(400)
                yield b"x" * 400

    city = CityClient(URL, "key", httpx.MockTransport(lambda _: httpx.Response(200, stream=Endless())))
    with pytest.raises(CityError, match="TOO_BIG"):
        asyncio.run(city.file("R-1", "/v1/files/F-1"))
    assert sum(read) == 1200


# --- Lookups ---

def test_lookups_that_do_not_need_each_other_run_together() -> None:
    waiting = most = 0

    class Run(RunState):
        def __init__(self) -> None:
            self.transfers = {}

        async def get(self, path: str, params: None = None) -> Row:
            nonlocal waiting, most
            waiting += 1
            most = max(most, waiting)
            await asyncio.sleep(0.01)
            waiting -= 1
            if path.startswith("/transfers/"):
                return {"ref": path[11:], "at": "2027-01-01T22:00:00+06:00", "amount": 5, "memo": "",
                        "from_account": "A-1", "from_bank": "BCB", "to_account": path[11:], "to_bank": "SKY"}
            hidden = [{"ref": f"TX-{n}", "at": "2027-01-01T22:00:00+06:00", "amount": 5, "dir": "OUT",
                       "other": None, "other_bank": "SKY"} for n in range(4)]
            return {"account_id": "A-1", "bank": "BCB", "transfers": hidden}

    _, rows = asyncio.run(look_up(Run(), "A-1"))
    assert most == 4
    assert {row["ref"]: row["to_account"] for row in rows} == {f"TX-{n}": f"TX-{n}" for n in range(4)}


# --- The clock ---

def test_city_minutes_pass_faster_than_real_ones() -> None:
    now = datetime.now(timezone.utc)
    run = {"clock_city": now, "clock_real": now - timedelta(seconds=90), "seconds_per_minute": 9,
           "starts_at": now, "ends_at": now + timedelta(minutes=65)}
    assert minutes_left(run) == pytest.approx(55, abs=0.1)  # 90 real seconds are 10 city minutes


# --- A caller who lost money twice ---

def test_a_second_payment_within_minutes_belongs_to_the_same_theft() -> None:
    start = datetime(2027, 1, 1, 23, 19, tzinfo=timezone.utc)

    def paid(ref: str, minutes: int, amount: int, to: str) -> Row:
        return {"ref": ref, "at": start + timedelta(minutes=minutes), "amount": amount, "to_account": to}

    sent = [paid("NAMED", 0, 25000, "A-1"), paid("SECOND", 1, 25000, "A-2"), paid("SMALL", 2, 460, "A-3"),
            paid("LATER", 40, 25000, "A-4"), paid("OLD", -9000, 900, "A-5"), paid("FRIEND", 3, 20000, "A-5")]
    match = add_second_payments({"refs": ["NAMED"], "total": 25000, "why": "named"}, sent)
    assert (match["refs"], match["total"]) == (["NAMED", "SECOND"], 50000)
