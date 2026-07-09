from __future__ import annotations

from . import config
from .time_utils import (
    is_after_close,
    isoformat_shanghai,
    iso_year_week,
    now_shanghai,
    parse_date,
    previous_iso_week,
)
from .validation import validate_record


def _effective_records(records):
    """Trading days that carry a valid, positive combined total."""
    result = []
    for record in records:
        if record.total_a_share_amount_cny is None:
            continue
        if record.total_a_share_amount_cny <= 0:
            continue
        if validate_record(record):
            continue
        result.append(record)
    return sorted(result, key=lambda item: item.date)


def _mean(values):
    return sum(values) / len(values)


def compute_partial_week(current_week, checked_dt):
    """A week is 'partial' when it is the ongoing calendar week and not yet closed."""
    today = checked_dt.date()
    if iso_year_week(today) != current_week:
        return False
    weekday = today.weekday()
    if weekday >= 5:  # weekend: the trading week is over
        return False
    if weekday == 4 and is_after_close(checked_dt):  # Friday after close
        return False
    return True


def generate_weekly_fact(records, freshness, validation_status, checked_dt=None, generated_at=None):
    checked_dt = checked_dt or now_shanghai()
    effective = _effective_records(records)
    if not effective:
        raise ValueError("cannot generate weekly fact without any valid trading-day totals")

    latest = effective[-1]
    latest_date = parse_date(latest.date)
    current_week = iso_year_week(latest_date)
    prev_week = previous_iso_week(*current_week)

    current_week_records = [r for r in effective if iso_year_week(parse_date(r.date)) == current_week]
    previous_week_records = [r for r in effective if iso_year_week(parse_date(r.date)) == prev_week]

    current_totals = [r.total_a_share_amount_cny for r in current_week_records]
    current_avg = _mean(current_totals)

    if previous_week_records:
        previous_totals = [r.total_a_share_amount_cny for r in previous_week_records]
        previous_avg = _mean(previous_totals)
        # Daily-average comparison; never compares raw weekly sums.
        wow_change = current_avg / previous_avg - 1
    else:
        # Refuse to fabricate a WoW when the prior week has no valid trading days.
        previous_avg = None
        wow_change = None

    window = config.ROLLING_WINDOW
    if len(effective) >= window:
        rolling_totals = [r.total_a_share_amount_cny for r in effective[-window:]]
        rolling_avg = _mean(rolling_totals)
        vs_20d = current_avg / rolling_avg - 1
    else:
        rolling_avg = None
        vs_20d = None

    partial_week = compute_partial_week(current_week, checked_dt)

    return {
        "indicator": config.INDICATOR,
        "name": config.INDICATOR_NAME,
        "asset_module": config.ASSET_MODULE,
        "week_id": "%04d-W%02d" % current_week,
        "current_week_start": current_week_records[0].date,
        "current_week_end": current_week_records[-1].date,
        "current_week_trade_days": len(current_week_records),
        "current_week_avg_amount_cny": current_avg,
        "previous_week_trade_days": len(previous_week_records),
        "previous_week_avg_amount_cny": previous_avg,
        "wow_change": wow_change,
        "rolling_20d_avg_amount_cny": rolling_avg,
        "vs_20d_avg": vs_20d,
        "latest_trade_date": latest.date,
        "partial_week": partial_week,
        "data_status": freshness.get("freshness_status", "UNKNOWN"),
        "historical_validation_status": validation_status,
        "generated_at": generated_at or isoformat_shanghai(checked_dt),
    }
