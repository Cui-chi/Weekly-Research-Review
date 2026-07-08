from __future__ import annotations

from datetime import date, timedelta

from .config import CSI300_CODE, CSI300_INDICATOR
from .time_utils import isoformat_shanghai, parse_date


def _iso_year_week(date_value):
    iso = date_value.isocalendar()
    return iso[0], iso[1]


def _previous_iso_week(year, week):
    jan4 = date(year, 1, 4)
    first_monday = jan4 - timedelta(days=jan4.isoweekday() - 1)
    first_day = first_monday + timedelta(weeks=week - 1)
    previous_day = first_day - timedelta(days=7)
    return _iso_year_week(previous_day)


def generate_weekly_fact(
    primary_bars,
    freshness,
    cross_validation,
    generated_at=None,
):
    if not primary_bars:
        raise ValueError("cannot generate weekly fact without primary bars")
    sorted_bars = sorted(primary_bars, key=lambda item: item.date)
    latest_bar = sorted_bars[-1]
    latest_date = parse_date(latest_bar.date)
    current_year, current_week = _iso_year_week(latest_date)
    previous_year, previous_week = _previous_iso_week(current_year, current_week)
    current_week_bars = []
    previous_week_bars = []
    for bar in sorted_bars:
        year, week = _iso_year_week(parse_date(bar.date))
        if (year, week) == (current_year, current_week):
            current_week_bars.append(bar)
        elif (year, week) == (previous_year, previous_week):
            previous_week_bars.append(bar)
    if not previous_week_bars:
        raise ValueError("previous ISO week has no valid close; refusing to substitute an earlier week")
    current_last = current_week_bars[-1]
    previous_last = previous_week_bars[-1]
    weekly_return = current_last.close / previous_last.close - 1
    today = parse_date(freshness["checked_at"][:10])
    partial_week = _iso_year_week(today) == (current_year, current_week) and today.weekday() < 5
    return {
        "indicator": CSI300_INDICATOR,
        "code": CSI300_CODE,
        "week_id": "%04d-W%02d" % (current_year, current_week),
        "current_week_last_trade_date": current_last.date,
        "current_week_close": current_last.close,
        "previous_week_last_trade_date": previous_last.date,
        "previous_week_close": previous_last.close,
        "weekly_return": weekly_return,
        "partial_week": partial_week,
        "primary_source": "eastmoney",
        "historical_validation_source": "yahoo",
        "primary_freshness_status": freshness["freshness_status"],
        "historical_validation_status": cross_validation["validation_status"],
        "generated_at": generated_at or isoformat_shanghai(),
    }
