"""City time. The city's clock runs faster than ours: normally 9 real seconds are 1 city minute."""
from datetime import datetime, timedelta

from app.types import Row
from app.worker.database import run_sql
from app.worker.jobs import real_now

DEFAULT_SECONDS_PER_MINUTE = 9
AI_STOPS_AT = 1.5  # city minutes before the end of the run


def city_now(run: Row) -> datetime:
    """`run` is a row of the runs table. clock_city was the city time at clock_real."""
    if not run["clock_real"]:
        return run["starts_at"] or real_now()
    real_seconds = (real_now() - run["clock_real"]).total_seconds()
    return run["clock_city"] + timedelta(minutes=real_seconds / seconds_per_minute(run))


def real_seconds_until(run: Row, city_time: datetime) -> float:
    city_minutes = (city_time - city_now(run)).total_seconds() / 60
    return max(0.0, city_minutes * seconds_per_minute(run))


def minutes_left(run: Row) -> float:
    """City minutes until the run ends."""
    if not run["ends_at"]:
        return 999
    return (run["ends_at"] - city_now(run)).total_seconds() / 60


def seconds_for_ai(run: Row) -> float:
    """Real seconds in which the AI may still answer. After that, cases must close without it."""
    return (minutes_left(run) - AI_STOPS_AT) * seconds_per_minute(run)


def seconds_per_minute(run: Row) -> float:
    return run["seconds_per_minute"] or DEFAULT_SECONDS_PER_MINUTE


def set_clock(run_key: str, city_time: datetime | str, real_time: datetime) -> None:
    run_sql("UPDATE runs SET clock_city = %s, clock_real = %s WHERE run_key = %s", city_time, real_time, run_key)
