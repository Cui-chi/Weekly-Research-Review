from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from typing import Optional, Tuple


SHANGHAI_TZ = timezone(timedelta(hours=8), name="Asia/Shanghai")


def now_shanghai() -> datetime:
    return datetime.now(SHANGHAI_TZ)


def isoformat_shanghai(dt: Optional[datetime] = None) -> str:
    return (dt or now_shanghai()).astimezone(SHANGHAI_TZ).isoformat()


def parse_date(value: str) -> date:
    return datetime.strptime(value, "%Y-%m-%d").date()


def compact_date(value: date) -> str:
    return value.strftime("%Y%m%d")


def from_compact(value: str) -> str:
    return "%s-%s-%s" % (value[0:4], value[4:6], value[6:8])


def previous_weekday(value: date) -> date:
    current = value - timedelta(days=1)
    while current.weekday() >= 5:
        current -= timedelta(days=1)
    return current


def weekdays_between(start: date, end: date) -> int:
    """Count of weekdays strictly after start, up to and including end."""
    count = 0
    current = start + timedelta(days=1)
    while current <= end:
        if current.weekday() < 5:
            count += 1
        current += timedelta(days=1)
    return count


def is_after_close(dt: datetime) -> bool:
    local = dt.astimezone(SHANGHAI_TZ)
    return local.time() >= time(16, 30)


def iso_year_week(value: date) -> Tuple[int, int]:
    iso = value.isocalendar()
    return iso[0], iso[1]


def previous_iso_week(year: int, week: int) -> Tuple[int, int]:
    jan4 = date(year, 1, 4)
    first_monday = jan4 - timedelta(days=jan4.isoweekday() - 1)
    first_day = first_monday + timedelta(weeks=week - 1)
    previous_day = first_day - timedelta(days=7)
    return iso_year_week(previous_day)
