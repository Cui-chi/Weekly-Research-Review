"""US-equity time handling.

Trading days are understood in America/New_York with real DST handling (no
hard-coded UTC-4/UTC-5 offsets); all persisted timestamps stay Asia/Shanghai
per project convention. Never derive a US trading date from the Beijing
calendar date.

Timezone source is resolved at import so the module works across the two
interpreters present in this project: Python 3.9+ (stdlib ``zoneinfo``) and
Python 3.7 (``dateutil.tz`` — the only tz library installed there). Both give
a real, DST-aware ``America/New_York`` tzinfo. ISO-week helpers avoid
``date.fromisocalendar`` (3.8+) so the whole module stays 3.7-compatible, in
line with the rest of the WIR codebase.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone


def _new_york_tz():
    try:
        from zoneinfo import ZoneInfo  # Python 3.9+
        return ZoneInfo("America/New_York")
    except ImportError:
        try:
            from dateutil.tz import gettz  # Python 3.7/3.8 fallback
        except ImportError as exc:  # pragma: no cover - neither tz lib present
            raise ImportError(
                "America/New_York timezone needs either stdlib zoneinfo "
                "(Python 3.9+) or python-dateutil; neither is available. "
                "Install python-dateutil for this interpreter."
            ) from exc
        tz = gettz("America/New_York")
        if tz is None:  # pragma: no cover - system tz database missing
            raise ImportError("dateutil could not load the America/New_York zone")
        return tz


NY_TZ = _new_york_tz()
SHANGHAI_TZ = timezone(timedelta(hours=8), name="Asia/Shanghai")

US_MARKET_CLOSE_HOUR = 16  # 16:00 ET cash close


def _date_from_isocalendar(iso_year, iso_week, iso_weekday):
    """3.7-compatible stand-in for date.fromisocalendar (added in 3.8).

    Verified to match the stdlib exactly across 2019-2030 incl. edge weeks.
    """
    jan4 = date(iso_year, 1, 4)  # Jan 4 is always in ISO week 1
    week1_monday = jan4 - timedelta(days=jan4.isoweekday() - 1)
    return week1_monday + timedelta(weeks=iso_week - 1, days=iso_weekday - 1)


def now_ny():
    return datetime.now(NY_TZ)


def now_shanghai():
    return datetime.now(SHANGHAI_TZ)


def isoformat_shanghai(dt=None):
    return (dt or now_shanghai()).astimezone(SHANGHAI_TZ).isoformat()


def is_weekend(day):
    return day.weekday() >= 5


def previous_business_day(day):
    day = day - timedelta(days=1)
    while is_weekend(day):
        day -= timedelta(days=1)
    return day


def last_complete_ny_trading_date(reference=None):
    """Most recent NY weekday whose cash session has fully closed.

    Weekday-based only (no holiday calendar); freshness rules stay conservative
    around holidays by treating a one-business-day gap as UNKNOWN, not STALE.
    """
    ref = (reference or now_ny()).astimezone(NY_TZ)
    day = ref.date()
    if is_weekend(day):
        return previous_business_day(day + timedelta(days=1))
    if ref.hour >= US_MARKET_CLOSE_HOUR:
        return day
    return previous_business_day(day)


def business_days_between(earlier, later):
    """Business days strictly after `earlier` up to and including `later`."""
    if earlier >= later:
        return 0
    count = 0
    day = earlier
    while day < later:
        day += timedelta(days=1)
        if not is_weekend(day):
            count += 1
    return count


def parse_date(value):
    return date.fromisoformat(value)


def week_id_of(day):
    iso = day.isocalendar()
    return "%04d-W%02d" % (iso[0], iso[1])


def week_period(week_id):
    year, week = int(week_id[:4]), int(week_id[6:])
    monday = _date_from_isocalendar(year, week, 1)
    return {"start": monday.isoformat(), "end": (monday + timedelta(days=6)).isoformat()}


def friday_of_week(week_id):
    year, week = int(week_id[:4]), int(week_id[6:])
    return _date_from_isocalendar(year, week, 5)
