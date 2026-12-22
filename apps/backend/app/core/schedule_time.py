from datetime import date, datetime, time, timezone
from typing import Literal
from zoneinfo import ZoneInfo


ScheduleTimezone = Literal["UTC", "Asia/Karachi"]


def schedule_zone(name: str):
    """Return a supported medication schedule timezone."""

    if name == "UTC":
        return timezone.utc

    if name == "Asia/Karachi":
        return ZoneInfo(name)

    raise ValueError("Unsupported schedule timezone")


def occurrence_utc(
    day: date,
    scheduled_time: time,
    timezone_name: str = "UTC",
) -> datetime:
    """Convert a local scheduled occurrence to UTC."""

    local = datetime.combine(
        day,
        scheduled_time,
        tzinfo=schedule_zone(timezone_name),
    )

    return local.astimezone(timezone.utc)