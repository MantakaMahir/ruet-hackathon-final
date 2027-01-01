"""The two routes for machines: POST /events for the city, GET /health for us."""
import hmac
import logging
import os
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import AwareDatetime, BaseModel, ConfigDict

from app.db.connection import connect
from app.types import Row
from app.worker.inbox import save_event

log = logging.getLogger("events")
router = APIRouter()
WORKER_DEAD_AFTER_S = 60


class Event(BaseModel):
    """The four fields every event has. The others stay in the raw payload."""
    model_config = ConfigDict(extra="allow")
    run_id: str
    n: int
    kind: str
    at: AwareDatetime


@router.post("/events")
def receive_event(event: Event, authorization: Annotated[str, Header()] = "") -> Row:
    """Check the key, save the event, answer at once. The worker does the rest."""
    wanted = f"Bearer {os.environ.get('CITY_KEY', '')}"
    if wanted == "Bearer " or not hmac.compare_digest(authorization.encode(), wanted.encode()):
        raise HTTPException(401, "Wrong key")
    if event.kind == "CONNECTION_CHECK":
        return {"ok": True}
    try:
        with connect() as db:
            save_event(db, os.environ["CITY_URL"].rstrip("/"), event.model_dump(mode="json"))
    except Exception as problem:
        log.error("event was not saved: %s", type(problem).__name__)
        raise HTTPException(503, "Not saved, please send it again") from problem
    return {"ok": True}


@router.get("/health")
def health() -> JSONResponse:
    """Is the database up, and is the worker alive? It uses the database several times a second."""
    try:
        with connect() as db:
            row = db.execute(
                "SELECT extract(epoch FROM now() - max(state_change)) AS seconds FROM pg_stat_activity"
                " WHERE application_name = 'golden-worker'"
            ).fetchone()
    except Exception:
        return JSONResponse({"ok": False, "database": False, "worker_seen_seconds_ago": None}, 503)
    seen = None if not row or row["seconds"] is None else max(0, int(row["seconds"]))
    alive = seen is not None and seen < WORKER_DEAD_AFTER_S
    return JSONResponse({"ok": alive, "database": True, "worker_seen_seconds_ago": seen})
