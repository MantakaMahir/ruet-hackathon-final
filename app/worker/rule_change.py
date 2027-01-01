"""A bank changed a rule during the run."""
from app.worker.run_state import RunState


async def change_rule(run: RunState, job: dict) -> None:
    raise NotImplementedError("step 4")
