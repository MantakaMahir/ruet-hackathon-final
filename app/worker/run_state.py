"""What the worker keeps in memory for one run: documents, rule cards and the transfers we have seen.

All of it can be read again from the database or the city, so a restart loses nothing.
"""
import asyncio
import json
import logging
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path

from app.ai import steps as ai
from app.city.client import CityClient, CityError
from app.db.connection import Connection
from app.fraud.trace import TraceResult
from app.types import Row
from app.worker.database import all_rows, as_json, db, the_row
from app.worker.records import save_usage

log = logging.getLogger("worker")

LIBRARY_CARDS = Path(__file__).parents[1] / "fraud" / "data" / "rule_cards.json"
LIBRARY = Path(__file__).parents[1] / "fraud" / "data" / "library.json"


class RunState:
    def __init__(self, run_key: str, city: CityClient) -> None:
        self.key = run_key
        self.city = city
        self.city_id = self.row()["city_run_id"]
        self.documents: list[Row] = []          # this run's documents, with withdrawn_at
        self.transfers: dict[str, Row] = {}     # ref -> transfer, both sides filled in
        self.opening = asyncio.Lock()            # one message at a time may open or join a case
        self._loading = asyncio.Lock()
        self.tracing = asyncio.Lock()
        self.last_trace: tuple[datetime, list[Row], tuple[TraceResult, dict[str, tuple[Row, list[Row]]]]] | None = None
        # last_trace: when it started, its thefts, the answer of follow_money
        self.ready: dict[str, tuple[str, Row, list[str]]] = {}  # case -> what close_case() needs, once its texts are written

    def row(self) -> Row:
        """The run as it is in the database now."""
        return the_row("SELECT * FROM runs WHERE run_key = %s", self.key)

    async def get(self, path: str, params: Row | None = None) -> Row:
        return await self.city.get(self.city_id, path, params)

    async def post(self, path: str, body: Row, key: str | None = None) -> Row:
        return await self.city.post(self.city_id, path, body, key)

    async def load_rules(self) -> None:
        """Read this run's document list once, and copy the library's rule cards into the run."""
        async with self._loading:
            if self.documents:
                return
            documents = await self.city.documents(self.city_id)
            known = {doc["id"]: doc for doc in json.loads(LIBRARY.read_text(encoding="utf8"))}
            cards = json.loads(LIBRARY_CARDS.read_text(encoding="utf8"))
            for doc in documents:  # a PDF has no body, so use the text we read from it before
                doc["text"] = doc.get("body") or known.get(doc["id"], {}).get("text") or ""
            have = {row["document_id"] for row in
                    all_rows("SELECT document_id FROM rule_cards WHERE run_key = %s", self.key)}
            in_run = {doc["id"] for doc in documents}
            with db() as conn:
                for card in cards:
                    if card["source_id"] in in_run and card["source_id"] not in have:
                        save_card(conn, self.key, card)
            for doc in documents:
                if doc["id"] not in known and doc["id"] not in have:
                    await self.read_new_document(doc, in_run)
            self.documents = documents

    async def read_new_document(self, doc: Row, known_ids: Iterable[str]) -> int:
        """Turn a document we have never seen into rule cards, for this run only. Returns how many."""
        pdf = None
        if not doc.get("body") and doc.get("attachment"):
            try:
                pdf = await self.city.file(self.city_id, doc["attachment"]["url"])
            except CityError as problem:
                if problem.code not in ("TOO_BIG", "BAD_FILE_URL"):
                    raise  # the job tries again
                pdf = b""  # then it has no text, so no rule
            doc["text"] = ai.pdf_text(pdf)
        read = await ai.read_document(doc, list(known_ids), pdf)
        save_usage(self.key, read.usage)
        for problem in read.problems:
            log.warning("rule not used: %s", problem)
        rules = [rule.model_dump(by_alias=True) for rule in read.data.rules] if read.data else []
        with db() as conn:
            for card in rules:
                save_card(conn, self.key, card)
        return len(rules)

    def cards(self) -> list[Row]:
        return [row["card"] for row in all_rows("SELECT card FROM rule_cards WHERE run_key = %s", self.key)]


def save_card(conn: Connection, run_key: str, card: Row) -> None:
    conn.execute(
        "INSERT INTO rule_cards (run_key, document_id, section, action, issuer, effective, card)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
        [run_key, card["source_id"], card["section"] or "", card["action"] or "", card["issuer"],
         card["effective"], as_json(card)],
    )
