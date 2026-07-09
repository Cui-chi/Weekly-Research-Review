from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Optional


SHANGHAI_TZ = timezone(timedelta(hours=8), name="Asia/Shanghai")


def isoformat_shanghai(dt: Optional[datetime] = None) -> str:
    return (dt or datetime.now(SHANGHAI_TZ)).astimezone(SHANGHAI_TZ).isoformat()


def week_period(week_id):
    """Return {'start','end'} (Mon..Sun ISO dates) for a 'YYYY-Www' id."""
    if not week_id or "-W" not in week_id:
        return {"start": None, "end": None}
    year_text, week_text = week_id.split("-W")
    year, week = int(year_text), int(week_text)
    jan4 = date(year, 1, 4)
    first_monday = jan4 - timedelta(days=jan4.isoweekday() - 1)
    start = first_monday + timedelta(weeks=week - 1)
    end = start + timedelta(days=6)
    return {"start": start.isoformat(), "end": end.isoformat()}
