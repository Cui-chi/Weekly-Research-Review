from __future__ import annotations

from .time_utils import iso_year_week, isoformat_shanghai, parse_date, previous_iso_week


def generate_weekly_fact(config, primary_bars, freshness, validation, generated_at=None):
    if not primary_bars:
        raise ValueError("cannot generate weekly fact without primary bars")
    sorted_bars = sorted(primary_bars, key=lambda item: item.date)
    latest_bar = sorted_bars[-1]
    latest_date = parse_date(latest_bar.date)
    current_year, current_week = iso_year_week(latest_date)
    previous_year, previous_week = previous_iso_week(current_year, current_week)
    current_week_bars = []
    previous_week_bars = []
    for bar in sorted_bars:
        year, week = iso_year_week(parse_date(bar.date))
        if (year, week) == (current_year, current_week):
            current_week_bars.append(bar)
        elif (year, week) == (previous_year, previous_week):
            previous_week_bars.append(bar)
    if not previous_week_bars:
        raise ValueError("previous ISO week has no valid close; refusing to substitute an earlier week")
    current_last = current_week_bars[-1]
    previous_last = previous_week_bars[-1]
    today = parse_date(freshness["checked_at"][:10])
    return {
        "indicator": config.indicator,
        "name": config.name,
        "asset_module": config.asset_module,
        "code": config.code,
        "week_id": "%04d-W%02d" % (current_year, current_week),
        "current_week_last_trade_date": current_last.date,
        "current_week_close": current_last.close,
        "previous_week_last_trade_date": previous_last.date,
        "previous_week_close": previous_last.close,
        "weekly_return": current_last.close / previous_last.close - 1,
        "partial_week": iso_year_week(today) == (current_year, current_week) and today.weekday() < 5,
        "primary_source": config.primary_source,
        "primary_freshness_status": freshness["freshness_status"],
        "historical_validation_source": config.backup_source if validation["validation_status"] != "PRIMARY_ONLY" else None,
        "historical_validation_status": validation["validation_status"],
        "generated_at": generated_at or isoformat_shanghai(),
    }

