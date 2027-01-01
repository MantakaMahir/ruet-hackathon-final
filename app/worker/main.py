"""The worker: python -m app.worker.main

One process. It handles new events in order, and runs jobs at the same time for different cases,
but never two jobs at once for the same case. All its state is in the database.
"""
import asyncio
import logging
import os
from collections.abc import Callable, Coroutine
from functools import partial
from typing import Any

from psycopg import OperationalError

from app.db.connection import load_env

load_env()  # before the AI client is imported, because it reads its settings at import

from app.ai.client import answer_by  # noqa: E402
from app.city.client import BankDown, CityClient, RunOver  # noqa: E402
from app.private_logs import start_logs  # noqa: E402
from app.types import Row
from app.worker import actions, cases, jobs, messages, rule_change, runs  # noqa: E402
from app.worker.clock import seconds_for_ai  # noqa: E402
from app.worker.handle import handle_new_events  # noqa: E402
from app.worker.run_state import RunState  # noqa: E402

log = logging.getLogger("worker")

LOOK_EVERY_S = 0.2
CATCH_UP_EVERY_S = 20
DATABASE_AGAIN_S = 2

JOBS = {
    "CONNECT_BANK": runs.connect_bank,
    "LOAD_RULES": runs.load_rules,
    "CATCH_UP": runs.catch_up,
    "READ_MESSAGE": messages.read_new_message,
    "ADVANCE_CASE": cases.advance_case,
    "ADOPT_ACTION": actions.adopt_action,
    "CHANGE_RULE": rule_change.change_rule,
    "CHANGE_FREEZE": rule_change.change_freeze_later,
}


class Worker:
    def __init__(self, city: CityClient) -> None:
        self.city = city
        self.runs: dict[str, RunState] = {}
        self.busy: set[str] = set()   # cases and messages that have a job running now
        self.tasks: set[asyncio.Task[None]] = set()

    def run_state(self, run_key: str) -> RunState:
        if run_key not in self.runs:
            self.runs[run_key] = RunState(run_key, self.city)
        return self.runs[run_key]

    def start_due_jobs(self) -> None:
        for job in jobs.due_jobs():
            place = f"{job['run_key']}:{job['case_id'] or job['id']}"
            if place in self.busy:
                continue
            self.busy.add(place)
            self.keep(self.do_job(job, place))

    def keep(self, work: Coroutine[Any, Any, None]) -> None:
        """Start a task and hold on to it, or Python may throw it away."""
        task = asyncio.create_task(work)
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def do_job(self, job: Row, place: str) -> None:
        """A job returns None when done, or the number of seconds until it wants to look again."""
        try:
            jobs.start_job(job)
            run = self.run_state(job["run_key"])
            answer_by.set(asyncio.get_running_loop().time() + seconds_for_ai(run.row()))
            again_in = await JOBS[job["kind"]](run, job)
            save = partial(jobs.finish_job, job, again_in)
        except RunOver:
            save = partial(jobs.finish_job, job, None)
        except BankDown as problem:
            save = partial(jobs.wait_for_city, job, str(problem))
        except Exception as problem:
            log.exception("job %s failed", job["kind"])
            save = partial(jobs.fail_job, job, f"{type(problem).__name__}: {problem}")
        try:
            await self.save_when_possible(save)
        finally:
            self.busy.discard(place)

    async def save_when_possible(self, save: Callable[[], None]) -> None:
        """Without this, a job that ends while the database is away would stay RUNNING for good."""
        while True:
            try:
                return save()
            except OperationalError:
                log.warning("the database is away, trying again")
                await asyncio.sleep(DATABASE_AGAIN_S)

    async def catch_up_forever(self) -> None:
        """Every 20 seconds, ask the city for events we missed and for its clock."""
        while True:
            await self.save_when_possible(runs.add_catch_up_jobs)
            await asyncio.sleep(CATCH_UP_EVERY_S)

    async def work(self) -> None:
        jobs.restart_jobs("RUNNING", "FAILED")  # nobody else runs jobs, so a RUNNING one was cut off
        actions.mark_cut_off_actions()
        self.keep(self.catch_up_forever())
        log.info("worker started")
        while True:
            try:
                handle_new_events()
                self.start_due_jobs()
            except Exception:  # for example the database restarted: wait and go on
                log.exception("the main loop had a problem")
                await asyncio.sleep(DATABASE_AGAIN_S)
            await asyncio.sleep(LOOK_EVERY_S)


async def main() -> None:
    start_logs(logging.INFO)
    for name in ("httpx", "httpx2"):
        logging.getLogger(name).setLevel(logging.WARNING)
    city = CityClient(os.environ["CITY_URL"], os.environ["CITY_KEY"])
    try:
        await Worker(city).work()
    finally:
        await city.close()


if __name__ == "__main__":
    asyncio.run(main())
