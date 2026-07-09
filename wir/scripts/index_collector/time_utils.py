from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from typing import Optional


SHANGHAI_TZ = timezone(timedelta(hours=8), name="Asia/Shanghai")


def now_shanghai():
    return datetime.now(SHANGHAI_TZ)


def isoformat_shanghai(dt: Optional[datetime] = None):
    return (dt or now_shanghai()).astimezone(SHANGHAI_TZ).isoformat()


def parse_date(value):
    return datetime.strptime(value, "%Y-%m-%d").date()


def compact_date(value):
    return value.strftime("%Y%m%d")


def previous_weekday(value):
    current = value - timedelta(days=1)
    while current.weekday() >= 5:
        current -= timedelta(days=1)
    return current


def is_after_close(dt):
    return dt.astimezone(SHANGHAI_TZ).time() >= time(16, 30)


def iso_year_week(value):
    iso = value.isocalendar()
    return iso[0], iso[1]


def previous_iso_week(year, week):
    jan4 = date(year, 1, 4)
    first_monday = jan4 - timedelta(days=jan4.isoweekday() - 1)
    first_day = first_monday + timedelta(weeks=week - 1)
    prev_day = first_day - timedelta(days=7)
    return iso_year_week(prev_day)

