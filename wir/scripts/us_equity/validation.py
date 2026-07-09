"""Validation for US-equity series: per-record checks, series checks, NY-aware
freshness, and index cross-source validation against the FRED official channel.

Rules that differ from A-share collectors and must not regress:
- TIPS real yields may be negative: `value > 0` is NOT a legality check there.
- Yields/dollar follow publication-lag freshness, not stock-close freshness.
- Out-of-range values only warn; nothing is auto-corrected.
"""
from __future__ import annotations

from . import config
from .time_utils import (
    business_days_between,
    last_complete_ny_trading_date,
    now_ny,
    parse_date,
)


# ---------- record / series validation ----------

def validate_price_bar(bar):
    errors = []
    if not bar.date:
        errors.append("date is empty")
    for field in ("open", "high", "low", "close"):
        if getattr(bar, field) is None or getattr(bar, field) <= 0:
            errors.append("%s <= 0" % field)
    if not errors:
        if bar.high < bar.open or bar.high < bar.close:
            errors.append("high < open/close")
        if bar.low > bar.open or bar.low > bar.close:
            errors.append("low > open/close")
        if bar.high < bar.low:
            errors.append("high < low")
    return errors


def validate_observation(obs, allow_negative):
    errors = []
    if not obs.date:
        errors.append("date is empty")
    if obs.value is None:
        errors.append("value is missing")
    elif not allow_negative and obs.value <= 0:
        errors.append("value <= 0")
    return errors


def validate_series(records, indicator, previous_latest_date=None):
    cfg = config.indicator_config(indicator)
    allow_negative = cfg.get("allow_negative", False)
    errors = []
    warnings = []
    seen = set()
    prev = None
    for record in records:
        if record.date in seen:
            errors.append("date is duplicated: %s" % record.date)
        seen.add(record.date)
        if prev is not None and record.date <= prev:
            errors.append("dates are not ascending at %s" % record.date)
        prev = record.date
        record_errors = (validate_price_bar(record) if hasattr(record, "close")
                         else validate_observation(record, allow_negative))
        errors.extend("%s: %s" % (record.date, msg) for msg in record_errors)
    if previous_latest_date and records and records[-1].date < previous_latest_date:
        errors.append("latest fetched date is earlier than local latest date")
    warnings.extend(check_ranges(records, indicator))
    return {"errors": errors, "warnings": warnings}


def check_ranges(records, indicator):
    """Advisory only: report out-of-band values, never modify them."""
    bounds = config.RANGE_WARNINGS.get(indicator)
    if not bounds:
        return []
    low, high = bounds
    warnings = []
    for record in records:
        value = record.close if hasattr(record, "close") else record.value
        if value is not None and not (low <= value <= high):
            warnings.append("%s value %.4f outside advisory range [%s, %s]"
                            % (record.date, value, low, high))
    return warnings


# ---------- freshness (New York calendar) ----------

def evaluate_freshness(latest_date, indicator, reference=None):
    """FRESH / UNKNOWN / STALE per indicator publication rules, judged in NY time."""
    if not latest_date:
        return {"freshness_status": "UNKNOWN", "reason": "no observations"}
    cfg = config.indicator_config(indicator)
    latest = parse_date(latest_date)
    ref = reference or now_ny()

    max_calendar = cfg.get("fresh_max_calendar_days")
    if max_calendar is not None:
        # Lagged official publication (e.g. Fed H.10 dollar index).
        age = (ref.date() - latest).days
        if age <= max_calendar:
            return {"freshness_status": "FRESH", "reason": "within publication window (%sd)" % age}
        if age <= cfg.get("unknown_max_calendar_days", max_calendar + 7):
            return {"freshness_status": "UNKNOWN", "reason": "beyond normal publication window (%sd)" % age}
        return {"freshness_status": "STALE", "reason": "publication lag too large (%sd)" % age}

    expected = last_complete_ny_trading_date(ref)
    lag = business_days_between(latest, expected) if latest < expected else 0
    allowance = cfg.get("publication_lag_business_days", 0)
    if lag <= allowance:
        return {"freshness_status": "FRESH", "reason": "lag %sbd within allowance %sbd" % (lag, allowance)}
    if lag == allowance + 1:
        # One extra business day could be a US holiday (no holiday calendar);
        # stay conservative: unknown, never assumed fresh.
        return {"freshness_status": "UNKNOWN", "reason": "lag %sbd; possible US holiday" % lag}
    return {"freshness_status": "STALE", "reason": "lag %sbd exceeds allowance" % lag}


# ---------- cross-source validation (index prices) ----------

def cross_validate_index(bars, backup_closes, reference=None):
    """Compare primary closes vs FRED official-channel closes on common dates."""
    if backup_closes is None:
        return {"status": "UNAVAILABLE", "detail": "backup source unavailable"}
    common = [(bar.date, bar.close, backup_closes[bar.date])
              for bar in bars if bar.date in backup_closes]
    if len(common) < config.CROSS_CHECK_MIN_COMMON_DAYS:
        return {"status": "UNAVAILABLE",
                "detail": "only %s common dates with backup" % len(common)}
    mismatches = [
        {"date": day, "primary": ours, "backup": theirs}
        for day, ours, theirs in common
        if theirs and abs(ours - theirs) / theirs > config.CROSS_CHECK_TOLERANCE
    ]
    if mismatches:
        return {"status": "FAIL", "detail": "close mismatch beyond %.2f%% tolerance"
                % (config.CROSS_CHECK_TOLERANCE * 100), "mismatches": mismatches[:5]}
    backup_latest = max(backup_closes)
    expected = last_complete_ny_trading_date(reference)
    lag = business_days_between(parse_date(backup_latest), expected)
    if lag <= config.BACKUP_FRESH_MAX_BUSINESS_DAYS:
        return {"status": "PASS", "detail": "%s common dates match; backup lag %sbd"
                % (len(common), lag)}
    return {"status": "PASS_WITH_STALE_BACKUP",
            "detail": "%s common dates match; backup lags %sbd" % (len(common), lag)}
