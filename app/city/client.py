"""Client for the Byte City API. The only file that talks to the city.

    city = CityClient(url, key)
    await city.get(run_id, "/accounts/A-1")
    await city.post(run_id, "/cases", {"message_ids": ["MSG-1"]})

It keeps each run under 10 requests a second and turns every failure into one of these errors:

    CityError      the city said no. Look at error.code
    RunOver        the run has ended or does not exist, so stop working on it
    BankDown       503, or we never reached the city: the request did NOT happen, send it again
    UnknownResult  504, or the line dropped: it may have happened, so check before sending again
"""
import asyncio
import json
import logging
import time
from collections import defaultdict, deque
from urllib.parse import quote, unquote

import httpx

from app.types import Row

log = logging.getLogger("city")

REQUESTS_PER_WINDOW = 8   # the city allows 10 a second for each run. 9 was sometimes too fast
WINDOW_S = 1.1
TRIES = 4                 # for lookups and for SLOW_DOWN
MAX_BYTES = 20_000_000    # for one answer. A scanned police report has 1 or 2 million


class CityError(Exception):
    def __init__(self, status: int, code: str, details: Row | None = None) -> None:
        super().__init__(f"{status} {code}")
        self.status = status
        self.code = code
        self.details = details or {}

    @property
    def case_id(self) -> str | None:
        return self.details.get("case_id")


class RunOver(CityError):
    """RUN_FINISHED or RUN_NOT_FOUND."""


class BankDown(CityError):
    """The request did not happen. Safe to send again with the same key."""


class UnknownResult(CityError):
    """The request may or may not have worked. Check before sending it again."""


class RateLimit:
    """At most REQUESTS_PER_WINDOW requests in any WINDOW_S seconds."""

    def __init__(self) -> None:
        self.sent: deque[float] = deque()
        self.lock = asyncio.Lock()
        self.lookups = asyncio.Lock()  # one lookup at a time stands in line, so a freeze never waits behind many

    async def wait(self) -> None:
        async with self.lock:
            while True:
                now = time.monotonic()
                while self.sent and now - self.sent[0] > WINDOW_S:
                    self.sent.popleft()
                if len(self.sent) < REQUESTS_PER_WINDOW:
                    self.sent.append(now)
                    return
                await asyncio.sleep(WINDOW_S - (now - self.sent[0]) + 0.01)


class CityClient:
    def __init__(self, url: str, key: str, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.http = httpx.AsyncClient(
            base_url=url.rstrip("/"), headers={"Authorization": f"Bearer {key}"},
            timeout=httpx.Timeout(15.0, connect=5.0), transport=transport,
        )
        self.limits: defaultdict[str, RateLimit] = defaultdict(RateLimit)  # one for each run id

    async def close(self) -> None:
        await self.http.aclose()

    async def get(self, run_id: str, path: str, params: Row | None = None) -> Row:
        """A lookup. Always safe to repeat, so it is retried here."""
        return json.loads(await self._lookup(run_id, address(run_id, path), params))

    async def file(self, run_id: str, url: str) -> bytes:
        """Download a PDF. `url` comes from the city and starts with /v1/."""
        if not url.startswith("/v1/") or ".." in unquote(url) or set("?#\\") & set(unquote(url)):
            raise CityError(0, "BAD_FILE_URL")  # never send our key to another address
        return await self._lookup(run_id, url, None)

    async def documents(self, run_id: str) -> list[Row]:
        """All documents of this run, every page."""
        found: list[Row] = []
        while True:
            page = await self.get(run_id, "/documents", {"limit": 50, "offset": len(found)})
            found += page["documents"]
            if not page["next"] or not page["documents"]:
                return found

    async def post(self, run_id: str, path: str, body: Row, key: str | None = None) -> Row:
        """Something that changes the city. Sent once. Only SLOW_DOWN is retried here."""
        headers = {"Idempotency-Key": key} if key else {}
        attempt = 0
        while True:
            attempt += 1
            await self.limits[run_id].wait()
            try:
                response = await self.http.post(address(run_id, path), json=body, headers=headers)
            except (httpx.ConnectError, httpx.ConnectTimeout) as problem:
                raise BankDown(0, "NOT_REACHED") from problem
            except httpx.HTTPError as problem:
                raise UnknownResult(0, type(problem).__name__) from problem
            if response.is_success:
                return response.json()
            error = read_error(response)
            if error.code != "SLOW_DOWN" or attempt == TRIES:
                raise error
            await asyncio.sleep(1)

    async def _lookup(self, run_id: str, path: str, params: Row | None) -> bytes:
        error = CityError(0, "NOT_SENT")
        for attempt in range(TRIES):
            if attempt:
                await asyncio.sleep(attempt)
            async with self.limits[run_id].lookups:
                await self.limits[run_id].wait()
            try:
                async with self.http.stream("GET", path, params=params) as response:
                    body = await read_body(response)
            except httpx.HTTPError as problem:
                error = BankDown(0, type(problem).__name__)
                continue
            if response.is_success:
                return body
            error = read_error(response, body)
            if response.status_code < 500 and error.code != "SLOW_DOWN":
                break
        if error.status >= 500:  # also 502 or 504: a lookup changes nothing, so it is always safe to ask again later
            raise BankDown(error.status, error.code)
        raise error


def address(run_id: str, path: str) -> str:
    """The full path of a request. Ids in it can come from a customer's message, so none may change where it goes.

    "%" stays as it is: look_up() already quotes a whole id, because only there we know that a "/" is part of it."""
    whole = f"/v1/runs/{quote(run_id, safe='')}{quote(path, safe='/%')}"
    if {".", ".."} & set(unquote(whole).split("/")):
        raise CityError(404, "BAD_ADDRESS")
    return whole


async def read_body(response: httpx.Response) -> bytes:
    """Read an answer, and stop as soon as it is too big."""
    body = bytearray()
    async for part in response.aiter_bytes():
        body += part
        if len(body) > MAX_BYTES:
            raise CityError(413, "TOO_BIG")
    return bytes(body)


def read_error(response: httpx.Response, body: bytes | None = None) -> CityError:
    """Turn an answer that is not 2xx into the right error."""
    try:
        details = json.loads(response.content if body is None else body)
    except ValueError:
        details: dict[str, str] = {}
    if not isinstance(details, dict):
        details = {}
    code = details.get("error", "NO_CODE")
    status = response.status_code
    if code in ("RUN_FINISHED", "RUN_NOT_FOUND"):
        return RunOver(status, code, details)
    if status == 503:
        return BankDown(status, code, details)
    if status >= 500:
        return UnknownResult(status, code, details)
    log.warning("city said no: %s %s field=%s", status, code, details.get("field"))
    return CityError(status, code, details)
