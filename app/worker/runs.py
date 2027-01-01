"""Jobs about a whole run: connect its banks, load its rules, catch up after a gap or a restart."""
import logging
import os

from app.city.client import CityError, RunOver
from app.types import Row
from app.worker.clock import set_clock
from app.worker.database import all_rows, db, run_sql, the_row
from app.worker.inbox import save_event
from app.worker.jobs import add_job, real_now, restart_jobs
from app.worker.run_state import RunState

log = logging.getLogger("worker")


async def connect_bank(run: RunState, job: Row) -> None:
    """Send the bank's token back. The city's clock waits until every bank is connected."""
    bank = job["payload"]["bank"]
    row = the_row("SELECT * FROM run_banks WHERE run_key = %s AND bank = %s", run.key, bank)
    if row["connected"]:
        return
    try:
        await run.post(f"/banks/{bank}/connect", {"token": row["token"]})
    except RunOver:
        raise
    except CityError as problem:
        if problem.code == "TOKEN_INVALID":
            log.error("bank %s refused its token", bank)  # trying again can't help
            return
        raise
    run_sql("UPDATE run_banks SET connected = true WHERE run_key = %s AND bank = %s", run.key, bank)
    log.info("bank %s connected", bank)


async def load_rules(run: RunState, _job: Row) -> None:
    await run.load_rules()
    log.info("rules loaded: %s documents, %s cards", len(run.documents), len(run.cards()))


def add_catch_up_jobs() -> None:
    restart_jobs("FAILED")  # or its case stays open until the next event
    city_url = os.environ["CITY_URL"].rstrip("/")
    with db() as conn:
        for row in all_rows("SELECT run_key FROM runs WHERE status <> 'ENDED' AND city_url = %s", city_url):
            add_job(conn, row["run_key"], "CATCH_UP", name="catch-up")


async def catch_up(run: RunState, _job: Row) -> None:
    """Fetch missed events and save them the same way as the web route does.

    We ask from the start (after=0), because that also shows if this run id now belongs to a new run:
    save_event sees another token and then starts a new run for it.
    """
    try:
        events = (await run.get("/inbox", {"after": 0}))["events"]
        city = await run.get("")
    except RunOver:  # the city does not know this run any more
        run_sql("UPDATE runs SET status = 'ENDED' WHERE run_key = %s", run.key)
        raise
    new = 0
    for event in events:
        with db() as conn:
            new += save_event(conn, run.row()["city_url"], event)
    if run.row()["status"] == "RUNNING":
        set_clock(run.key, city["at"], real_now())
    if new:
        log.info("catch-up found %s missed events", new)
