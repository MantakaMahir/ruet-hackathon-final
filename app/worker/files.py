"""Read one PDF from a caller."""
import logging

from app.ai import steps as ai
from app.city.client import CityError, RunOver
from app.worker.database import as_json, run_sql, the_row
from app.worker.records import save_usage
from app.worker.run_state import RunState

log = logging.getLogger("worker")


async def read_file(run: RunState, file_id: str) -> bool:
    """Download one PDF and save what it says. It is only a claim until the records agree.

    False if there is nothing new. A failed download never stops the case: its next look tries again."""
    row = the_row("SELECT * FROM evidence WHERE run_key = %s AND evidence_id = %s", run.key, file_id)
    before = row["read_result"]
    if "read" in before and not before.get("without_ai"):
        return False
    try:
        pdf = await run.city.file(run.city_id, row["read_result"]["url"])
    except RunOver:
        raise
    except CityError as problem:
        log.warning("file=%s not downloaded: %s", file_id, problem)
        if problem.code not in ("TOO_BIG", "BAD_FILE_URL"):
            return False
        pdf = b""  # it will never work, so it counts as a file that nobody can read
    step = await ai.read_file(file_id, pdf)
    save_usage(run.key, step.usage, row["case_id"], row["message_id"])
    if "read" in before and step.used_fallback:
        return False  # the AI is still down
    run_sql("UPDATE evidence SET read_result = read_result || %s WHERE run_key = %s AND evidence_id = %s",
            as_json({"read": step.data.model_dump(), "without_ai": step.used_fallback}), run.key, file_id)
    return True
