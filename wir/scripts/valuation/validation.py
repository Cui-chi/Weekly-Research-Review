from __future__ import annotations

from datetime import datetime

from . import config
from .time_utils import SHANGHAI_TZ, parse_date, previous_weekday, weekdays_between


def validate_bar(bar, pb_required=False):
    """Single-observation validation. Returns error strings (empty = valid).

    pb is nullable by design (the official source does not cover every index);
    when present it must be positive. pe_ttm is the core field and required.
    """
    errors = []
    if not bar.date:
        errors.append("date is empty")
    if bar.pe_ttm is None:
        errors.append("pe_ttm is missing")
    elif bar.pe_ttm <= 0:
        errors.append("pe_ttm <= 0")
    if bar.pb is None:
        if pb_required:
            errors.append("pb is missing")
    elif bar.pb <= 0:
        errors.append("pb <= 0")
    return errors


def check_ranges(bar):
    """Advisory range warnings from configurable thresholds; never auto-corrects."""
    warnings = []
    for field, bounds in config.RANGE_WARNINGS.items():
        value = getattr(bar, field, None)
        if value is None:
            continue
        if value < bounds["min"] or value > bounds["max"]:
            warnings.append(
                "%s on %s is %.4f, outside advisory range [%s, %s]"
                % (field, bar.date, value, bounds["min"], bounds["max"])
            )
    return warnings


def mark_validation_status(bars):
    marked = []
    for bar in bars:
        errors = validate_bar(bar)
        bar.validation_status = "PASS" if not errors else "FAIL"
        marked.append(bar)
    return marked


def validate_series(bars, previous_latest_date=None):
    errors = []
    warnings = []
    dates = [bar.date for bar in bars]
    if len(set(dates)) != len(dates):
        errors.append("date is duplicated")
    if dates != sorted(dates):
        errors.append("date is not strictly ascending")
    if previous_latest_date and dates:
        if max(dates) < previous_latest_date:
            errors.append("latest fetched date is earlier than local latest date")
    for bar in bars:
        bar_errors = validate_bar(bar)
        if bar_errors:
            errors.append("%s: %s" % (bar.date, "; ".join(bar_errors)))
        warnings.extend(check_ranges(bar))
    return {"errors": errors, "warnings": warnings}


def evaluate_freshness(bars, checked_at=None):
    """Valuation-specific freshness.

    Official valuation series are published after the close, typically visible
    T+0 evening or T+1. We therefore do NOT reuse the intraday price logic:
    - 0~1 weekdays behind today -> FRESH (normal publication lag)
    - 2 weekdays behind        -> UNKNOWN (possible holiday; no trading calendar)
    - more                     -> STALE
    """
    checked_at = checked_at or datetime.now(SHANGHAI_TZ)
    latest = max((bar.date for bar in bars), default=None)
    if not latest:
        return {
            "latest_observation_date": None,
            "freshness_status": "UNKNOWN",
            "freshness_reason": "no usable valuation records",
            "checked_at": checked_at.isoformat(),
        }
    latest_date = parse_date(latest)
    today = checked_at.date()
    if today.weekday() >= 5:
        expected = previous_weekday(today)
        gap = weekdays_between(latest_date, expected)
        if gap <= 1:
            status, reason = "FRESH", "weekend; latest observation within publication lag"
        elif gap == 2:
            status, reason = "UNKNOWN", "weekend; two weekdays behind, possible holiday"
        else:
            status, reason = "STALE", "weekend; observation older than publication lag allows"
    else:
        gap = weekdays_between(latest_date, today)
        if gap <= 1:
            status, reason = "FRESH", "within valuation publication lag (T+1)"
        elif gap == 2:
            status, reason = "UNKNOWN", "two weekdays behind; possible holiday without a trading calendar"
        else:
            status, reason = "STALE", "observation older than publication lag allows"
    return {
        "latest_observation_date": latest,
        "freshness_status": status,
        "freshness_reason": reason,
        "checked_at": checked_at.isoformat(),
    }


def derive_validation_status(bars):
    """Official single source: valid data => PRIMARY_ONLY (no second official
    same-caliber source exists to cross-validate against)."""
    if not bars:
        return "UNAVAILABLE"
    valid = [bar for bar in bars if not validate_bar(bar)]
    if not valid:
        return "FAIL"
    return "PRIMARY_ONLY"
