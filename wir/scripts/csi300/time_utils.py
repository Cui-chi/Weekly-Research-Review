from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from typing import Optional


SHANGHAI_TZ = timezone(timedelta(hours=8), name="Asia/Shanghai")


def now_shanghai() -> datetime:
    return datetime.now(SHANGHAI_TZ)


def isoformat_shanghai(dt: Optional[datetime] = None) -> str:
    return (dt or now_shanghai()).astimezone(SHANGHAI_TZ).isoformat()


def parse_date(value: str) -> date:
    return datetime.strptime(value, "%Y-%m-%d").date()


def compact_date(value: date) -> str:
    return value.strftime("%Y%m%d")


def previous_weekday(value: date) -> date:
    current = value - timedelta(days=1)
    while current.weekday() >= 5:
        current -= timedelta(days=1)
    return current


def is_after_close(dt: datetime) -> bool:
    local = dt.astimezone(SHANGHAI_TZ)
    return local.time() >= time(16, 30)
