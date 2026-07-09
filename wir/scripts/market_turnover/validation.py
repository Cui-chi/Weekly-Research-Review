from __future__ import annotations

from datetime import datetime

from . import config
from .time_utils import SHANGHAI_TZ, is_after_close, parse_date, previous_weekday


TOTAL_TOLERANCE_CNY = 1.0  # allow sub-元 float rounding


def validate_record(record):
    """Single-day validation. Returns a list of error strings (empty = valid)."""
    errors = []
    if not record.date:
        errors.append("date is empty")
    sse = record.sse_stock_amount_cny
    szse = record.szse_stock_amount_cny
    total = record.total_a_share_amount_cny
    if sse is None:
        errors.append("sse_stock_amount_cny is missing")
    elif sse <= 0:
        errors.append("sse_stock_amount_cny <= 0")
    if szse is None:
        errors.append("szse_stock_amount_cny is missing")
    elif szse <= 0:
        errors.append("szse_stock_amount_cny <= 0")
    if total is None:
        errors.append("total_a_share_amount_cny is missing")
    elif total <= 0:
        errors.append("total_a_share_amount_cny <= 0")
    if sse is not None and szse is not None and total is not None:
        if abs(total - (sse + szse)) > TOTAL_TOLERANCE_CNY:
            errors.append("total != sse + szse")
    return errors


def check_magnitude(record):
    """Non-blocking unit/magnitude sanity check. Returns list of warning strings."""
    warnings = []
    for name, value in (
        ("sse_stock_amount_cny", record.sse_stock_amount_cny),
        ("szse_stock_amount_cny", record.szse_stock_amount_cny),
    ):
        if value is None:
            continue
        if value < config.SINGLE_MARKET_MIN_CNY:
            warnings.append(
                "%s on %s is below %.0f元 (%.2f亿元); possible unit error"
                % (name, record.date, config.SINGLE_MARKET_MIN_CNY, value / config.YI_TO_CNY)
            )
        elif value > config.SINGLE_MARKET_MAX_CNY:
            warnings.append(
                "%s on %s is above %.0f元 (%.2f亿元); possible unit error"
                % (name, record.date, config.SINGLE_MARKET_MAX_CNY, value / config.YI_TO_CNY)
            )
    return warnings


def mark_validation_status(records):
    marked = []
    for record in records:
        errors = validate_record(record)
        record.validation_status = "PASS" if not errors else "FAIL"
        marked.append(record)
    return marked


def validate_series(records, previous_latest_date=None):
    errors = []
    warnings = []
    dates = [r.date for r in records]
    if len(set(dates)) != len(dates):
        errors.append("date is duplicated")
    if dates != sorted(dates):
        errors.append("date is not strictly ascending")
    if previous_latest_date and dates:
        if max(dates) < previous_latest_date:
            errors.append("latest fetched date is earlier than local latest date")
    for record in records:
        record_errors = validate_record(record)
        if record_errors:
            errors.append("%s: %s" % (record.date, "; ".join(record_errors)))
        warnings.extend(check_magnitude(record))
    sorted_records = sorted(records, key=lambda item: item.date)
    for idx in range(1, len(sorted_records)):
        prev = sorted_records[idx - 1]
        current = sorted_records[idx]
        if prev.total_a_share_amount_cny and current.total_a_share_amount_cny:
            change = abs(current.total_a_share_amount_cny / prev.total_a_share_amount_cny - 1)
            if change > config.EXTREME_JUMP_THRESHOLD:
                warnings.append(
                    "%s total turnover jump %.4f exceeds %.4f (advisory only)"
                    % (current.date, change, config.EXTREME_JUMP_THRESHOLD)
                )
    return {"errors": errors, "warnings": warnings}


def evaluate_freshness(records, checked_at=None):
    checked_at = checked_at or datetime.now(SHANGHAI_TZ)
    latest = max((r.date for r in records), default=None)
    if not latest:
        return {
            "latest_trade_date": None,
            "freshness_status": "UNKNOWN",
            "freshness_reason": "no usable turnover records",
            "checked_at": checked_at.isoformat(),
        }
    latest_date = parse_date(latest)
    today = checked_at.date()
    weekday = today.weekday()
    if weekday >= 5:
        expected = previous_weekday(today)
        if latest_date >= expected:
            status, reason = "FRESH", "weekend; latest date is the prior weekday or later"
        else:
            status, reason = "STALE", "weekend; latest date is earlier than the prior weekday"
    else:
        if latest_date == today:
            status, reason = "FRESH", "weekday; latest date is today"
        elif latest_date == previous_weekday(today) and not is_after_close(checked_at):
            status, reason = "FRESH", "weekday before close; latest date is previous weekday"
        elif latest_date < previous_weekday(today):
            status, reason = "STALE", "weekday; latest date is earlier than previous weekday"
        else:
            status, reason = "UNKNOWN", "weekday after close or possible holiday without a trading calendar"
    return {
        "latest_trade_date": latest,
        "freshness_status": status,
        "freshness_reason": reason,
        "checked_at": checked_at.isoformat(),
    }


def derive_validation_status(records, backup_available=False, backup_stale=False):
    """Derive the indicator-level validation status.

    Both markets are sourced from their own exchange's official statistics, which
    is the highest-authority tier. There is no independent stock-only-split source
    of equal authority, so the healthy state is PRIMARY_ONLY rather than PASS.
    """
    valid = [r for r in records if not validate_record(r)]
    if not valid:
        if not records:
            return "UNAVAILABLE"
        return "FAIL"
    if not backup_available:
        return "PRIMARY_ONLY"
    if backup_stale:
        return "PASS_WITH_STALE_BACKUP"
    return "PASS"
