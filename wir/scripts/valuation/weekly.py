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
from .validation import validate_bar


def _last_with(records, field):
    """Latest record (by date) carrying a non-None value for `field`."""
    for record in sorted(records, key=lambda item: item.date, reverse=True):
        if getattr(record, field) is not None:
            return record
    return None


def compute_partial_week(current_week, checked_dt):
    today = checked_dt.date()
    if iso_year_week(today) != current_week:
        return False
    weekday = today.weekday()
    if weekday >= 5:
        return False
    if weekday == 4 and is_after_close(checked_dt):
        return False
    return True


def generate_weekly_fact(indicator, bars, freshness, validation_status, checked_dt=None, generated_at=None):
    index_cfg = config.INDEXES[indicator]
    checked_dt = checked_dt or now_shanghai()
    valid = [bar for bar in bars if not validate_bar(bar)]
    if not valid:
        raise ValueError("cannot generate valuation weekly fact for %s without valid observations" % indicator)
    valid.sort(key=lambda item: item.date)

    latest = valid[-1]
    current_week = iso_year_week(parse_date(latest.date))
    prev_week = previous_iso_week(*current_week)
    current_week_bars = [b for b in valid if iso_year_week(parse_date(b.date)) == current_week]
    previous_week_bars = [b for b in valid if iso_year_week(parse_date(b.date)) == prev_week]

    cur_pe_bar = _last_with(current_week_bars, "pe_ttm")
    prev_pe_bar = _last_with(previous_week_bars, "pe_ttm")
    cur_pb_bar = _last_with(current_week_bars, "pb")
    prev_pb_bar = _last_with(previous_week_bars, "pb")

    pe_ttm = cur_pe_bar.pe_ttm if cur_pe_bar else None
    previous_pe = prev_pe_bar.pe_ttm if prev_pe_bar else None
    # Missing prior-week data leaves the change None — never substituted.
    pe_weekly_change = (pe_ttm / previous_pe - 1) if (pe_ttm is not None and previous_pe) else None

    pb = cur_pb_bar.pb if cur_pb_bar else None
    previous_pb = prev_pb_bar.pb if prev_pb_bar else None
    pb_weekly_change = (pb / previous_pb - 1) if (pb is not None and previous_pb) else None

    if not index_cfg["pb_available"]:
        pb_status = "NOT_AVAILABLE"       # 暂未接入：无可靠指数PB来源
    elif pb is None:
        pb_status = "MISSING"
    elif previous_pb is None:
        pb_status = "NO_HISTORY"          # 当前值可用，历史尚未积累
    else:
        pb_status = "OK"

    return {
        "type": "valuation",
        "indicator": index_cfg["valuation_indicator"],
        "index_indicator": indicator,
        "name": index_cfg["valuation_name"],
        "asset_module": config.ASSET_MODULE,
        "week_id": "%04d-W%02d" % current_week,
        "latest_observation_date": latest.date,
        "pe_ttm": pe_ttm,
        "pb": pb,
        "previous_week_pe_ttm": previous_pe,
        "previous_week_pb": previous_pb,
        "pe_weekly_change": pe_weekly_change,
        "pb_weekly_change": pb_weekly_change,
        "pb_status": pb_status,
        "data_status": freshness.get("freshness_status", "UNKNOWN"),
        "validation_status": validation_status,
        "source_authority": config.SOURCE_AUTHORITY,
        "primary_source": config.SOURCE_NAME,
        "partial_week": compute_partial_week(current_week, checked_dt),
        "generated_at": generated_at or isoformat_shanghai(checked_dt),
    }
